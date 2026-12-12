"""REST API v1 — the product. The human UI posts to these same routes
(form posts get a redirect back to the page; JSON clients get JSON)."""
import asyncio, hashlib, json
from pathlib import Path
from urllib.parse import urlencode
from fastapi import APIRouter, File, Request, UploadFile
from fastapi.responses import FileResponse, RedirectResponse, Response, StreamingResponse
from . import adapters, cpu_tools, routing, service
from .service import ApiError

def make_router(store):
    r = APIRouter(prefix="/api/v1", tags=["AI Local Tools v1"])

    async def payload(request):
        ct = request.headers.get("content-type", "")
        if "application/json" in ct:
            try: return await request.json(), False
            except Exception: raise ApiError("bad_json", "Request body is not valid JSON.")
        if "form" in ct:
            return {k: v for k, v in (await request.form()).items() if isinstance(v, str)}, True
        return {}, False
    def reply(data, is_form, redirect=None, status=200):
        if is_form and redirect: return RedirectResponse(redirect, status_code=303)
        return Response(json.dumps(data, default=str), status_code=status, media_type="application/json")
    def project_or_404(pid):
        p = store.one("SELECT * FROM projects WHERE id=?", (pid,))
        if not p: raise ApiError("project_not_found", f"No project {pid}.", "GET /api/v1/projects", 404)
        return p
    def page(items, limit, offset):
        limit, offset = max(1, min(1000, int(limit))), max(0, int(offset))
        return {"items": items[offset:offset + limit], "total": len(items), "limit": limit, "offset": offset}

    @r.get("/health")
    def health(): return {"ok": True, "name": "AI Local Tools", "api_version": "v1", **store.status()}
    @r.get("/capabilities")
    def caps(): return service.capabilities(store)
    @r.get("/routing")
    def get_routing(): return routing.status(store)
    @r.post("/routing")
    async def set_routing(request: Request):
        d, form = await payload(request)
        try: routing.set_global_mode(store, str(d.get("mode", "")))
        except ValueError as e: raise ApiError("bad_routing_mode", str(e))
        from urllib.parse import urlparse
        ref = urlparse(request.headers.get("referer", ""))
        back = (ref.path + ("?" + ref.query if ref.query else "")) if ref.path.startswith("/") and not ref.path.startswith("//") else "/"
        return reply(routing.status(store), form, back)
    @r.post("/projects/{pid}/upload-policy")
    async def upload_policy(pid: int, request: Request):
        project_or_404(pid); d, form = await payload(request)
        policy = d.get("upload_policy") or ("never" if str(d.get("never_upload")).lower() in ("1","true","yes") else None)
        try: row = store.set_upload_policy(pid, str(policy or ""))
        except ValueError as e: raise ApiError("bad_upload_policy", str(e))
        return reply({**row, "never_upload": row["upload_policy"] == "never"}, form,
                     f"/?project={pid}&notice=Upload+policy+saved:+{row['upload_policy']}.")
    @r.get("/projects")
    def projects(limit: int = 100, offset: int = 0):
        rows = store.q("""SELECT p.*,COUNT(a.id) assets FROM projects p LEFT JOIN assets a
                          ON a.project_id=p.id GROUP BY p.id ORDER BY p.name""")
        return page(rows, limit, offset)
    @r.post("/projects", status_code=201)
    async def create_project(request: Request):
        d, form = await payload(request)
        if not str(d.get("name", "")).strip(): raise ApiError("name_required", "Give the project a name.")
        pid = store.create_project(str(d["name"]).strip(), d.get("kind", "folder"),
                                   d.get("adapter", "folder"), d.get("config") or {})
        return reply(project_or_404(pid), form, f"/?project={pid}&notice=Project+created.+Drop+images+in.", 201)
    @r.get("/projects/{pid}")
    def project(pid: int): return project_or_404(pid)
    @r.get("/projects/{pid}/assets")
    def assets(pid: int, q: str = "", status: str = "", limit: int = 200, offset: int = 0):
        project_or_404(pid)
        rows = [service.asset_row(store, a) for a in
                store.q("SELECT * FROM assets WHERE project_id=? ORDER BY rel_path", (pid,))]
        rows = [a for a in rows if (not q or q.lower() in a["rel_path"].lower())
                and (not status or a["status"] == status)]
        return page(rows, limit, offset)
    @r.post("/projects/{pid}/import")
    async def import_path(pid: int, request: Request):
        project_or_404(pid); d, form = await payload(request)
        path = service.safe_path(store, d.get("path"), must_exist=True)
        try:
            fn = adapters.import_renpy if d.get("adapter") == "renpy" else adapters.import_folder
            added = fn(store, pid, path, d.get("config")) if d.get("adapter") == "renpy" else fn(store, pid, path)
        except Exception as e:
            if form: return RedirectResponse("/?" + urlencode({"project": pid, "error": str(e)}), status_code=303)
            raise ApiError("import_failed", str(e))
        return reply({"imported": len(added), "assets": [a["id"] for a in added]}, form,
                     f"/?project={pid}&notice=Imported+{len(added)}+image(s)+in+place.+Originals+untouched.")
    @r.post("/projects/{pid}/upload")
    async def upload(pid: int, files: list[UploadFile] = File(...)):
        project_or_404(pid); added, skipped = [], []
        if len(files) > 5000: raise ApiError("too_many_files", "5000 files per upload max.", status=413)
        for f in files:
            data = await f.read(64 * 1048576 + 1)  # bounded read, not read-then-check
            if len(data) > 64 * 1048576: raise ApiError("upload_too_large", f"{f.filename} exceeds 64 MB.", status=413)
            coll = "/".join(Path(f.filename).parts[:-1]) or "Dropped in"
            try: added.append(adapters.import_upload(store, pid, f.filename, data, coll)["id"])
            except ValueError: skipped.append(f.filename)
        return {"added": len(added), "asset_ids": added, "skipped": skipped}
    @r.post("/projects/{pid}/history")
    async def history(pid: int, request: Request):
        d, _ = await payload(request)
        path = service.safe_path(store, d.get("manifest"), must_exist=True)
        return {"recognised": adapters.import_history(store, pid, path,
                d.get("recipe", "faithful-enhance"), d.get("engine", "local"))}
    @r.post("/projects/{pid}/export")
    async def export(pid: int, request: Request):
        d, form = await payload(request); path = service.safe_path(store, d.get("path"))
        copied = adapters.export_folder(store, pid, path)
        return reply({"exported": copied}, form,
                     f"/?project={pid}&notice=Exported+{len(copied)}+keeper(s),+hashes+verified.")
    @r.get("/projects/{pid}/duplicates")
    def duplicates(pid: int, threshold: int = 6):
        groups = cpu_tools.duplicate_groups(store.q("SELECT * FROM assets WHERE project_id=?", (pid,)), threshold)
        return {"groups": [[{"asset": service.asset_row(store, a), "distance": d} for a, d in g] for g in groups],
                "note": "review only; nothing is ever deleted automatically"}
    @r.get("/projects/{pid}/rename-plan")
    def rename_plan(pid: int, pattern: str = "{n:03d}-{stem}"):
        return {"plan": cpu_tools.batch_rename_plan(
            store.q("SELECT * FROM assets WHERE project_id=? ORDER BY rel_path", (pid,)), pattern),
            "note": "a plan only; originals are never renamed"}
    @r.get("/projects/{pid}/contact-sheet")
    def contact(pid: int, cols: int = 4):
        rows = store.q("""SELECT COALESCE(o.path,a.source_path) path,a.rel_path FROM assets a
            LEFT JOIN runs r ON r.asset_id=a.id AND r.status='done' LEFT JOIN outputs o ON o.run_id=r.id
            WHERE a.project_id=? GROUP BY a.id ORDER BY a.rel_path LIMIT 120""", (pid,))
        dest = store.data / f"contact-sheet-{pid}.png"
        cpu_tools.contact_sheet([(x["path"], x["rel_path"]) for x in rows], dest, cols)
        return FileResponse(dest, filename="ai-local-tools-contact-sheet.png")
    @r.get("/assets/{aid}")
    def asset(aid: int):
        a = store.one("SELECT * FROM assets WHERE id=?", (aid,))
        if not a: raise ApiError("asset_not_found", f"No asset {aid}.", status=404)
        return {**service.asset_row(store, a),
                "runs": [service.run_row(store, x) for x in store.q("SELECT * FROM runs WHERE asset_id=? ORDER BY id DESC", (aid,))]}
    @r.get("/assets/{aid}/image")
    def asset_image(aid: int):
        a = store.one("SELECT source_path FROM assets WHERE id=?", (aid,))
        if not a: raise ApiError("asset_not_found", f"No asset {aid}.", status=404)
        if not Path(a["source_path"]).exists():
            raise ApiError("file_missing", f"The file for asset {aid} is not on disk any more: {a['source_path']}", status=404)
        return FileResponse(a["source_path"])
    @r.get("/outputs/{oid}/image")
    def output_image(oid: int):
        o = store.one("SELECT path FROM outputs WHERE id=?", (oid,))
        if not o: raise ApiError("output_not_found", f"No output {oid}.", status=404)
        if not Path(o["path"]).exists():
            raise ApiError("file_missing", f"The file for output {oid} is not on disk any more: {o['path']}", status=404)
        return FileResponse(o["path"])
    @r.post("/outputs/{oid}/open-folder")
    async def open_folder(oid: int, request: Request):
        """Open the result's folder in the OS file manager. The path comes
        from the database, never from the caller; there is no shell route."""
        import os, subprocess, sys
        o = store.one("SELECT path FROM outputs WHERE id=?", (oid,))
        if not o: raise ApiError("output_not_found", f"No output {oid}.", status=404)
        folder = str(Path(o["path"]).parent)
        if sys.platform == "win32": os.startfile(folder)  # noqa
        elif sys.platform == "darwin": subprocess.Popen(["open", folder])
        else: subprocess.Popen(["xdg-open", folder])
        d, form = await payload(request)
        from urllib.parse import urlparse
        ref = urlparse(request.headers.get("referer", ""))
        back = ref.path if ref.path.startswith("/") and not ref.path.startswith("//") else "/"
        return reply({"opened": folder}, form, back)
    @r.post("/assets/{aid}/object-remove")
    async def object_remove(aid: int, request: Request, mask: UploadFile = File(...)):
        data = await mask.read(64 * 1048576 + 1)
        if len(data) > 64 * 1048576: raise ApiError("upload_too_large", "Mask exceeds 64 MB.", status=413)
        folder = store.data / "masks"; folder.mkdir(exist_ok=True)
        p = folder / f"asset{aid}-{hashlib.sha256(data).hexdigest()[:12]}.png"; p.write_bytes(data)
        form = await request.form()
        run = store.enqueue(aid, "object-remove",
                            {"mask_path": str(p), "prompt": str(form.get("prompt", ""))},
                            str(form.get("engine") or "") or None)
        store.set_paused(False); return service.run_row(store, run)
    @r.post("/dry-run")
    async def dry(request: Request):
        d, _ = await payload(request)
        scope_ids = d.get("asset_ids") or ([d["asset_id"]] if d.get("asset_id") else None)
        return service.dry_run(store, int(d["project_id"]), d.get("recipe", "faithful-enhance"),
                               d.get("params"), d.get("engine"), d.get("routing"),
                               str(d.get("queue_anyway")).lower() in ("1","true","yes"),
                               asset_ids=scope_ids, q=d.get("q"), status=d.get("status"),
                               collection=d.get("collection"))
    @r.post("/queue", status_code=201)
    async def queue(request: Request):
        d, form = await payload(request)
        idem = request.headers.get("idempotency-key", "")
        if idem and store.kv_get(f"idem:{idem}"):
            ids = json.loads(store.kv_get(f"idem:{idem}"))
            return reply({"runs": [service.run_row(store, store.one("SELECT * FROM runs WHERE id=?", (i,)))
                                   for i in ids], "idempotent_replay": True}, form, "/queue", 201)
        recipe = d.get("recipe", "faithful-enhance")
        if d.get("engine") not in (None, "", "mock", "local", "kaggle", "auto"):
            raise ApiError("bad_engine", "Engine must be auto, local, kaggle, or mock (test/dev).")
        if d.get("routing") not in (None, "", "auto", "local", "kaggle"):
            raise ApiError("bad_routing_mode", "Routing must be auto, local, or kaggle.")
        params = d.get("params") if isinstance(d.get("params"), dict) else _form_params(recipe, d)
        params = {k: v for k, v in params.items() if k != "mask_path"}  # masks arrive by upload only
        if d.get("asset_ids"): ids = [int(x) for x in d["asset_ids"]]
        elif d.get("asset_id"): ids = [int(d["asset_id"])]
        else:
            pid = int(d["project_id"]); project_or_404(pid)
            rows = store.q("SELECT * FROM assets WHERE project_id=? ORDER BY rel_path", (pid,))
            if d.get("q"): rows = [a for a in rows if str(d["q"]).lower() in a["rel_path"].lower()]
            if d.get("collection"):
                rows = [a for a in rows if (store.one("SELECT name FROM collections WHERE id=?",
                        (a["collection_id"],)) or {}).get("name") == d["collection"]]
            if d.get("status"):
                from .ui import asset_status
                rows = [a for a in rows if asset_status(store, a["id"]) == d["status"]]
            ids = [a["id"] for a in rows]
        chain = d.get("chain")
        if form and d.get("chain_enhance") and recipe != "faithful-enhance":
            chain = [{"recipe": "faithful-enhance"}, {"recipe": recipe, "params": params}]
        # Routing, once per project in the batch. Mock stays a separate
        # test/dev engine: configured mock + no explicit choice = mock.
        requested = d.get("routing") or (d.get("engine") if d.get("engine") in routing.MODES else None)
        decisions = {}
        if ids and d.get("engine") != "mock" and (requested or store.cfg.get("engine") != "mock"):
            by_project = {}
            for aid in ids:
                a = store.one("SELECT project_id FROM assets WHERE id=?", (aid,))
                if not a: raise ApiError("asset_not_found", f"No asset {aid}.", status=404)
                by_project.setdefault(a["project_id"], []).append(aid)
            for pid2, pids in by_project.items():
                dec = routing.decide(store, project_or_404(pid2), recipe, len(pids), requested,
                                     str(d.get("queue_anyway")).lower() in ("1","true","yes"), chain=bool(chain))
                if dec["blocked"]:
                    clean = {k: v for k, v in d.items() if k not in ("_csrf", "engine", "routing", "queue_anyway")
                             and isinstance(v, (str, int, float, bool, list, dict))}
                    if form:
                        # The next step must be one that exists: telling someone
                        # whose tool just failed eligibility to "pick Kaggle"
                        # was the merge UI pass's clearest defect.
                        nxt = {"kaggle_ineligible": " Run it locally below, or pick a tool that can run on Kaggle.",
                               "never_upload": " Run it locally below, or change this project's upload policy first.",
                               "kaggle_quota": " Queue it locally below, or wait for the Saturday quota reset.",
                               "chain_local_only": " Queue the chain locally below."}.get(
                                   dec["code"], " Pick Kaggle or queue locally anyway below.")
                        return RedirectResponse("/?" + urlencode({"project": pid2, "error":
                            dec["reason"] + nxt, "recipe": recipe,
                            "routing": requested or ""}), status_code=303)
                    raise ApiError(dec["code"], dec["reason"],
                        "See error.guidance for the exact Kaggle and local payloads, quota, and policy.",
                        409, guidance=routing.guidance(dec, clean))
                decisions.update({aid: dec for aid in pids})
        runs = []
        for aid in ids:
            dec = decisions.get(aid)
            eng = dec["engine"] if dec else (d.get("engine") if d.get("engine") in ("mock","local","kaggle") else None)
            rmode, rreason = (dec["mode"], dec["reason"]) if dec else ("mock", "Mock — test/dev engine")
            who = str(d.get("submitted_by") or request.headers.get("x-submitted-by") or ("UI" if form else ""))[:80]
            if chain:
                runs += store.enqueue_chain(aid, [(c["recipe"],
                    {k: v for k, v in (c.get("params") or {}).items() if k != "mask_path"}) for c in chain],
                    eng, rmode, rreason, who)
            else:
                runs.append(store.enqueue(aid, recipe, params, eng, None, rmode, rreason, who))
        if d.get("callback_url"):
            _check_callback(str(d["callback_url"]))
            store.kv_set(f"callback:{','.join(str(x['id']) for x in runs)}", str(d["callback_url"]))
        store.set_paused(False)
        if idem: store.kv_set(f"idem:{idem}", json.dumps([x["id"] for x in runs]))
        return reply({"queued": len(ids), "routing": list({id(x): x for x in decisions.values()}.values()),
                      "runs": [service.run_row(store, x) for x in runs]},
                     form, f"/queue?notice=Queued+{len(ids)}+image(s).", 201)
    @r.get("/queue")
    def queue_status(): return store.status()
    @r.post("/queue/pause")
    async def pause(request: Request):
        _, form = await payload(request); store.set_paused(True)
        return reply(store.status(), form, "/queue")
    @r.post("/queue/resume")
    async def resume(request: Request):
        _, form = await payload(request); store.set_paused(False)
        return reply(store.status(), form, "/queue")
    @r.get("/runs")
    def runs(status: str = "", project_id: int = None, limit: int = 200, offset: int = 0):
        rows = store.q("""SELECT r.* FROM runs r JOIN assets a ON a.id=r.asset_id
            WHERE (?='' OR r.status=?) AND (? IS NULL OR a.project_id=?) ORDER BY r.id DESC""",
            (status, status, project_id, project_id))
        return page([service.run_row(store, x) for x in rows], limit, offset)
    @r.get("/runs/{rid}")
    def run(rid: int):
        x = store.one("SELECT * FROM runs WHERE id=?", (rid,))
        if not x: raise ApiError("run_not_found", f"No run {rid}.", status=404)
        return service.run_row(store, x)
    @r.post("/runs/{rid}/retry")
    async def retry(rid: int, request: Request):
        _, form = await payload(request); store.retry(rid); store.set_paused(False)
        return reply(run(rid), form, "/queue")
    @r.post("/runs/{rid}/cancel")
    async def cancel(rid: int, request: Request):
        _, form = await payload(request); store.cancel(rid)
        return reply(run(rid), form, "/queue")
    @r.post("/installs")
    async def install(request: Request):
        d, _ = await payload(request)
        path = service.safe_path(store, d.get("override_dir"))
        return {"install_id": adapters.install_output(store, int(d["output_id"]), path)}
    @r.post("/installs/{iid}/rollback")
    def rollback(iid: int): return {"rolled_back": adapters.rollback(store, iid)}
    @r.get("/qa")
    def qa(limit: int = 300, offset: int = 0):
        rows = store.q("SELECT * FROM outputs ORDER BY id DESC")
        return page([service.output_row(store, o) for o in rows], limit, offset)
    @r.get("/events")
    def events(limit: int = 100, offset: int = 0):
        return page(store.q("SELECT * FROM events ORDER BY id DESC"), limit, offset)
    @r.get("/events/stream")
    async def stream(request: Request, max_seconds: int = 3600):
        async def gen():
            last = ""
            for _ in range(max(1, max_seconds)):
                if await request.is_disconnected(): break
                cur = json.dumps(store.status())
                if cur != last: yield f"event: status\ndata: {cur}\n\n"; last = cur
                await asyncio.sleep(1)
        return StreamingResponse(gen(), media_type="text/event-stream")
    return r

