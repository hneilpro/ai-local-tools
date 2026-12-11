"""Engine routing: this machine's GPU first, the internal Kaggle engine when it is busy. Interface, detection, estimates and guidance
live here; real dispatch goes through ai_local_tools.kaggle
through engines.KaggleEngine and is never faked.

Precedence, always: per-project never-upload > per-job override >
persisted global mode (auto | local | kaggle). A project whose upload
policy is still "ask" is never uploaded silently by Auto: the caller
gets a 409 with the exact explicit-Kaggle payload instead. Content
policy is not coded here: eligibility is hardware/recipe proof, privacy
is the project flag, and an owner policy hook may add its own rules.
"""
import json, shutil, subprocess, time, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

MODES = ("auto", "local", "kaggle")
POLICIES = ("ask", "allow", "never")
CPU_RECIPES = ("document-cleanup", "convert", "near-duplicates", "contact-sheet", "batch-rename-plan")
# Fits a 15 GiB T4 AND the recipe is proven there. Anything else says why.
KAGGLE = {
 "faithful-enhance": (True, "SeedVR2 INT8 proven on a T4; fits 15 GiB"),
 "upscale": (True, "SeedVR2 INT8 proven on a T4; fits 15 GiB at v1 sizes"),
 "background": (False, "BiRefNet fits a T4, but this recipe is not proven on Kaggle yet"),
 "expand-canvas": (False, "edit-model graph template not verified yet"),
 "object-remove": (False, "edit-model graph template not verified yet"),
 "face-restore": (False, "interface only until the model licence is settled"),
 "old-photo": (False, "edit-model graph template not verified yet"),
 "document-cleanup": (False, "CPU tool; no GPU needed"),
 "convert": (False, "CPU tool; no GPU needed"),
}
def eligibility(recipe):
    ok, why = KAGGLE.get(recipe, (False, "not a GPU recipe"))
    return {"eligible": ok, "reason": why, "hardware": "2x T4 15 GiB"}

def global_mode(store):
    m = store.kv_get("routing_mode") or store.cfg.get("routing_mode", "auto")
    return m if m in MODES else "auto"
def set_global_mode(store, mode):
    if mode not in MODES: raise ValueError(f"routing mode must be one of {', '.join(MODES)}")
    store.kv_set("routing_mode", mode); return mode

def _run(cfg, argv):
    fn = cfg.get("_gpu_runner")
    if fn: return fn(argv)
    kw = {}
    import sys
    if sys.platform == "win32": kw["creationflags"] = subprocess.CREATE_NO_WINDOW
    r = subprocess.run(argv, capture_output=True, text=True, timeout=4, **kw)
    if r.returncode: raise RuntimeError((r.stderr or "probe failed")[:200])
    return r.stdout

