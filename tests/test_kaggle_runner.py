"""Consolidated runner + dispatch: config, dry-run per tool, proven graph
shapes, run-folder build, and the refusal cases. No network, no GPU."""
import json
from pathlib import Path
import pytest
from ai_local_tools.kaggle import dispatch, runner

BASE = {
 "enhance": {"items": [{"name": "a", "input": "a.webp"}]},
 "upscale": {"items": [{"name": "a", "input": "a.webp"}]},
 "background": {"items": [{"name": "a", "input": "a.jpg"}]},
 "expand": {"items": [{"name": "a", "input": "a.jpg"}]},
 "object-removal": {"items": [{"name": "a", "input": "a.jpg", "mask": "m.png"}]},
 "generate-nova": {"items": [{"name": "a", "input": "a.jpg", "prompt": "p"}]},
 "generate-qwen": {"items": [{"name": "a", "input": "a.jpg", "prompt": "p"}]},
 "klein-reference": {"items": [{"name": "a", "prompt": "p"}]},
}
def cfg(tool, **kw): return {"job_id": "t-01", "tool": tool, **BASE[tool], **kw}

@pytest.mark.parametrize("tool", sorted(runner.TOOLS))
def test_dry_run_plan_every_tool(tool, capsys):
    p = runner.plan(cfg(tool))
    assert p["kernel"] == "ai-tools-runner" and p["tool"] == tool
    assert p["estimate_minutes"] > 0 and p["models"] and p["outputs"][-1] == "summary.json"
    # Intentional change (DECISIONS 0012): the live runs replaced
    # "untested-live" with proven / quality-failed / conditional labels;
    # only a proven tool may claim a measured rate.
    assert ("ESTIMATE" in p["estimate_basis"]) == ("proven" not in p["status"])
    assert runner.main.__module__  # import-safe: no GPU work at import

