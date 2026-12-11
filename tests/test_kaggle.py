"""The Kaggle engine contract, faked end to end. CI never touches
Kaggle, spends quota, or needs a token: the transport below is a
synthetic in-process fake and the kernel template is written in code."""
import hashlib, json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from PIL import Image

from ai_local_tools import routing
from ai_local_tools.kaggle import KaggleEngine, KaggleRefused
from ai_local_tools.kaggle.validate import errors, validate_job
from conftest import make_image

MONDAY = lambda: datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)  # mid quota week
KERNEL = ("import time\nSELF_DEADLINE_SECONDS = 3600\n"
          "print('batch: read manifest, write outputs, end')\n")


class FakeTransport:
    """Reviewed-transport shape: push(job)/status/pull, no network."""
    def __init__(self, corrupt=False, drop=False, fail=False):
        self.jobs, self.corrupt, self.drop, self.fail, self.cancelled = {}, corrupt, drop, fail, []
    def push(self, job):
        self.jobs["remote-1"] = job; return "remote-1"
    def status(self, remote_id):
        return {"status": "failed" if self.fail else "done",
                "detail": "synthetic", "quota_hours_used": 0.08}
    def pull(self, remote_id, dest_dir):
        outputs = []
        for frame in self.jobs[remote_id]["manifest"]["frames"]:
            if self.drop and outputs: break
            path = Path(dest_dir) / frame["output"]
            Image.new("RGB", (16, 16), (90, 60, 30)).save(path)
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            outputs.append({"name": frame["output"],
                            "sha256": "0" * 64 if self.corrupt else digest})
        return {"outputs": outputs}
    def cancel(self, remote_id): self.cancelled.append(remote_id)


@pytest.fixture
def wired(cfg, tmp_path):
    template = tmp_path / "kernel.py"; template.write_text(KERNEL)
    cfg.update(kaggle_kernel_template=str(template), kaggle_quota_hours_remaining=20,
               _kaggle_transport=FakeTransport(), _kaggle_now=MONDAY,
               _kaggle_sleep=lambda s: None)
    return cfg


