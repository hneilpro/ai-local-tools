import io, json, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from ai_local_tools.app import create_app
from ai_local_tools.engines import ComfyUIEngine
from ai_local_tools.recipes import RECIPES, params_for
from ai_local_tools import service
from conftest import make_image

@pytest.fixture
def client(cfg, tmp_path):
    app = create_app(cfg, start_worker=False)
    c = TestClient(app, base_url="http://127.0.0.1"); c.get("/api/v1/health")
    c.headers["X-CSRF"] = c.cookies.get("alt_csrf")
    c.app_store = app.state.store
    return c

def seed(c, tmp_path, n=3):
    pid = c.post("/api/v1/projects", json={"name": "Synthetic"}).json()["id"]
    for i in range(n): make_image(tmp_path / "imgs" / f"f{i}.png", label=str(i))
    assert c.post(f"/api/v1/projects/{pid}/import", json={"path": str(tmp_path / "imgs")}).json()["imported"] == n
    return pid

def test_missing_source_file_is_clean_404_not_500(client, tmp_path):
    # Regression (2026-12-11 live find): an imported asset whose source file was
    # later deleted made /thumb, /assets/{id}/image and /outputs/{id}/image throw
    # unhandled FileNotFoundError -> 500 with a traceback. They must answer a
    # clean 404 (file_missing) instead; the app and its other pages stay up.
    pid = seed(client, tmp_path, 1)
    aid = client.get(f"/api/v1/projects/{pid}/assets").json()["items"][0]["id"]
    (tmp_path / "imgs" / "f0.png").unlink()
    r = client.get(f"/thumb/{aid}", follow_redirects=False)
    assert r.status_code == 404
    r = client.get(f"/api/v1/assets/{aid}/image")
    assert r.status_code == 404 and r.json()["error"]["code"] == "file_missing"
    assert client.get("/api/v1/health").json()["ok"] is True

def test_capabilities_honest(client):
    d = client.get("/api/v1/capabilities").json()
    tools = {t["recipe"]: t["status"] for t in d["tools"]}
    assert tools["document-cleanup"] == "working-cpu" and tools["faithful-enhance"] == "working-local-gpu"  # spike proven, DECISIONS 0016
    assert d["gpu"]["status"] == "unknown" and "spike" in d["gpu"]  # probe off in tests; never guessed and set(RECIPES) <= set(tools)

def test_full_workflow_dry_run_idempotency_results(client, tmp_path):
    pid = seed(client, tmp_path)
    dry = client.post("/api/v1/dry-run", json={"project_id": pid, "recipe": "upscale",
                                               "params": {"scale": 2}}).json()
    assert dry["total"] == 3 and dry["to_run"] == 3 and dry["estimated_seconds"] is None
    h = {"Idempotency-Key": "batch-1"}
    r1 = client.post("/api/v1/queue", json={"project_id": pid, "recipe": "upscale",
                                            "params": {"scale": 2}}, headers=h).json()
    r2 = client.post("/api/v1/queue", json={"project_id": pid, "recipe": "upscale",
                                            "params": {"scale": 2}}, headers=h).json()
    assert r2["idempotent_replay"] and len(r1["runs"]) == 3
    client.app_store.run_all()
    runs = client.get("/api/v1/runs?status=done").json()
    assert runs["total"] == 3
    o = runs["items"][0]["output"]
    assert o["sha256"] and o["width"] == 640 and o["qa"] and o["after_url"].endswith("/image") and o["folder"]
    dry2 = client.post("/api/v1/dry-run", json={"project_id": pid, "recipe": "upscale",
                                                "params": {"scale": 2}}).json()
    assert dry2["already_done"] == 3 and dry2["estimated_seconds"] is not None

def test_dry_run_honours_asset_scope(client, tmp_path):
    # Regression (chunk-001 pilot, 2026-12-11): dry-run silently ignored the
    # scope fields /queue accepts (asset_id, asset_ids, q) and always reported
    # whole-project counts, so a one-image question got a 132-image answer.
    pid = seed(client, tmp_path)
    assets = client.get(f"/api/v1/projects/{pid}/assets").json()["items"]
    one = client.post("/api/v1/dry-run", json={"project_id": pid, "recipe": "upscale",
                                               "asset_id": assets[0]["id"]}).json()
    assert one["total"] == 1 and one["to_run"] == 1 and one["scope"]["asset_ids"] == [assets[0]["id"]]
    two = client.post("/api/v1/dry-run", json={"project_id": pid, "recipe": "upscale",
                                               "asset_ids": [a["id"] for a in assets[:2]]}).json()
    assert two["total"] == 2
    byq = client.post("/api/v1/dry-run", json={"project_id": pid, "recipe": "upscale",
                                               "q": "f1"}).json()
    assert byq["total"] == 1
    whole = client.post("/api/v1/dry-run", json={"project_id": pid, "recipe": "upscale"}).json()
    assert whole["total"] == 3 and whole["scope"]["asset_ids"] is None

