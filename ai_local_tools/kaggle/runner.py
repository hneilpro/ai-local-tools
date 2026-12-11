"""ai-tools-runner: the ONE Kaggle kernel for every image tool.

One parameterized script kernel with tool dispatch, replacing the old
one-off job scripts. A run is this file verbatim plus a JOB_CONFIG dict
and (usually) hash-pinned embedded inputs appended by dispatch.py; the
kernel slug never changes, only the config does. A script, not a
notebook, on purpose: diffable, lintable, identical locally, and the
API push path sends one text file -- notebooks add cell/JSON churn and
hidden state for zero dispatch benefit. A thin .ipynb wrapper for human
browsing lives in docs; it is never the source of truth.

Tools and honest status (never upgrade a label without a live run
recorded in the repo timeline):
- enhance / upscale  SeedVR2 3B INT8 native ComfyUI graph. PROVEN live
  on a Kaggle T4 (2x, 1 step, lab colour, Pillow Lanczos to target).
  Through this runner 2026-12-11: 2x in 34.9s, PSNR 43.54 against the
  original -- the proven one-off recipe reproduced exactly; 3x/5760px
  (18.7 MP, one T4, no OOM) in 78.2s but no better than 2x at matched
  size. Off-runner the same day (DECISIONS 0013): small inputs fast
  (720p2x 12.9s, 480p4x 23.8s, 1080p2x 30.5s), but 720p4x to
  5120x2880 took 813.7s, 12.1 GB, no OOM -- a content/size-dependent
  time cliff, not a clean limit. The app gate stays 3x/5760px;
  8192px is untested and not promised.
- generate-nova      SenseNova U1.6 INT8 reference edit. PROVEN live.
  A re-render/remaster engine, not a faithful enhancer.
- generate-qwen      Qwen-Image Turbo INT8 reference edit. PROVEN live.
  Research licence: non-commercial research/evaluation, runtime
  download only, never redistributed, never a production default.
- klein-reference    FLUX.2 Klein 4B reference latent. PROVEN live in
  the baseline this graph was copied from (both conditionings carry
  the reference, CFG 1.0, 4 steps).
- background         BiRefNet_lite ONNX, standalone, no ComfyUI. MIT.
  Pinned file + sha256 below. PROVEN live on a CPU kernel 2026-12-11
  (zero GPU quota; 67.7s for three modes of one 1024x2048 portrait,
  ~15-20s an item), with caveats: transparent/black usable, a thin dark
  fringe and faint halo on white, one soft background wedge kept between
  the legs, interior alpha 254 not 255. One portrait, not every subject.
  Full BiRefNet on GPU was proven cleaner off-runner (0013: 10.1s
  first frame / 2.3 GB, a game frame 3.3s, clean hair/mask edges, a
  foreground pole kept as salient -- a cutout, not subject-only);
  it is a recorded future GPU variant, not wired here, and CPU lite
  at zero GPU quota stays the runner default until it is.
- expand             MECHANICS PASS, QUALITY FAIL live 2026-12-11: the
  borders came back a blurred smear, because the reference canvas is a
  blurred stretch and Klein is faithful to its reference. Kept in the
  runner as the recorded experiment, never labelled proven, not
  app-eligible. True masked Klein inpaint was also tried off-runner
  (0013, VAEEncodeForInpaint noise_mask, 20 steps, daylight, 176.8s)
  and failed differently: sharp but wrong panels, hard seams, colour
  mismatch. Klein is not an inpaint model either way; the next route
  is a different, real inpaint/edit model, not another Klein template.
- object-removal     CONDITIONAL live 2026-12-11: one small object in a
  soft dark background removed convincingly, everything outside the
  feathered mask pixel-identical, but the patch is blur, not
  reconstruction. Daylight then FAILED off-runner under true masked
  Klein inpaint (0013: visible patched strip, 119.5s, worse than the
  dark conditional pass); in-focus texture and large objects have no
  pass either. Not app-eligible; needs a real inpaint/edit model.
  Neither edit tool invents node names: both reuse the proven Klein
  reference graph verbatim and composite the original pixels back
  everywhere the tool was not asked to change.

Batch only: pinned downloads, hash-verified inputs, ComfyUI (when used)
is a loopback child terminated before exit, self-deadline enforced,
summary.json manifest with hashes and pixel QA. No credentials, ever.
Inputs are disposable and non-sensitive: private on Kaggle means not
other users, never not the platform.
"""
import base64, hashlib, json, os, re, shutil, subprocess, sys, time
import urllib.error, urllib.request
from pathlib import Path

os.environ.setdefault("HF_HOME", "/tmp/hf-cache")
os.environ.setdefault("PIP_CACHE_DIR", "/tmp/pip-cache")
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
START = time.monotonic()
COMFY_DIR = Path("/tmp/ComfyUI")
OUT = Path("/kaggle/working") if os.path.isdir("/kaggle/working") else Path("./out")
LOG_PATH = Path("/tmp/comfyui.log")
API = "http://127.0.0.1:8188"
COMFYUI_TAG = "v0.48.0"
COMFYUI_COMMIT = "96489a738aa2b10cf8505d63348543d5d9e0595a"
SIGMAS = "1.0, 0.978453, 0.95418, 0.926626, 0.89508, 0.845148, 0.704534, 0.414568, 0"
KERNEL_SLUG = "ai-tools-runner"
# Appended by dispatch.py for a real run; empty when imported or when a
# config path is passed on the command line (local dry-run).
JOB_CONFIG = None
EMBEDDED_INPUTS = {}