def manifest(tmp_path, n=1, recipe="faithful-enhance", params=None):
    frames = []
    for i in range(n):
        p = make_image(tmp_path / "private-folder-name" / f"scene {i}.png", label=str(i))
        frames.append({"asset_id": i + 1, "rel_path": f"private-folder-name/scene {i}.png",
                       "sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "path": str(p)})
    return {"recipe": recipe, "params": params or {"tool": "enhance", "seed": 1234},
            "frames": frames, "quota_estimate": {}}


def test_health_honest_when_unwired_and_leaks_nothing(cfg):
    h = KaggleEngine(cfg).health()
    assert h["engine"] == "kaggle" and h["ok"] is False and h["dispatch_wired"] is False
    assert h["token_configured"] is False and "placeholder" in h["detail"]
    assert "transport" in h["detail"] and "nothing uploads" in h["detail"]
    cfg.update(kaggle_kernel_id="some-account/secret-slug", kaggle_kernel_template="/nope/x.py")
    blob = json.dumps(KaggleEngine(cfg).health())
    assert "some-account" not in blob and "/nope" not in blob  # no account, no local path


def test_placeholder_and_shipped_templates_pass_validator():
    root = Path(__file__).resolve().parent.parent / "ai_local_tools" / "kaggle" / "templates"
    for name in ("cpu_smoke_test", "gpu_batch", "consolidated"):
        config = json.loads((root / name / "job.json").read_text())
        assert validate_job((root / name / "job.py").read_text(), config) == [], name
    assert "TEMPLATE_PLACEHOLDER = True" in (root / "consolidated" / "job.py").read_text()


def test_unwired_dispatch_refuses_and_uploads_nothing(cfg, tmp_path):
    with pytest.raises(KaggleRefused, match="Nothing was uploaded"):
        KaggleEngine(cfg).dispatch(manifest(tmp_path))


def test_quota_measured_live_snapshot_and_unknown(cfg):
    assert KaggleEngine(cfg).quota(30)["estimated_quota_hours"] == 0.39
    assert KaggleEngine(cfg).quota(1)["quota_hours_remaining"] is None  # never invented
    cfg["_kaggle_quota_snapshot"] = {"gpuQuota": {"timeUsed": "36000s", "timeReserved": "0s",
                                                  "totalTimeAllowed": "108000s"}}
    q = KaggleEngine(cfg).quota(30)
    assert q["quota_hours_remaining"] == 20 and q["enough"] and "snapshot" in q["quota_source"]
    est = KaggleEngine(cfg).estimate({}, {"tool": "enhance"})
    assert est["seconds"] == 256.0 and "measured" in est["detail"]  # 40s + 3.6 min setup
    assert KaggleEngine(cfg).estimate({}, {"recipe": "background"})["seconds"] is None
    assert KaggleEngine(cfg).estimate({}, {"tool": "background"})["seconds"] is None


def test_dispatch_poll_pull_verify_round_trip(wired, tmp_path):
    eng = KaggleEngine(wired)
    m = manifest(tmp_path, params={"tool": "enhance", "seed": 1234,
                                   "mask_path": str(tmp_path / "m.png"), "api_token": "x"})
    job_id = eng.dispatch(m)
    assert eng.dispatch(m) == job_id  # idempotent: same work, quota spent once
    sent = wired["_kaggle_transport"].jobs["remote-1"]
    blob = json.dumps(sent["manifest"])
    assert "private-folder-name" not in blob and str(tmp_path) not in blob
    assert "mask_path" not in blob and "api_token" not in blob
    assert sent["manifest"]["frames"][0]["name"] == "frame-0001.png"
    assert [f["name"] for f in sent["files"]] == ["frame-0001.png"]  # explicit allowlist
    assert eng.poll(job_id) == {"status": "done", "detail": "synthetic", "quota_hours_used": 0.08}
    landed = eng.pull_verify(job_id, tmp_path / "out" / "result.png")
    assert Path(landed["path"]).is_file()
    assert landed["sha256"] == hashlib.sha256(Path(landed["path"]).read_bytes()).hexdigest()


def test_run_one_frame_and_app_seam(wired, tmp_path):
    from ai_local_tools.engines import KaggleEngine as Seam
    source = make_image(tmp_path / "in.png")
    out = Seam(wired).run(source, {"tool": "upscale", "scale": 2.0}, tmp_path / "big.png")
    assert out["engine"] == "kaggle" and out["job_id"].startswith("k-") and len(out["sha256"]) == 64
    assert Seam(wired).health()["installed"] is True
    with pytest.raises(KaggleRefused, match="no Kaggle recipe"):
        KaggleEngine(wired).run(source, {"tool": "background"}, tmp_path / "x.png")


def test_mechanical_refusals_only(wired, tmp_path):
    eng = KaggleEngine(wired)
    with pytest.raises(KaggleRefused, match="not proven on Kaggle"):  # eligibility unchanged
        eng.dispatch(manifest(tmp_path, recipe="background"))
    assert not routing.eligibility("expand-canvas")["eligible"]
    assert not routing.eligibility("object-remove")["eligible"]
    wired["kaggle_quota_hours_remaining"] = 0.05  # genuinely insufficient, margin included
    with pytest.raises(KaggleRefused, match="quota gate refused.*resets"):
        eng.dispatch(manifest(tmp_path, n=3))
    wired["kaggle_quota_hours_remaining"] = None  # unknown quota is not a guess
    with pytest.raises(KaggleRefused, match="unknown"):
        eng.dispatch(manifest(tmp_path))
    wired["kaggle_quota_hours_remaining"] = 20
    changed = manifest(tmp_path); changed["frames"][0]["sha256"] = "0" * 64
    with pytest.raises(KaggleRefused, match="hash mismatch"):
        eng.dispatch(changed)
    planted = "KGAT_" + "A1" * 12  # assembled at runtime, never scannable in the repo
    with pytest.raises(KaggleRefused, match="secret-shaped") as exc:
        eng.dispatch(manifest(tmp_path, params={"tool": "enhance", "prompt": planted}))
    assert planted not in str(exc.value)


def test_validator_and_metadata_gates(wired, tmp_path):
    Path(wired["kaggle_kernel_template"]).write_text(
        KERNEL + "import subprocess; subprocess.run(['ngrok', 'http', '8000'])\n")
    with pytest.raises(KaggleRefused, match="pre-push validator"):
        KaggleEngine(wired).dispatch(manifest(tmp_path))
    Path(wired["kaggle_kernel_template"]).write_text(KERNEL)
    wired.update(kaggle_kernel_id="some-account/tools", kaggle_enable_internet=False)
    KaggleEngine(wired).dispatch(manifest(tmp_path))
    meta = wired["_kaggle_transport"].jobs["remote-1"]["metadata"]
    assert meta["is_private"] is True and meta["enable_internet"] is False and meta["enable_gpu"]


def test_pull_verify_no_partial_success(wired, tmp_path):
    for n, fake in enumerate((FakeTransport(corrupt=True), FakeTransport(drop=True))):
        wired["_kaggle_transport"] = fake
        eng = KaggleEngine(wired)
        job_id = eng.dispatch(manifest(tmp_path, n=2, params={"tool": "enhance", "seed": 100 + n}))
        with pytest.raises(KaggleRefused):
            eng.pull_verify(job_id, tmp_path / "dest")
    wired["_kaggle_transport"] = FakeTransport(fail=True)
    with pytest.raises(RuntimeError, match="Kaggle job failed"):
        KaggleEngine(wired).run(make_image(tmp_path / "f.png"), {"tool": "enhance"}, tmp_path / "o.png")


def test_cancel_reaches_transport(wired, tmp_path):
    eng = KaggleEngine(wired); eng.dispatch(manifest(tmp_path))
    assert eng.cancel() is True and wired["_kaggle_transport"].cancelled == ["remote-1"]


def test_app_never_imports_torch():
    root = Path(__file__).resolve().parent.parent / "ai_local_tools"
    for path in root.rglob("*.py"):
        if "templates" in path.parts: continue  # kernels run on Kaggle, not in the app
        assert "import torch" not in path.read_text(), path


def test_consolidated_template_injection_and_summary(wired, tmp_path):
    # The real consolidated kernel's shape: clean template, run injected
    # as __MANIFEST_JSON__ + __INPUTS_B64__, summary.json hashes back.
    Path(wired["kaggle_kernel_template"]).write_text(
        "import json, time\nSELF_DEADLINE_SECONDS = 3600\n"
        "MANIFEST = json.loads(r'''__MANIFEST_JSON__''')\nINPUTS_B64 = __INPUTS_B64__\n")
    class KernelFake(FakeTransport):
        def pull(self, remote_id, dest_dir):
            got = super().pull(remote_id, dest_dir)
            summary = {"items": [{"id": "frame-0001", "outputs":
                                  [{"file": o["name"], "sha256": o["sha256"]} for o in got["outputs"]]}],
                       "errors": []}
            (Path(dest_dir) / "summary.json").write_text(json.dumps(summary))
            return {}  # engine must read summary.json itself
    wired["_kaggle_transport"] = KernelFake()
    eng = KaggleEngine(wired)
    job_id = eng.dispatch(manifest(tmp_path, params={"tool": "enhance", "seed": 7, "note": "it's fine"}))
    script = wired["_kaggle_transport"].jobs["remote-1"]["script"]
    assert "__MANIFEST_JSON__" not in script and "__INPUTS_B64__" not in script
    assert "private-folder-name" not in script and str(tmp_path) not in script
    ns = {}; exec(script, ns)  # rendered kernel is valid Python, data intact
    assert ns["MANIFEST"]["items"] == [{"id": "frame-0001", "recipe": "faithful-enhance",
                                        "input": "frame-0001",
                                        "params": {"tool": "enhance", "seed": 7, "note": "it's fine"}}]
    import base64
    raw = base64.b64decode(ns["INPUTS_B64"]["frame-0001"])
    assert hashlib.sha256(raw).hexdigest() == ns["MANIFEST"]["inputs"]["frame-0001"]["sha256"]
    assert eng.pull_verify(job_id, tmp_path / "landed.png")["sha256"]


def test_embedded_input_size_gate(wired, tmp_path):
    Path(wired["kaggle_kernel_template"]).write_text(
        "import json\nSELF_DEADLINE_SECONDS = 3600\n"
        "MANIFEST = json.loads(r'''__MANIFEST_JSON__''')\nINPUTS_B64 = __INPUTS_B64__\n")
    wired["kaggle_max_script_bytes"] = 500
    with pytest.raises(KaggleRefused, match="script gate.*Nothing was uploaded"):
        KaggleEngine(wired).dispatch(manifest(tmp_path))
