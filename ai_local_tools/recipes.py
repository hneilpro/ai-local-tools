"""Versioned recipes. SeedVR2 graph = ComfyUI native template
(utility_seedvr2_3b_int8_upscale_image), as proven by the owner on
ComfyUI v0.48.0: resize -> SeedVR2Preprocess -> VAEEncode ->
SeedVR2Conditioning -> 1-step KSampler (seed 1234) -> VAEDecode ->
SeedVR2PostProcessing (lab). The proven run saved the native larger
frame and downscaled with Pillow Lanczos afterwards; this code keeps
that exact shape (no in-graph downscale) so the look cannot drift.
Live verification on the target machine happened 2026-12-11 (DECISIONS 0016).
"""
import hashlib, json

RECIPES = {
    "faithful-enhance": {"tool": "enhance", "label": "Enhance", "multiplier": 2.0,
        "seed": 1234, "steps": 1, "color": "lab", "size_policy": "same"},
    "upscale": {"tool": "upscale", "label": "Upscale", "scale": 2.0, "longest_edge": 0,
        "seed": 1234, "steps": 1, "color": "lab", "size_policy": "larger"},
    "background": {"tool": "background", "label": "Background", "mode": "transparent",
        "color": "#000000", "feather": 1.0},
    "expand-canvas": {"tool": "expand", "label": "Expand canvas", "direction": "all",
        "amount_pct": 25, "aspect": "", "prompt": ""},
    "object-remove": {"tool": "inpaint", "label": "Object removal", "mask_path": "", "prompt": ""},
    "face-restore": {"tool": "face", "label": "Face restore", "strength": 0.7},
    "document-cleanup": {"tool": "document", "label": "Document cleanup", "whiten": 1,
        "autocrop": 1, "contrast": 1.15, "deskew": 1},
    "old-photo": {"tool": "oldphoto", "label": "Old photo restore", "colorize": 0, "prompt": ""},
    "convert": {"tool": "convert", "label": "Convert", "format": "webp", "quality": 90,
        "strip_exif": 1, "longest_edge": 0},
}
# Honest per-tool status, shown in the UI and README. Never upgrade a
# label without a live test on the target machine.
TOOL_STATUS = {
 "faithful-enhance": "Working · SeedVR2 live-tested on the 4090 (2026-12-11)",
 "upscale": "Working · SeedVR2 live-tested on the 4090 (2026-12-11)",
 "background": "Working · BiRefNet live-tested locally (2026-12-11)",
 "expand-canvas": "Mock working · edit-model graph template needed",
 "object-remove": "Mask UI + mock working · edit-model graph template needed",
 "face-restore": "Mock working · GFPGAN interface only",
 "document-cleanup": "Working (CPU)",
 "old-photo": "Mock working · edit-model graph template needed",
 "convert": "Working (CPU)",
}
def expand_size(width, height, params):
    aspect = str(params.get("aspect") or "")
    if aspect and ":" in aspect:
        aw, ah = (float(x) for x in aspect.split(":", 1)); ratio = aw / ah
        w, h = (round(height * ratio), height) if width / height < ratio else (width, round(width / ratio))
    else:
        amt = max(1, int(params.get("amount_pct", 25))) / 100; d = params.get("direction", "all")
        w = width + (round(width * amt) if d in ("all", "left", "right", "sides") else 0)
        h = height + (round(height * amt) if d in ("all", "top", "bottom") else 0)
    if w < width or h < height or max(w, h) > 8192:
        raise ValueError(f"expand target {w}x{h} is out of range (max 8192px longest edge)")
    d = params.get("direction", "all")
    x = 0 if d == "right" else (w - width if d == "left" else (w - width) // 2)
    y = 0 if d == "bottom" else (h - height if d == "top" else (h - height) // 2)
    return w, h, x, y
MAX_LONGEST = 8192  # above this, tiling is required; not in v1, refused plainly

_ENUMS = {"format": ("webp", "png", "jpg", "jpeg"), "mode": ("transparent", "black", "white", "custom"),
          "direction": ("all", "sides", "left", "right", "top", "bottom"),
          "size_policy": ("same", "keep_2x", "larger"), "color": None}
def params_for(name, overrides=None):
    if name not in RECIPES: raise ValueError(f"unknown recipe {name}")
    p = dict(RECIPES[name])
    # tool/label are the recipe's identity, never caller-settable: overriding
    # "tool" would let one recipe run another tool's code path.
    p.update({k: v for k, v in (overrides or {}).items() if k in p and k not in ("tool", "label")})
    for k, allowed in _ENUMS.items():
        if allowed and k in p and str(p[k]).lower() not in allowed:
            raise ValueError(f"bad {k}: {p[k]!r} (allowed: {', '.join(allowed)})")
    if "format" in p: p["format"] = str(p["format"]).lower()
    if "quality" in p: p["quality"] = max(1, min(100, int(p["quality"])))
    if "feather" in p: p["feather"] = max(0.0, min(8.0, float(p["feather"])))
    if "multiplier" in p: p["multiplier"] = max(0.25, min(4.0, float(p["multiplier"])))
    if "amount_pct" in p: p["amount_pct"] = max(1, min(200, int(p["amount_pct"])))
    return p

def target_size(width, height, params):
    tool = params.get("tool")
    if tool == "upscale":
        edge = int(params.get("longest_edge") or 0)
        scale = edge / max(width, height) if edge else float(params.get("scale", 2.0))
        if scale <= 1.0: raise ValueError("upscale target must be larger than the original")
        w, h = round(width * scale), round(height * scale)
        if max(w, h) > MAX_LONGEST:
            raise ValueError(f"target {w}x{h} exceeds {MAX_LONGEST}px longest edge; tiled upscale is not in v1")
        return w, h, scale
    if tool == "enhance" and params.get("size_policy") == "keep_2x":
        if max(width, height) * 2 > MAX_LONGEST:
            raise ValueError(f"target {width*2}x{height*2} exceeds {MAX_LONGEST}px longest edge; tiled work is not in v1")
        return width * 2, height * 2, 2.0
    return width, height, 1.0

def seedvr2_graph(image_name, prefix, multiplier, params, unet, vae):
    return {
     "1": {"class_type": "LoadImage", "inputs": {"image": image_name}},
     "2": {"class_type": "ResizeImageMaskNode", "inputs": {"input": ["1", 0],
        "resize_type": "scale by multiplier", "resize_type.multiplier": float(multiplier),
        "scale_method": "lanczos"}},
     "3": {"class_type": "SeedVR2Preprocess", "inputs": {"resized_images": ["2", 0]}},
     "4": {"class_type": "VAELoader", "inputs": {"vae_name": vae}},
     "5": {"class_type": "UNETLoader", "inputs": {"unet_name": unet, "weight_dtype": "default"}},
     "6": {"class_type": "VAEEncode", "inputs": {"pixels": ["3", 0], "vae": ["4", 0]}},
     "7": {"class_type": "SeedVR2Conditioning", "inputs": {"model": ["5", 0], "vae_conditioning": ["6", 0]}},
     "8": {"class_type": "KSampler", "inputs": {"model": ["5", 0], "seed": int(params.get("seed", 1234)),
        "steps": int(params.get("steps", 1)), "cfg": 1.0, "sampler_name": "euler",
        "scheduler": "simple", "positive": ["7", 0], "negative": ["7", 1],
        "latent_image": ["6", 0], "denoise": 1.0}},
     "9": {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["4", 0]}},
     "10": {"class_type": "SeedVR2PostProcessing", "inputs": {"images": ["9", 0],
        "original_resized_images": ["2", 0], "color_correction_method": params.get("color", "lab")}},
     "12": {"class_type": "SaveImage", "inputs": {"images": ["10", 0], "filename_prefix": prefix}}}

def graph_hash(graph):
    return hashlib.sha256(json.dumps(graph, sort_keys=True).encode()).hexdigest()
