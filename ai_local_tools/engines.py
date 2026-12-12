"""Engines: health / estimate / run / cancel. The app never imports torch.
Mock is deterministic Pillow work, labelled mock everywhere it surfaces.
Local routes SeedVR2 recipes to ComfyUI over HTTP and Background to a
BiRefNet ONNX subprocess. Local is code-complete but NOT live-tested yet;
scripts/spike_local_gpu.py ran on the target machine 2026-12-11 (DECISIONS 0016).
"""
import json, subprocess, sys, time, urllib.parse, urllib.request, uuid
from pathlib import Path
import numpy as np
from PIL import Image, ImageEnhance, ImageFilter
from . import cpu_tools
from .recipes import seedvr2_graph, target_size

def composite(rgba, params):
    mode = params.get("mode", "transparent")
    if mode == "transparent": return rgba
    color = {"black": (0,0,0), "white": (255,255,255)}.get(mode)
    if color is None:
        h = str(params.get("color", "#000000")).lstrip("#")
        color = tuple(int(h[i:i+2], 16) for i in (0, 2, 4))
    bg = Image.new("RGB", rgba.size, color); bg.paste(rgba, mask=rgba.split()[3]); return bg

def apply_mask(img, mask, params):
    feather = float(params.get("feather", 1.0))
    if feather > 0: mask = mask.filter(ImageFilter.GaussianBlur(feather))
    rgba = img.convert("RGBA"); rgba.putalpha(mask); return composite(rgba, params)

class MockEngine:
    name = "mock"
    def health(self): return {"engine": "mock", "ok": True, "detail": "Deterministic Pillow mock. No AI model, no GPU."}
    def estimate(self, asset, params): return {"seconds": 0.2}
    def cancel(self): return True
    def run(self, source, params, dest):
        img = Image.open(source); tool = params["tool"]
        if tool == "background":
            rgb = img.convert("RGB"); a = np.asarray(rgb, dtype=np.float64)
            corners = np.stack([a[0,0], a[0,-1], a[-1,0], a[-1,-1]])
            dist = np.sqrt(((a[:, :, None, :] - corners[None, None]) ** 2).sum(axis=3)).min(axis=2)
            alpha = np.clip((dist - 18) * 6, 0, 255).astype("uint8")  # corner-colour matte
            out = apply_mask(rgb, Image.fromarray(alpha), params)
        elif tool == "upscale":
            w, h, _ = target_size(img.width, img.height, params)
            out = img.convert("RGB").resize((w, h), Image.LANCZOS).filter(
                ImageFilter.UnsharpMask(radius=2, percent=70, threshold=2))
        elif tool == "document":
            out = cpu_tools.document_cleanup(img, params)
        elif tool == "convert":
            out = cpu_tools.convert_image(img, params)
            cpu_tools.save_converted(out, dest, params)
            return {"engine": "cpu", "note": "real CPU convert, EXIF dropped"}
        elif tool == "expand":
            out = cpu_tools.mock_expand(img, params)
        elif tool == "inpaint":
            if not params.get("mask_path"): raise ValueError("object removal needs a painted mask")
            out = cpu_tools.mock_inpaint(img, Image.open(params["mask_path"]))
        elif tool in ("face", "oldphoto"):
            out = img.convert("RGB").filter(ImageFilter.MedianFilter(3))
            out = ImageEnhance.Contrast(out).enhance(1.08).filter(
                ImageFilter.UnsharpMask(radius=2, percent=80, threshold=2))
            if tool == "oldphoto" and params.get("colorize"):
                out = ImageEnhance.Color(out).enhance(1.35)
        else:
            w, h, _ = target_size(img.width, img.height, params)
            out = img.convert("RGB").filter(ImageFilter.MedianFilter(3))
            out = ImageEnhance.Contrast(out).enhance(1.04).filter(
                ImageFilter.UnsharpMask(radius=2, percent=90, threshold=2))
            if (w, h) != out.size: out = out.resize((w, h), Image.LANCZOS)
        out.save(dest, "PNG"); return {"engine": "mock", "note": "mock output, not an AI model"}

