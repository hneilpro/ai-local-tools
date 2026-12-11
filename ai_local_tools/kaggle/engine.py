"""The Kaggle engine behind docs/kaggle-engine-interface.md.

Merged in from the former standalone overflow lane (DECISIONS 0009,
0011) and reconciled with the live runner (0012): the kernel is
``runner.py``, the one parameterized script proven live on Kaggle
2026-12-11 (background on CPU, upscale on a T4; expand quality-failed
and object-removal conditional, so neither is app-eligible). A run is
that file verbatim plus a JOB_CONFIG and hash-pinned embedded inputs,
assembled by ``dispatch.assemble_script`` -- the same path the manual
run-folder builder uses, so the two cannot drift. The placeholder
template and the manifest shape guessed for it are gone; this speaks
the runner's real config and summary.json (``images``, not items).

What is deliberately NOT here is a credential or a way to ask for one.
One runtime seam remains, supplied from the owner's secure local
config / credential store and never committed:

- Auth: a callable that adds authentication to a prepared request
  (client.py). Used only for the read-only live quota snapshot.
- Transport: the reviewed push/poll/pull helper, an object with
  ``push(job) -> remote_id``, ``status(remote_id) -> dict``,
  ``pull(remote_id, dest_dir) -> {"outputs": [{"name", "sha256"}]}``
  and optionally ``cancel(remote_id)``. ``job`` carries the assembled
  validated script, private kernel metadata (when a kernel id is
  configured), the upload-safe manifest, the runner config, and the
  explicit file allowlist with local paths for the transport's own
  reading -- local paths never enter the manifest or anything
  uploaded. The transport must upload exactly that, read visibility
  back private (client.require_private), and never log signed URLs
  or headers. See docs/kaggle.md.

Config names a factory as ``"module:factory"`` under
``kaggle_transport`` / ``kaggle_auth`` (an owner-local module outside
this repo), or tests inject ``_kaggle_transport`` / ``_kaggle_auth``
directly. Until a transport is configured, dispatch refuses plainly
and nothing uploads: the runner is live-proven, this app path through
a transport is not yet, and health() says exactly that. (The app path
was proven for the background recipe on 2026-12-11 once the owner's
transport was configured — TIMELINE.md; GPU recipes through the app
remain untested.)

Refusals are mechanical only: ineligible recipe, a size past the
proven limit, quota unknown or genuinely insufficient (gate_run, with
margin, session cap and reset boundary; CPU work spends no GPU
quota), validator errors, a hash that does not match, a missing
transport. Per-project never-upload is enforced by routing before a
job ever reaches here. No content ceiling is coded in this repo; an
owner policy hook may add its own rules outside it.
"""
from __future__ import annotations

import base64
import hashlib
import importlib
import json
import shutil
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .. import routing
from . import client, dispatch as run_dispatch, runner
from .metadata import kernel_metadata
from .quota import AcceleratorQuota, QuotaSnapshot, gate_run, parse_quota_response
from .validate import check_kernel_metadata, errors, scan_secrets, validate_job

RUNNER_PATH = run_dispatch.RUNNER_PATH
# App recipe -> runner tool. Only eligible recipes appear: expand
# quality-failed live and object-removal is conditional (routing.KAGGLE),
# and the runner's generation tools are not app recipes at all.
_RECIPE_TOOLS = {"faithful-enhance": "enhance", "upscale": "upscale",
                 "background": "background"}
_TOOL_RECIPES = {tool: recipe for recipe, tool in _RECIPE_TOOLS.items()}
# Proven upscale ceiling (2026-12-11, DECISIONS 0013): 3x / 5760px /
# 18.7 MP fit one T4 in 78.2s. 4x was then tested off-runner to
# 5120x2880: no OOM (12.1 GB) but an 813.7s time cliff and no quality
# case (3x already gained nothing over 2x); 8192px stays untested. The
# cliff is content/size dependent, not a clean limit, so the gate does
# not move and quota is not spent finding out inside a user's job.
MAX_KAGGLE_SCALE, MAX_KAGGLE_EDGE = 3.0, 5760


