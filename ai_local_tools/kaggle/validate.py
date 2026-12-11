"""Pre-push validator: the rules, enforced in code instead of remembered.

A job script is checked before anything is uploaded:

- secrets (tokens, keys, passwords) -- hard error, value never echoed
- serving / tunnel / keep-alive patterns -- hard error; Kaggle's
  Acceptable Use Policy bans server farming, and a batch job runs,
  writes outputs, and ends
- accelerator mismatches (e.g. BF16 or FlashAttention-2 on a T4,
  which supports neither) -- warning
- missing self-deadline, writes outside /kaggle/working, implausible
  output size -- error or warning as noted

This is a static tripwire, not a proof. It catches the obvious and the
accidental; it does not replace reading the job. See docs/kaggle.md.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

MAX_SCRIPT_BYTES = 1_000_000
WORKING_GB = 20

# (code, pattern). Patterns are written so this file itself contains no
# string that matches them; the engine reuses this table before any dispatch.
SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("kaggle-token", re.compile(r"KGAT_[A-Za-z0-9_-]{16,}")),
    ("github-token", re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}")),
    ("github-fine-grained-token", re.compile(r"github_pat_[A-Za-z0-9_]{20,}")),
    ("aws-access-key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("private-key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |)PRIVATE KEY-----")),
    ("bearer-value", re.compile(r"[Bb]earer\s+[A-Za-z0-9._~+/-]{16,}={0,2}")),
    ("openai-style-key", re.compile(r"sk-[A-Za-z0-9_-]{20,}")),
    (
        "hardcoded-credential",
        re.compile(
            r"(?i)\b(password|passwd|api[_-]?key|access[_-]?token|auth[_-]?token|secret)"
            r"\s*[:=]\s*['\"][^'\"\s]{8,}['\"]"
        ),
    ),
)

# Anything whose purpose is an endpoint waiting for requests, a tunnel
# into a notebook, a live terminal, or staying alive to hold quota.
SERVING_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("tunnel", re.compile(r"(?i)\b(ngrok|cloudflared|localtunnel|bore\.pub|trycloudflare)\b")),
    ("web-server", re.compile(r"(?i)\b(uvicorn|gunicorn|hypercorn)\b")),
    ("flask-serve", re.compile(r"\bapp\.run\s*\(")),
    ("http-server", re.compile(r"\bhttp\.server\b|\bHTTPServer\s*\(|\bserve_forever\s*\(")),
    ("model-server", re.compile(r"(?i)\bollama\s+serve\b|\bvllm\.entrypoints\b|\bllama[_-]?server\b")),
    ("socket-listen", re.compile(r"\.bind\s*\(\s*\(.*\)\s*\)\s*\n?.*\.listen\s*\(", re.S)),
    ("remote-shell", re.compile(r"(?i)\b(ttyd|gotty|wetty|reverse[_ -]?shell)\b")),
    ("keep-alive", re.compile(r"(?i)keep[_ -]?alive|prevent[_ -]?(idle|timeout|disconnect)")),
)

# T4 is Turing: FP16 tensor cores, no BF16/TF32/FP8, no FlashAttention-2.
T4_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("bf16-on-t4", re.compile(r"\bbfloat16\b|\bbf16\s*=\s*True\b")),
    ("flash-attention-2-on-t4", re.compile(r"flash_attention_2|flash_attn\b")),
    ("tf32-on-t4", re.compile(r"\ballow_tf32\s*=\s*True\b|\btf32\s*=\s*True\b")),
    ("fp8-on-t4", re.compile(r"\bfloat8_(e4m3|e5m2)\w*\b")),
)

# Community artifacts are code. Pickle-family loads and remote code
# execution do not ride along in a job; safetensors is the default.
UNSAFE_LOAD_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("pickle-load", re.compile(r"\bpickle\.(load|loads)\s*\(|\bdill\.(load|loads)\s*\(|\bcloudpickle\.loads?\s*\(")),
    ("trust-remote-code", re.compile(r"trust_remote_code\s*=\s*True")),
    ("unsafe-yaml", re.compile(r"\byaml\.load\s*\((?![^)]*SafeLoader)")),
    ("shell-true", re.compile(r"shell\s*=\s*True")),
)

_DEADLINE_RE = re.compile(r"(?i)self[_-]?deadline|deadline\s*=")
# open("/some/abs/path", "w") and friends, plus pathlib write calls on
# absolute paths. /kaggle/working is the only saved disk; /kaggle/input
# is read-only.
_ABS_WRITE_RE = re.compile(
    r"""(?:open|Path)\s*\(\s*['"](/[^'"]*)['"]\s*(?:,\s*['"]([rwax+bt]*)['"])?"""
)
_WHILE_TRUE_RE = re.compile(r"^\s*while\s+True\s*:", re.M)


@dataclass(frozen=True)
class Issue:
    severity: str  # "error" | "warning"
    code: str
    message: str
    line: int | None = None

    def __str__(self) -> str:
        where = f"line {self.line}: " if self.line else ""
        return f"[{self.severity}] {where}{self.code}: {self.message}"


def _line_of(text: str, index: int) -> int:
    return text.count("\n", 0, index) + 1


def scan_secrets(text: str) -> list[Issue]:
    """Secret patterns only. The matched value is never included."""
    issues = []
    for code, pattern in SECRET_PATTERNS:
        for match in pattern.finditer(text):
            issues.append(
                Issue(
                    "error",
                    code,
                    "possible secret in source (value withheld); "
                    "credentials come from the environment at runtime, never files",
                    _line_of(text, match.start()),
                )
            )
    return issues


def validate_job(script: str, config: dict | None = None) -> list[Issue]:
    """Check one job script plus its config dict. Empty list means clean."""
    config = config or {}
    accelerator = str(config.get("accelerator", "cpu")).lower()
    issues: list[Issue] = []


    if len(script.encode("utf-8")) > MAX_SCRIPT_BYTES:
        issues.append(
            Issue("error", "script-too-large", "script exceeds 1 MB; data belongs in a dataset")
        )

    estimated_gb = config.get("estimated_output_gb")
    if isinstance(estimated_gb, (int, float)) and estimated_gb > WORKING_GB:
        issues.append(
            Issue(
                "error",
                "output-too-large",
                f"estimated output {estimated_gb} GB exceeds the {WORKING_GB} GB "
                "/kaggle/working limit",
            )
        )

    issues += scan_secrets(script)

    for code, pattern in SERVING_PATTERNS:
        for match in pattern.finditer(script):
            issues.append(
                Issue(
                    "error",
                    code,
                    "serving/tunnel/keep-alive pattern; this lane is batch only "
                    "(run, write outputs, end) -- see docs/kaggle.md hard lines",
                    _line_of(script, match.start()),
                )
            )

    for code, pattern in UNSAFE_LOAD_PATTERNS:
        for match in pattern.finditer(script):
            issues.append(
                Issue(
                    "error",
                    code,
                    "unsafe loading/execution; safetensors over pickle, no "
                    "remote code, no shell strings -- see docs/kaggle.md",
                    _line_of(script, match.start()),
                )
            )

    if _WHILE_TRUE_RE.search(script):
        issues.append(
            Issue(
                "warning",
                "unbounded-loop",
                "'while True' in a batch job; loop against the self-deadline instead",
                _line_of(script, _WHILE_TRUE_RE.search(script).start()),
            )
        )

    if accelerator == "gpu":
        for code, pattern in T4_PATTERNS:
            for match in pattern.finditer(script):
                issues.append(
                    Issue(
                        "warning",
                        code,
                        "unsupported on the T4 (Turing): use FP16 and SDPA/eager attention",
                        _line_of(script, match.start()),
                    )
                )

    if not _DEADLINE_RE.search(script):
        issues.append(
            Issue(
                "error",
                "missing-self-deadline",
                "no self-deadline found; a job must stop, save, and exit clean "
                "well under the session cap so outputs commit instead of being killed",
            )
        )

    for match in _ABS_WRITE_RE.finditer(script):
        path, mode = match.group(1), match.group(2) or ""
        writing = any(flag in mode for flag in "wax+")
        if path.startswith("/kaggle/input") and writing:
            issues.append(
                Issue("error", "write-to-input", "/kaggle/input is read-only",
                      _line_of(script, match.start()))
            )
        elif writing and not path.startswith("/kaggle/working"):
            issues.append(
                Issue(
                    "warning",
                    "write-outside-working",
                    f"writes to {path!r}; only /kaggle/working survives the session",
                    _line_of(script, match.start()),
                )
            )

    return issues


def validate_path(script_path: str | Path, config: dict | None = None) -> list[Issue]:
    return validate_job(Path(script_path).read_text(encoding="utf-8"), config)


def errors(issues: list[Issue]) -> list[Issue]:
    return [issue for issue in issues if issue.severity == "error"]


# --- Uploads: explicit allowlist only ------------------------------------
# Folder-upload tooling in the wild ships .env files, hidden files,
# symlink targets, and .git history without asking. So an upload here
# is a named list of files, verified against the folder before anything
# moves: nothing hidden, no symlinks, no traversal, nothing extra.

_FORBIDDEN_NAMES = {".git", ".env", ".kaggle", "kaggle.json", "access_token"}
_FORBIDDEN_SUFFIXES = {".pem", ".key", ".p12", ".pfx", ".token"}


def check_upload_files(root: str | Path, allowlist: list[str]) -> list[Issue]:
    """Verify a staged upload folder contains exactly the allowlist."""
    root = Path(root)
    issues: list[Issue] = []
    allowed = set()
    for name in allowlist:
        parts = Path(name).parts
        if Path(name).is_absolute() or ".." in parts or not parts:
            issues.append(Issue("error", "path-traversal",
                                f"allowlist entry escapes the folder: {name!r}"))
            continue
        allowed.add(Path(name).as_posix())

    seen = set()
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        posix = relative.as_posix()
        if path.is_symlink():
            issues.append(Issue("error", "symlink-upload",
                                f"symlinks never upload: {posix}"))
            continue
        if any(part.startswith(".") for part in relative.parts):
            issues.append(Issue("error", "hidden-upload",
                                f"hidden files/dirs never upload: {posix}"))
            continue
        if not path.is_file():
            continue
        seen.add(posix)
        if path.name in _FORBIDDEN_NAMES or path.suffix in _FORBIDDEN_SUFFIXES:
            issues.append(Issue("error", "forbidden-upload",
                                f"credential-shaped file in upload folder: {posix}"))
        elif posix not in allowed:
            issues.append(Issue("error", "not-allowlisted",
                                f"file not on the explicit allowlist: {posix}"))
    for missing in sorted(allowed - seen):
        issues.append(Issue("error", "allowlist-missing",
                            f"allowlisted file not present: {missing}"))
    return issues


def check_kernel_metadata(metadata: dict, allow_internet: bool = False) -> list[Issue]:
    """Private-by-accident gate, outbound half.

    ``is_private`` must be explicitly true -- absent is not good enough,
    defaults change. Internet must be explicitly false unless the job
    justified it and the caller says so here. The inbound half is
    ``client.require_private`` on the read-back after create/push.
    """
    issues: list[Issue] = []
    if metadata.get("is_private") is not True:
        issues.append(Issue("error", "not-explicitly-private",
                            "is_private must be explicitly true; never make "
                            "something public to fix an error"))
    if metadata.get("enable_internet") is not False and not allow_internet:
        issues.append(Issue("error", "internet-not-off",
                            "enable_internet defaults false and stays false "
                            "unless the job justifies it in writing"))
    code_file = str(metadata.get("code_file", ""))
    if Path(code_file).name != code_file or not code_file.endswith(".py"):
        issues.append(Issue("error", "code-file-traversal",
                            f"code_file must be a plain .py filename: {code_file!r}"))
    return issues