def _check_callback(url):
    from urllib.parse import urlparse
    u = urlparse(url)
    if u.scheme not in ("http", "https") or u.hostname not in ("127.0.0.1", "localhost", "::1") \
            or u.username or u.password:
        raise ApiError("bad_callback", "Callback URLs must be local http(s) without credentials.", status=403)

def _form_params(recipe, f):
    num = lambda k, d=0: float(f.get(k) or d)
    return {
     "faithful-enhance": {"size_policy": f.get("enhance_size", "same")},
     "upscale": {"scale": num("upscale_scale", 2), "longest_edge": int(num("upscale_edge"))},
     "background": {"mode": f.get("bg_mode", "transparent"), "color": f.get("bg_color", "#000000"),
                    "feather": num("bg_feather", 1)},
     "expand-canvas": {"direction": f.get("expand_direction", "all"),
                       "amount_pct": int(num("expand_amount", 25)), "aspect": f.get("expand_aspect", "")},
     "face-restore": {"strength": num("face_strength", .7)},
     "document-cleanup": {"contrast": num("doc_contrast", 1.15)},
     "old-photo": {"colorize": int(num("old_colorize"))},
     "convert": {"format": f.get("convert_format", "webp"), "quality": int(num("convert_quality", 90))},
    }.get(recipe, {})
