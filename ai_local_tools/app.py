"""FastAPI app: API v1 first, human UI as its client. 127.0.0.1 by
default, Host check, CSRF for browser posts, optional API token
(required for any non-localhost bind)."""
import hashlib, hmac, secrets
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from PIL import Image
from . import cpu_tools, service, ui
from .api import make_router
from .config import load_config
from .core import Store, Worker
from .engines import get_engine
from .service import ApiError

ALLOWED_HOSTS = {"127.0.0.1", "localhost", "[::1]"}
_CSRF_KEY = secrets.token_bytes(32)  # per process; a made-up cookie is not a cookie we issued
def _csrf_value():
    nonce = secrets.token_urlsafe(24)
    return nonce + "." + hmac.new(_CSRF_KEY, nonce.encode(), hashlib.sha256).hexdigest()
def _csrf_issued(value):
    nonce, _, sig = (value or "").partition(".")
    return bool(nonce) and hmac.compare_digest(
        sig, hmac.new(_CSRF_KEY, nonce.encode(), hashlib.sha256).hexdigest())

def create_app(cfg=None, start_worker=True):
    cfg = cfg or load_config(); service.check_bind(cfg); store = Store(cfg)
    app = FastAPI(title="AI Local Tools", version="0.1.0",
                  description="Local AI image tools. API-first: every UI action is an /api/v1 route.",
                  openapi_url="/api/openapi.json", docs_url="/api/docs")
    app.state.store = store; app.state.worker = Worker(store)
    if start_worker: app.state.worker.start()

    @app.exception_handler(ApiError)
    async def api_error(request, exc):
        err = {"code": exc.code, "message": exc.message, "hint": exc.hint}
        if getattr(exc, "guidance", None): err["guidance"] = exc.guidance
        return JSONResponse({"error": err}, status_code=exc.status)

    @app.exception_handler(ValueError)
    async def bad_value(request, exc):
        return JSONResponse({"error": {"code": "bad_request", "message": str(exc), "hint": ""}}, status_code=400)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        local_bind = cfg.get("host") in ("127.0.0.1", "localhost", "::1")
        host = request.headers.get("host", "").rsplit(":", 1)[0].lower()
        if local_bind and host not in ALLOWED_HOSTS:
            return JSONResponse({"error": {"code": "localhost_only", "message": "AI Local Tools is localhost-only.", "hint": ""}}, 403)
        has_token = bool(cfg.get("api_token")) and secrets.compare_digest(
            str(cfg["api_token"]), request.headers.get("x-api-token", ""))
        # Off-localhost the token is the only credential, for the UI pages
        # too. A CSRF cookie is handed to anyone who asks, so it can never
        # stand in for the token; on a localhost bind it only proves the
        # request came from a page this process served.
        if not local_bind and not has_token and request.url.path != "/api/v1/health":
            return JSONResponse({"error": {"code": "token_required", "message": "Send X-API-Token.", "hint": "Non-localhost binds are API-only; the token lives in local config."}}, 401)
        if local_bind and cfg.get("api_token") and request.url.path.startswith("/api/v1") \
                and not has_token and not _csrf_issued(request.cookies.get("alt_csrf", "")):
            return JSONResponse({"error": {"code": "token_required", "message": "Send X-API-Token.", "hint": "Token lives in local config."}}, 401)
        if request.method == "POST" and not has_token:  # CSRF: browsers + bundled clients
            cookie, sent = request.cookies.get("alt_csrf", ""), request.headers.get("x-csrf", "")
            if not sent and "application/x-www-form-urlencoded" in request.headers.get("content-type", ""):
                body = await request.body()
                from urllib.parse import parse_qs
                sent = (parse_qs(body.decode()).get("_csrf") or [""])[0]; request._body = body
            if not _csrf_issued(cookie) or not secrets.compare_digest(cookie, sent):
                return JSONResponse({"error": {"code": "csrf_failed", "message": "CSRF check failed.",
                    "hint": "Browser: reload. API client: GET /api/v1/health first and send the alt_csrf cookie back as X-CSRF, or set an api_token and send X-API-Token."}}, 403)
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault("Content-Security-Policy",
            "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
            "script-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        if not _csrf_issued(request.cookies.get("alt_csrf", "")):
            response.set_cookie("alt_csrf", _csrf_value(), httponly=False, samesite="strict")
        return response

    app.include_router(make_router(store))
    app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def home(project: int = None, q: str = "", status: str = "", error: str = "", notice: str = "",
             recipe: str = "", routing: str = ""):
        return ui.library(store, project, q, status, error, notice, recipe, routing)
    @app.get("/assets/{asset_id}", response_class=HTMLResponse, include_in_schema=False)
    def asset(asset_id: int): return ui.compare(store, asset_id)
    @app.get("/assets/{asset_id}/mask", response_class=HTMLResponse, include_in_schema=False)
    def mask(asset_id: int): return ui.mask_page(store, asset_id)
    @app.get("/queue", response_class=HTMLResponse, include_in_schema=False)
    def queue(notice: str = ""): return ui.queue_page(store, notice=notice)
    @app.get("/qa", response_class=HTMLResponse, include_in_schema=False)
    def qa(): return ui.qa_page(store)
    @app.get("/settings", response_class=HTMLResponse, include_in_schema=False)
    def settings():
        try: health = get_engine(cfg.get("engine", "mock"), cfg).health()
        except Exception as e: health = {"ok": False, "detail": str(e)}
        return ui.settings_page(store, health)
    @app.get("/duplicates", response_class=HTMLResponse, include_in_schema=False)
    def duplicates(project: int = None):
        assets = store.q("SELECT * FROM assets WHERE (? IS NULL OR project_id=?)", (project, project))
        return ui.duplicates_page(store, cpu_tools.duplicate_groups(assets), project)
    @app.get("/thumb/{asset_id}", include_in_schema=False)
    def thumb(asset_id: int):
        a = store.one("SELECT source_path,sha256 FROM assets WHERE id=?", (asset_id,))
        if not a: return Response(status_code=404)
        cache = store.data / "thumbs"; cache.mkdir(exist_ok=True)
        p = cache / f"{a['sha256'][:20]}.jpg"
        if not p.exists():
            try:
                im = Image.open(a["source_path"]).convert("RGB"); im.thumbnail((480, 320), Image.LANCZOS)
            except (FileNotFoundError, OSError):
                return Response(status_code=404)  # source file moved/deleted: clean 404, never a 500
            im.save(p, "JPEG", quality=82)
        return FileResponse(p)
    @app.get("/llms.txt", include_in_schema=False)
    def llms():
        p = Path(__file__).parent.parent / "llms.txt"
        return Response(p.read_text() if p.exists() else "AI Local Tools: see /api/docs", media_type="text/plain")
    return app

def main():
    import uvicorn
    cfg = load_config()
    uvicorn.run(create_app(cfg), host=cfg["host"], port=int(cfg["port"]), log_level="info")

if __name__ == "__main__":
    main()