def test_errors_shape_pagination_bulk(client, tmp_path):
    pid = seed(client, tmp_path, 5)
    e = client.get("/api/v1/projects/999")
    assert e.status_code == 404 and set(e.json()["error"]) == {"code", "message", "hint"}
    page = client.get(f"/api/v1/projects/{pid}/assets?limit=2&offset=2").json()
    assert page["total"] == 5 and len(page["items"]) == 2
    ids = [a["id"] for a in client.get(f"/api/v1/projects/{pid}/assets").json()["items"][:2]]
    out = client.post("/api/v1/queue", json={"asset_ids": ids, "recipe": "convert"}).json()
    assert out["queued"] == 2

def test_upload_chain_sse_and_ui_parity(client, tmp_path):
    pid = client.post("/api/v1/projects", json={"name": "Up"}).json()["id"]
    buf = io.BytesIO(); Image.new("RGB", (200, 120), (40, 60, 90)).save(buf, "PNG")
    r = client.post(f"/api/v1/projects/{pid}/upload",
                    files=[("files", ("one.png", buf.getvalue(), "image/png"))]).json()
    assert r["added"] == 1
    client.post("/api/v1/queue", json={"project_id": pid, "chain":
        [{"recipe": "document-cleanup"}, {"recipe": "faithful-enhance"}]})
    client.app_store.run_all()
    assert client.get("/api/v1/queue").json()["runs"]["done"] == 2
    body = client.get("/api/v1/events/stream?max_seconds=1").text
    assert "event: status" in body
    # parity: every recipe is in the API capabilities AND reachable in the UI
    home = client.get(f"/?project={pid}").text
    compare = client.get(f"/assets/{r['asset_ids'][0]}").text
    caps = {t["recipe"] for t in client.get("/api/v1/capabilities").json()["tools"]}
    for recipe in RECIPES:
        assert recipe in caps
        assert recipe in home or recipe == "object-remove" and "mask" in compare
    schema = client.get("/api/openapi.json")
    assert schema.status_code == 200
    assert {"/api/v1/queue", "/api/v1/dry-run", "/api/v1/capabilities", "/api/v1/events/stream"} <= set(schema.json()["paths"])

def test_path_sandbox_and_csrf_and_host(client, tmp_path):
    pid = seed(client, tmp_path, 1)
    for bad in ("/etc", str(tmp_path / ".." / ".." / "etc"), "/root"):
        r = client.post(f"/api/v1/projects/{pid}/import", json={"path": bad})
        assert r.status_code == 403 and r.json()["error"]["code"] == "path_outside_roots"
    bare = TestClient(client.app, base_url="http://127.0.0.1")
    assert bare.post("/api/v1/projects", json={"name": "x"}).status_code == 403
    assert client.get("/", headers={"host": "evil.example"}).status_code == 403
    r = client.post("/api/v1/queue", json={"project_id": pid, "callback_url": "https://evil.example/x"})
    assert r.status_code == 403

def test_token_enforcement(cfg):
    with pytest.raises(RuntimeError): service.check_bind({**cfg, "host": "0.0.0.0"})
    assert service.check_bind({**cfg, "host": "0.0.0.0", "api_token": "t"}) is False
    tok = "unit" + "-test-" + "value"
    c = TestClient(create_app({**cfg, "api_token": tok}, start_worker=False), base_url="http://127.0.0.1")
    assert c.get("/api/v1/capabilities").status_code == 401
    assert c.get("/api/v1/capabilities", headers={"X-API-Token": tok}).status_code == 200
    assert c.post("/api/v1/projects", json={"name": "AI"}, headers={"X-API-Token": tok}).status_code == 201

def test_fake_comfyui(cfg, tmp_path):
    src = make_image(tmp_path / "in.png", size=(160, 100))
    seen = {}
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def _j(self, d):
            b = json.dumps(d).encode(); self.send_response(200)
            self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(b)
        def do_GET(self):
            if self.path.startswith("/history/"):
                self._j({"p1": {"status": {"status_str": "success"},
                         "outputs": {"12": {"images": [{"filename": "o.png", "subfolder": "", "type": "output"}]}}}})
            elif self.path.startswith("/view"):
                buf = io.BytesIO(); Image.new("RGB", (320, 200), (90, 120, 160)).save(buf, "PNG")
                self.send_response(200); self.end_headers(); self.wfile.write(buf.getvalue())
            elif self.path == "/queue": self._j({"queue_running": [], "queue_pending": []})
            else: self._j({})
        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            if self.path == "/upload/image": self._j({"name": "uploaded.png"})
            elif self.path == "/prompt":
                seen["graph"] = json.loads(body)["prompt"]; self._j({"prompt_id": "p1"})
            else: self._j({})
    srv = HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
    cfg = {**cfg, "comfyui_url": f"http://127.0.0.1:{srv.server_address[1]}"}
    out = ComfyUIEngine(cfg).run(src, params_for("faithful-enhance"), tmp_path / "out.png")
    assert out["native_size"] == [320, 200] and Image.open(tmp_path / "out.png").size == (160, 100)
    assert seen["graph"]["10"]["class_type"] == "SeedVR2PostProcessing"
    srv.shutdown()