def probe_gpu(cfg):
    """busy | free | unknown, with evidence. Injectable for tests via
    cfg['gpu_state_override'] or cfg['_gpu_runner'] / cfg['_comfy_queue']."""
    if cfg.get("gpu_state_override"):
        return {**cfg["gpu_state_override"], "source": "configured override (test/demo)"}
    if cfg.get("gpu_probe") == "off":
        return {"state": "unknown", "detail": "GPU probe off in config", "reasons": [], "source": "config"}
    cached = cfg.get("_gpu_cache")
    if cached and time.monotonic() - cached[0] < 10: return cached[1]
    reasons, vram, occupants, queue, seen = [], None, [], None, False
    exe = cfg.get("nvidia_smi_path") or shutil.which("nvidia-smi")
    if exe:
        try:
            out = _run(cfg, [exe, "--query-gpu=name,memory.used,memory.total,utilization.gpu",
                             "--format=csv,noheader,nounits"]).strip().splitlines()[0]
            name, used, total, util = [x.strip() for x in out.split(",")]
            vram = {"name": name, "used_gb": round(float(used) / 1024, 1),
                    "total_gb": round(float(total) / 1024, 1), "util_pct": float(util)}
            seen = True
            if vram["used_gb"] >= float(cfg.get("gpu_busy_vram_gb", 4)):
                reasons.append(f"{vram['used_gb']} GB VRAM in use")
            apps = _run(cfg, [exe, "--query-compute-apps=process_name,used_memory",
                              "--format=csv,noheader,nounits"]).strip()
            for line in apps.splitlines():
                if "," in line:
                    proc, mem = [x.strip() for x in line.rsplit(",", 1)]
                    if float(mem) >= 512: occupants.append(Path(proc).name)
            if occupants: reasons.append("GPU held by " + ", ".join(sorted(set(occupants))))
        except Exception:
            pass
    try:
        fn = cfg.get("_comfy_queue")
        if fn: queue = int(fn())
        else:
            with urllib.request.urlopen(cfg["comfyui_url"].rstrip("/") + "/queue", timeout=1.5) as r:
                d = json.loads(r.read()); queue = len(d.get("queue_running", [])) + len(d.get("queue_pending", []))
        seen = True
        if queue >= int(cfg.get("gpu_busy_queue_length", 1)):
            reasons.append(f"ComfyUI queue has {queue} job(s)")
    except Exception:
        pass
    if not seen:
        result = {"state": "unknown", "reasons": [], "vram": None, "comfyui_queue": None,
                  "occupants": [], "source": "nvidia-smi + ComfyUI queue",
                  "detail": "No readable GPU here (off-machine or tools not running); not guessed."}
    else:
        result = {"state": "busy" if reasons else "free", "reasons": reasons, "vram": vram,
                  "comfyui_queue": queue, "occupants": sorted(set(occupants)),
                  "source": "nvidia-smi + ComfyUI queue",
                  "detail": "; ".join(reasons) if reasons else "GPU readable and idle."}
    cfg["_gpu_cache"] = (time.monotonic(), result); return result

def next_reset(now=None):
    now = now or datetime.now(timezone.utc)
    days = (5 - now.weekday()) % 7  # Saturday
    reset = (now + timedelta(days=days)).replace(hour=0, minute=0, second=0, microsecond=0)
    return reset + timedelta(days=7) if reset <= now else reset

# Measured, not allowed for: SeedVR2 INT8 on a Kaggle T4 ran ~36-40s per
# frame after ~3.6 min of session setup in the owner's live runs of
# 2026-12-11 (docs/kaggle.md). The slow end is the planning number, and
# only for the recipes that earned it (faithful-enhance, upscale); a new
# eligible recipe brings its own measured rate or says unknown.
MEASURED_SECONDS_PER_FRAME = 40
MEASURED_SETUP_MINUTES = 3.6

def quota(cfg, frames=0):
    per = float(cfg.get("kaggle_planning_seconds_per_frame", MEASURED_SECONDS_PER_FRAME))
    overhead = float(cfg.get("kaggle_session_overhead_minutes", MEASURED_SETUP_MINUTES))
    seconds = frames * per + (overhead * 60 if frames else 0)
    est = round(seconds / 3600, 2) if frames else 0.0
    remaining = cfg.get("kaggle_quota_hours_remaining")
    return {"frames": frames, "estimated_quota_hours": est, "estimated_seconds": round(seconds, 1),
            "quota_hours_remaining": float(remaining) if remaining is not None else None,
            "weekly_quota_hours": float(cfg.get("kaggle_weekly_quota_hours", 30)),
            "reset_at_utc": next_reset().isoformat(),
            "reset_note": "Saturday 00:00 UTC; unused hours do not roll over",
            "estimate_basis": f"measured SeedVR2 on a T4: ~36-40s/frame ({per:g}s used) + "
                              f"~{overhead:g} min session setup (live runs 2026-12-11, docs/kaggle.md); "
                              "the Kaggle engine re-checks real quota before dispatch",
            "enough": None if remaining is None else est <= float(remaining)}

def policy_of(project):
    p = (project or {}).get("upload_policy") or "ask"
    return p if p in POLICIES else "ask"