def _m(repo, revision, path, dest, sha256, bytes_=None):
    d = {"repo": repo, "revision": revision, "path": path, "dest": dest, "sha256": sha256}
    if bytes_: d["bytes"] = bytes_
    return d

MODELS = {
 "seedvr2": [
  _m("Comfy-Org/SeedVR2", "a31b4bb015e3c4c5e0f518cfbe071c808e3929ce",
     "diffusion_models/seedvr2_3b_int8_convrot.safetensors",
     "models/diffusion_models/seedvr2_3b_int8_convrot.safetensors",
     "c3dec8bcc5916843a8a858572970597462e1f2dc598d6dfd818f6cd40f53a157", 3458259704),
  _m("Comfy-Org/SeedVR2", "a31b4bb015e3c4c5e0f518cfbe071c808e3929ce",
     "vae/seedvr2_ema_vae_fp16.safetensors", "models/vae/seedvr2_ema_vae_fp16.safetensors",
     "20678548f420d98d26f11442d3528f8b8c94e57ee046ef93dbb7633da8612ca1", 501324814)],
 "nova": [
  _m("Comfy-Org/SenseNova-U1", "1945bcc8fbd56b9ed09aee3e207ea269ad64858d",
     "checkpoints/sensenova_u1.6_8b_mot_int8_convrot.safetensors",
     "models/checkpoints/sensenova_u1.6_8b_mot_int8_convrot.safetensors",
     "f6e5dc3bfb2023c3d009a8134b8dea8481551afb21b4a03b0e40ce7c651b6f78", 17628895236),
  _m("Comfy-Org/SenseNova-U1", "1945bcc8fbd56b9ed09aee3e207ea269ad64858d",
     "loras/sensenova_u1.6_8b_mot_8step_lora_bf16.safetensors",
     "models/loras/sensenova_u1.6_8b_mot_8step_lora_bf16.safetensors",
     "e37315e45125c53b3aeccaf99a58343409a0b7b344454a8978d29d993bb9b2c5", 814855596)],
 "qwen": [
  _m("Comfy-Org/Qwen-Image-2.1", "aacf31a6d48e707f352ecba714cee0680da3479b",
     "diffusion_models/qwen_image_2.1_turbo_int8_convrot.safetensors",
     "models/diffusion_models/qwen_image_2.1_turbo_int8_convrot.safetensors",
     "8144a0182964aa8403ad6dbc011db837304167d235161b9aabaa8532e967314c", 7256787829),
  _m("Comfy-Org/Qwen-Image-2.1", "aacf31a6d48e707f352ecba714cee0680da3479b",
     "text_encoders/qwen3vl_8b_int8_convrot.safetensors",
     "models/text_encoders/qwen3vl_8b_int8_convrot.safetensors",
     "8bfd0f6e12abf2d2d697ecc888e5e90b0d6741d6708f05799f53afa560452e8f", 9350798360),
  _m("Comfy-Org/Qwen-Image-2.1", "aacf31a6d48e707f352ecba714cee0680da3479b",
     "vae/qwen_image_2.1_vae_bf16.safetensors", "models/vae/qwen_image_2.1_vae_bf16.safetensors",
     "bb21f7473051e1ac368515dd3f2e15cd44d7a11748ee8823e1ddca3e4876b7c9", 675509688)],
 "klein": [
  _m("black-forest-labs/FLUX.2-klein-4b-fp8", "5b4408e59397a4a37ccb46afe426d8ed86379441",
     "flux-2-klein-4b-fp8.safetensors", "models/diffusion_models/flux-2-klein-4b-fp8.safetensors",
     "97ed34fe0567e436200f2faee3939b88f2b5d99f8af2a4dc16532c4245c0ccb6", 4070624520),
  _m("Comfy-Org/flux2-klein-4B", "5b3abca5c0dc1ecd4eaf3340868d09063fc1c965",
     "split_files/text_encoders/qwen_3_4b.safetensors", "models/text_encoders/qwen_3_4b.safetensors",
     "6c671498573ac2f7a5501502ccce8d2b08ea6ca2f661c458e708f36b36edfc5a", 8044982048),
  _m("Comfy-Org/flux2-klein-4B", "5b3abca5c0dc1ecd4eaf3340868d09063fc1c965",
     "split_files/vae/flux2-vae.safetensors", "models/vae/flux2-vae.safetensors",
     "868fe7b343cc8f3a19dbcfcafbc3d5f888802be3f89bd81b65b3621a066ce8f3", 336211292)],
 # BiRefNet_lite fp32 ONNX (MIT code and weights; training-data caveat in
 # docs/models.md). onnx-community export endorsed by the model author,
 # pinned revision; sha256 cross-checked against an independent mirror
 # manifest 2026-12-11. Byte count from the first live run 2026-12-11
 # (ai-tools-runner v3, onnxruntime 1.32.0 in session, CPU, 67.7s/3 items).
 "birefnet": [
  _m("onnx-community/BiRefNet_lite-ONNX", "de15b22ba131738a16dff04aab8bdf8dc32e3ac1",
     "onnx/model.onnx", "birefnet_lite.onnx",
     "5600024376f572a557870a5eb0afb1e5961636bef4e1e22132025467d0f03333", 224005088)],
}
# status / stack / default accelerator / measured-or-estimated minutes.
# Estimates include clone+pip+download cold start; proven numbers are
# from live T4 runs, untested ones are labelled estimates in the plan.
TOOLS = {
 "enhance":        {"status": "proven-live", "stack": "seedvr2", "accelerator": "gpu",
                    "setup_min": 4, "per_item_min": 0.7, "input": True},
 "upscale":        {"status": "proven-live", "stack": "seedvr2", "accelerator": "gpu",
                    "setup_min": 4, "per_item_min": 0.7, "input": True},
 "generate-nova":  {"status": "proven-live", "stack": "nova", "accelerator": "gpu",
                    "setup_min": 7, "per_item_min": 1.6, "input": True, "prompt": True},
 "generate-qwen":  {"status": "proven-live-research-licence", "stack": "qwen",
                    "accelerator": "gpu", "setup_min": 5, "per_item_min": 1.0,
                    "input": True, "prompt": True},
 "klein-reference": {"status": "proven-live", "stack": "klein", "accelerator": "gpu",
                    "setup_min": 5, "per_item_min": 0.8, "input": False, "prompt": True},
 "background":     {"status": "proven-live-cpu-with-caveats", "stack": "birefnet", "accelerator": "cpu",
                    "setup_min": 3, "per_item_min": 0.5, "input": True},
 "expand":         {"status": "quality-failed-live", "stack": "klein", "accelerator": "gpu",
                    "setup_min": 5, "per_item_min": 0.8, "input": True},
 "object-removal": {"status": "conditional-live-small-soft-dark-only", "stack": "klein", "accelerator": "gpu",
                    "setup_min": 5, "per_item_min": 0.8, "input": True, "mask": True},
}
PARAM_DEFAULTS = {
 "enhance": {"multiplier": 2.0, "size_policy": "same", "color": "lab", "steps": 1},
 "upscale": {"scale": 2.0, "longest_edge": 0, "color": "lab", "steps": 1},
 "generate-nova": {"mp": 2.0},
 "generate-qwen": {"resolution": 992},
 "klein-reference": {"width": 1024, "height": 1024, "steps": 4},
 "background": {"mode": "transparent", "color": "#000000", "feather": 1.0},
 "expand": {"direction": "all", "amount_pct": 25, "aspect": "", "steps": 4,
            "prompt": "Extend this exact scene naturally into the new border, "
                      "same lighting, colours, style and perspective, seamless, "
                      "no new subjects, no text."},
 "object-removal": {"steps": 4, "feather": 6.0,
            "prompt": "Remove the grey masked region completely and reconstruct "
                      "the background behind it naturally, same lighting, colours "
                      "and style, seamless, no new subjects, no text."},
}
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")

