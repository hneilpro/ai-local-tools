"""One service layer. The REST API calls it, the human UI posts to the
same API endpoints and renders reads from these same functions, the CLI
and MCP server are HTTP clients. No feature lives in only one surface."""
import secrets
from pathlib import Path
from . import adapters, cpu_tools
from .core import allowed_roots_for, within_roots
from .recipes import RECIPES, TOOL_STATUS
from . import routing

class ApiError(Exception):
    def __init__(self, code, message, hint="", status=400, guidance=None):
        super().__init__(message); self.code, self.message, self.hint, self.status = code, message, hint, status
        self.guidance = guidance

def check_bind(cfg):
    local = cfg.get("host", "127.0.0.1") in ("127.0.0.1", "localhost", "::1")
    if not local and not cfg.get("api_token"):
        raise RuntimeError("refusing non-localhost bind without api_token in local config")
    return local

def token_ok(cfg, supplied):
    token = cfg.get("api_token", "")
    return not token or secrets.compare_digest(token, supplied or "")

def allowed_roots(store):
    return allowed_roots_for(store.cfg, store.data, store.outputs)

def safe_path(store, raw, must_exist=False):
    if not raw: raise ApiError("path_required", "A path is required.")
    resolved = within_roots(allowed_roots(store), raw)  # collapses ../, follows symlinks
    if resolved is None:
        raise ApiError("path_outside_roots", f"Path is outside the configured roots: {raw}",
                       "Add its folder to allowed_roots in local config, or move the files under an allowed root.", 403)
    if must_exist and not resolved.exists():
        raise ApiError("path_not_found", f"Path not found: {raw}", "Check the folder exists on this machine.", 404)
    return resolved

def asset_row(store, a):
    from .ui import asset_status
    out = store.one("""SELECT o.* FROM outputs o JOIN runs r ON r.id=o.run_id
                       WHERE r.asset_id=? AND r.status='done' ORDER BY o.id DESC""", (a["id"],))
    return {**a, "status": asset_status(store, a["id"]),
            "before_url": f"/api/v1/assets/{a['id']}/image",
            "latest_output": output_row(store, out) if out else None}

def output_row(store, o):
    if not o: return None
    qa = {r["metric"]: r["value"] for r in store.q("SELECT * FROM qa WHERE output_id=?", (o["id"],))}
    return {**o, "qa": qa, "after_url": f"/api/v1/outputs/{o['id']}/image",
            "folder": str(Path(o["path"]).parent)}

def run_row(store, r):
    out = store.one("SELECT * FROM outputs WHERE run_id=? ORDER BY id DESC", (r["id"],))
    rec = store.one("SELECT name,version,params_json FROM recipes WHERE id=?", (r["recipe_id"],))
    import json
    return {**r, "recipe": rec["name"], "recipe_version": rec["version"],
            "params": json.loads(rec["params_json"]), "output": output_row(store, out)}