class ComfyUIEngine:
    name = "comfyui"
    def __init__(self, cfg): self.cfg = cfg; self.base = cfg["comfyui_url"].rstrip("/")
    def _get(self, path, timeout=10):
        with urllib.request.urlopen(self.base + path, timeout=timeout) as r: return r.read()
    def health(self):
        try:
            stats = json.loads(self._get("/system_stats", 4)); info = json.loads(self._get("/object_info", 10))
            nodes = [n for n in ("SeedVR2Preprocess","SeedVR2Conditioning","SeedVR2PostProcessing") if n in info]
            return {"engine": "comfyui", "ok": len(nodes) == 3, "nodes": nodes,
                    "detail": str(stats.get("system", {}).get("comfyui_version", "version unknown"))}
        except Exception as e:
            return {"engine": "comfyui", "ok": False, "detail": f"ComfyUI not reachable at {self.base}: {e}"}
    def queue(self):
        d = json.loads(self._get("/queue", 5)); return len(d.get("queue_running", [])) + len(d.get("queue_pending", []))
    def estimate(self, asset, params): return {"seconds": 8, "detail": "measured on the 4090 (2026-12-11): 7.98s warm / 17.8s cold incl. model load, 1920x1080 SeedVR2 2x; larger frames cost more"}
    def cancel(self):
        req = urllib.request.Request(self.base + "/interrupt", data=b"{}", headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=5).read(); return True
    def _upload(self, source):
        # ComfyUI /upload/image, multipart by hand (no extra dependency)
        name = f"ai-local-tools-{uuid.uuid4().hex[:12]}.png"
        tmp, cleanup = Path(source), None
        if tmp.suffix.lower() != ".png":
            # Never write beside the original: its folder may be read-only,
            # watched, or the one place we promised not to touch.
            import tempfile
            fd, name_tmp = tempfile.mkstemp(suffix=".png", prefix="ai-local-tools-")
            import os; os.close(fd); tmp = cleanup = Path(name_tmp)
            Image.open(source).convert("RGB").save(tmp)
        boundary = uuid.uuid4().hex; body = b""
        for field, value in (("overwrite", "true"),):
            body += f"--{boundary}\r\nContent-Disposition: form-data; name=\"{field}\"\r\n\r\n{value}\r\n".encode()
        body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{name}\"\r\n"
                 "Content-Type: image/png\r\n\r\n").encode() + tmp.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
        req = urllib.request.Request(self.base + "/upload/image", data=body,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r: return json.loads(r.read()).get("name", name)
        finally:
            if cleanup: cleanup.unlink(missing_ok=True)
    def run(self, source, params, dest):
        img = Image.open(source)
        if params["tool"] == "upscale":
            w, h, mult = target_size(img.width, img.height, params)
        else:
            w, h, _ = target_size(img.width, img.height, params); mult = float(params.get("multiplier", 2.0))
        uploaded = self._upload(source)
        graph = seedvr2_graph(uploaded, "ai-local-tools", mult, params,
                              self.cfg["seedvr2_unet"], self.cfg["seedvr2_vae"])
        req = urllib.request.Request(self.base + "/prompt", data=json.dumps({"prompt": graph}).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as r: pid = json.loads(r.read())["prompt_id"]
        deadline = time.monotonic() + float(self.cfg.get("comfyui_timeout_seconds", 900)); hist = None
        while time.monotonic() < deadline:
            d = json.loads(self._get(f"/history/{pid}", 10))
            if pid in d: hist = d[pid]; break
            time.sleep(1.5)
        if hist is None: raise TimeoutError("ComfyUI gave no result before the timeout")
        if hist.get("status", {}).get("status_str") == "error":
            raise RuntimeError("ComfyUI error: " + json.dumps(hist["status"])[:1200])
        saved = [i for n in hist.get("outputs", {}).values() for i in n.get("images", [])]
        if len(saved) != 1: raise RuntimeError(f"expected 1 ComfyUI image, got {len(saved)}")
        q = urllib.parse.urlencode({"filename": saved[0]["filename"],
            "subfolder": saved[0].get("subfolder", ""), "type": saved[0].get("type", "output")})
        raw = Path(str(dest) + ".native.png"); raw.write_bytes(self._get("/view?" + q, 60))
        out = Image.open(raw).convert("RGB"); native = out.size
        if out.size != (w, h): out = out.resize((w, h), Image.LANCZOS)  # proven post step
        out.save(dest, "PNG"); raw.unlink(missing_ok=True)
        return {"engine": "comfyui", "prompt_id": pid, "native_size": list(native)}

    def run_template(self, source, params, dest):
        """Edit/face tools: the ComfyUI graph is a template exported from
        the owner's own ComfyUI during the spike (node names are never
        invented here). Placeholders: __IMAGE__ __MASK__ __PROMPT__
        __PREFIX__. Config: graph_templates: {tool: path}."""
        tpl = (self.cfg.get("graph_templates") or {}).get(params["tool"], "")
        if not tpl or not Path(tpl).exists():
            raise RuntimeError(f"no verified ComfyUI graph template for '{params['tool']}' yet; "
                               "export it in the spike step (see docs/models.md). Mock engine works today.")
        text = Path(tpl).read_text()
        text = text.replace("__IMAGE__", self._upload(source)).replace("__PREFIX__", "ai-local-tools")
        text = text.replace("__PROMPT__", json.dumps(str(params.get("prompt", "")))[1:-1])
        if "__MASK__" in text:
            if not params.get("mask_path"): raise ValueError("this tool needs a painted mask")
            text = text.replace("__MASK__", self._upload(params["mask_path"]))
        graph = json.loads(text)
        req = urllib.request.Request(self.base + "/prompt", data=json.dumps({"prompt": graph}).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as r: pid = json.loads(r.read())["prompt_id"]
        deadline = time.monotonic() + float(self.cfg.get("comfyui_timeout_seconds", 900)); hist = None
        while time.monotonic() < deadline:
            d = json.loads(self._get(f"/history/{pid}", 10))
            if pid in d: hist = d[pid]; break
            time.sleep(1.5)
        if hist is None: raise TimeoutError("ComfyUI gave no result before the timeout")
        if hist.get("status", {}).get("status_str") == "error":
            raise RuntimeError("ComfyUI error: " + json.dumps(hist["status"])[:1200])
        saved = [i for n in hist.get("outputs", {}).values() for i in n.get("images", [])]
        if not saved: raise RuntimeError("ComfyUI returned no image")
        q = urllib.parse.urlencode({"filename": saved[0]["filename"],
            "subfolder": saved[0].get("subfolder", ""), "type": saved[0].get("type", "output")})
        Path(dest).write_bytes(self._get("/view?" + q, 60))
        return {"engine": "comfyui-template", "prompt_id": pid}

class BiRefNetEngine:
    """BiRefNet (MIT code and weights; see docs/models.md) in a
    subprocess with onnxruntime, so the app process stays light. Untested live."""
    name = "birefnet"
    def __init__(self, cfg): self.cfg = cfg
    def health(self):
        m = self.cfg.get("birefnet_model", "")
        return {"engine": "birefnet", "ok": bool(m and Path(m).exists()),
                "detail": "model configured" if m else "no BiRefNet ONNX model configured yet"}
    def estimate(self, asset, params): return {"seconds": None}
    def cancel(self): return True
    def run(self, source, params, dest):
        if not self.health()["ok"]: raise RuntimeError("BiRefNet model not configured; set birefnet_model in local config (docs/models.md)")
        python = self.cfg.get("birefnet_python") or sys.executable
        mask = Path(str(dest) + ".mask.png")
        kw = {}
        if sys.platform == "win32": kw["creationflags"] = subprocess.CREATE_NO_WINDOW
        r = subprocess.run([python, "-m", "ai_local_tools.birefnet_worker", self.cfg["birefnet_model"],
                            str(source), str(mask)], capture_output=True, text=True, timeout=600, **kw)
        if r.returncode: raise RuntimeError("BiRefNet worker failed: " + (r.stderr or r.stdout)[-1200:])
        out = apply_mask(Image.open(source), Image.open(mask).convert("L"), params)
        out.save(dest, "PNG"); mask.unlink(missing_ok=True); return {"engine": "birefnet"}

class LocalEngine:
    name = "local"
    def __init__(self, cfg): self.comfy, self.bg = ComfyUIEngine(cfg), BiRefNetEngine(cfg)
    def health(self): return {"engine": "local", "comfyui": self.comfy.health(), "birefnet": self.bg.health()}
    def estimate(self, a, p): return {"seconds": None}
    def cancel(self): return self.comfy.cancel()
    def run(self, s, p, d):
        if p["tool"] in ("document", "convert"): return MockEngine().run(s, p, d)  # real CPU
        if p["tool"] == "background": return self.bg.run(s, p, d)
        if p["tool"] in ("enhance", "upscale"): return self.comfy.run(s, p, d)
        return self.comfy.run_template(s, p, d)

class KaggleEngine:
    """Seam for the internal ai_local_tools.kaggle package (quota gate,
    validators, the one live-proven runner kernel and its builder —
    merged in, not a separate repo; DECISIONS 0012). Full contract:
    docs/kaggle-engine-interface.md. The package provides
    KaggleEngine(cfg) with health() / quota(frames) / estimate(asset,
    params) / dispatch(manifest) -> job_id / poll(job_id) /
    pull_verify(job_id, dest) -> {path, sha256} / run(source, params,
    dest) / cancel(). run() is dispatch+poll+pull_verify for one frame;
    this app then temp-then-renames, hash-verifies and QA's the result
    exactly like a local run, engine='kaggle' on the run. The token
    comes from secure local config only, never repo, logs, or manifest.
    Absent package = honest failure; a dispatch is never faked."""
    name = "kaggle"
    def __init__(self, cfg): self.cfg = cfg; self._impl = None; self._tried = False
    def _load(self):
        if self._tried: return self._impl
        self._tried = True
        mod = self.cfg.get("_kaggle_module")  # test injection only
        if mod is None:
            try:
                from . import kaggle as mod
            except ImportError:
                return None
        self._impl = mod.KaggleEngine(self.cfg); return self._impl
    def health(self):
        impl = self._load()
        if impl is None:
            return {"engine": "kaggle", "ok": False, "installed": False, "dispatch_wired": False,
                    "token_configured": bool(self.cfg.get("kaggle_token_configured")),
                    "detail": "Kaggle engine not installed yet (ai_local_tools.kaggle absent). "
                              "Routing, estimates and guidance work; nothing uploads."}
        return {"installed": True, **impl.health()}
    def estimate(self, asset, params):
        impl = self._load()
        if impl: return impl.estimate(asset, params)
        from .routing import quota
        return {"seconds": None, "quota": quota(self.cfg, 1)}
    def cancel(self):
        impl = self._load(); return impl.cancel() if impl else True
    def run(self, source, params, dest):
        impl = self._load()
        if impl is None:
            raise RuntimeError("Kaggle engine not installed yet (ai_local_tools.kaggle absent). "
                               "Nothing was uploaded.")
        return impl.run(source, params, dest)


def get_engine(name, cfg):
    if name == "mock": return MockEngine()
    if name == "local": return LocalEngine(cfg)
    if name == "kaggle": return KaggleEngine(cfg)
    raise ValueError(f"unknown engine {name!r} (mock|local|kaggle)")

class GpuLease:
    """One GPU job at a time. Mock/no-op friendly; the live dance (queue
    empty, record and restore other GPU tenants) lands with the spike,
    because it cannot be verified without the machine."""
    def __init__(self, store, engine_name): self.store, self.engine_name = store, engine_name
    def __enter__(self):
        if self.engine_name == "local" and self.store.kv_get("gpu_lease"):
            raise RuntimeError("GPU lease already held")
        if self.engine_name == "local": self.store.kv_set("gpu_lease", self.engine_name)
        return self
    def __exit__(self, *a):
        if self.engine_name == "local": self.store.kv_set("gpu_lease", "")
