import pytest
from fastapi.testclient import TestClient
from ai_local_tools import routing
from ai_local_tools.app import create_app
from conftest import make_image

BUSY = {"state": "busy", "reasons": ["18.0 GB VRAM in use", "GPU held by ComfyUI"],
        "vram": {"used_gb": 18.0, "total_gb": 24.0}, "comfyui_queue": 2, "occupants": ["ComfyUI"]}
FREE = {"state": "free", "reasons": [], "vram": {"used_gb": 0.5, "total_gb": 24.0},
        "comfyui_queue": 0, "occupants": []}

@pytest.fixture
def client(cfg, tmp_path):
    cfg["kaggle_quota_hours_remaining"] = 20
    app = create_app(cfg, start_worker=False)
    c = TestClient(app, base_url="http://127.0.0.1"); c.get("/api/v1/health")
    c.headers["X-CSRF"] = c.cookies.get("alt_csrf"); c.store = app.state.store
    pid = c.post("/api/v1/projects", json={"name": "Scenes"}).json()["id"]
    for i in range(3): make_image(tmp_path / "imgs" / f"f{i}.png", label=str(i))
    c.post(f"/api/v1/projects/{pid}/import", json={"path": str(tmp_path / "imgs")})
    c.pid = pid; return c

def gpu(c, state): c.store.cfg["gpu_state_override"] = state

def test_probe_busy_free_unknown(cfg):
    cfg.pop("gpu_probe", None)
    cfg["_gpu_runner"] = lambda a: "GPU X, 18432, 24576, 90" if "query-gpu" in a[1] else "ComfyUI.exe, 17000"
    cfg["nvidia_smi_path"] = "nvidia-smi"; cfg["_comfy_queue"] = lambda: 2
    d = routing.probe_gpu(cfg); assert d["state"] == "busy" and d["occupants"] == ["ComfyUI.exe"]
    cfg.pop("_gpu_cache", None)
    cfg["_gpu_runner"] = lambda a: "GPU X, 512, 24576, 2" if "query-gpu" in a[1] else ""
    cfg["_comfy_queue"] = lambda: 0; assert routing.probe_gpu(cfg)["state"] == "free"
    assert routing.probe_gpu({"gpu_probe": "off"})["state"] == "unknown"

def test_quota_estimate_and_reset():
    q = routing.quota({"kaggle_quota_hours_remaining": 20}, 30)
    # Intentional change (DECISIONS 0011): measured SeedVR2 ~40s/frame +
    # ~3.6 min setup replaces the 120s + 10 min planning allowance.
    assert q["frames"] == 30 and q["estimated_quota_hours"] == 0.39 and q["enough"]
    assert q["estimated_seconds"] == 1416.0
    assert q["weekly_quota_hours"] == 30 and q["reset_at_utc"].endswith("T00:00:00+00:00")
    assert "measured SeedVR2" in q["estimate_basis"]

def test_toggle_persistence_and_capabilities(client, cfg):
    assert client.post("/api/v1/routing", json={"mode": "kaggle"}).json()["mode"] == "kaggle"
    assert client.post("/api/v1/routing", json={"mode": "shell"}).status_code == 400
    from ai_local_tools.core import Store
    assert routing.global_mode(Store(cfg)) == "kaggle"  # persisted, not in-memory
    caps = client.get("/api/v1/capabilities").json()
    assert caps["routing"]["mode"] == "kaggle" and caps["routing"]["quota"]["weekly_quota_hours"] == 30
    tools = {t["recipe"]: t for t in caps["tools"]}
    assert tools["faithful-enhance"]["kaggle"]["eligible"]
    assert not tools["expand-canvas"]["kaggle"]["eligible"]

