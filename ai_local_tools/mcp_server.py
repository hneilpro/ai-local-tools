"""MCP server (stdio, JSON-RPC) — a thin wrapper over /api/v1, no logic
of its own. Run: python -m ai_local_tools.mcp_server
Env: AI_LOCAL_TOOLS_URL (default http://127.0.0.1:8912), AI_LOCAL_TOOLS_TOKEN.
"""
import json, sys, time
from .client import Client

TOOLS = [
 ("capabilities", "Tools, honest per-tool status, engines, models, GPU state.", {}),
 ("status", "Queue counts, paused, measured rate, ETA.", {}),
 ("list_projects", "All projects with asset counts.", {}),
 ("create_project", "Create a project.", {"name": "string"}),
 ("import_folder", "Import a folder in place (originals never modified). adapter: folder|renpy.",
  {"project_id": "integer", "path": "string", "adapter": "string"}),
 ("list_assets", "Assets with status, before URL, latest output + QA.",
  {"project_id": "integer", "q": "string", "status": "string"}),
 ("dry_run", "Count, already-done, time/storage estimate before a batch.",
  {"project_id": "integer", "recipe": "string", "params": "object"}),
 ("queue", "Queue a recipe or chain for a project/collection/assets. Recipes: faithful-enhance, upscale, background, expand-canvas, face-restore, document-cleanup, old-photo, convert. Hash-idempotent.",
  {"project_id": "integer", "recipe": "string", "params": "object", "asset_ids": "array",
   "collection": "string", "chain": "array", "engine": "string"}),
 ("wait", "Poll until the queue is idle or timeout; returns final status.", {"timeout_seconds": "integer"}),
 ("runs", "Runs with exact output paths, sha256, dimensions, QA.", {"status": "string", "project_id": "integer"}),
 ("retry_run", "Retry a failed run.", {"run_id": "integer"}),
 ("pause_queue", "Pause the queue.", {}), ("resume_queue", "Resume the queue.", {}),
 ("duplicates", "Near-duplicate groups (review only, never auto-delete).", {"project_id": "integer"}),
 ("export", "Export keepers to a folder, hashes verified.", {"project_id": "integer", "path": "string"}),
]

def dispatch(client, name, a):
    if name == "capabilities": return client.get("/api/v1/capabilities")
    if name == "status": return client.get("/api/v1/queue")
    if name == "list_projects": return client.get("/api/v1/projects")
    if name == "create_project": return client.post("/api/v1/projects", {"name": a["name"]})
    if name == "import_folder":
        return client.post(f"/api/v1/projects/{a['project_id']}/import",
                           {"path": a["path"], "adapter": a.get("adapter", "folder")})
    if name == "list_assets":
        from urllib.parse import urlencode
        q = urlencode({k: a[k] for k in ("q", "status") if a.get(k)})
        return client.get(f"/api/v1/projects/{a['project_id']}/assets?{q}")
    if name == "dry_run": return client.post("/api/v1/dry-run", a)
    if name == "queue": return client.post("/api/v1/queue", a)
    if name == "wait":
        deadline = time.time() + int(a.get("timeout_seconds", 600))
        while time.time() < deadline:
            s = client.get("/api/v1/queue")
            if not s["runs"].get("queued") and not s["runs"].get("running"): return s
            time.sleep(1)
        return client.get("/api/v1/queue")
    if name == "runs":
        from urllib.parse import urlencode
        return client.get("/api/v1/runs?" + urlencode({k: a[k] for k in ("status", "project_id") if a.get(k)}))
    if name == "retry_run": return client.post(f"/api/v1/runs/{a['run_id']}/retry")
    if name == "pause_queue": return client.post("/api/v1/queue/pause")
    if name == "resume_queue": return client.post("/api/v1/queue/resume")
    if name == "duplicates": return client.get(f"/api/v1/projects/{a['project_id']}/duplicates")
    if name == "export": return client.post(f"/api/v1/projects/{a['project_id']}/export", {"path": a["path"]})
    raise ValueError(f"unknown tool {name}")

def handle(client, msg):
    method, mid = msg.get("method"), msg.get("id")
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": mid, "result": {
            "protocolVersion": "2024-11-05", "capabilities": {"tools": {}},
            "serverInfo": {"name": "ai-local-tools", "version": "0.1.0"}}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": [
            {"name": n, "description": d, "inputSchema": {"type": "object",
             "properties": {k: {"type": v} for k, v in props.items()}}} for n, d, props in TOOLS]}}
    if method == "tools/call":
        p = msg.get("params", {})
        try:
            out = dispatch(client, p["name"], p.get("arguments") or {})
            return {"jsonrpc": "2.0", "id": mid, "result": {
                "content": [{"type": "text", "text": json.dumps(out, default=str)}], "isError": False}}
        except Exception as e:
            return {"jsonrpc": "2.0", "id": mid, "result": {
                "content": [{"type": "text", "text": str(e)}], "isError": True}}
    if mid is None: return None  # notification
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"unknown method {method}"}}

def main():
    client = Client()
    for line in sys.stdin:
        if not line.strip(): continue
        out = handle(client, json.loads(line))
        if out is not None: print(json.dumps(out), flush=True)

if __name__ == "__main__":
    main()