def validate_config(cfg):
    """Pure config check, shared by dispatch, dry-run and the kernel.
    Raises ValueError with a plain reason; returns a normalized copy."""
    if not isinstance(cfg, dict): raise ValueError("config must be a JSON object")
    tool = cfg.get("tool")
    if tool not in TOOLS: raise ValueError(f"unknown tool {tool!r}; one of {sorted(TOOLS)}")
    spec = TOOLS[tool]
    job_id = str(cfg.get("job_id") or "")
    if not _NAME.match(job_id): raise ValueError("job_id must be a plain slug (letters, digits, - _)")
    items = cfg.get("items")
    if not isinstance(items, list) or not 1 <= len(items) <= 64:
        raise ValueError("items must be a list of 1..64 jobs")
    deadline = float(cfg.get("self_deadline_minutes") or 0) or estimate_minutes(cfg) * 2 + 15
    if not 5 <= deadline <= 660:
        raise ValueError("self_deadline_minutes must be 5..660 (well under the session cap)")
    seen = set(); norm = []
    for it in items:
        if not isinstance(it, dict): raise ValueError("each item must be an object")
        name = str(it.get("name") or "")
        if not _NAME.match(name) or name in seen:
            raise ValueError(f"item name {name!r} is not a unique plain slug")
        seen.add(name)
        params = dict(PARAM_DEFAULTS[tool])
        for src in (cfg.get("params") or {}, it.get("params") or {}):
            unknown = set(src) - set(params)
            if unknown: raise ValueError(f"unknown {tool} params: {sorted(unknown)}")
            params.update(src)
        row = {"name": name, "input": it.get("input"), "mask": it.get("mask"),
               "prompt": it.get("prompt") or params.pop("prompt", None),
               "seed": int(it.get("seed", cfg.get("seed", 1234))), "params": params}
        params.pop("prompt", None)
        if spec.get("input") and not row["input"]:
            raise ValueError(f"{name}: {tool} needs an input image")
        if spec.get("mask") and not row["mask"]:
            raise ValueError(f"{name}: {tool} needs a mask image (white = remove)")
        if spec.get("prompt") and not str(row["prompt"] or "").strip():
            raise ValueError(f"{name}: {tool} needs a prompt")
        if tool == "background" and params["mode"] not in ("transparent", "black", "white", "custom"):
            raise ValueError(f"{name}: bad background mode {params['mode']!r}")
        if tool in ("enhance", "upscale"):
            mult = float(params.get("multiplier", params.get("scale", 2.0)))
            if not 0.25 <= mult <= 4.0: raise ValueError(f"{name}: scale {mult} outside 0.25..4")
        norm.append(row)
    return {"job_id": job_id, "tool": tool, "dry_run": bool(cfg.get("dry_run")),
            "self_deadline_minutes": deadline, "items": norm,
            "dataset_sources": list(cfg.get("dataset_sources") or [])}

def estimate_minutes(cfg):
    spec = TOOLS[cfg["tool"]]
    return round(spec["setup_min"] + spec["per_item_min"] * len(cfg.get("items") or []) + 2, 1)

