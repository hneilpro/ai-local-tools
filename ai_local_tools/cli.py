"""ai-local-tools CLI: init/serve touch the core; everything else is a
thin /api/v1 client, so the CLI can never drift from the API or UI."""
import argparse, json, time
from .client import Client
from .config import load_config

def main(argv=None):
    p = argparse.ArgumentParser(prog="ai-local-tools", description="AI Local Tools — local AI image tools")
    p.add_argument("--url"); p.add_argument("--config")
    sub = p.add_subparsers(dest="cmd", required=True)
    for n in ("init", "serve", "status", "capabilities", "projects", "mcp"): sub.add_parser(n)
    a = sub.add_parser("project"); a.add_argument("name")
    a = sub.add_parser("import"); a.add_argument("project", type=int); a.add_argument("folder"); a.add_argument("--renpy", action="store_true")
    a = sub.add_parser("dry-run"); a.add_argument("project", type=int); a.add_argument("recipe", nargs="?", default="faithful-enhance")
    a = sub.add_parser("queue"); a.add_argument("project", type=int); a.add_argument("recipe", nargs="?", default="faithful-enhance")
    a.add_argument("--engine"); a.add_argument("--params", default="{}"); a.add_argument("--wait", action="store_true")
    a = sub.add_parser("export"); a.add_argument("project", type=int); a.add_argument("folder")
    a = sub.add_parser("history"); a.add_argument("project", type=int); a.add_argument("manifest")
    args = p.parse_args(argv)
    if args.cmd == "serve":
        from .app import main as serve; return serve()
    if args.cmd == "mcp":
        from .mcp_server import main as mcp; return mcp()
    if args.cmd == "init":
        from .core import Store
        print(f"AI Local Tools ready. Data: {Store(load_config(args.config)).data}"); return
    c = Client(args.url); show = lambda d: print(json.dumps(d, indent=2, default=str))
    if args.cmd == "status": show(c.get("/api/v1/queue"))
    elif args.cmd == "capabilities": show(c.get("/api/v1/capabilities"))
    elif args.cmd == "projects": show(c.get("/api/v1/projects"))
    elif args.cmd == "project": show(c.post("/api/v1/projects", {"name": args.name}))
    elif args.cmd == "import":
        show(c.post(f"/api/v1/projects/{args.project}/import",
                    {"path": args.folder, "adapter": "renpy" if args.renpy else "folder"}))
    elif args.cmd == "dry-run": show(c.post("/api/v1/dry-run", {"project_id": args.project, "recipe": args.recipe}))
    elif args.cmd == "queue":
        out = c.post("/api/v1/queue", {"project_id": args.project, "recipe": args.recipe,
                                       "params": json.loads(args.params), "engine": args.engine})
        print(f"queued {out['queued']} image(s)")
        while args.wait:
            s = c.get("/api/v1/queue")
            if not s["runs"].get("queued") and not s["runs"].get("running"): show(s); break
            time.sleep(1)
    elif args.cmd == "export": show(c.post(f"/api/v1/projects/{args.project}/export", {"path": args.folder}))
    elif args.cmd == "history": show(c.post(f"/api/v1/projects/{args.project}/history", {"manifest": args.manifest}))

if __name__ == "__main__":
    main()