def _past_proven_upscale(params):
    params = params or {}
    return (float(params.get("scale") or 2) > MAX_KAGGLE_SCALE
            or int(params.get("longest_edge") or 0) > MAX_KAGGLE_EDGE)
_STATUS = {"queued": "queued", "pending": "queued", "running": "running",
           "done": "done", "complete": "done", "completed": "done", "success": "done",
           "failed": "failed", "error": "failed", "cancelled": "failed", "canceled": "failed"}
# Params that must never ride along: local paths and anything credential-shaped.
_DROP_PARAMS = {"mask_path", "path", "paths", "source", "dest"}


class KaggleRefused(RuntimeError):
    """A mechanical refusal. Nothing was uploaded, ever, when this raises."""


def _factory(spec, cfg):
    """'module:factory' from local config -> factory(cfg). Errors stay
    generic on purpose: a local module name is local information."""
    try:
        module, _, name = str(spec).partition(":")
        return getattr(importlib.import_module(module), name)(cfg)
    except Exception:
        return None


def _upload_safe_params(params):
    safe = {}
    for key, value in dict(params or {}).items():
        low = str(key).lower()
        if low in _DROP_PARAMS or low.endswith("_path") or "token" in low or "secret" in low:
            continue
        if isinstance(value, (str, int, float, bool)) or value is None:
            safe[str(key)] = value
    return safe


def runner_config(job_id, recipe, params, frames, cfg):
    """One app job as the live runner's real config (runner.validate_config).

    Params are filtered to the tool's own keys -- the app recipe carries
    tool/label/size_policy-for-local and the runner refuses unknown keys
    on purpose. Items are frame-0001 and so on; original names stay home.
    """
    tool = _RECIPE_TOOLS[recipe]
    known = runner.PARAM_DEFAULTS[tool]
    clean = {k: v for k, v in dict(params or {}).items() if k in known}
    config = {"job_id": job_id, "tool": tool, "params": clean,
              "seed": int((params or {}).get("seed", 1234)),
              "items": [{"name": Path(f["name"]).stem, "input": f["name"]}
                        for f in frames]}
    if cfg.get("kaggle_self_deadline_minutes"):
        config["self_deadline_minutes"] = float(cfg["kaggle_self_deadline_minutes"])
    try:
        return runner.validate_config(config)
    except ValueError as e:
        raise KaggleRefused(f"runner refused this config: {e}. Nothing was uploaded.") from e


def render_kernel(job_id, recipe, params, frames, files, cfg):
    """(assembled script, runner config): runner.py verbatim plus this
    run's JOB_CONFIG and the allowlisted frames, hash-pinned and renamed.
    No local path or credential anywhere in it."""
    config = runner_config(job_id, recipe, params, frames, cfg)
    embedded = {}
    for f in files:
        data = Path(f["path"]).read_bytes()
        embedded[f["name"]] = {"bytes": len(data), "sha256": f["sha256"],
                               "b64": base64.b64encode(data).decode()}
    return run_dispatch.assemble_script(config, embedded), config


def outputs_from_summary(summary):
    """The runner's summary.json -> [{name, sha256}]. Real shape, from the
    live runs: ``images`` rows of {name, file, sha256, seconds, pixel QA},
    plus ``errors`` and ``finished``. Extra files (background masks) are
    named inside a row, never as an image; the engine still requires
    every expected frame output by name and hash, so a summary with an
    error row and a missing frame can never read as done."""
    return [{"name": str(row["file"]), "sha256": str(row.get("sha256") or "")}
            for row in (summary or {}).get("images") or [] if row.get("file")]