def plan(cfg):
    cfg = validate_config(cfg); spec = TOOLS[cfg["tool"]]
    return {"kernel": KERNEL_SLUG, "job_id": cfg["job_id"], "tool": cfg["tool"],
            "status": spec["status"], "stack": spec["stack"],
            "accelerator": spec["accelerator"],
            "comfyui": None if spec["stack"] == "birefnet" else f"{COMFYUI_TAG} {COMFYUI_COMMIT[:12]}",
            "models": [{"repo": m["repo"], "path": m["path"], "sha256": m["sha256"][:16] + "...",
                        "gb": round(m.get("bytes", 0) / 1e9, 2) or "unrecorded"}
                       for m in MODELS[spec["stack"]]],
            "items": [i["name"] for i in cfg["items"]],
            "outputs": [f"{i['name']}.png" for i in cfg["items"]] + ["summary.json"],
            "estimate_minutes": estimate_minutes(cfg),
            "self_deadline_minutes": cfg["self_deadline_minutes"],
            "estimate_basis": "measured live" if "proven" in spec["status"] else "ESTIMATE, not proven"}

# --- Proven graphs, copied verbatim in shape from the live runs ----------
def seedvr_graph(image, prefix, multiplier, seed, steps=1, color="lab"):
    # Native template; the proven run saved the native larger frame and
    # downscaled with Pillow Lanczos afterwards (no in-graph downscale).
    return {
     "1": {"class_type": "LoadImage", "inputs": {"image": image}},
     "2": {"class_type": "ResizeImageMaskNode", "inputs": {"input": ["1",0], "resize_type": "scale by multiplier", "resize_type.multiplier": float(multiplier), "scale_method": "lanczos"}},
     "3": {"class_type": "SeedVR2Preprocess", "inputs": {"resized_images": ["2",0]}},
     "4": {"class_type": "VAELoader", "inputs": {"vae_name": "seedvr2_ema_vae_fp16.safetensors"}},
     "5": {"class_type": "UNETLoader", "inputs": {"unet_name": "seedvr2_3b_int8_convrot.safetensors", "weight_dtype": "default"}},
     "6": {"class_type": "VAEEncode", "inputs": {"pixels": ["3",0], "vae": ["4",0]}},
     "7": {"class_type": "SeedVR2Conditioning", "inputs": {"model": ["5",0], "vae_conditioning": ["6",0]}},
     "8": {"class_type": "KSampler", "inputs": {"model": ["5",0], "seed": int(seed), "steps": int(steps), "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple", "positive": ["7",0], "negative": ["7",1], "latent_image": ["6",0], "denoise": 1.0}},
     "9": {"class_type": "VAEDecode", "inputs": {"samples": ["8",0], "vae": ["4",0]}},
     "10": {"class_type": "SeedVR2PostProcessing", "inputs": {"images": ["9",0], "original_resized_images": ["2",0], "color_correction_method": color}},
     "12": {"class_type": "SaveImage", "inputs": {"images": ["10",0], "filename_prefix": prefix}}}

def nova_graph(image, prefix, prompt, seed, mp=2.0):
    return {
 "1": {"class_type":"CheckpointLoaderSimple","inputs":{"ckpt_name":"sensenova_u1.6_8b_mot_int8_convrot.safetensors"}},
 "2": {"class_type":"LoraLoaderModelOnly","inputs":{"model":["1",0],"lora_name":"sensenova_u1.6_8b_mot_8step_lora_bf16.safetensors","strength_model":1.0}},
 "3": {"class_type":"LoadImage","inputs":{"image":image}},
 "4": {"class_type":"ResizeImageMaskNode","inputs":{"input":["3",0],"resize_type":"scale total pixels","resize_type.megapixels":float(mp),"scale_method":"area"}},
 "5": {"class_type":"ResizeImageMaskNode","inputs":{"input":["4",0],"resize_type":"scale to multiple","resize_type.multiple":32,"scale_method":"lanczos"}},
 "6": {"class_type":"GetImageSize","inputs":{"image":["5",0]}},
 "7": {"class_type":"EmptyHiDreamO1LatentImage","inputs":{"width":["6",0],"height":["6",1],"batch_size":1}},
 "8": {"class_type":"CLIPTextEncode","inputs":{"clip":["1",1],"text":prompt}},
 "9": {"class_type":"CLIPTextEncode","inputs":{"clip":["1",1],"text":""}},
 "10":{"class_type":"HiDreamO1ReferenceImages","inputs":{"positive":["8",0],"negative":["9",0],"images.image_1":["5",0]}},
 "11":{"class_type":"SenseNovaConditioning","inputs":{"clip":["1",1],"conditioning":["10",0],"negative":["10",1],"task":"image","max_tokens":1024}},
 "12":{"class_type":"KSampler","inputs":{"model":["2",0],"seed":int(seed),"steps":8,"cfg":1.0,"sampler_name":"euler","scheduler":"simple","positive":["11",0],"negative":["11",2],"latent_image":["7",0],"denoise":1.0}},
 "13":{"class_type":"VAEDecode","inputs":{"samples":["12",0],"vae":["1",2]}},
 "14":{"class_type":"SaveImage","inputs":{"images":["13",0],"filename_prefix":prefix}}}