def test_auto_busy_allowed_routes_kaggle_with_reason(client):
    gpu(client, BUSY)
    client.post(f"/api/v1/projects/{client.pid}/upload-policy", json={"upload_policy": "allow"})
    r = client.post("/api/v1/queue", json={"project_id": client.pid, "recipe": "faithful-enhance", "engine": "auto"})
    assert r.status_code == 201, r.text
    run = r.json()["runs"][0]
    assert run["engine"] == "kaggle" and run["routing_reason"] == "Kaggle — 4090 busy"
    assert "Kaggle — 4090 busy" in client.get("/queue").text
    # engine code is present but live dispatch is unwired; nothing is faked
    client.store.run_all()
    failed = client.get(f"/api/v1/runs/{run['id']}").json()
    assert failed["status"] == "failed" and "Nothing was uploaded" in failed["error"]

def test_precedence_never_beats_job_and_global(client):
    gpu(client, BUSY); client.post("/api/v1/routing", json={"mode": "kaggle"})
    client.post(f"/api/v1/projects/{client.pid}/upload-policy", json={"never_upload": True})
    r = client.post("/api/v1/queue", json={"project_id": client.pid, "recipe": "faithful-enhance", "engine": "kaggle"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "never_upload"
    r = client.post("/api/v1/queue", json={"project_id": client.pid, "recipe": "faithful-enhance", "engine": "auto"})
    assert r.json()["runs"][0]["routing_reason"] == "Local — never-upload project"

def test_per_job_beats_global_and_free_auto_stays_local(client):
    gpu(client, FREE); client.post("/api/v1/routing", json={"mode": "kaggle"})
    r = client.post("/api/v1/queue", json={"project_id": client.pid, "recipe": "upscale", "engine": "local"})
    assert r.json()["runs"][0]["routing_reason"] == "Local — you chose it"
    d = client.post("/api/v1/dry-run", json={"project_id": client.pid, "recipe": "faithful-enhance", "engine": "auto"}).json()
    assert d["routing"]["engine"] == "local" and d["routing"]["reason"] == "Local — 4090 free"
    assert d["quota"]["frames"] == 3

def test_busy_409_guidance_payload(client):
    gpu(client, BUSY)  # default policy: ask
    r = client.post("/api/v1/queue", json={"project_id": client.pid, "recipe": "faithful-enhance", "engine": "local"})
    assert r.status_code == 409
    g = r.json()["error"]["guidance"]
    assert g["kaggle_alternative"]["endpoint"] == "/api/v1/queue"
    assert g["kaggle_alternative"]["payload"]["engine"] == "kaggle"
    assert g["kaggle_alternative"]["payload"]["project_id"] == client.pid
    assert g["local_alternative"]["payload"]["queue_anyway"] is True
    assert g["quota"]["quota_hours_remaining"] == 20 and g["upload_policy"] == "ask"
    assert g["kaggle_eligibility"]["eligible"]
    # Auto + ask also stops and asks, never uploads silently
    r2 = client.post("/api/v1/queue", json={"project_id": client.pid, "recipe": "faithful-enhance", "engine": "auto"})
    assert r2.status_code == 409 and r2.json()["error"]["code"] == "upload_ask"

def test_ineligible_and_cpu_and_ui_state(client):
    gpu(client, BUSY)
    r = client.post("/api/v1/queue", json={"project_id": client.pid, "recipe": "expand-canvas", "engine": "kaggle"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "kaggle_ineligible"
    r = client.post("/api/v1/queue", json={"project_id": client.pid, "recipe": "convert", "engine": "kaggle"})
    assert r.json()["runs"][0]["engine"] == "local"  # CPU never leaves the machine
    home = client.get(f"/?project={client.pid}").text
    for text in ("Run jobs", "Auto", "Local only", "Kaggle only", "4090 busy",
                 "run on Kaggle free quota instead?", "Ask before any upload",
                 "This job only", "quota hours", "live dispatch not wired yet"):
        assert text in home, text

def test_kaggle_seam_fake_package(cfg, tmp_path):
    import types
    from ai_local_tools.engines import KaggleEngine
    from PIL import Image
    # Intentional change (DECISIONS 0011): the package landed, unwired.
    real = KaggleEngine(cfg).health()
    assert real["installed"] is True and real["dispatch_wired"] is False and real["ok"] is False
    class Fake:
        def __init__(self, cfg): pass
        def health(self): return {"engine": "kaggle", "ok": True, "dispatch_wired": True}
        def quota(self, frames): return {"frames": frames, "estimated_quota_hours": 0.1}
        def estimate(self, a, p): return {"seconds": 60}
        def dispatch(self, manifest): return "job-1"
        def poll(self, job_id): return {"status": "done"}
        def pull_verify(self, job_id, dest):
            Image.new("RGB", (8, 8)).save(dest); return {"path": str(dest), "sha256": "x"}
        def run(self, source, params, dest): return {"engine": "kaggle", **self.pull_verify(self.dispatch({}), dest)}
        def cancel(self): return True
    mod = types.SimpleNamespace(KaggleEngine=Fake)
    eng = KaggleEngine({**cfg, "_kaggle_module": mod})
    assert eng.health()["installed"] and eng.run("s", {}, tmp_path / "o.png")["engine"] == "kaggle"

def test_large_api_batch_needs_no_approval(client, tmp_path):
    gpu(client, BUSY)
    client.post(f"/api/v1/projects/{client.pid}/upload-policy", json={"upload_policy": "allow"})
    for i in range(60): make_image(tmp_path / "big" / f"b{i}.png", size=(64, 40), label=str(i))
    client.post(f"/api/v1/projects/{client.pid}/import", json={"path": str(tmp_path / "big")})
    r = client.post("/api/v1/queue", json={"project_id": client.pid, "recipe": "faithful-enhance",
                    "engine": "auto", "submitted_by": "test-ai"})
    assert r.status_code == 201 and r.json()["queued"] >= 60
    assert all(x["status"] in ("queued", "done") and "approval" not in x for x in r.json()["runs"])
    assert {x["submitted_by"] for x in r.json()["runs"]} == {"test-ai"}
    assert "submitted by test-ai" in client.get("/queue").text

def test_quota_insufficient_refuses_with_numbers(client):
    gpu(client, BUSY); client.store.cfg["kaggle_quota_hours_remaining"] = 0.01
    client.post(f"/api/v1/projects/{client.pid}/upload-policy", json={"upload_policy": "allow"})
    r = client.post("/api/v1/queue", json={"project_id": client.pid, "recipe": "faithful-enhance", "engine": "kaggle"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "kaggle_quota"
    q = r.json()["error"]["guidance"]["quota"]
    assert q["estimated_quota_hours"] > q["quota_hours_remaining"] and q["reset_at_utc"]

def test_merge_ui_text_comes_from_the_gate_not_a_hand_list(client):
    # 2026-12-11 merge UI pass defects, pinned: the busy note hand-listed
    # two eligible tools and missed background; eligibility reasons were
    # invisible until a blocked submit; a blocked ineligible form told the
    # user to "pick Kaggle"; Auto stored the whole evidence paragraph as a
    # bold queue headline.
    gpu(client, BUSY)
    home = client.get(f"/?project={client.pid}").text
    assert "Eligible tools: Make it cleaner, Make it bigger, Cut the background" in home
    assert "What can run on Kaggle, and why" in home
    assert "813.7s" in home and "quality-failed both ways" in home  # reasons before submitting
    assert "big upscales near 3x can take far longer" in home
    r = client.post("/api/v1/queue", data={"project_id": client.pid, "recipe": "expand-canvas",
                                           "routing": "kaggle"}, follow_redirects=True)
    assert "Run it locally below" in r.text and "Pick Kaggle or queue" not in r.text
    client.post(f"/api/v1/projects/{client.pid}/upload-policy", json={"upload_policy": "allow"})
    r = client.post("/api/v1/queue", json={"project_id": client.pid, "recipe": "expand-canvas",
                                           "engine": "auto"})
    reason = r.json()["runs"][0]["routing_reason"]
    assert reason == "Local — 4090 busy, but this tool cannot run on Kaggle yet"
    assert len(reason) < 80  # headline, not the evidence file
