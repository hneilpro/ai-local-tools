"""UI audit 2026-12-11 (dedicated responsiveness pass): paused-queue ETA
honesty and blocked-submit choice preservation. See
_history/2026-12-11-ui-audit-critique.md."""
import pytest
from fastapi.testclient import TestClient
from ai_local_tools import ui
from ai_local_tools.app import create_app
from conftest import make_image

BUSY = {"state": "busy", "reasons": ["18.0 GB VRAM in use"],
        "vram": {"used_gb": 18.0, "total_gb": 24.0}, "comfyui_queue": 2, "occupants": []}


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


def test_paused_queue_never_promises_a_countdown(client):
    store = client.store
    asset = store.q("SELECT id FROM assets WHERE project_id=?", (client.pid,))[0]
    store.enqueue(asset["id"], "faithful-enhance", engine="mock")
    store.set_paused(True)
    home = ui.library(store, client.pid)
    assert "Queue <b>paused</b>" in home and "Time left" not in home
    queue = ui.queue_page(store)
    assert "Paused — nothing new will start." in queue
    assert "safe to walk away" not in queue  # paused work is not walking away


def test_blocked_form_keeps_the_tool_and_routing_chosen(client):
    client.store.cfg["gpu_state_override"] = BUSY
    r = client.post("/api/v1/queue", data={"project_id": client.pid, "recipe": "expand-canvas",
                                           "routing": "kaggle"}, follow_redirects=True)
    assert "Run it locally below" in r.text
    assert 'value="expand-canvas" checked' in r.text  # the tool they picked stays picked
    assert 'value=kaggle checked' in r.text           # and so does the routing they picked
    assert 'value="faithful-enhance" checked' not in r.text