def qwen_graph(image, prefix, prompt, seed, resolution=992, placed=False):
    g = {
     "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "qwen_image_2.1_turbo_int8_convrot.safetensors", "weight_dtype": "default"}},
     "2": {"class_type": "QwenImage21Cache", "inputs": {"model": ["1",0], "device": "auto", "dtype": "default"}},
     "3": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen3vl_8b_int8_convrot.safetensors", "type": "qwen_image", "device": "default"}},
     "4": {"class_type": "VAELoader", "inputs": {"vae_name": "qwen_image_2.1_vae_bf16.safetensors"}},
     "14": {"class_type": "LoadImage", "inputs": {"image": image}},
     "7": {"class_type": "CFGGuider", "inputs": {"model": ["2",0], "positive": ["5",0], "negative": ["5",1], "cfg": 1.0}},
     "8": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}},
     "9": {"class_type": "ManualSigmas", "inputs": {"sigmas": SIGMAS}},
     "10": {"class_type": "RandomNoise", "inputs": {"noise_seed": int(seed)}},
     "11": {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": ["10",0], "guider": ["7",0], "sampler": ["8",0], "sigmas": ["9",0], "latent_image": ["5",2]}},
     "12": {"class_type": "VAEDecode", "inputs": {"samples": ["11",0], "vae": ["4",0]}},
     "13": {"class_type": "SaveImage", "inputs": {"images": ["12",0], "filename_prefix": prefix}}}
    clip = ["3",0]
    if placed:  # text encoder on the second card, when the node offers it
        g["15"] = {"class_type": "SelectCLIPDevice", "inputs": {"clip": ["3",0], "device": "gpu:1"}}
        clip = ["15",0]
    g["5"] = {"class_type": "TextEncodeQwenImage21", "inputs": {"clip": clip,
        "vae": ["4",0], "prompt": prompt, "negative_prompt": "",
        "resolution": int(resolution), "images.image_1": ["14",0]}}
    return g

def klein_graph(prefix, prompt, seed, width, height, steps=4, ref_name=None):
    graph = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "flux-2-klein-4b-fp8.safetensors", "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen_3_4b.safetensors", "type": "flux2"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "flux2-vae.safetensors"}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["2", 0]}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": "", "clip": ["2", 0]}},
        "6": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["5", 0]}},
        "8": {"class_type": "Flux2Scheduler", "inputs": {"steps": int(steps), "width": int(width), "height": int(height)}},
        "9": {"class_type": "EmptyFlux2LatentImage", "inputs": {"width": int(width), "height": int(height), "batch_size": 1}},
        "10": {"class_type": "RandomNoise", "inputs": {"noise_seed": int(seed)}},
        "11": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}},
        "12": {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": ["10", 0], "guider": ["7", 0], "sampler": ["11", 0], "sigmas": ["8", 0], "latent_image": ["9", 0]}},
        "13": {"class_type": "VAEDecode", "inputs": {"samples": ["12", 0], "vae": ["3", 0]}},
        "14": {"class_type": "SaveImage", "inputs": {"images": ["13", 0], "filename_prefix": prefix}}}
    positive, negative = ["4", 0], ["6", 0]
    if ref_name:
        graph.update({
            "15": {"class_type": "LoadImage", "inputs": {"image": ref_name}},
            "16": {"class_type": "ImageScaleToTotalPixels", "inputs": {"image": ["15", 0], "upscale_method": "lanczos", "megapixels": 1.0, "resolution_steps": 64}},
            "17": {"class_type": "VAEEncode", "inputs": {"pixels": ["16", 0], "vae": ["3", 0]}},
            # BOTH sides, exactly as proven. Positive-only is a different graph.
            "18": {"class_type": "ReferenceLatent", "inputs": {"conditioning": ["4", 0], "latent": ["17", 0]}},
            "19": {"class_type": "ReferenceLatent", "inputs": {"conditioning": ["6", 0], "latent": ["17", 0]}}})
        positive, negative = ["18", 0], ["19", 0]
    graph["7"] = {"class_type": "CFGGuider", "inputs": {"model": ["1", 0],
                  "positive": positive, "negative": negative, "cfg": 1.0}}
    return graph

