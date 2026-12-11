import sys
from pathlib import Path
import pytest
from PIL import Image, ImageDraw
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ai_local_tools.core import Store

def make_image(path, size=(320, 200), bg=(30, 40, 70), fg=(230, 180, 90), label=""):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    im = Image.new("RGB", size, bg); d = ImageDraw.Draw(im)
    for i in range(size[1]):  # gradient sky
        d.line([(0, i), (size[0], i)], fill=(bg[0] + i // 6, bg[1] + i // 8, bg[2] + i // 5))
    d.ellipse([size[0]//3, size[1]//4, size[0]*2//3, size[1]*3//4], fill=fg)
    d.rectangle([10, size[1]-30, size[0]-10, size[1]-10], fill=(20, 26, 34))
    if label: d.text((14, 10), label, fill=(255, 255, 255))
    im.save(path); return path

@pytest.fixture
def cfg(tmp_path):
    return {"host": "127.0.0.1", "port": 8912, "engine": "mock",
            "data_dir": str(tmp_path / "data"), "output_dir": str(tmp_path / "outputs"),
            "comfyui_url": "http://127.0.0.1:9", "allowed_roots": [str(tmp_path)],
            "seedvr2_unet": "seedvr2_3b_int8_convrot.safetensors",
            "seedvr2_vae": "seedvr2_ema_vae_fp16.safetensors", "gpu_probe": "off", "gpu_label": "4090"}

@pytest.fixture
def store(cfg): return Store(cfg)

@pytest.fixture
def project(store, tmp_path):
    from ai_local_tools import adapters
    pid = store.create_project("Synthetic")
    for i in range(3):
        make_image(tmp_path / "imgs" / "scene-a" / f"frame-{i}.png", fg=(200 + i*15, 160, 90), label=f"f{i}")
    adapters.import_folder(store, pid, tmp_path / "imgs")
    return pid
