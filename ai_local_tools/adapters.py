"""Importers/exporters. Originals are referenced in place and never
modified; drag-in uploads are the one case copied into data/imports,
because a browser upload has no stable source path."""
import hashlib, io, json, shutil
from pathlib import Path
from PIL import Image
from .core import IMAGE_EXTS, allowed_roots_for, now, sha256_file, slug, within_roots

def _roots(store): return allowed_roots_for(store.cfg, store.data, store.outputs)
def _checked(store, raw, what="path"):
    p = within_roots(_roots(store), raw)
    if p is None: raise ValueError(f"{what} is outside the configured allowed_roots: {raw}")
    return p
def _images_under(store, base):
    """Image files whose *resolved* path stays in the roots. Checking only
    the folder the caller named is not enough: a symlinked file or
    subfolder inside it points anywhere on the disk."""
    roots = _roots(store)
    for p in sorted(Path(base).rglob("*")):
        if p.suffix.lower() in IMAGE_EXTS and p.is_file() and within_roots(roots, p) is not None:
            yield p
def _dest_under(folder, rel):
    folder = Path(folder).expanduser().resolve()
    if (folder / rel).is_symlink(): raise ValueError(f"refusing to write through a symlink: {rel}")
    dest = (folder / rel).resolve()
    if dest != folder and folder not in dest.parents:
        raise ValueError(f"destination escapes its folder: {rel}")
    return dest

def import_folder(store, project_id, folder):
    folder = Path(folder).expanduser()
    if not folder.is_dir(): raise ValueError(f"folder not found: {folder}")
    added = []
    for p in _images_under(store, folder):
        rel = p.relative_to(folder)
        added.append(store.add_asset(project_id, p, rel.as_posix(),
                                     rel.parent.as_posix() if rel.parent != Path(".") else ""))
    store.event("import", project_id, f"Folder import: {len(added)} image(s) from {folder.name}")
    return added

def import_upload(store, project_id, filename, data, collection="Dropped in"):
    name = Path(filename).name
    if Path(name).suffix.lower() not in IMAGE_EXTS: raise ValueError(f"not a supported image: {name}")
    try:  # extension is a claim; the bytes have to be a real image
        with Image.open(io.BytesIO(data)) as im: im.verify()
    except Exception: raise ValueError(f"not a readable image: {name}")
    dest_dir = store.data / "imports" / str(project_id); dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{hashlib.sha256(data).hexdigest()[:10]}-{slug(name)}"
    if not dest.exists(): dest.write_bytes(data)
    return store.add_asset(project_id, dest, name, collection)

def export_folder(store, project_id, folder):
    folder = Path(folder).expanduser(); folder.mkdir(parents=True, exist_ok=True); copied = []
    rows = store.q("""SELECT o.path,a.rel_path,r.id run_id FROM outputs o JOIN runs r ON r.id=o.run_id
        JOIN assets a ON a.id=r.asset_id WHERE a.project_id=? AND o.is_keeper=1 AND r.status='done'""", (project_id,))
    for r in rows:
        dest = _dest_under(folder, Path(r["rel_path"]).with_suffix(".png"))
        if dest.is_symlink(): raise ValueError(f"refusing to write through a symlink: {dest}")
        if dest.exists() and sha256_file(dest) != sha256_file(r["path"]):
            dest = dest.with_name(f"{dest.stem}-run{r['run_id']}.png")
        dest.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(r["path"], dest)
        if sha256_file(dest) != sha256_file(r["path"]): raise IOError(f"export hash mismatch: {dest}")
        copied.append(str(dest))
    return copied

def import_renpy(store, project_id, root, config=None):
    """Generic Ren'Py layout: <root>/game/images/<day>/<scene>/... or any
    nested image tree. config: images_subdir, preferred_subdir (for
    example a PC-originals folder that wins over a same-named frame)."""
    cfg = config or {}; root = Path(root).expanduser().resolve()
    # images_subdir is caller config: an absolute or ../ value must not
    # walk out of the root the sandbox already approved.
    base = _dest_under(root, cfg.get("images_subdir", "game/images"))
    if not base.is_dir(): base = root
    preferred = cfg.get("preferred_subdir", ""); seen, added = {}, []
    files = list(_images_under(store, base))
    for p in files:  # preferred variant wins, the other is skipped
        rel = p.relative_to(base); parts = [x for x in rel.parts if x != preferred]
        key = "/".join(parts)
        if key not in seen or preferred in rel.parts: seen[key] = (p, rel)
    for key, (p, rel) in sorted(seen.items()):
        coll = " / ".join(Path(key).parts[:-1])
        added.append(store.add_asset(project_id, p, key, coll))
    store.event("import", project_id, f"Ren'Py import: {len(added)} frame(s)")
    return added

