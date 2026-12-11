"""Build one ai-tools-runner run folder from a job config. Local only:
this module never talks to Kaggle and never holds a credential. It
writes the exact folder the operator's reviewed helper consumes
(image_job.py = runner.py verbatim + appended config/inputs,
kernel-metadata.json, upload-manifest.json), validates it with the
merged validator, and prints the exact helper commands.

Why inputs ride inside the script: the reviewed helper has no dataset
upload path yet, and every proven run embedded hash-pinned inputs under
its 1 MB script cap. That stays the default and is refused plainly when
it does not fit; `dataset_sources` + `input: "<dataset>/<file>"` is the
already-wired route for bigger batches once a private dataset exists.
Never embed anything sensitive either way: private means not other
users, never not the platform.
"""
from __future__ import annotations
import base64, hashlib, json
from pathlib import Path
from . import runner
from .metadata import kernel_metadata
from .validate import check_kernel_metadata, errors, validate_job

MAX_SCRIPT_BYTES = 1_000_000  # the helper's cap; data beyond this needs a dataset
RUNNER_PATH = Path(__file__).with_name("runner.py")

def assemble_script(cfg, embedded):
    """runner.py verbatim + this run's config and hash-pinned inputs.
    The one assembly path: build_run below and the app engine both use
    it, so the uploaded script cannot drift between them."""
    script = RUNNER_PATH.read_text()
    # The runner's __main__ guard sits above this appendix, so drop it and
    # re-add it last: config must exist before main() runs.
    guard = 'if __name__ == "__main__":\n    raise SystemExit(main())\n'
    assert script.endswith(guard), "runner.py tail changed; update dispatch"
    script = script[: -len(guard)]
    # JSON is not Python (false/null) -- embed as a string and json.loads
    # it. Raw json.dumps here killed the first live run 2026-12-11 with
    # NameError: 'false'; compile() in tests could not catch that.
    return script + (f"\nJOB_CONFIG = json.loads({json.dumps(cfg)!r})\n"
                     f"EMBEDDED_INPUTS = json.loads({json.dumps(embedded)!r})\n" + guard)

def build_run(cfg, dest, owner="OWNER", input_root=".", extra_manifest=None):
    cfg = runner.validate_config(cfg)
    spec = runner.TOOLS[cfg["tool"]]
    dest = Path(dest); dest.mkdir(parents=True, exist_ok=True)
    embedded = {}
    if not cfg["dataset_sources"]:
        for it in cfg["items"]:
            for key in ("input", "mask"):
                name = it.get(key)
                if not name or name in embedded: continue
                path = Path(input_root) / name
                if not path.is_file():
                    raise FileNotFoundError(f"{it['name']}: {key} {name!r} not found under {input_root}")
                data = path.read_bytes()
                embedded[name] = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
                                  "b64": base64.b64encode(data).decode()}
    script = assemble_script(cfg, embedded)
    size = len(script.encode())
    if size > MAX_SCRIPT_BYTES:
        raise ValueError(
            f"script would be {size:,} bytes, over the {MAX_SCRIPT_BYTES:,} cap: "
            "send fewer/smaller inputs per run (a same-dimension JPEG derivative "
            "is the proven trick), or attach a private dataset via dataset_sources")
    estimate = runner.estimate_minutes(cfg)
    meta = kernel_metadata(f"{owner}/{runner.KERNEL_SLUG}", runner.KERNEL_SLUG,
                           code_file="image_job.py", accelerator=spec["accelerator"],
                           enable_internet=True, dataset_sources=cfg["dataset_sources"] or None)
    manifest = {
        "files": ["image_job.py", "kernel-metadata.json"],
        "estimate_minutes": estimate,
        "session_timeout_seconds": int(cfg["self_deadline_minutes"] * 60) + 900,
        # No attestation is asserted here: this repo codes no content
        # ceiling and never signs on the submitter's behalf. A local
        # helper that requires legacy fields gets them, out loud, from
        # the submitter via extra_manifest.
        **(extra_manifest or {}),
        "internet_justification": (
            f"Pinned downloads only for {cfg['tool']}: "
            + ("BiRefNet_lite ONNX (MIT) at a pinned revision, sha256 verified; "
               "onnxruntime from PyPI only if the session lacks it."
               if spec["stack"] == "birefnet" else
               f"ComfyUI {runner.COMFYUI_TAG} clone+pip, anonymous safetensors at "
               "pinned revisions, size+sha256 verified. Loopback-only ComfyUI "
               "terminated before exit.")
            + " Inputs hash-pinned; private batch; self-deadline enforced."),
    }
    issues = errors(validate_job(script, {"accelerator": spec["accelerator"]}))
    issues += errors(check_kernel_metadata(meta, allow_internet=True))
    if issues:
        raise ValueError("validator refused this run:\n" + "\n".join(str(i) for i in issues))
    (dest / "image_job.py").write_text(script)
    (dest / "kernel-metadata.json").write_text(json.dumps(meta, indent=1, sort_keys=True) + "\n")
    (dest / "upload-manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n")
    return {"folder": str(dest), "script_bytes": size, "estimate_minutes": estimate,
            "plan": runner.plan(cfg),
            "embedded": {k: {"bytes": v["bytes"], "sha256": v["sha256"]} for k, v in embedded.items()}}

def helper_commands(folder, owner="<kaggle-username>", helper="<operator-helper>/kaggle_jobs.py"):
    f = str(folder)
    return [
        f"python3 {helper} quota",
        f"python3 {helper} probe --folder {f} --manifest {f}/upload-manifest.json --owner {owner}",
        f"python3 {helper} probe --folder {f} --manifest {f}/upload-manifest.json --owner {owner} --execute",
        f"python3 {helper} push --folder {f} --manifest {f}/upload-manifest.json --owner {owner} --yes-spend-quota",
        f"python3 {helper} status --kernel {owner}/{runner.KERNEL_SLUG}",
        f"python3 {helper} pull --kernel {owner}/{runner.KERNEL_SLUG} --dest <output-folder>",
        f"python3 {helper} quota",
    ]

def main(argv=None):
    import argparse, sys
    ap = argparse.ArgumentParser(prog="ai_local_tools.kaggle.dispatch")
    ap.add_argument("config", help="job config JSON (see examples/kaggle/)")
    ap.add_argument("--dest", required=True, help="run folder to create")
    ap.add_argument("--input-root", default=".", help="where input/mask names resolve")
    ap.add_argument("--owner", default="OWNER", help="Kaggle username, or leave OWNER for the helper")
    ap.add_argument("--dry-run", action="store_true", help="print the plan, write nothing")
    ap.add_argument("--manifest-extra", default="",
                    help="JSON object of legacy fields your local helper requires, "
                         "set by you the submitter (the repo asserts none)")
    a = ap.parse_args(argv)
    cfg = json.loads(Path(a.config).read_text())
    if a.dry_run:
        print(json.dumps(runner.plan(cfg), indent=2)); return 0
    result = build_run(cfg, a.dest, owner=a.owner, input_root=a.input_root,
                       extra_manifest=json.loads(a.manifest_extra) if a.manifest_extra else None)
    print(json.dumps(result, indent=2))
    print("\n# Submit with the operator's reviewed helper (quota gate is in push):")
    print("\n".join(helper_commands(a.dest, a.owner if a.owner != "OWNER" else "<kaggle-username>")))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