def decide(store, project, recipe, frames=1, requested=None, queue_anyway=False, chain=False):
    """One decision object for UI, API, dry-run and the stored run."""
    cfg, gpu, elig, q = store.cfg, probe_gpu(store.cfg), eligibility(recipe), quota(store.cfg, frames)
    policy, mode = policy_of(project), requested if requested in MODES else global_mode(store)
    base = {"mode": mode, "requested": requested, "gpu": gpu, "kaggle_eligibility": elig,
            "quota": q, "upload_policy": policy, "never_upload": policy == "never",
            "blocked": False, "code": None}
    def done(engine, reason): return {**base, "engine": engine, "reason": reason}
    def block(code, reason): return {**base, "engine": None, "reason": reason, "blocked": True, "code": code}
    if chain:
        return block("chain_local_only", "Chained steps stay on this machine in v1.") if mode == "kaggle" \
            else done("local", "Local — chained steps stay together")
    if recipe in CPU_RECIPES:
        return done("local", "Local — CPU tool, no GPU needed")
    if policy == "never":  # wins over per-job and global, no exceptions
        return block("never_upload", "This project is marked never-upload, so Kaggle is not an option.") \
            if mode == "kaggle" else done("local", "Local — never-upload project")
    busy = gpu["state"] == "busy"; label = cfg.get("gpu_label", "local GPU")
    why_busy = "; ".join(gpu.get("reasons") or ["GPU busy"])
    if mode == "local":
        if busy and not queue_anyway:
            return block("gpu_busy", f"The {label} is busy ({why_busy}).")
        return done("local", "Local — you chose it" + (" (queued while busy)" if busy else ""))
    if mode == "kaggle":
        if not elig["eligible"]: return block("kaggle_ineligible", f"Not Kaggle-eligible yet: {elig['reason']}.")
        if q["enough"] is False: return block("kaggle_quota", "Estimated quota exceeds what is left this week.")
        return done("kaggle", "Kaggle — you chose it")
    # Auto: local GPU first.
    if not busy:
        return done("local", f"Local — {label} free" if gpu["state"] == "free"
                    else "Local — GPU state unknown, so Auto does not upload on a guess")
    if not elig["eligible"]: return done("local", f"Local — {label} busy, but {elig['reason']}")
    if policy == "ask":
        return block("upload_ask", f"The {label} is busy ({why_busy}) and this project asks before any upload.")
    if q["enough"] is False: return done("local", f"Local — {label} busy, but Kaggle quota is short this week")
    return done("kaggle", f"Kaggle — {label} busy")

def guidance(decision, payload):
    """Exact next call for another AI: no guessing endpoints or fields."""
    alt = None
    if decision["code"] in ("gpu_busy", "upload_ask") and decision["kaggle_eligibility"]["eligible"] \
            and not decision["never_upload"]:
        alt = {"method": "POST", "endpoint": "/api/v1/queue",
               "payload": {**payload, "engine": "kaggle"},
               "note": "Explicit Kaggle for this job only. Results are pulled back, hash-verified, "
                       "and tracked with the same QA; the run records engine and reason."}
    local = {"method": "POST", "endpoint": "/api/v1/queue",
             "payload": {**payload, "engine": "local", "queue_anyway": True},
             "note": "Queue on this machine anyway and wait for the GPU."}
    return {"decision": decision, "kaggle_alternative": alt, "local_alternative": local,
            "quota": decision["quota"], "kaggle_eligibility": decision["kaggle_eligibility"],
            "upload_policy": decision["upload_policy"], "never_upload": decision["never_upload"]}

def status(store):
    from .engines import KaggleEngine
    return {"mode": global_mode(store), "modes": list(MODES),
            "precedence": "never-upload project > per-job override > global mode",
            "gpu": probe_gpu(store.cfg), "quota": quota(store.cfg),
            "kaggle_adapter": KaggleEngine(store.cfg).health()}