def import_history(store, project_id, manifest_path, recipe_name="faithful-enhance", engine="local"):
    """Recognise work done before this tool existed. Manifest JSON:
    [{"rel_path": ..., "output_path": ..., "installed_path": ...?}]
    Matching assets get a done run + hash-verified output (+ install),
    so the queue will never regenerate them."""
    entries = json.loads(Path(manifest_path).read_text()); recognised = []
    for e in entries:
        asset = store.one("SELECT * FROM assets WHERE project_id=? AND rel_path=?", (project_id, e["rel_path"]))
        if not asset: continue
        # A manifest is data, not authority: every path in it gets the same
        # allowed_roots check as a path typed into the API.
        out_path = _checked(store, e["output_path"], "manifest output_path")
        if not out_path.exists(): continue
        inst_path = _checked(store, e["installed_path"], "manifest installed_path") if e.get("installed_path") else None
        run = store.enqueue(asset["id"], recipe_name, engine=engine)
        if run["status"] != "done":
            p = out_path
            with Image.open(p) as im: w, h = im.size
            with store.lock:
                cur = store.db.execute("INSERT INTO outputs(run_id,path,sha256,width,height,bytes) VALUES(?,?,?,?,?,?)",
                    (run["id"], str(p), sha256_file(p), w, h, p.stat().st_size)); oid = cur.lastrowid
                store.db.execute("UPDATE runs SET status='done',finished_at=?,error=NULL WHERE id=?", (now(), run["id"]))
                store.db.commit()
        else:
            oid = store.one("SELECT id FROM outputs WHERE run_id=? ORDER BY id DESC", (run["id"],))["id"]
        if inst_path is not None:
            tid = target(store, project_id, "renpy-override", {})
            with store.lock:
                store.db.execute("""INSERT INTO installs(target_id,output_id,installed_path,previous_state_json,installed_at)
                    SELECT ?,?,?,?,? WHERE NOT EXISTS(SELECT 1 FROM installs WHERE output_id=? AND rolled_back_at IS NULL)""",
                    (tid, oid, str(inst_path), json.dumps({"existed": inst_path.exists(), "history": True}), now(), oid))
                store.db.commit()
        recognised.append(e["rel_path"])
    store.event("history", project_id, f"History recognised: {len(recognised)} finished frame(s), not regenerated")
    return recognised

def target(store, project_id, kind, config):
    row = store.one("SELECT id FROM targets WHERE project_id=? AND kind=? AND config_json=?",
                    (project_id, kind, json.dumps(config, sort_keys=True)))
    if row: return row["id"]
    with store.lock:
        cur = store.db.execute("INSERT INTO targets(project_id,kind,config_json) VALUES(?,?,?)",
                               (project_id, kind, json.dumps(config, sort_keys=True))); store.db.commit()
    return cur.lastrowid

def install_output(store, output_id, override_dir):
    row = store.one("""SELECT o.*,a.rel_path,a.project_id FROM outputs o JOIN runs r ON r.id=o.run_id
        JOIN assets a ON a.id=r.asset_id WHERE o.id=?""", (output_id,))
    dest = _dest_under(override_dir, Path(row["rel_path"]).with_suffix(".png"))
    if dest.is_symlink(): raise ValueError(f"refusing to write through a symlink: {dest}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    previous = {"existed": dest.exists()}
    if dest.exists():
        backup = store.data / "_backups" / f"{slug(row['rel_path'])}-{sha256_file(dest)[:10]}.png"
        backup.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(dest, backup)
        previous["backup"] = str(backup)
    shutil.copy2(row["path"], dest)
    if sha256_file(dest) != row["sha256"]: raise IOError("install hash mismatch")
    tid = target(store, row["project_id"], "renpy-override", {"override_dir": str(override_dir)})
    with store.lock:
        cur = store.db.execute("INSERT INTO installs(target_id,output_id,installed_path,previous_state_json,installed_at) VALUES(?,?,?,?,?)",
                               (tid, output_id, str(dest), json.dumps(previous), now())); store.db.commit()
    return cur.lastrowid

def rollback(store, install_id):
    row = store.one("SELECT * FROM installs WHERE id=? AND rolled_back_at IS NULL", (install_id,))
    if not row: raise ValueError("install not found or already rolled back")
    prev = json.loads(row["previous_state_json"])
    dest = _checked(store, row["installed_path"], "installed_path")
    if prev.get("history") and not prev.get("backup"):
        # We never wrote this file and hold no backup of it; deleting it on
        # "rollback" would destroy the owner's own work.
        raise ValueError("history install has no backup; refusing to delete a file this tool did not write")
    if prev.get("existed") and prev.get("backup"):
        backup = within_roots([store.data.resolve()], prev["backup"])
        if backup is None: raise ValueError("backup path is outside the data folder")
        shutil.copy2(backup, dest)
    else: dest.unlink(missing_ok=True)
    with store.lock:
        store.db.execute("UPDATE installs SET rolled_back_at=? WHERE id=?", (now(), install_id)); store.db.commit()
    return True