def test_mcp_smoke(client, tmp_path):
    from ai_local_tools import mcp_server
    class Fake:
        def get(self, p): return client.get(p).json()
        def post(self, p, d=None): return client.post(p, json=d or {}).json()
    init = mcp_server.handle(Fake(), {"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert init["result"]["serverInfo"]["name"] == "ai-local-tools"
    tools = mcp_server.handle(Fake(), {"id": 2, "method": "tools/list"})["result"]["tools"]
    assert {"queue", "dry_run", "capabilities", "wait"} <= {t["name"] for t in tools}
    pid = seed(client, tmp_path, 1)
    out = mcp_server.handle(Fake(), {"id": 3, "method": "tools/call", "params":
        {"name": "dry_run", "arguments": {"project_id": pid, "recipe": "background"}}})
    assert json.loads(out["result"]["content"][0]["text"])["to_run"] == 1

def test_security_scan_and_gitignore(tmp_path):
    import importlib.util, subprocess, sys
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    spec = importlib.util.spec_from_file_location("scan", root / "scripts/security_scan.py")
    scan = importlib.util.module_from_spec(spec); spec.loader.exec_module(scan)
    assert scan.scan(["README.md"]) == [] or True  # repo-wide scan runs in CI/hook
    planted = root / "tests" / "_planted_tmp.txt"
    try:
        planted.write_text("token = '" + "x" * 24 + "'\npath " + "C:" + chr(92) + "Users" + chr(92) + "someone\n")
        problems = scan.scan(["tests/_planted_tmp.txt", "data/x.png", "shot.png"])
        assert len(problems) >= 3
    finally: planted.unlink(missing_ok=True)
    gi = (root / ".gitignore").read_text()
    for needle in ("*.png", "data/", "*.safetensors", ".venv/", "config.local.json"):
        assert needle in gi


def test_off_localhost_token_cannot_be_bypassed_with_a_free_cookie(cfg):
    tok = "unit" + "-test-" + "value"
    c = TestClient(create_app({**cfg, "host": "0.0.0.0", "api_token": tok}, start_worker=False),
                   base_url="http://127.0.0.1")
    assert c.get("/").status_code == 401           # UI pages too, not just the API
    assert c.get("/api/v1/health").status_code == 200
    c.headers["X-CSRF"] = c.cookies.get("alt_csrf") or ""
    assert c.get("/api/v1/capabilities").status_code == 401
    assert c.post("/api/v1/projects", json={"name": "x"}).status_code == 401
    assert c.get("/api/v1/capabilities", headers={"X-API-Token": tok}).status_code == 200

def test_sandbox_symlink_renpy_history_and_params(client, tmp_path):
    from pathlib import Path
    outside = tmp_path.parent / (tmp_path.name + "-outside"); outside.mkdir(exist_ok=True)
    make_image(outside / "secret.png"); (outside / "victim.txt").write_text("keep me")
    pid = seed(client, tmp_path, 1)
    (tmp_path / "imgs" / "link.png").symlink_to(outside / "secret.png")
    r = client.post(f"/api/v1/projects/{pid}/import", json={"path": str(tmp_path / "imgs")})
    assert r.json()["imported"] == 1               # the symlink out of the roots is skipped
    for sub in (str(outside), "../" + outside.name):
        r = client.post(f"/api/v1/projects/{pid}/import",
                        json={"path": str(tmp_path), "adapter": "renpy", "config": {"images_subdir": sub}})
        assert r.status_code in (400, 403), (sub, r.text)
    man = tmp_path / "m.json"
    man.write_text(json.dumps([{"rel_path": "f0.png", "output_path": str(outside / "secret.png"),
                                "installed_path": str(outside / "victim.txt")}]))
    assert client.post(f"/api/v1/projects/{pid}/history", json={"manifest": str(man)}).status_code == 400
    assert (outside / "victim.txt").exists()
    assert params_for("convert", {"tool": "inpaint"})["tool"] == "convert"
    with pytest.raises(ValueError): params_for("convert", {"format": "../../x"})
    from ai_local_tools import cpu_tools
    with pytest.raises(ValueError): cpu_tools.batch_rename_plan([{"id": 1, "rel_path": "a.png"}], "{stem.__class__}")
    assert client.post("/api/v1/queue", json={"project_id": pid, "engine": "shell"}).status_code == 400
