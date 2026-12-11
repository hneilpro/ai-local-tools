import json, os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULTS = {
    "host": "127.0.0.1", "port": 8912, "engine": "mock",
    "data_dir": "data", "output_dir": "data/outputs", "format": "png",
    "comfyui_url": "http://127.0.0.1:8188", "comfyui_timeout_seconds": 900,
    "birefnet_model": "", "birefnet_python": "", "gpu_idle_stop_minutes": 10,
    "seedvr2_unet": "seedvr2_3b_int8_convrot.safetensors",
    "seedvr2_vae": "seedvr2_ema_vae_fp16.safetensors",
    "routing_mode": "auto", "gpu_label": "local GPU", "gpu_busy_vram_gb": 4,
    "gpu_busy_queue_length": 1, "kaggle_weekly_quota_hours": 30,
    "kaggle_quota_hours_remaining": None, "kaggle_planning_seconds_per_frame": 40,
    "kaggle_session_overhead_minutes": 3.6, "kaggle_token_configured": False,
    "kaggle_quota_safety_minutes": 30, "kaggle_kernel_template": "",
    "kaggle_transport": "", "kaggle_auth": "", "kaggle_kernel_id": "",
    "kaggle_enable_internet": False,
}

def load_config(path=None):
    cfg = dict(DEFAULTS)
    p = Path(path) if path else ROOT / "data" / "config.local.json"
    if p.exists():
        cfg.update(json.loads(p.read_text(encoding="utf-8")))
    if os.environ.get("AI_LOCAL_TOOLS_DATA"):
        cfg["data_dir"] = os.environ["AI_LOCAL_TOOLS_DATA"]
        cfg["output_dir"] = str(Path(cfg["data_dir"]) / "outputs")
    if os.environ.get("AI_LOCAL_TOOLS_PORT"):
        cfg["port"] = int(os.environ["AI_LOCAL_TOOLS_PORT"])
    for k in ("data_dir", "output_dir"):
        q = Path(cfg[k]); cfg[k] = str(q if q.is_absolute() else ROOT / q)
    return cfg
