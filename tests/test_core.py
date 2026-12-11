import json
from pathlib import Path
import pytest
from PIL import Image
from ai_local_tools import adapters, cpu_tools, qa
from ai_local_tools.core import Store, sha256_file
from ai_local_tools.recipes import expand_size, params_for, seedvr2_graph, target_size
from conftest import make_image

def assets(store, pid): return store.q("SELECT * FROM assets WHERE project_id=? ORDER BY rel_path", (pid,))

def test_migrations_and_wal(store):
    # intentional change 2026-12-11: 002_routing adds upload policy + run routing
    assert store.one("SELECT COUNT(*) n FROM schema_migrations")["n"] == 2
    tables = {r["name"] for r in store.q("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"projects","collections","assets","recipes","runs","outputs","qa","targets","installs","events"} <= tables

def test_import_hash_idempotent_and_originals_untouched(store, project, tmp_path):
    before = {p: sha256_file(p) for p in (tmp_path/"imgs").rglob("*.png")}
    adapters.import_folder(store, project, tmp_path / "imgs")
    assert len(assets(store, project)) == 3
    store.enqueue(assets(store, project)[0]["id"], "faithful-enhance"); store.run_all()
    assert {p: sha256_file(p) for p in before} == before

def test_mock_enhance_done_qa_and_never_redone(store, project):
    a = assets(store, project)[0]
    r1 = store.enqueue(a["id"], "faithful-enhance"); store.run_all()
    r2 = store.enqueue(a["id"], "faithful-enhance")
    assert r1["id"] == r2["id"] and r2["status"] == "done" and store.run_all() == []
    out = store.one("SELECT * FROM outputs WHERE run_id=?", (r1["id"],))
    assert sha256_file(out["path"]) == out["sha256"] and (out["width"], out["height"]) == (320, 200)
    assert store.q("SELECT * FROM qa WHERE output_id=?", (out["id"],))

def test_crash_recovery_and_pause(store, project, cfg):
    a = assets(store, project)[0]; r = store.enqueue(a["id"], "faithful-enhance")
    store.db.execute("UPDATE runs SET status='running' WHERE id=?", (r["id"],)); store.db.commit()
    store2 = Store(cfg)  # restart
    assert store2.one("SELECT status FROM runs WHERE id=?", (r["id"],))["status"] == "queued"
    store2.set_paused(True); assert store2.process_next() is None
    store2.set_paused(False); assert store2.process_next()["status"] == "done"

def test_cancel_retry_failure(store, project):
    a = assets(store, project)[0]
    r = store.enqueue(a["id"], "upscale", {"scale": 40}); store.run_all()
    failed = store.one("SELECT * FROM runs WHERE id=?", (r["id"],))
    assert failed["status"] == "failed" and "8192" in failed["error"]
    r2 = store.enqueue(a["id"], "convert"); store.cancel(r2["id"])
    assert store.one("SELECT status FROM runs WHERE id=?", (r2["id"],))["status"] == "cancelled"
    store.retry(r2["id"]); store.run_all()
    assert store.one("SELECT status FROM runs WHERE id=?", (r2["id"],))["status"] == "done"

def test_upscale_math():
    assert target_size(320, 200, params_for("upscale", {"scale": 2}))[:2] == (640, 400)
    assert target_size(320, 200, params_for("upscale", {"longest_edge": 1280}))[:2] == (1280, 800)
    with pytest.raises(ValueError): target_size(320, 200, params_for("upscale", {"scale": 1}))
    with pytest.raises(ValueError): target_size(4000, 3000, params_for("upscale", {"scale": 4}))

def test_background_alpha_and_solid(store, project):
    a = assets(store, project)[0]
    r = store.enqueue(a["id"], "background", {"mode": "transparent"}); store.run_all()
    out = store.one("SELECT * FROM outputs WHERE run_id=?", (r["id"],))
    im = Image.open(out["path"]); assert im.mode == "RGBA"
    assert qa.metrics(a["source_path"], out["path"])["transparent_pct"] > 5
    r = store.enqueue(a["id"], "background", {"mode": "black"}); store.run_all()
    out = store.one("SELECT * FROM outputs WHERE run_id=?", (r["id"],))
    assert Image.open(out["path"]).convert("RGB").getpixel((2, 2))[0] < 25

def test_chain_feeds_next(store, project):
    a = assets(store, project)[0]
    runs = store.enqueue_chain(a["id"], [("faithful-enhance", {}), ("upscale", {"scale": 2}),
                                         ("background", {"mode": "transparent"})])
    store.run_all()
    done = [store.one("SELECT * FROM runs WHERE id=?", (r["id"],)) for r in runs]
    assert [r["status"] for r in done] == ["done"] * 3
    assert done[1]["input_output_id"] and done[2]["parent_run_id"] == done[1]["id"]
    out = store.one("SELECT * FROM outputs WHERE run_id=?", (done[2]["id"],))
    assert (out["width"], out["height"]) == (640, 400)

def test_seedvr2_graph_snapshot():
    g = seedvr2_graph("in.png", "ai-local-tools", 2.0, params_for("faithful-enhance"),
                      "seedvr2_3b_int8_convrot.safetensors", "seedvr2_ema_vae_fp16.safetensors")
    assert [g[k]["class_type"] for k in sorted(g, key=int)] == [
        "LoadImage","ResizeImageMaskNode","SeedVR2Preprocess","VAELoader","UNETLoader","VAEEncode",
        "SeedVR2Conditioning","KSampler","VAEDecode","SeedVR2PostProcessing","SaveImage"]
    assert g["8"]["inputs"]["seed"] == 1234 and g["8"]["inputs"]["steps"] == 1
    assert g["10"]["inputs"]["color_correction_method"] == "lab"
    assert g["2"]["inputs"]["resize_type.multiplier"] == 2.0

def test_expand_and_inpaint_mock(store, project, tmp_path):
    assert expand_size(320, 200, params_for("expand-canvas", {"aspect": "16:9"}))[:2] == (356, 200)
    a = assets(store, project)[0]
    r = store.enqueue(a["id"], "expand-canvas", {"direction": "sides", "amount_pct": 50}); store.run_all()
    out = store.one("SELECT * FROM outputs WHERE run_id=?", (r["id"],))
    assert (out["width"], out["height"]) == (480, 200)
    mask = Image.new("L", (320, 200), 0)
    from PIL import ImageDraw; ImageDraw.Draw(mask).ellipse([120, 60, 200, 140], fill=255)
    mask.save(tmp_path / "mask.png")
    r = store.enqueue(a["id"], "object-remove", {"mask_path": str(tmp_path / "mask.png")}); store.run_all()
    assert store.one("SELECT status FROM runs WHERE id=?", (r["id"],))["status"] == "done"

def test_cpu_tools_real(store, tmp_path):
    # document: tilted dark text on grey paper -> whiter, cropped
    doc = Image.new("RGB", (600, 400), (205, 200, 190))
    from PIL import ImageDraw; d = ImageDraw.Draw(doc)
    for y in range(80, 330, 28): d.rectangle([90, y, 500, y + 8], fill=(25, 25, 25))
    doc.rotate(2, expand=True, fillcolor=(205, 200, 190)).save(tmp_path / "doc.png")
    out = cpu_tools.document_cleanup(Image.open(tmp_path / "doc.png"), params_for("document-cleanup"))
    assert out.getpixel((3, 3))[0] > 225 and out.width < 640
    # convert strips EXIF
    im = Image.new("RGB", (60, 40), (10, 20, 30)); ex = Image.Exif(); ex[271] = "TestCam"
    im.save(tmp_path / "x.jpg", exif=ex)
    cpu_tools.save_converted(cpu_tools.convert_image(Image.open(tmp_path / "x.jpg"), {}),
                             tmp_path / "x.webp", {"format": "webp", "quality": 90})
    assert not dict(Image.open(tmp_path / "x.webp").getexif())
    # duplicates + contact sheet + rename plan
    a = make_image(tmp_path / "d/a.png"); b = make_image(tmp_path / "d/b.png")
    c = make_image(tmp_path / "d/c.png", bg=(200, 30, 30), fg=(10, 10, 10))
    rows = [{"id": i, "source_path": str(p), "rel_path": p.name} for i, p in enumerate([a, b, c], 1)]
    assert cpu_tools.duplicate_groups(rows)
    assert cpu_tools.contact_sheet([(str(a), "a"), (str(c), "c")], tmp_path / "sheet.png")[0] > 300
    assert cpu_tools.batch_rename_plan(rows)[0]["to"].startswith("001-")

def test_renpy_history_install_rollback(store, tmp_path):
    root = tmp_path / "game-root"
    for i in range(11):
        make_image(root / "game/images/day2/scene-e" / f"f-{i:02d}.png", label=str(i))
    make_image(root / "game/images/day2/scene-e/pc-originals/f-00.png", fg=(10, 220, 220))
    pid = store.create_project("Game", "renpy", "renpy")
    added = adapters.import_renpy(store, pid, root, {"preferred_subdir": "pc-originals"})
    assert len(added) == 11
    manifest = []
    for a in assets(store, pid):
        out = make_image(tmp_path / "done" / Path(a["rel_path"]).name, fg=(90, 200, 140))
        manifest.append({"rel_path": a["rel_path"], "output_path": str(out),
                         "installed_path": str(tmp_path / "override" / a["rel_path"])})
    (tmp_path / "m.json").write_text(json.dumps(manifest))
    assert len(adapters.import_history(store, pid, tmp_path / "m.json")) == 11
    assert store.run_all() == []  # recognised, never regenerated
    out = store.one("SELECT * FROM outputs ORDER BY id")
    override = tmp_path / "live-override"; (override / "day2/scene-e").mkdir(parents=True)
    make_image(override / "day2/scene-e/f-00.png", fg=(1, 2, 3))
    old = sha256_file(override / "day2/scene-e/f-00.png")
    iid = adapters.install_output(store, out["id"], override)
    assert sha256_file(override / "day2/scene-e/f-00.png") == out["sha256"]
    adapters.rollback(store, iid)
    assert sha256_file(override / "day2/scene-e/f-00.png") == old

def test_qa_metrics_and_flicker(tmp_path):
    a = make_image(tmp_path / "a.png"); b = make_image(tmp_path / "b.png", bg=(120, 120, 120))
    m = qa.metrics(a, a); assert m["psnr"] == 99 and m["verdict"] == "ok"
    assert qa.metrics(a, b)["verdict"] == "flag" and qa.flicker([a, b])

def test_export_transparency(store, project, tmp_path):
    a = assets(store, project)[0]
    store.enqueue(a["id"], "background", {"mode": "transparent"}); store.run_all()
    copied = adapters.export_folder(store, project, tmp_path / "exp")
    assert Image.open(copied[0]).mode == "RGBA"

def test_parallel_reads_do_not_crash_shared_connection(store, project):
    # Regression (independent audit): unlocked q/one on the shared connection
    # gave intermittent 500s when a browser loaded thumbnails in parallel.
    from concurrent.futures import ThreadPoolExecutor
    ids = [a["id"] for a in assets(store, project)]
    def read(i):
        return store.one("SELECT id FROM assets WHERE id=?", (ids[i % len(ids)],))["id"]
    with ThreadPoolExecutor(max_workers=16) as ex:
        assert len(list(ex.map(read, range(400)))) == 400