def capabilities(store):
    from .engines import BiRefNetEngine, ComfyUIEngine
    status_map = {"document-cleanup": "working-cpu", "convert": "working-cpu"}
    tools = []
    for name, params in RECIPES.items():
        label = TOOL_STATUS[name]
        kind = status_map.get(name) or ("interface-only" if "interface only" in label else
               "working-local-gpu" if "live-tested" in label else "mock-working-template-needed")
        tools.append({"recipe": name, "tool": params["tool"], "version": 1,
                      "status": kind, "status_detail": label, "default_params": params,
                      "kaggle": routing.eligibility(name)})
    tools += [{"recipe": n, "tool": n, "version": 1, "status": "working-cpu",
               "status_detail": "Working (CPU)", "default_params": {}, "kaggle": routing.eligibility(n)}
              for n in ("near-duplicates", "contact-sheet", "batch-rename-plan")]
    return {"name": "AI Local Tools", "api_version": "v1", "tools": tools,
            "engines": [{"name": "mock", "detail": "deterministic Pillow, no AI model"},
                        {"name": "local", "detail": "ComfyUI SeedVR2 + BiRefNet subprocess + edit graph templates"},
                        {"name": "kaggle", "detail": "internal ai_local_tools.kaggle package (quota gate, validators, templates); "
                                     "routing.kaggle_adapter says whether live dispatch is wired"},
                        {"name": "auto", "detail": "local GPU first, Kaggle when busy (allowed, eligible projects only)"}],
            "routing": routing.status(store),
            "active_engine": store.cfg.get("engine", "mock"),
            "models": {"birefnet": BiRefNetEngine(store.cfg).health(),
                       "seedvr2_unet": store.cfg.get("seedvr2_unet"), "seedvr2_vae": store.cfg.get("seedvr2_vae"),
                       "graph_templates": list((store.cfg.get("graph_templates") or {}).keys())},
            "gpu": {**routing.probe_gpu(store.cfg), "status": routing.probe_gpu(store.cfg)["state"],
                    "spike": "Spike ran on the 4090 2026-12-11 (DECISIONS 0016): SeedVR2 and BiRefNet live-tested, rates and QA in docs/models.md."},
            "limits": {"max_upload_mb": 64, "max_upscale_longest_edge": 8192, "bind": store.cfg.get("host")},
            "chaining": "POST /api/v1/queue with chain:[{recipe,params},...]"}

def dry_run(store, project_id, recipe, params=None, engine=None, routing_mode=None, queue_anyway=False,
            asset_ids=None, q=None, status=None, collection=None):
    assets = store.q("SELECT * FROM assets WHERE project_id=?", (project_id,))
    # Same scope fields as /queue (asset_id/asset_ids, q, status, collection).
    # Before the chunk-001 pilot fix, dry-run silently ignored them and always
    # reported whole-project counts - a scoped question got a project answer.
    if asset_ids:
        wanted = {int(x) for x in asset_ids}
        assets = [a for a in assets if a["id"] in wanted]
    if q:
        assets = [a for a in assets if str(q).lower() in a["rel_path"].lower()]
    if collection:
        assets = [a for a in assets if (store.one("SELECT name FROM collections WHERE id=?",
                        (a["collection_id"],)) or {}).get("name") == collection]
    if status:
        from .ui import asset_status
        assets = [a for a in assets if asset_status(store, a["id"]) == status]
    rec = store.recipe(recipe, params); engine = engine or store.cfg.get("engine", "mock")
    done = 0
    import hashlib
    for a in assets:
        key = hashlib.sha256(f"{a['sha256']}|{rec['id']}|{engine}|".encode()).hexdigest()
        r = store.one("SELECT status FROM runs WHERE idempotency_key=?", (key,))
        if r and r["status"] == "done": done += 1
    st = store.status(); rate = st["measured_seconds_per_image"]
    todo = len(assets) - done
    requested = routing_mode if routing_mode in routing.MODES else (engine if engine in routing.MODES else None)
    project = store.one("SELECT * FROM projects WHERE id=?", (project_id,))
    decision = ({"engine": "mock", "reason": "Mock — test/dev engine", "mode": "mock", "blocked": False}
                if engine == "mock" or (not requested and store.cfg.get("engine") == "mock")
                else routing.decide(store, project, recipe, max(todo, 1), requested, queue_anyway))
    return {"project_id": project_id, "recipe": recipe, "engine": engine,
            "scope": {"asset_ids": [int(x) for x in asset_ids] if asset_ids else None,
                      "q": q, "status": status, "collection": collection},
            "total": len(assets),
            "already_done": done, "to_run": todo,
            "estimated_seconds": round(rate * todo, 1) if rate else None,
            "estimate_basis": "measured rate on this machine" if rate else "unknown: nothing measured yet, no invented number",
            "estimated_storage_mb": round(sum(a["bytes"] for a in assets) / 1048576 * 4, 1),
            "storage_basis": "rough: 4x source bytes for PNG keepers",
            "model_needed": TOOL_STATUS.get(recipe, ""), "routing": decision,
            "quota": decision.get("quota") or routing.quota(store.cfg, todo)}