class KaggleEngine:
    name = "kaggle"

    def __init__(self, cfg):
        self.cfg = cfg or {}
        self._transport = self._auth = self._unset = object()
        self._cancelled = threading.Event()
        self._current_remote = None
        self._quota_cache = None

    # -- runtime seams -------------------------------------------------
    def _get_transport(self):
        if self._transport is self._unset:
            self._transport = self.cfg.get("_kaggle_transport")
            if self._transport is None and self.cfg.get("kaggle_transport"):
                self._transport = _factory(self.cfg["kaggle_transport"], self.cfg)
        return self._transport

    def _get_auth(self):
        if self._auth is self._unset:
            self._auth = self.cfg.get("_kaggle_auth")
            if self._auth is None and self.cfg.get("kaggle_auth"):
                self._auth = _factory(self.cfg["kaggle_auth"], self.cfg)
        return self._auth

    def _missing(self):
        return ([] if self._get_transport() is not None
                else ["no reviewed push/poll/pull transport configured"])

    def _now(self):
        fn = self.cfg.get("_kaggle_now")
        return fn() if callable(fn) else datetime.now(timezone.utc)

    # -- contract: health / quota / estimate ---------------------------
    def health(self):
        missing = self._missing()
        wired = not missing
        return {"engine": "kaggle", "ok": wired, "dispatch_wired": wired,
                "token_configured": bool(self.cfg.get("kaggle_token_configured")
                                         or self._get_auth() or self._get_transport()),
                "status": "runner-live-proven-app-path-proven-background",
                "kernel": runner.KERNEL_SLUG,
                "detail": ("Kaggle runner live-proven (2026-12-11) and dispatch wired; "
                           "this app path through the configured transport is proven "
                           "only by a recorded run in TIMELINE.md, never assumed."
                           if wired else
                           "Kaggle runner live-proven (2026-12-11), live dispatch not "
                           "wired yet: " + "; ".join(missing) + ". Kaggle jobs fail "
                           "plainly and nothing uploads today.")}

    def _snapshot(self):
        """Live quota snapshot when one is readable, else None. Injected
        snapshot (tests / owner helper) first, then the read-only API
        call through the injected auth, cached a minute."""
        injected = self.cfg.get("_kaggle_quota_snapshot")
        if isinstance(injected, QuotaSnapshot):
            return injected, "handed-in live snapshot"
        if isinstance(injected, dict):
            return parse_quota_response(injected), "handed-in live snapshot"
        auth = self._get_auth()
        if auth is None:
            return None, None
        if self._quota_cache and time.monotonic() - self._quota_cache[0] < 60:
            return self._quota_cache[1], "live Kaggle quota API"
        try:
            snap = client.fetch_quota(auth)
        except Exception:
            return None, "live quota read failed; remaining stays unknown, never guessed"
        self._quota_cache = (time.monotonic(), snap)
        return snap, "live Kaggle quota API"

    def quota(self, frames=0, recipe=None, params=None):
        q = routing.quota(self.cfg, frames, recipe, params)
        snap, source = self._snapshot()
        if snap is not None and snap.gpu is not None:
            q["quota_hours_remaining"] = round(snap.gpu.remaining.total_seconds() / 3600, 3)
            q["weekly_quota_hours"] = round(snap.gpu.total_time_allowed.total_seconds() / 3600, 3)
            q["quota_source"] = source
            if q["accelerator"] != "cpu":  # a CPU kernel spends no GPU quota
                q["enough"] = q["estimated_quota_hours"] <= q["quota_hours_remaining"]
        elif q["quota_hours_remaining"] is not None:
            q["quota_source"] = "local config (not a live read)"
        else:
            q["quota_source"] = source or "unknown (no live snapshot readable)"
        return q

    def estimate(self, asset, params):
        recipe = (params or {}).get("recipe") or _TOOL_RECIPES.get((params or {}).get("tool"))
        if not recipe or not routing.eligibility(recipe)["eligible"]:
            # A recipe that has not earned a rate does not borrow SeedVR2's.
            return {"seconds": None, "quota": self.quota(0),
                    "detail": routing.eligibility(recipe)["reason"] if recipe
                              else "no Kaggle recipe for this tool yet"}
        if recipe == "upscale" and _past_proven_upscale(params):
            return {"seconds": None, "quota": self.quota(0, recipe),
                    "detail": f"past the proven {MAX_KAGGLE_SCALE:g}x/{MAX_KAGGLE_EDGE}px; "
                              "4x tested off-runner only to 5120px hit an 813.7s time "
                              "cliff (no OOM, no quality case; 8192px untested), so "
                              "Kaggle dispatch refuses it"}
        q = self.quota(1, recipe, params)
        return {"seconds": q["estimated_seconds"],
                "detail": q["estimate_basis"], "quota": q}

    # -- job records (local only; never uploaded) ----------------------
    def _jobs_dir(self):
        base = Path(self.cfg.get("data_dir") or ".") / "kaggle-jobs"
        base.mkdir(parents=True, exist_ok=True)
        return base

    def _save(self, record):
        path = self._jobs_dir() / f"{record['job_id']}.json"
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        tmp.replace(path)

    def _load(self, job_id):
        if not str(job_id).replace("-", "").isalnum():
            raise KaggleRefused("unknown Kaggle job id")
        path = self._jobs_dir() / f"{job_id}.json"
        if not path.is_file():
            raise KaggleRefused(f"unknown Kaggle job {job_id!r}; no local record")
        return json.loads(path.read_text(encoding="utf-8"))

    # -- contract: dispatch / poll / pull_verify / run / cancel --------
    def dispatch(self, manifest):
        recipe = (manifest or {}).get("recipe")
        frames = list((manifest or {}).get("frames") or [])
        elig = routing.eligibility(recipe)
        if not elig["eligible"]:
            raise KaggleRefused(f"Not Kaggle-eligible yet: {elig['reason']}. Nothing was uploaded.")
        if not frames:
            raise KaggleRefused("Kaggle dispatch needs at least one frame. Nothing was uploaded.")
        missing = self._missing()
        if missing:
            raise KaggleRefused("Kaggle live dispatch is not wired yet: " + "; ".join(missing)
                                + ". Nothing was uploaded.")
        tool = _RECIPE_TOOLS[recipe]
        accelerator = runner.TOOLS[tool]["accelerator"]
        params = dict(manifest.get("params") or {})
        if recipe == "upscale" and _past_proven_upscale(params):
            raise KaggleRefused(
                f"Kaggle upscale is proven to {MAX_KAGGLE_SCALE:g}x / {MAX_KAGGLE_EDGE}px "
                "(18.7 MP, one T4, 2026-12-11); 4x tested off-runner only to 5120px "
                "took 813.7s — a content/size-dependent time cliff, no OOM and no "
                "quality case, 8192px untested — so this stays local or comes down "
                "a size. Nothing was uploaded.")
        script = RUNNER_PATH.read_text(encoding="utf-8")
        issues = errors(validate_job(script, {"accelerator": accelerator}))
        if issues:
            raise KaggleRefused("Runner failed the pre-push validator ("
                                + "; ".join(f"{i.code} line {i.line}" for i in issues)
                                + "). Nothing was uploaded.")

        # Verify every listed frame on disk against its manifest hash, and
        # rename it for upload: original names and folders stay home.
        upload_frames, files = [], []
        for n, frame in enumerate(frames, 1):
            source = Path(frame["path"])
            if not source.is_file():
                raise KaggleRefused(f"frame {n} is not readable. Nothing was uploaded.")
            digest = client.sha256_file(source)
            if frame.get("sha256") and frame["sha256"] != digest:
                raise KaggleRefused(f"frame {n} changed since it was queued (hash mismatch). "
                                    "Nothing was uploaded.")
            name = f"frame-{n:04d}{source.suffix.lower() or '.png'}"
            upload_frames.append({"name": name, "sha256": digest,
                                  "output": f"frame-{n:04d}.png"})
            files.append({"name": name, "path": str(source), "sha256": digest})

        upload_manifest = {"recipe": recipe,
                           "params": _upload_safe_params(manifest.get("params")),
                           "frames": upload_frames}
        if scan_secrets(json.dumps(upload_manifest)):
            raise KaggleRefused("Manifest carries a secret-shaped string (value withheld). "
                                "Nothing was uploaded.")

        # Real quota, re-checked here, whatever routing estimated earlier.
        q = self.quota(len(frames), recipe, params)
        snap, _ = self._snapshot()
        if snap is None and q["quota_hours_remaining"] is not None:
            total = timedelta(hours=q["weekly_quota_hours"])
            snap = QuotaSnapshot(None, AcceleratorQuota(
                total - timedelta(hours=q["quota_hours_remaining"]), timedelta(0), total), None)
        decision = gate_run(
            accelerator, timedelta(seconds=q["estimated_seconds"]), snap, now=self._now(),
            safety_margin=timedelta(minutes=float(self.cfg.get("kaggle_quota_safety_minutes", 30))))
        if not decision.allowed:
            raise KaggleRefused("Kaggle quota gate refused: " + "; ".join(decision.reasons)
                                + f" (estimate {q['estimated_quota_hours']} h, remaining "
                                f"{q['quota_hours_remaining']}, resets {q['reset_at_utc']}). "
                                "Nothing was uploaded.")

        metadata = None
        if self.cfg.get("kaggle_kernel_id"):
            if not self.cfg.get("kaggle_enable_internet"):
                raise KaggleRefused(
                    "the runner downloads its pinned, hash-verified models, so the "
                    "kernel needs internet: set kaggle_enable_internet in local config, "
                    "out loud. Nothing was uploaded.")
            metadata = kernel_metadata(
                self.cfg["kaggle_kernel_id"],
                self.cfg.get("kaggle_kernel_title", runner.KERNEL_SLUG),
                code_file="image_job.py", accelerator=accelerator, is_private=True,
                enable_internet=bool(self.cfg.get("kaggle_enable_internet")),
                dataset_sources=list(self.cfg.get("kaggle_dataset_sources") or []))
            bad = check_kernel_metadata(metadata,
                                        allow_internet=bool(self.cfg.get("kaggle_enable_internet")))
            if bad:
                raise KaggleRefused("Kernel metadata failed the private/internet gate. "
                                    "Nothing was uploaded.")

        fingerprint = hashlib.sha256(json.dumps(
            {"manifest": upload_manifest, "script": hashlib.sha256(script.encode()).hexdigest()},
            sort_keys=True).encode()).hexdigest()
        job_id = "k-" + fingerprint[:16]
        existing = self._jobs_dir() / f"{job_id}.json"
        if existing.is_file():
            record = json.loads(existing.read_text(encoding="utf-8"))
            if record.get("status") in ("queued", "running", "done"):
                return job_id  # idempotent: same work never spends quota twice

        rendered, config = render_kernel(job_id, recipe, upload_manifest["params"],
                                         upload_frames, files, self.cfg)
        limit = int(self.cfg.get("kaggle_max_script_bytes", run_dispatch.MAX_SCRIPT_BYTES))
        if len(rendered.encode()) > limit:
            raise KaggleRefused(
                f"rendered kernel is {len(rendered.encode())} bytes, over the {limit}-byte "
                "script gate: embedded inputs suit a few small frames, and the private "
                "dataset route for large batches is not built yet. Nothing was uploaded.")
        remote_id = self._get_transport().push(
            {"job_id": job_id, "code_file": "image_job.py", "script": rendered,
             "metadata": metadata, "manifest": upload_manifest, "files": files,
             "runner_config": config, "accelerator": accelerator,
             "quota_estimate": q})
        self._current_remote = str(remote_id)
        self._save({"job_id": job_id, "remote_id": str(remote_id), "status": "queued",
                    "recipe": recipe, "frames": upload_frames,
                    "local_frames": [{"asset_id": f.get("asset_id"), "rel_path": f.get("rel_path")}
                                     for f in frames],
                    "quota_estimate": q, "created_at": self._now().isoformat(),
                    "detail": "dispatched", "quota_hours_used": None})
        return job_id

    def poll(self, job_id):
        record = self._load(job_id)
        if record["status"] in ("done", "failed"):
            return {"status": record["status"], "detail": record.get("detail", ""),
                    "quota_hours_used": record.get("quota_hours_used")}
        transport = self._get_transport()
        if transport is None:
            raise KaggleRefused("no Kaggle transport configured; the job cannot be polled")
        raw = transport.status(record["remote_id"]) or {}
        status = _STATUS.get(str(raw.get("status", "")).lower(), "running")
        record.update(status=status, detail=client.scrub(str(raw.get("detail", "")))[:300],
                      quota_hours_used=raw.get("quota_hours_used"))
        self._save(record)
        return {"status": status, "detail": record["detail"],
                "quota_hours_used": record["quota_hours_used"]}

    def pull_verify(self, job_id, dest):
        record = self._load(job_id)
        transport = self._get_transport()
        if transport is None:
            raise KaggleRefused("no Kaggle transport configured; results cannot be pulled")
        staging = self._jobs_dir() / f"{job_id}-out"
        if staging.exists():
            shutil.rmtree(staging)
        staging.mkdir(parents=True)
        result = transport.pull(record["remote_id"], staging) or {}
        outputs = list(result.get("outputs") or [])
        if not outputs and isinstance(result.get("summary"), dict):
            outputs = outputs_from_summary(result["summary"])
        if not outputs and (staging / "summary.json").is_file():
            outputs = outputs_from_summary(
                json.loads((staging / "summary.json").read_text(encoding="utf-8")))
        reported = {str(o.get("name")): str(o.get("sha256") or "") for o in outputs}
        verified = []
        for frame in record["frames"]:  # every frame, or no success at all
            name, path = frame["output"], staging / frame["output"]
            if Path(name).name != name or not path.is_file():
                raise KaggleRefused(f"Kaggle result is missing {name}; no partial success")
            digest = client.sha256_file(path)
            if not reported.get(name):
                raise KaggleRefused(f"Kaggle result carries no hash for {name}; unverified is not done")
            if reported[name] != digest:
                raise KaggleRefused(f"Kaggle result hash mismatch for {name}; refusing it")
            verified.append((name, path, digest))
        dest = Path(dest)
        if len(verified) == 1:
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_name(dest.name + ".kaggle-tmp")
            shutil.copyfile(verified[0][1], tmp)
            if client.sha256_file(tmp) != verified[0][2]:
                tmp.unlink(missing_ok=True)
                raise KaggleRefused("pulled result changed while landing; refusing it")
            tmp.replace(dest)
            landed = {"path": str(dest), "sha256": verified[0][2]}
        else:
            dest.mkdir(parents=True, exist_ok=True)
            for name, path, _ in verified:
                tmp = dest / (name + ".kaggle-tmp")
                shutil.copyfile(path, tmp); tmp.replace(dest / name)
            landed = {"path": str(dest),
                      "sha256": hashlib.sha256("".join(d for _, _, d in verified).encode()).hexdigest(),
                      "outputs": [{"name": n, "sha256": d} for n, _, d in verified]}
        shutil.rmtree(staging, ignore_errors=True)
        record.update(status="done", detail="pulled and hash-verified")
        self._save(record)
        return landed

    def run(self, source, params, dest):
        params = dict(params or {})
        recipe = params.get("recipe") or _TOOL_RECIPES.get(params.get("tool"))
        if not recipe:
            raise KaggleRefused(f"tool {params.get('tool')!r} has no Kaggle recipe yet. "
                                "Nothing was uploaded.")
        source = Path(source)
        job_id = self.dispatch({"recipe": recipe, "params": params, "frames": [
            {"asset_id": None, "rel_path": source.name,
             "sha256": client.sha256_file(source) if source.is_file() else None,
             "path": str(source)}],
            "quota_estimate": self.quota(1, recipe, params)})
        sleep = self.cfg.get("_kaggle_sleep") or time.sleep
        deadline = time.monotonic() + float(self.cfg.get("kaggle_timeout_seconds", 4 * 3600))
        while True:
            if self._cancelled.is_set():
                raise KaggleRefused("Kaggle job cancelled locally; no result was landed")
            state = self.poll(job_id)
            if state["status"] == "done":
                break
            if state["status"] == "failed":
                raise RuntimeError(f"Kaggle job failed: {state['detail'] or 'no detail reported'}")
            if time.monotonic() > deadline:
                raise TimeoutError("Kaggle job gave no result before the timeout; "
                                   "it may still be running and spending quota")
            sleep(float(self.cfg.get("kaggle_poll_seconds", 20)))
        landed = self.pull_verify(job_id, dest)
        return {"engine": "kaggle", "job_id": job_id, "sha256": landed["sha256"],
                "quota_hours_used": state.get("quota_hours_used")}

    def cancel(self):
        self._cancelled.set()
        transport = self._get_transport()
        stop = getattr(transport, "cancel", None)
        if stop and self._current_remote:
            try:
                stop(self._current_remote)
            except Exception:
                return False
        return True