def test_dry_run_main_prints_plan_and_touches_nothing(tmp_path, capsys):
    f = tmp_path / "c.json"; f.write_text(json.dumps(cfg("background", dry_run=True)))
    assert runner.main([str(f)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["accelerator"] == "cpu" and out["comfyui"] is None

@pytest.mark.parametrize("bad", [
    {"job_id": "x", "tool": "nope", "items": [{"name": "a"}]},
    {"job_id": "bad id!", "tool": "enhance", "items": [{"name": "a", "input": "a"}]},
    {"job_id": "x", "tool": "enhance", "items": []},
    {"job_id": "x", "tool": "enhance", "items": [{"name": "a"}]},
    {"job_id": "x", "tool": "object-removal", "items": [{"name": "a", "input": "a"}]},
    {"job_id": "x", "tool": "generate-nova", "items": [{"name": "a", "input": "a"}]},
    {"job_id": "x", "tool": "enhance", "params": {"bogus": 1},
     "items": [{"name": "a", "input": "a"}]},
    {"job_id": "x", "tool": "enhance", "self_deadline_minutes": 9999,
     "items": [{"name": "a", "input": "a"}]},
    {"job_id": "x", "tool": "enhance",
     "items": [{"name": "a", "input": "a"}, {"name": "a", "input": "b"}]},
])
def test_config_refusals(bad):
    with pytest.raises(ValueError): runner.validate_config(bad)

def test_proven_graph_shapes():
    g = runner.seedvr_graph("a.png", "a", 2.0, 1234)
    assert g["8"]["inputs"]["steps"] == 1 and g["10"]["inputs"]["color_correction_method"] == "lab"
    assert "11" not in g  # no in-graph downscale, exactly as proven
    n = runner.nova_graph("a.png", "a", "p", 1)
    assert n["11"]["class_type"] == "SenseNovaConditioning" and n["12"]["inputs"]["steps"] == 8
    q = runner.qwen_graph("a.png", "a", "p", 1, placed=True)
    assert q["15"]["inputs"]["device"] == "gpu:1" and q["5"]["inputs"]["resolution"] == 992
    k = runner.klein_graph("a", "p", 1, 1024, 1024, ref_name="a.png")
    assert k["18"]["class_type"] == k["19"]["class_type"] == "ReferenceLatent"
    assert k["7"]["inputs"]["positive"] == ["18", 0] and k["7"]["inputs"]["negative"] == ["19", 0]

def test_expand_geometry_matches_recipe_rules():
    assert runner.expand_geometry(1000, 500, {"direction": "sides", "amount_pct": 25}) == (1250, 500, 125, 0)
    w, h, x, y = runner.expand_geometry(1000, 1000, {"aspect": "16:9"})
    assert (w, h) == (1778, 1000)

def test_every_model_pinned():
    for stack, models in runner.MODELS.items():
        for m in models:
            assert len(m["revision"]) == 40 and len(m["sha256"]) == 64, (stack, m["path"])

def test_build_run_folder(tmp_path):
    (tmp_path / "a.jpg").write_bytes(b"\xff\xd8\xff" + b"x" * 500)
    r = dispatch.build_run(cfg("background"), tmp_path / "run", input_root=tmp_path)
    folder = Path(r["folder"])
    meta = json.loads((folder / "kernel-metadata.json").read_text())
    man = json.loads((folder / "upload-manifest.json").read_text())
    script = (folder / "image_job.py").read_text()
    assert meta["id"] == "OWNER/ai-tools-runner" and meta["is_private"] is True
    assert meta["enable_gpu"] is False and man["files"] == ["image_job.py", "kernel-metadata.json"]
    assert "JOB_CONFIG = " in script and script.rstrip().endswith("raise SystemExit(main())")
    compile(script, "image_job.py", "exec")  # the exact uploaded file parses
    assert r["script_bytes"] < dispatch.MAX_SCRIPT_BYTES

def test_build_refuses_oversize_and_missing(tmp_path):
    with pytest.raises(FileNotFoundError):
        dispatch.build_run(cfg("background"), tmp_path / "r1", input_root=tmp_path)
    (tmp_path / "a.jpg").write_bytes(b"x" * 900_000)
    with pytest.raises(ValueError, match="cap"):
        dispatch.build_run(cfg("background"), tmp_path / "r2", input_root=tmp_path)

def test_assembled_script_actually_executes_dry_run(tmp_path):
    # Regression 2026-12-11: dispatch embedded raw JSON (false/null) as
    # Python; compile() passed, first live kernel died NameError 'false'.
    # The exact uploaded file must run, not just parse.
    import subprocess, sys
    (tmp_path / "a.jpg").write_bytes(b"\xff\xd8\xff" + b"x" * 500)
    r = dispatch.build_run(cfg("background"), tmp_path / "run", input_root=tmp_path)
    out = subprocess.run([sys.executable, str(Path(r["folder"]) / "image_job.py"),
                          "--dry-run"], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout)["tool"] == "background"

def test_live_labels_are_the_verdicts_not_wishes():
    s = {t: v["status"] for t, v in runner.TOOLS.items()}
    assert s["expand"] == "quality-failed-live" and "proven" not in s["expand"]
    assert s["object-removal"].startswith("conditional-live")
    assert s["background"] == "proven-live-cpu-with-caveats"
    assert runner.TOOLS["background"]["accelerator"] == "cpu"

def test_build_run_asserts_no_attestation(tmp_path):
    (tmp_path / "a.jpg").write_bytes(b"\xff\xd8\xff" + b"x" * 500)
    r = dispatch.build_run(cfg("background"), tmp_path / "run", input_root=tmp_path)
    man = json.loads((Path(r["folder"]) / "upload-manifest.json").read_text())
    assert not [k for k in man if "attestation" in k]  # the repo signs nothing
    r = dispatch.build_run(cfg("background"), tmp_path / "r2", input_root=tmp_path,
                           extra_manifest={"legacy_field": True})
    man = json.loads((Path(r["folder"]) / "upload-manifest.json").read_text())
    assert man["legacy_field"] is True  # the submitter's, out loud

def test_examples_all_validate():
    root = Path(__file__).resolve().parent.parent / "examples" / "kaggle"
    files = sorted(root.glob("*.json")); assert len(files) == 8
    for f in files: runner.validate_config(json.loads(f.read_text()))
