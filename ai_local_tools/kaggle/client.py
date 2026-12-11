"""Talking to Kaggle: reviewed stdlib helpers, injected auth, no CLI.

STATUS: UNTESTED LIVE through this package, and deliberately
incomplete. The quota endpoint, field names, and duration encoding
were confirmed from the official SDK/CLI source, and the pure
parsing/gating logic is unit tested -- but no authenticated call has
been made through this code yet, and no label here claims otherwise.
Kernel push/poll/pull reach the engine only as a reviewed transport
injected at runtime (engine.py); the stubs below are the default.

Why so small (see docs/kaggle.md for the review behind this):

- A Kaggle personal API token is effectively full-account: long-lived,
  no read-only scope, no expiry. It is treated like a password.
- The official CLI therefore stays UNAUTHENTICATED, permanently. As of
  the version reviewed, importing it auto-authenticates by POSTing the
  raw token in a JSON body, a generic ``VERBOSE=1`` in the environment
  prints full Authorization headers and bodies, one subcommand writes
  a live API key into a cwd ``.env``, and folder uploads ship hidden
  files and symlink targets without a confirmation listing. None of
  that is a credential path this package will wrap.
- So there is no token in an environment variable, a config folder, a
  ``.env``, or a CI secret anywhere in this design. Authenticated
  calls take an *auth injector*: a callable supplied by the operator's
  secret store that adds authentication to a prepared request (for
  example a surrogate header swapped for the real credential outside
  this process). This code never reads, holds, logs, or stores a raw
  token, and it has no way to ask for one.
- Kernel push/poll/pull are NOT implemented here. Each needs its own
  reviewed helper (allowlisted uploads, transfer-host decisions,
  private read-back) rather than a wrapper around the authenticated
  CLI. A smaller honest core beats a fake complete one; the stubs
  below say exactly that instead of pretending.
"""

from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlparse

from .quota import QuotaSnapshot, parse_quota_response
from .validate import SECRET_PATTERNS

# The operator's secret store supplies this; it mutates the request to
# add authentication. This package ships no implementation of it.
AuthInjector = Callable[[urllib.request.Request], None]

ALLOWED_HOSTS = frozenset({"api.kaggle.com"})
QUOTA_URL = (
    "https://api.kaggle.com/v1/kernels.KernelsApiService/"
    "GetAcceleratorQuotaStatistics"
)
MAX_RESPONSE_BYTES = 1_000_000
MAX_ERROR_BYTES = 8_192


class ClientError(RuntimeError):
    pass


class NotYetReviewed(ClientError):
    """A live path that does not exist until its helper is reviewed."""


def scrub(text: str) -> str:
    """Replace secret-shaped strings before anything is printed.

    Server error bodies can echo request details; nothing leaves this
    module unscrubbed.
    """
    for code, pattern in SECRET_PATTERNS:
        text = pattern.sub(f"[scrubbed:{code}]", text)
    return text


def _check_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED_HOSTS:
        raise ClientError(f"host not allowlisted: {parsed.hostname!r}")


class _RefuseRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D102
        raise ClientError(f"refusing redirect ({code}) away from the allowlisted host")


def _post_json(url: str, body: dict, auth: AuthInjector, timeout: float = 30.0) -> dict:
    _check_url(url)
    if auth is None:
        raise ClientError(
            "no auth injector supplied. Authentication comes from the "
            "operator's secret store as a callable; this code never reads "
            "a raw token from the environment or a file. See docs/kaggle.md."
        )
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "User-Agent": "ai-local-tools/0.1.0",
        },
    )
    auth(request)  # the only place authentication enters, from outside
    opener = urllib.request.build_opener(_RefuseRedirects)
    try:
        with opener.open(request, timeout=timeout) as response:
            _check_url(response.geturl())  # final origin, not just the first
            raw = response.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        detail = scrub(exc.read(MAX_ERROR_BYTES).decode("utf-8", "replace"))
        raise ClientError(f"Kaggle API returned HTTP {exc.code}: {detail[:300]}") from None
    except urllib.error.URLError as exc:
        raise ClientError(f"Kaggle API unreachable: {scrub(str(exc.reason))}") from None
    if len(raw) > MAX_RESPONSE_BYTES:
        raise ClientError("Kaggle API response exceeded the size cap; refusing it")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ClientError("Kaggle API returned non-JSON") from None
    if not isinstance(payload, dict):
        raise ClientError("Kaggle API returned a non-object response")
    # The API can return HTTP 200 with an error body; that is an error.
    if isinstance(payload.get("code"), int) and payload["code"] >= 400:
        message = scrub(str(payload.get("message", "")))[:300]
        raise ClientError(f"Kaggle API error {payload['code']}: {message}")
    return payload


