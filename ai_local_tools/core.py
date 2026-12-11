import hashlib, json, os, re, sqlite3, threading, time
from datetime import datetime, timezone
from pathlib import Path
from PIL import Image
from . import qa as qa_mod
from .engines import GpuLease, get_engine
from .recipes import params_for

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
def now(): return datetime.now(timezone.utc).isoformat(timespec="seconds")
def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""): h.update(chunk)
    return h.hexdigest()
def slug(s): return re.sub(r"[^A-Za-z0-9._-]+", "-", str(s)).strip("-") or "item"

def allowed_roots_for(cfg, data, outputs):
    # Fail closed: without explicit allowed_roots only our own data/output
    # folders are reachable, never the whole home directory.
    roots = cfg.get("allowed_roots") or [str(data), str(outputs)]
    return [Path(r).expanduser().resolve() for r in roots]

def within_roots(roots, raw):
    resolved = Path(str(raw)).expanduser().resolve()
    return resolved if any(resolved == r or r in resolved.parents for r in roots) else None

class Store:
    def __init__(self, cfg):
        self.cfg = cfg; self.data = Path(cfg["data_dir"]); self.outputs = Path(cfg["output_dir"])
        self.data.mkdir(parents=True, exist_ok=True); self.outputs.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.data / "ai-local-tools.db", check_same_thread=False)
        self.db.row_factory = sqlite3.Row; self.lock = threading.RLock()
        self.db.execute("PRAGMA journal_mode=WAL"); self.db.execute("PRAGMA foreign_keys=ON")
        self.migrate(); self.recover()
    def migrate(self):
        self.db.execute("CREATE TABLE IF NOT EXISTS schema_migrations(name TEXT PRIMARY KEY,applied_at TEXT)")
        done = {r[0] for r in self.db.execute("SELECT name FROM schema_migrations")}
        for f in sorted((Path(__file__).parent / "migrations").glob("*.sql")):
            if f.name not in done:
                self.db.executescript(f.read_text())
                self.db.execute("INSERT INTO schema_migrations VALUES(?,?)", (f.name, now()))
        self.db.commit()
    def recover(self):
        with self.lock:
            n = self.db.execute("UPDATE runs SET status='queued',error='recovered after restart' WHERE status='running'").rowcount
            self.db.commit()
            if n: self.event("recovery", "", f"{n} interrupted run(s) returned to the queue")
        return n
    # Reads take the same RLock as writes: one shared sqlite connection across
    # uvicorn threads otherwise throws InterfaceError under parallel thumbnail loads.
    def q(self, sql, args=()):
        with self.lock: return [dict(r) for r in self.db.execute(sql, args)]
    def one(self, sql, args=()):
        with self.lock:
            r = self.db.execute(sql, args).fetchone(); return dict(r) if r else None
    def event(self, kind, ref, message):
        with self.lock:
            self.db.execute("INSERT INTO events(ts,kind,ref,message) VALUES(?,?,?,?)", (now(), kind, str(ref), message)); self.db.commit()
    def kv_get(self, k, default=""):
        r = self.one("SELECT value FROM kv WHERE key=?", (k,)); return r["value"] if r else default
    def kv_set(self, k, v):
        with self.lock:
            self.db.execute("INSERT INTO kv VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (k, v)); self.db.commit()
    # projects / assets -------------------------------------------------
    def create_project(self, name, kind="folder", adapter="folder", config=None):
        with self.lock:
            cur = self.db.execute("INSERT INTO projects(name,kind,adapter,config_json,created_at) VALUES(?,?,?,?,?)",
                (name, kind, adapter, json.dumps(config or {}), now())); self.db.commit()
        self.event("project", cur.lastrowid, f"Project created: {name}"); return cur.lastrowid
    def set_upload_policy(self, project_id, policy):
        if policy not in ("ask", "allow", "never"): raise ValueError("upload_policy must be ask, allow, or never")
        with self.lock:
            self.db.execute("UPDATE projects SET upload_policy=? WHERE id=?", (policy, project_id)); self.db.commit()
        return self.one("SELECT * FROM projects WHERE id=?", (project_id,))
    def collection(self, project_id, name):
        if not name: return None
        with self.lock:
            self.db.execute("INSERT OR IGNORE INTO collections(project_id,name,sort_key) VALUES(?,?,?)", (project_id, name, name))
            self.db.commit()
        return self.one("SELECT id FROM collections WHERE project_id=? AND name=?", (project_id, name))["id"]
    def add_asset(self, project_id, path, rel_path, collection_name=""):
        path = Path(path); digest = sha256_file(path)
        with Image.open(path) as im: w, h, fmt = im.width, im.height, (im.format or path.suffix[1:]).lower()
        cid = self.collection(project_id, collection_name)
        with self.lock:
            self.db.execute("""INSERT OR IGNORE INTO assets(project_id,collection_id,rel_path,source_path,sha256,width,height,bytes,format)
                VALUES(?,?,?,?,?,?,?,?,?)""", (project_id, cid, rel_path, str(path), digest, w, h, path.stat().st_size, fmt))
            self.db.commit()
        return self.one("SELECT * FROM assets WHERE project_id=? AND sha256=? AND rel_path=?", (project_id, digest, rel_path))
    def recipe(self, name, overrides=None):
        params = params_for(name, overrides); pj = json.dumps(params, sort_keys=True)
        with self.lock:
            self.db.execute("INSERT OR IGNORE INTO recipes(name,version,params_json,created_at) VALUES(?,1,?,?)", (name, pj, now()))
            self.db.commit()
        r = self.one("SELECT * FROM recipes WHERE name=? AND version=1 AND params_json=?", (name, pj))
        r["params"] = params; return r
    # queue -------------------------------------------------------------
    def enqueue(self, asset_id, recipe_name, overrides=None, engine=None, parent_run_id=None, routing_mode='', routing_reason='', submitted_by=''):
        engine = engine or self.cfg.get("engine", "mock")
        asset = self.one("SELECT * FROM assets WHERE id=?", (asset_id,)); rec = self.recipe(recipe_name, overrides)
        parent_key = ""
        if parent_run_id:
            parent_key = self.one("SELECT idempotency_key FROM runs WHERE id=?", (parent_run_id,))["idempotency_key"]
        key = hashlib.sha256(f"{asset['sha256']}|{rec['id']}|{engine}|{parent_key}".encode()).hexdigest()
        existing = self.one("SELECT * FROM runs WHERE idempotency_key=?", (key,))
        if existing:
            if existing["status"] in ("failed", "cancelled"): self.retry(existing["id"])
            return self.one("SELECT * FROM runs WHERE id=?", (existing["id"],))
        with self.lock:
            cur = self.db.execute("""INSERT INTO runs(asset_id,recipe_id,engine,parent_run_id,queued_at,idempotency_key,routing_mode,routing_reason,submitted_by)
                VALUES(?,?,?,?,?,?,?,?,?)""", (asset_id, rec["id"], engine, parent_run_id, now(), key, routing_mode, routing_reason, str(submitted_by)[:80])); self.db.commit()
        return self.one("SELECT * FROM runs WHERE id=?", (cur.lastrowid,))
    def enqueue_chain(self, asset_id, steps, engine=None, routing_mode='', routing_reason='', submitted_by=''):
        runs, parent = [], None
        for name, overrides in steps:
            run = self.enqueue(asset_id, name, overrides, engine, parent, routing_mode, routing_reason, submitted_by); runs.append(run); parent = run["id"]
        return runs
    def retry(self, run_id):
        with self.lock:
            self.db.execute("UPDATE runs SET status='queued',error=NULL WHERE id=? AND status IN ('failed','cancelled')", (run_id,)); self.db.commit()
    def cancel(self, run_id):
        with self.lock:
            self.db.execute("UPDATE runs SET status='cancelled' WHERE id=? AND status='queued'", (run_id,)); self.db.commit()
    @property
    def paused(self): return self.kv_get("queue_paused") == "1"
    def set_paused(self, v): self.kv_set("queue_paused", "1" if v else "0")
    def next_run(self):
        return self.one("""SELECT r.* FROM runs r LEFT JOIN runs p ON p.id=r.parent_run_id
            WHERE r.status='queued' AND (r.parent_run_id IS NULL OR p.status='done')
            ORDER BY r.priority DESC,r.id LIMIT 1""")
    def process_next(self):
        if self.paused: return None
        run = self.next_run()
        if not run: return None
        asset = self.one("SELECT * FROM assets WHERE id=?", (run["asset_id"],))
        rec = self.one("SELECT * FROM recipes WHERE id=?", (run["recipe_id"],)); params = json.loads(rec["params_json"])
        source, input_output_id = asset["source_path"], None
        if run["parent_run_id"]:
            out = self.one("SELECT * FROM outputs WHERE run_id=? ORDER BY id DESC", (run["parent_run_id"],))
            source, input_output_id = out["path"], out["id"]
        with self.lock:
            self.db.execute("UPDATE runs SET status='running',started_at=?,attempts=attempts+1,input_output_id=? WHERE id=?",
                            (now(), input_output_id, run["id"])); self.db.commit()
        project = self.one("SELECT name FROM projects WHERE id=?", (asset["project_id"],))["name"]
        coll = self.one("SELECT name FROM collections WHERE id=?", (asset["collection_id"],)) if asset["collection_id"] else None
        folder = self.outputs / slug(project) / slug(coll["name"] if coll else "loose") / f"{rec['name']}-v{rec['version']}"
        folder.mkdir(parents=True, exist_ok=True)
        ext = "." + str(params.get("format", "png")).lower().replace("jpeg", "jpg") if params["tool"] == "convert" else ".png"
        dest = folder / (Path(asset["rel_path"]).stem + f"-run{run['id']}{ext}")
        tmp = dest.with_name(dest.name + ".tmp"); t0 = time.monotonic()
        try:
            with GpuLease(self, run["engine"]):
                info = get_engine(run["engine"], self.cfg).run(source, params, tmp)
            digest = sha256_file(tmp)
            with Image.open(tmp) as im: w, h = im.size
            os.replace(tmp, dest)  # temp-then-rename: no half file counts as done
            if sha256_file(dest) != digest: raise IOError("output hash changed on write")
            with self.lock:
                cur = self.db.execute("INSERT INTO outputs(run_id,path,sha256,width,height,bytes) VALUES(?,?,?,?,?,?)",
                    (run["id"], str(dest), digest, w, h, dest.stat().st_size))
                oid = cur.lastrowid
                m = qa_mod.metrics(source, dest)
                for k, v in m.items():
                    if isinstance(v, (int, float)):
                        self.db.execute("INSERT INTO qa(output_id,metric,value,verdict,detail_json) VALUES(?,?,?,?,?)",
                                        (oid, k, v, m["verdict"], json.dumps(info, default=str)))
                self.db.execute("UPDATE runs SET status='done',finished_at=?,seconds=?,error=NULL WHERE id=?",
                                (now(), round(time.monotonic() - t0, 3), run["id"])); self.db.commit()
            self.event("run", run["id"], f"{rec['name']} done for {asset['rel_path']} ({run['engine']})")
        except Exception as e:
            tmp.unlink(missing_ok=True)
            with self.lock:
                self.db.execute("UPDATE runs SET status='failed',finished_at=?,seconds=?,error=? WHERE id=?",
                    (now(), round(time.monotonic() - t0, 3), str(e)[:1000], run["id"])); self.db.commit()
            self.event("run", run["id"], f"{rec['name']} failed: {e}")
        self._fire_callbacks()
        return self.one("SELECT * FROM runs WHERE id=?", (run["id"],))
    def _fire_callbacks(self):
        for row in self.q("SELECT * FROM kv WHERE key LIKE 'callback:%'"):
            ids = [int(x) for x in row["key"].split(":", 1)[1].split(",") if x]
            states = [self.one("SELECT status FROM runs WHERE id=?", (i,))["status"] for i in ids]
            if states and all(s in ("done", "failed", "cancelled") for s in states):
                try:
                    import urllib.request
                    req = urllib.request.Request(row["value"], data=json.dumps(
                        {"run_ids": ids, "statuses": states}).encode(),
                        headers={"Content-Type": "application/json"})
                    # Local-only is checked at queue time; refuse redirects
                    # so a local endpoint cannot bounce us elsewhere.
                    class _NoRedirect(urllib.request.HTTPRedirectHandler):
                        def redirect_request(self, *a, **k): return None
                    urllib.request.build_opener(_NoRedirect).open(req, timeout=5).read()
                except Exception as e:
                    self.event("callback", "", f"Callback failed: {e}")
                with self.lock:
                    self.db.execute("DELETE FROM kv WHERE key=?", (row["key"],)); self.db.commit()
    def run_all(self, limit=10000):
        done = []
        for _ in range(limit):
            r = self.process_next()
            if r is None: break
            done.append(r)
        return done
    def status(self):
        counts = {r["status"]: r["n"] for r in self.q("SELECT status,COUNT(*) n FROM runs GROUP BY status")}
        rates = [r["seconds"] for r in self.q("SELECT seconds FROM runs WHERE status='done' AND seconds IS NOT NULL ORDER BY id DESC LIMIT 20")]
        eta = round(sum(rates) / len(rates) * counts.get("queued", 0), 1) if rates and counts.get("queued") else None
        return {"projects": self.one("SELECT COUNT(*) n FROM projects")["n"],
                "assets": self.one("SELECT COUNT(*) n FROM assets")["n"],
                "runs": counts, "paused": self.paused, "eta_seconds": eta,
                "measured_seconds_per_image": round(sum(rates)/len(rates), 3) if rates else None}

class Worker(threading.Thread):
    def __init__(self, store): super().__init__(daemon=True); self.store, self.stop_flag = store, threading.Event()
    def run(self):
        while not self.stop_flag.is_set():
            if self.store.process_next() is None: self.stop_flag.wait(0.6)
