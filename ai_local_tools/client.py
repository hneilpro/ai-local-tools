"""Tiny HTTP client shared by the CLI and MCP server. One implementation
of every feature: the API."""
import http.cookiejar, json, os, urllib.request

class Client:
    def __init__(self, base=None, token=None):
        self.base = (base or os.environ.get("AI_LOCAL_TOOLS_URL", "http://127.0.0.1:8912")).rstrip("/")
        self.token = token or os.environ.get("AI_LOCAL_TOOLS_TOKEN", "")
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
        self._csrf = ""
    def _ensure_csrf(self):
        if not self._csrf and not self.token:
            self.opener.open(self.base + "/api/v1/health", timeout=10).read()
            self._csrf = next((c.value for c in self.jar if c.name == "alt_csrf"), "")
    def call(self, method, path, data=None, headers=None):
        if method == "POST": self._ensure_csrf()
        h = {"Content-Type": "application/json", **(headers or {})}
        if self.token: h["X-API-Token"] = self.token
        if self._csrf: h["X-CSRF"] = self._csrf
        req = urllib.request.Request(self.base + path, method=method, headers=h,
            data=json.dumps(data).encode() if data is not None else (b"{}" if method == "POST" else None))
        try:
            with self.opener.open(req, timeout=120) as r:
                body = r.read()
                return json.loads(body) if body else {}
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"{method} {path} -> {e.code}: {e.read().decode(errors='replace')[:500]}")
    def get(self, p): return self.call("GET", p)
    def post(self, p, d=None, **kw): return self.call("POST", p, d or {}, **kw)
