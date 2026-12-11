"""The Kaggle engine contract, faked end to end. CI never touches
Kaggle, spends quota, or needs a token: the transport below is a
synthetic in-process fake. The kernel is the real runner.py: dispatch
assembles it verbatim, and the summary shape below is the one the live
runs actually wrote (DECISIONS 0012)."""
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
    cfg.update(kaggle_quota_hours_remaining=20,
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
    assert h["token_configured"] is False and h["kernel"] == "ai-tools-runner"
    assert "live-proven" in h["detail"] and "transport" in h["detail"]
    assert "nothing uploads" in h["detail"] and "placeholder" not in h["detail"]
    cfg.update(kaggle_kernel_id="some-account/secret-slug")
    blob = json.dumps(KaggleEngine(cfg).health())
    assert "some-account" not in blob and "secret-slug" not in blob  # no account, ever


def test_the_one_runner_passes_the_validator_and_no_templates_remain():
    # Intentional change (DECISIONS 0012): the placeholder and the smoke/
    # batch templates are superseded by the one live runner; two kernels
    # would drift, so the directory is gone, not kept "just in case".
    root = Path(__file__).resolve().parent.parent / "ai_local_tools" / "kaggle"
    assert not (root / "templates").exists()
    script = (root / "runner.py").read_text()
    for accelerator in ("gpu", "cpu"):
        assert validate_job(script, {"accelerator": accelerator}) == [], accelerator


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
    # Background earned its own CPU rate live; it never borrows SeedVR2's,
    # and it spends no GPU quota even when the GPU pool is unknown.
    bg = KaggleEngine(cfg).estimate({}, {"recipe": "background"})
    assert bg["seconds"] == 38.0 and "CPU" in bg["detail"]  # 20s + 0.3 min
    assert bg["quota"]["estimated_quota_hours"] == 0.0 and bg["quota"]["enough"]
    assert KaggleEngine(cfg).estimate({}, {"tool": "background"})["seconds"] == 38.0
    assert KaggleEngine(cfg).estimate({}, {"recipe": "expand-canvas"})["seconds"] is None
    assert KaggleEngine(cfg).estimate({}, {"recipe": "object-remove"})["seconds"] is None
    big = KaggleEngine(cfg).estimate({}, {"recipe": "upscale", "scale": 3.0})
    assert big["seconds"] == 296.0  # 3x plans at its measured 78.2s, not 2x's rate
    assert KaggleEngine(cfg).estimate({}, {"recipe": "upscale", "scale": 4.0})["seconds"] is None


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
    cut = KaggleEngine(wired).run(source, {"tool": "background", "mode": "black",
                                           "color": "#000000", "feather": 1.0},
                                  tmp_path / "cut.png")
    assert cut["engine"] == "kaggle"
    job = wired["_kaggle_transport"].jobs["remote-1"]
    assert job["accelerator"] == "cpu" and job["runner_config"]["tool"] == "background"
    with pytest.raises(KaggleRefused, match="no Kaggle recipe"):
        KaggleEngine(wired).run(source, {"tool": "expand"}, tmp_path / "x.png")


def test_mechanical_refusals_only(wired, tmp_path):
    eng = KaggleEngine(wired)
    # The verdicts, gated (DECISIONS 0012, 0013): expand quality-failed
    # both ways, object removal conditional with daylight failed, and Auto
    # cannot gate "soft dark only". Intentional change 0013: 4x is no
    # longer "untested and may OOM" -- off-runner it ran without OOM into
    # an 813.7s cliff, and the refusal must say that, not the old guess.
    with pytest.raises(KaggleRefused, match="quality-failed"):
        eng.dispatch(manifest(tmp_path, recipe="expand-canvas"))
    with pytest.raises(KaggleRefused, match="conditional live pass"):
        eng.dispatch(manifest(tmp_path, recipe="object-remove"))
    assert routing.eligibility("background")["eligible"]
    assert "fringe" in routing.eligibility("background")["reason"]  # caveat rides along
    with pytest.raises(KaggleRefused, match="813.7s.*time cliff"):
        eng.dispatch(manifest(tmp_path, recipe="upscale", params={"scale": 4.0}))
    with pytest.raises(KaggleRefused, match="813.7s.*time cliff"):
        eng.dispatch(manifest(tmp_path, recipe="upscale", params={"longest_edge": 8192}))
    # The cliff warning rides where a user or AI plans, not only in docs.
    assert "813.7s" in routing.eligibility("upscale")["reason"]
    assert "TIME-CLIFF WARNING" in routing.quota({}, 1, "upscale")["estimate_basis"]
    assert "daylight" in routing.eligibility("object-remove")["reason"]
    assert "failed" in routing.eligibility("object-remove")["reason"]
    assert "both ways" in routing.eligibility("expand-canvas")["reason"]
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


def test_validator_and_metadata_gates(wired, tmp_path, monkeypatch):
    from ai_local_tools.kaggle import engine as engine_mod
    real = engine_mod.validate_job
    monkeypatch.setattr(engine_mod, "validate_job",
                        lambda s, c: real(s + "\nimport subprocess; subprocess.run(['ngrok'])\n", c))
    with pytest.raises(KaggleRefused, match="pre-push validator"):
        KaggleEngine(wired).dispatch(manifest(tmp_path))
    monkeypatch.undo()
    eng = KaggleEngine(wired)
    wired.update(kaggle_kernel_id="some-account/ai-tools-runner", kaggle_enable_internet=False)
    with pytest.raises(KaggleRefused, match="kaggle_enable_internet"):
        eng.dispatch(manifest(tmp_path))  # pinned downloads need it, said out loud
    wired["kaggle_enable_internet"] = True
    eng.dispatch(manifest(tmp_path))
    meta = wired["_kaggle_transport"].jobs["remote-1"]["metadata"]
    assert meta["is_private"] is True and meta["enable_internet"] is True and meta["enable_gpu"]
    assert meta["code_file"] == "image_job.py" and meta["title"] == "ai-tools-runner"
    wired["_kaggle_transport"] = FakeTransport()
    KaggleEngine(wired).dispatch(manifest(tmp_path, recipe="background",
                                           params={"mode": "transparent"}))
    meta = wired["_kaggle_transport"].jobs["remote-1"]["metadata"]
    assert meta["enable_gpu"] is False  # background is a CPU kernel, no GPU quota


def test_cpu_background_needs_no_gpu_quota_snapshot(wired, tmp_path):
    wired["kaggle_quota_hours_remaining"] = None  # GPU unknown refuses GPU work only
    eng = KaggleEngine(wired)
    assert eng.dispatch(manifest(tmp_path, recipe="background",
                                 params={"mode": "black"})).startswith("k-")
    with pytest.raises(KaggleRefused, match="unknown"):
        eng.dispatch(manifest(tmp_path))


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
        if path.name == "runner.py":
            # The kernel, on Kaggle, checks the GPU it was given -- deferred
            # inside setup, so importing it here loads no torch.
            assert "\nimport torch" not in path.read_text()
            continue
        assert "import torch" not in path.read_text(), path
    import sys
    from ai_local_tools.kaggle import dispatch, engine, runner  # noqa: F401
    assert "torch" not in sys.modules


def test_runner_assembly_and_real_summary_shape(wired, tmp_path):
    # The shape the live runs actually used (DECISIONS 0012), replacing the
    # guessed __MANIFEST_JSON__ one: runner.py verbatim + JOB_CONFIG +
    # EMBEDDED_INPUTS, and summary.json with `images` rows.
    class KernelFake(FakeTransport):
        def pull(self, remote_id, dest_dir):
            got = super().pull(remote_id, dest_dir)
            summary = {"job_id": "x", "kernel": "ai-tools-runner", "tool": "enhance",
                       "finished": True, "errors": [],
                       "images": [{"name": "frame-0001", "file": o["name"],
                                   "sha256": o["sha256"], "seconds": 34.9,
                                   "width": 16, "height": 16, "ok": True}
                                  for o in got["outputs"]]}
            (Path(dest_dir) / "summary.json").write_text(json.dumps(summary))
            return {}  # engine must read summary.json itself
    wired["_kaggle_transport"] = KernelFake()
    eng = KaggleEngine(wired)
    job_id = eng.dispatch(manifest(tmp_path, params={
        "tool": "enhance", "label": "Enhance", "seed": 7, "multiplier": 2.0,
        "size_policy": "same", "color": "lab", "steps": 1}))
    job = wired["_kaggle_transport"].jobs["remote-1"]
    script = job["script"]
    runner_text = (Path(__file__).resolve().parent.parent / "ai_local_tools"
                   / "kaggle" / "runner.py").read_text()
    assert script.startswith(runner_text[:2000]) and "JOB_CONFIG = json.loads(" in script
    assert "private-folder-name" not in script and str(tmp_path) not in script
    cfg = job["runner_config"]
    assert cfg["tool"] == "enhance" and cfg["items"][0]["name"] == "frame-0001"
    assert cfg["items"][0]["input"] == "frame-0001.png" and cfg["items"][0]["seed"] == 7
    assert cfg["items"][0]["params"] == {"multiplier": 2.0, "size_policy": "same",
                                         "color": "lab", "steps": 1}  # app keys filtered
    # The exact uploaded file runs, not just parses (the 2026-12-11 bug).
    import subprocess, sys
    f = tmp_path / "image_job.py"; f.write_text(script)
    out = subprocess.run([sys.executable, str(f), "--dry-run"],
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout)["tool"] == "enhance"
    assert eng.pull_verify(job_id, tmp_path / "landed.png")["sha256"]


def test_embedded_input_size_gate(wired, tmp_path):
    wired["kaggle_max_script_bytes"] = 500
    with pytest.raises(KaggleRefused, match="script gate.*Nothing was uploaded"):
        KaggleEngine(wired).dispatch(manifest(tmp_path))
