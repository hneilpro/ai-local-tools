#!/usr/bin/env python3
"""GPU spike — ran on the target machine 2026-12-11 (DECISIONS 0016).
Re-run only when the GPU is free. Refuses to run while ComfyUI's queue is busy.

  python scripts/spike_local_gpu.py --dry-run
  python scripts/spike_local_gpu.py --image <one frame> --reference <known-good result>

Checks, in order: app port free, ComfyUI reachable + version, native
SeedVR2 nodes and their exact inputs, model files present with sha256,
queue empty, one faithful-enhance frame timed, QA metrics vs the
reference look, BiRefNet model presence, edit graph templates present.
Prints a JSON report; paste it into TIMELINE.md before any batch.
"""
import argparse, hashlib, json, socket, sys, time, urllib.request
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ai_local_tools import qa
from ai_local_tools.config import load_config
from ai_local_tools.engines import BiRefNetEngine, ComfyUIEngine
from ai_local_tools.recipes import params_for

EXPECTED = {  # Comfy-Org/SeedVR2, pinned revision a31b4bb
 "seedvr2_3b_int8_convrot.safetensors": "c3dec8bcc5916843a8a858572970597462e1f2dc598d6dfd818f6cd40f53a157",
 "seedvr2_ema_vae_fp16.safetensors": "20678548f420d98d26f11442d3528f8b8c94e57ee046ef93dbb7633da8612ca1"}

def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""): h.update(c)
    return h.hexdigest()

def main():
    a = argparse.ArgumentParser(); a.add_argument("--dry-run", action="store_true")
    a.add_argument("--image"); a.add_argument("--reference"); a.add_argument("--comfyui-models")
    a.add_argument("--out", default="spike-result.png"); args = a.parse_args()
    cfg = load_config(); report = {"dry_run": args.dry_run, "checks": {}}
    with socket.socket() as s:
        report["checks"]["app_port_free"] = s.connect_ex(("127.0.0.1", int(cfg["port"]))) != 0
    comfy = ComfyUIEngine(cfg); report["checks"]["comfyui"] = comfy.health()
    report["checks"]["birefnet"] = BiRefNetEngine(cfg).health()
    report["checks"]["graph_templates"] = list((cfg.get("graph_templates") or {}).keys())
    report["checks"]["expected_model_sha256"] = EXPECTED
    if args.comfyui_models:
        found = {}
        for name, want in EXPECTED.items():
            hits = list(Path(args.comfyui_models).rglob(name))
            found[name] = {"present": bool(hits),
                           "sha256_ok": bool(hits) and sha(hits[0]) == want}
        report["checks"]["models"] = found
    if args.dry_run or not args.image:
        report["next"] = "Re-run with --image when the GPU is free. Nothing was run."
        print(json.dumps(report, indent=2)); return 0
    if not report["checks"]["comfyui"].get("ok"):
        print(json.dumps(report, indent=2)); print("STOP: ComfyUI/nodes not ready."); return 2
    if comfy.queue():
        print("STOP: ComfyUI queue is busy. Never fight other GPU work."); return 3
    t0 = time.monotonic()
    info = comfy.run(args.image, params_for("faithful-enhance"), args.out)
    report["one_frame"] = {**info, "seconds": round(time.monotonic() - t0, 2),
                           "qa_vs_original": qa.metrics(args.image, args.out)}
    if args.reference:
        report["one_frame"]["qa_vs_reference_look"] = qa.metrics(args.reference, args.out)
    print(json.dumps(report, indent=2)); return 0

if __name__ == "__main__":
    raise SystemExit(main())