def fetch_quota(auth: AuthInjector, timeout: float = 30.0) -> QuotaSnapshot:
    """Live quota snapshot. Read-only; spends no quota. UNTESTED LIVE."""
    return parse_quota_response(_post_json(QUOTA_URL, {}, auth, timeout))


def require_private(payload: dict, what: str = "resource") -> None:
    """Private-by-accident gate for read-back verification.

    Explicit ``is_private: true`` going up is half the rule; the other
    half is reading visibility back after a create/push and refusing
    to call the job done if the platform says anything else. Accepts
    the field spellings the API and metadata files use; a missing field
    is a failure, not an assumption.
    """
    for key in ("isPrivate", "is_private", "private"):
        if key in payload:
            if payload[key] is True:
                return
            raise ClientError(
                f"{what} read back as NOT private ({key}={payload[key]!r}); "
                "stop, make it private or delete it, and inspect its logs/outputs"
            )
    raise ClientError(f"{what} read-back carried no visibility field; unverified is not private")


# --- Not yet implemented, on purpose ------------------------------------
# Each of these gets built as its own reviewed stdlib helper when a real
# job needs it, with: explicit upload allowlists (validate.py), a
# deliberate transfer-host allowlist (upload/download URLs are
# server-named storage hosts, not api.kaggle.com -- that decision is
# made in the open, not inherited from a redirect), timeouts, bounded
# reads, scrubbed output, and require_private() on the read-back.
# Wrapping the authenticated CLI is not an acceptable shortcut.

_PENDING = (
    "not implemented: this live path waits for its own reviewed stdlib "
    "helper with injected auth. The official CLI stays unauthenticated "
    "and is never given the token. See docs/kaggle.md."
)


def push_kernel(*args, **kwargs):
    raise NotYetReviewed(f"push_kernel {_PENDING}")


def kernel_status(*args, **kwargs):
    raise NotYetReviewed(f"kernel_status {_PENDING}")


def pull_output(*args, **kwargs):
    raise NotYetReviewed(f"pull_output {_PENDING}")


# --- Downloads: hash, inspect, then extract -----------------------------
# Outputs coming back are untrusted until inspected. No blind unzip:
# record the hash, list the entries, refuse traversal/symlinks/bombs,
# extract into a fresh folder.


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def inspect_zip(path: str | Path, max_total_bytes: int = 25_000_000_000) -> list[str]:
    """Entry names of a zip, or ClientError if it is not safe to extract."""
    names: list[str] = []
    total = 0
    with zipfile.ZipFile(path) as archive:
        for info in archive.infolist():
            name = info.filename
            parts = Path(name).parts
            if name.startswith(("/", "\\")) or ".." in parts:
                raise ClientError(f"archive entry escapes the destination: {name!r}")
            if (info.external_attr >> 16) & 0o170000 == 0o120000:
                raise ClientError(f"archive entry is a symlink: {name!r}")
            total += info.file_size
            if total > max_total_bytes:
                raise ClientError("archive expands past the size cap; refusing it")
            names.append(name)
    return names


def safe_extract_zip(path: str | Path, destination: str | Path) -> list[str]:
    """Hash-then-inspect-then-extract. Returns the extracted names;
    the caller records sha256_file(path) alongside them."""
    names = inspect_zip(path)
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path) as archive:
        archive.extractall(destination)
    return names