def expand_geometry(width, height, params):
    """Same rules as the app recipe: aspect or percent, never shrink."""
    aspect = str(params.get("aspect") or "")
    if aspect and ":" in aspect:
        aw, ah = (float(x) for x in aspect.split(":", 1)); ratio = aw / ah
        w, h = (round(height * ratio), height) if width / height < ratio else (width, round(width / ratio))
    else:
        amt = max(1, int(params.get("amount_pct", 25))) / 100; d = params.get("direction", "all")
        w = width + (round(width * amt) if d in ("all", "left", "right", "sides") else 0)
        h = height + (round(height * amt) if d in ("all", "top", "bottom") else 0)
    if w < width or h < height or (w, h) == (width, height) or max(w, h) > 8192:
        raise ValueError(f"expand target {w}x{h} out of range")
    d = params.get("direction", "all")
    x = 0 if d == "right" else (w - width if d == "left" else (w - width) // 2)
    y = 0 if d == "bottom" else (h - height if d == "top" else (h - height) // 2)
    return w, h, x, y

def _round64(n): return max(64, -(-int(n) // 64) * 64)

# --- Runtime (kernel side; imports of torch/PIL stay inside functions) ---
SUMMARY = {}
def elapsed(): return time.monotonic() - START
def check_deadline(cfg, stage):
    left = cfg["self_deadline_minutes"] * 60 - elapsed()
    print(f"[{stage}] elapsed={elapsed():.0f}s self_deadline_left={left:.0f}s", flush=True)
    if left <= 0: raise TimeoutError(f"self-deadline hit at {stage}")
    return left
def run(cmd, **kw):
    print("+", " ".join(str(c) for c in cmd)[:300], flush=True)
    subprocess.run([str(c) for c in cmd], check=True, **kw)
def sha256_of(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for c in iter(lambda: fh.read(8*1024*1024), b""): h.update(c)
    return h.hexdigest()
def write_summary():
    SUMMARY["elapsed_seconds"] = round(elapsed(), 1)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "summary.json").write_text(json.dumps(SUMMARY, indent=2))

def download_models(cfg, stack, root):
    for m in MODELS[stack]:
        check_deadline(cfg, "download " + m["path"])
        dest = root / m["dest"]; dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists() and sha256_of(dest) == m["sha256"]: continue
        url = f"https://huggingface.co/{m['repo']}/resolve/{m['revision']}/{m['path']}"
        part = dest.with_suffix(dest.suffix + ".part")
        run(["curl", "-L", "--fail", "--retry", "5", "--retry-delay", "3", "-o", part, url])
        size, digest = part.stat().st_size, sha256_of(part)
        if digest != m["sha256"] or (m.get("bytes") and size != m["bytes"]):
            part.unlink(missing_ok=True)
            raise RuntimeError(f"{dest.name}: {size} B {digest} != pinned; refusing")
        part.replace(dest); m.setdefault("bytes", size)
        print("OK verified", dest.name, size, flush=True)

def resolve_input(name):
    """Embedded (hash-checked) first, then an attached private dataset
    under /kaggle/input, then a local path (local testing only)."""
    if name in EMBEDDED_INPUTS:
        e = EMBEDDED_INPUTS[name]; data = base64.b64decode(e["b64"])
        if len(data) != e["bytes"] or hashlib.sha256(data).hexdigest() != e["sha256"]:
            raise RuntimeError(f"embedded input {name} hash/size mismatch; refusing")
        p = Path("/tmp/inputs") / Path(name).name; p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data); return p
    for cand in (Path("/kaggle/input") / str(name), Path(str(name))):
        if cand.is_file(): return cand
    raise FileNotFoundError(f"input {name!r}: not embedded, not in /kaggle/input, not local")

def pixel_qa(path):
    import numpy as np
    from PIL import Image
    with Image.open(path) as img:
        mode, size = img.mode, img.size
        a = np.asarray(img.convert("RGB"), dtype=np.float32)
        alpha = np.asarray(img.getchannel("A"), dtype=np.float32) / 255 if "A" in img.getbands() else None
    row = {"width": size[0], "height": size[1], "mode": mode,
           "mean": round(float(a.mean()), 2), "stddev": round(float(a.std()), 2),
           "near_black_pct": round(float((a.max(axis=2) < 8).mean() * 100), 2),
           "finite": bool(np.isfinite(a).all())}
    if alpha is not None:
        row["alpha_coverage_pct"] = round(float((alpha > 0.5).mean() * 100), 2)
    row["ok"] = bool(row["finite"] and row["stddev"] > 2)
    return row

def record(name, dest, t0, extra=None):
    row = {"name": name, "file": dest.name, "seconds": round(time.monotonic() - t0, 1),
           "sha256": sha256_of(dest), **pixel_qa(dest), **(extra or {})}
    SUMMARY["images"].append(row); print(row, flush=True); write_summary(); return row

# --- background: standalone BiRefNet ONNX (no ComfyUI, CPU is enough) ----
def run_background(cfg):
    root = Path("/tmp/birefnet"); root.mkdir(parents=True, exist_ok=True)
    download_models(cfg, "birefnet", root)
    try:
        import onnxruntime as ort
    except ImportError:
        # First live run records the version in summary.json; pin it here
        # from that evidence instead of guessing a wheel that may not exist
        # for the session's Python.
        run([sys.executable, "-m", "pip", "install", "-q", "onnxruntime"])
        import onnxruntime as ort
    import numpy as np
    from PIL import Image, ImageFilter
    providers = [p for p in ("CUDAExecutionProvider", "CPUExecutionProvider")
                 if p in ort.get_available_providers()]
    sess = ort.InferenceSession(str(root / "birefnet_lite.onnx"), providers=providers)
    SUMMARY["environment"] = {"python": sys.version, "onnxruntime": ort.__version__,
        "providers": sess.get_providers(),
        "model_inputs": [(i.name, i.shape, i.type) for i in sess.get_inputs()],
        "model_outputs": [(o.name, o.shape) for o in sess.get_outputs()]}
    print(SUMMARY["environment"], flush=True)
    for it in cfg["items"]:
        check_deadline(cfg, it["name"]); t0 = time.monotonic()
        try:
            img = Image.open(resolve_input(it["input"])).convert("RGB"); size = img.size
            x = np.asarray(img.resize((1024, 1024), Image.BILINEAR), dtype=np.float32) / 255.0
            x = (x - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
            x = x.transpose(2, 0, 1)[None].astype(np.float32)
            out = sess.run(None, {sess.get_inputs()[0].name: x})[0]
            m = np.squeeze(out).astype(np.float64)
            if m.min() < 0 or m.max() > 1: m = 1 / (1 + np.exp(-m))  # logits -> matte
            mask = Image.fromarray((np.clip(m, 0, 1) * 255).astype("uint8")).resize(size, Image.BILINEAR)
            feather = float(it["params"]["feather"])
            if feather > 0: mask = mask.filter(ImageFilter.GaussianBlur(feather))
            mask.save(OUT / f"{it['name']}-mask.png")
            mode = it["params"]["mode"]
            if mode == "transparent":
                result = img.convert("RGBA"); result.putalpha(mask)
            else:
                colour = {"black": "#000000", "white": "#ffffff"}.get(mode, it["params"]["color"])
                from PIL import ImageColor
                result = Image.composite(img, Image.new("RGB", size, ImageColor.getrgb(colour)), mask)
            dest = OUT / f"{it['name']}.png"; result.save(dest)
            record(it["name"], dest, t0, {"mask_file": f"{it['name']}-mask.png", "mode": mode})
        except Exception as e:
            SUMMARY["errors"].append({"name": it["name"], "error": str(e)[:2000]}); write_summary()
            print(f"ITEM ERROR {it['name']}: {e}", flush=True)

# --- ComfyUI tools ---------------------------------------------------------
def api_get(p):
    with urllib.request.urlopen(f"{API}{p}", timeout=15) as r: return json.load(r)
def api_post(p, payload):
    req = urllib.request.Request(f"{API}{p}", data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r: return json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"ComfyUI {p} HTTP {e.code}: {e.read()[:3000].decode(errors='replace')}")

def setup_comfy(cfg, stack):
    import torch
    if not torch.cuda.is_available(): raise RuntimeError("no GPU in this session")
    SUMMARY["environment"] = {"python": sys.version, "torch": torch.__version__,
        "gpus": [torch.cuda.get_device_properties(i).name for i in range(torch.cuda.device_count())]}
    print(SUMMARY["environment"], flush=True)
    if not (COMFY_DIR / "main.py").exists():
        run(["git", "clone", "--depth", "1", "--branch", COMFYUI_TAG,
             "https://github.com/comfyanonymous/ComfyUI.git", COMFY_DIR])
    head = subprocess.run(["git", "-C", str(COMFY_DIR), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=True).stdout.strip()
    if head != COMFYUI_COMMIT: raise RuntimeError(f"ComfyUI HEAD {head} != pinned")
    run([sys.executable, "-m", "pip", "install", "-q", "-r", COMFY_DIR / "requirements.txt"])
    after = subprocess.run([sys.executable, "-c", "import torch; print(torch.__version__)"],
        capture_output=True, text=True, check=True).stdout.strip()
    if after != SUMMARY["environment"]["torch"]:
        raise RuntimeError(f"pip changed torch to {after}; aborting unproven stack")
    download_models(cfg, stack, COMFY_DIR)

# Launch flags exactly as proven per stack. Klein/SeedVR2 were pinned to
# one card; Nova/Qwen saw both (Qwen may place its encoder on gpu:1).
LAUNCH = {"klein": (["--lowvram", "--fp16-unet", "--fp16-text-enc", "--fp32-vae"], True),
          "seedvr2": ([], True), "nova": ([], False), "qwen": ([], False)}
def start_comfyui(stack):
    extra, one_card = LAUNCH[stack]
    env = dict(os.environ, **({"CUDA_VISIBLE_DEVICES": "0"} if one_card else {}))
    log = open(LOG_PATH, "w")
    server = subprocess.Popen([sys.executable, "main.py", "--listen", "127.0.0.1",
        "--port", "8188", "--disable-auto-launch"] + extra,
        cwd=str(COMFY_DIR), env=env, stdout=log, stderr=subprocess.STDOUT)
    deadline = time.monotonic() + 240
    while time.monotonic() < deadline:
        if server.poll() is not None:
            print(LOG_PATH.read_text(errors="replace")[-5000:], flush=True)
            raise RuntimeError("ComfyUI exited during startup")
        try:
            s = api_get("/system_stats")
            SUMMARY["environment"]["comfyui_version"] = s.get("system", {}).get("comfyui_version")
            print("ComfyUI up:", SUMMARY["environment"]["comfyui_version"], flush=True)
            return server
        except Exception: time.sleep(3)
    server.terminate(); raise RuntimeError("ComfyUI no loopback answer in 240s")

def stop(server):
    if server is not None and server.poll() is None:
        server.terminate()
        try: server.wait(timeout=30)
        except subprocess.TimeoutExpired: server.kill()

def generate(cfg, server, name, graph):
    left = check_deadline(cfg, name)
    pid = api_post("/prompt", {"prompt": graph})["prompt_id"]
    deadline = time.monotonic() + min(1200, left); hist = None
    while time.monotonic() < deadline:
        if server.poll() is not None:
            print(LOG_PATH.read_text(errors="replace")[-5000:], flush=True)
            raise RuntimeError("ComfyUI died during generation")
        d = api_get(f"/history/{pid}")
        if pid in d: hist = d[pid]; break
        time.sleep(2)
    if hist is None: raise TimeoutError(f"{name}: no result before deadline")
    if hist.get("status", {}).get("status_str") == "error":
        print(LOG_PATH.read_text(errors="replace")[-3000:], flush=True)
        raise RuntimeError(f"{name}: " + json.dumps(hist["status"])[:2500])
    saved = [i for n in hist.get("outputs", {}).values() for i in n.get("images", [])]
    if len(saved) != 1: raise RuntimeError(f"{name}: expected 1 image, got {len(saved)}")
    return COMFY_DIR / "output" / saved[0].get("subfolder", "") / saved[0]["filename"]

def _stage(img, filename):
    inp = COMFY_DIR / "input"; inp.mkdir(parents=True, exist_ok=True)
    img.save(inp / filename); return filename

def run_comfy_item(cfg, server, it, placed):
    from PIL import Image, ImageFilter
    tool, p, name = cfg["tool"], it["params"], it["name"]; t0 = time.monotonic()
    original = Image.open(resolve_input(it["input"])).convert("RGB") if it["input"] else None
    extra = {}
    if tool in ("enhance", "upscale"):
        ref = _stage(original, f"{name}-in.png")
        if tool == "enhance":
            mult = float(p["multiplier"])
            target = (original.width * 2, original.height * 2) if p["size_policy"] == "keep_2x" else original.size
        else:
            edge = int(p["longest_edge"] or 0)
            mult = edge / max(original.size) if edge else float(p["scale"])
            if mult <= 1.0: raise ValueError("upscale target must be larger than the original")
            target = (round(original.width * mult), round(original.height * mult))
        if max(target) > 8192: raise ValueError(f"target {target} over 8192px; tiling is not in v1")
        src = generate(cfg, server, name, seedvr_graph(ref, name, mult, it["seed"], p["steps"], p["color"]))
        img = Image.open(src).convert("RGB"); extra["native_size"] = list(img.size)
        if img.size != target: img = img.resize(target, Image.LANCZOS)
    elif tool == "generate-nova":
        ref = _stage(original, f"{name}-in.png")
        img = Image.open(generate(cfg, server, name,
            nova_graph(ref, name, it["prompt"], it["seed"], p["mp"]))).convert("RGB")
    elif tool == "generate-qwen":
        ref = _stage(original, f"{name}-in.png")
        try:
            src = generate(cfg, server, name, qwen_graph(ref, name, it["prompt"], it["seed"], p["resolution"], placed))
        except RuntimeError:
            if not placed: raise
            print("placed graph refused; retrying unplaced once", flush=True)
            src = generate(cfg, server, name, qwen_graph(ref, name, it["prompt"], it["seed"], p["resolution"], False))
        img = Image.open(src).convert("RGB")
    elif tool == "klein-reference":
        ref = _stage(original, f"{name}-in.png") if original else None
        img = Image.open(generate(cfg, server, name, klein_graph(
            name, it["prompt"], it["seed"], _round64(p["width"]), _round64(p["height"]),
            p["steps"], ref))).convert("RGB")
    elif tool == "expand":
        # QUALITY-FAILED live (see header). Reference = blurred stretch of the scene with the sharp
        # original in place, so the model sees plausible border colours;
        # original pixels are composited back exactly afterwards.
        w, h, x, y = expand_geometry(original.width, original.height, p)
        canvas = original.resize((w, h), Image.BILINEAR).filter(ImageFilter.GaussianBlur(24))
        canvas.paste(original, (x, y))
        ref = _stage(canvas, f"{name}-in.png")
        gen = Image.open(generate(cfg, server, name, klein_graph(
            name, it["prompt"], it["seed"], _round64(w), _round64(h), p["steps"], ref))).convert("RGB")
        img = gen.resize((w, h), Image.LANCZOS); img.paste(original, (x, y))
        extra["original_at"] = [x, y, original.width, original.height]
    elif tool == "object-removal":
        # CONDITIONAL live (see header). Masked region greyed in the reference; only the feathered
        # mask is taken from the generation, everything else stays original.
        mask = Image.open(resolve_input(it["mask"])).convert("L").resize(original.size)
        grey = Image.composite(Image.new("RGB", original.size, (128, 128, 128)), original, mask)
        ref = _stage(grey, f"{name}-in.png")
        gen = Image.open(generate(cfg, server, name, klein_graph(
            name, it["prompt"], it["seed"], _round64(original.width),
            _round64(original.height), p["steps"], ref))).convert("RGB")
        gen = gen.resize(original.size, Image.LANCZOS)
        soft = mask.filter(ImageFilter.GaussianBlur(float(p["feather"])))
        img = Image.composite(gen, original, soft)
    else:
        raise ValueError(tool)
    dest = OUT / f"{name}.png"; img.save(dest)
    record(name, dest, t0, {"seed": it["seed"], **extra})

def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    cfg = JOB_CONFIG
    if argv and argv[0] not in ("--dry-run",):
        cfg = json.loads(Path(argv[0]).read_text())
    if cfg is None:
        print("no JOB_CONFIG appended and no config path given; see docs/kaggle.md"); return 2
    if "--dry-run" in argv: cfg = dict(cfg, dry_run=True)
    cfg = validate_config(cfg)
    if cfg["dry_run"]:
        print(json.dumps(plan(cfg), indent=2)); return 0
    OUT.mkdir(parents=True, exist_ok=True)
    spec = TOOLS[cfg["tool"]]
    SUMMARY.update({"job_id": cfg["job_id"], "kernel": KERNEL_SLUG, "tool": cfg["tool"],
        "status": spec["status"], "config": cfg, "models": MODELS[spec["stack"]],
        "comfyui": None if spec["stack"] == "birefnet" else
                   {"tag": COMFYUI_TAG, "commit": COMFYUI_COMMIT},
        "images": [], "errors": [], "finished": False})
    write_summary()
    if spec["stack"] == "birefnet":
        run_background(cfg)
    else:
        setup_comfy(cfg, spec["stack"]); server = start_comfyui(spec["stack"])
        try:
            placed = False
            if cfg["tool"] == "generate-qwen":
                try: placed = "gpu:1" in json.dumps(api_get("/object_info/SelectCLIPDevice"))
                except Exception: placed = False
                SUMMARY["placement"] = "clip gpu:1" if placed else "single"
            for it in cfg["items"]:
                try: run_comfy_item(cfg, server, it, placed)
                except Exception as e:
                    SUMMARY["errors"].append({"name": it["name"], "error": str(e)[:2000]})
                    print(f"ITEM ERROR {it['name']}: {e}", flush=True); write_summary()
        finally:
            stop(server)
    SUMMARY["finished"] = len(SUMMARY["images"]) == len(cfg["items"]) and not SUMMARY["errors"]
    write_summary()
    print(f"done {elapsed():.0f}s images={len(SUMMARY['images'])} errors={len(SUMMARY['errors'])}", flush=True)
    return 0 if SUMMARY["images"] else 1

if __name__ == "__main__":
    raise SystemExit(main())
