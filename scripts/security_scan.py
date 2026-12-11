#!/usr/bin/env python3
"""Fail-closed public-repo scan. Run by the pre-commit hook and CI.

Fails on: tracked media/weights/databases/archives/keys/local config,
credential-shaped strings (code, JSON, and .env style), private keys,
emails, private IPs, Windows/UNC/home paths in tracked text, oversized
or binary files, and anything under data/. Placeholders such as
<workspace>, $TOKEN, and example.com are the only way to write examples.
This is a tripwire, not proof: keep GitHub push protection on as well.
"""
import re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MEDIA = {".png",".jpg",".jpeg",".webp",".gif",".bmp",".tif",".tiff",".svg",".ico",
         ".heic",".heif",".avif",".psd",".raw",".dng",".mp4",".mov",".mkv",".avi",
         ".webm",".wav",".mp3",".flac",".ogg",".safetensors",".onnx",".pt",".pth",
         ".ckpt",".bin",".gguf",".db",".db-wal",".db-shm",".sqlite",".sqlite3",
         ".log",".zip",".tar",".gz",".bz2",".xz",".7z",".rar",".pem",".key",
         ".p12",".pfx",".bak",".exe",".dll",".so",".dylib",".pyc"}
# Secret values in the three shapes that actually leak: quoted (code/JSON),
# .env (KEY=value), YAML (key: value). Placeholders ($VAR, <x>, {x}, ...)
# and code expressions are not values.
_KEY = (r"(password|passwd|secret|api[_-]?token|access[_-]?token|auth[_-]?token|"
        r"token|api[_-]?key|client[_-]?secret|aws_secret_access_key|private[_-]?key)")
PATTERNS = [
    ("private key", re.compile(r"BEGIN (RSA |EC |OPENSSH |PGP |DSA )?PRIVATE KEY")),
    ("github token", re.compile(r"\b(ghp|gho|ghu|ghs|ghr|github_pat)_[A-Za-z0-9_]{16,}")),
    ("api key shape", re.compile(r"\b(sk|hf|AKIA|ASIA|AIza|xox[baprs])[-_A-Za-z0-9]{16,}")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b")),
    ("assigned secret", re.compile(r"(?i)[\"']?" + _KEY + r"[\"']?\s*[:=]\s*['\"](?![<$*{]|\.\.\.)[^'\"\s]{8,}['\"]")),
    ("env secret", re.compile(r"(?im)^\s*(?:export\s+)?[A-Z0-9_]*" + _KEY + r"[A-Z0-9_]*=(?![<$*{\s]|\.\.\.)\S{8,}\s*$")),
    ("yaml secret", re.compile(r"(?im)^\s*" + _KEY + r"\s*:\s+(?![<$*{\"']|\.\.\.)[A-Za-z0-9/+_.\-]{12,}\s*$")),
    ("email address", re.compile(r"[A-Za-z0-9._%+-]+@(?!example\.com|users\.noreply\.github\.com)[A-Za-z0-9.-]+\.[A-Za-z]{2,}")),
    ("windows drive path", re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[\\/]")),
    ("unc path", re.compile(r"\\\\[A-Za-z0-9._-]+\\")),
    ("home path", re.compile(r"(/home/[a-z]|/Users/[A-Za-z]|C:/Users|/mnt/[a-z]/Users)")),
    ("private ip", re.compile(r"\b(192\.168\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3}|172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})\b")),
    ("bearer token", re.compile(r"(?i)bearer\s+(?![<$*{])[A-Za-z0-9._-]{16,}")),
    ("url credentials", re.compile(r"://[A-Za-z0-9._%+-]+:(?![<$*{])[^@\s/]{4,}@")),
]
SKIP = {"scripts/security_scan.py"}  # the patterns themselves
MAX_BYTES = 2_000_000

def tracked():
    out = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"],
                         cwd=ROOT, capture_output=True, text=True, check=True).stdout
    return [l for l in out.splitlines() if l]

def _bad_name(rel):
    p = Path(rel); name = p.name.lower()
    if rel.startswith("data/") or "/data/" in rel: return "data/ must never be tracked"
    if any(s in MEDIA for s in (x.lower() for x in p.suffixes)) or p.suffix.lower() in MEDIA:
        return "media/weights/db/archive/key files must never be tracked"
    if name == "config.local.json" or name == ".env" or name.startswith(".env.") \
            or name.endswith(".env") or name in ("id_rsa", "id_ed25519", "id_ecdsa", ".netrc", "credentials"):
        return "local config/credentials must never be tracked"
    return None

def _index():
    out = subprocess.run(["git", "ls-files", "-s"], cwd=ROOT, capture_output=True, text=True).stdout
    return {l.split("\t", 1)[1]: l.split(" ", 1)[0] for l in out.splitlines() if "\t" in l}

def scan(files=None):
    problems, staged = [], _index()
    for rel in files if files is not None else tracked():
        p = ROOT / rel
        bad = _bad_name(rel)
        if bad: problems.append(f"{rel}: {bad}")
        if rel in SKIP: continue
        if staged.get(rel) == "120000":
            problems.append(f"{rel}: symlink in a text-only repo"); continue
        if rel in staged:
            # Scan what will actually be committed, not the worktree: stage a
            # secret, clean the file, and a worktree scan waves it through.
            raw = subprocess.run(["git", "show", f":{rel}"], cwd=ROOT, capture_output=True).stdout
        elif p.is_symlink():
            problems.append(f"{rel}: symlink in a text-only repo"); continue
        elif p.is_file():
            raw = p.read_bytes()
        else:
            continue
        if len(raw) > MAX_BYTES:
            problems.append(f"{rel}: oversized file ({len(raw)} bytes); text-only repo, refusing to skip it")
            continue
        try: text = raw.decode("utf-8")
        except UnicodeDecodeError: problems.append(f"{rel}: binary file in a text-only repo"); continue
        if "\x00" in text: problems.append(f"{rel}: binary file in a text-only repo"); continue
        for name, rx in PATTERNS:
            for m in rx.finditer(text):
                line = text[:m.start()].count("\n") + 1
                problems.append(f"{rel}:{line}: {name} (value withheld)")
    return problems

if __name__ == "__main__":
    found = scan(sys.argv[1:] or None)
    if found:
        print("SECURITY SCAN FAILED — nothing was committed:\n" + "\n".join(found)); sys.exit(1)
    print("security scan clean: no media, data, secrets, emails, or local paths")
