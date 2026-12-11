#!/usr/bin/env python3
"""Fail-closed public-repo scan. Run by the pre-commit hook and CI.

Fails on: tracked media/weights/databases/local config, credential-shaped
strings, private keys, emails, Windows drive paths and home paths in
tracked text, and anything under data/. Placeholders such as
<workspace> and example.com are the only way to write examples.
"""
import re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MEDIA = {".png",".jpg",".jpeg",".webp",".gif",".bmp",".tif",".tiff",".mp4",".mov",".mkv",
         ".safetensors",".onnx",".pt",".pth",".bin",".gguf",".db",".sqlite",".sqlite3",".log"}
PATTERNS = [
    ("private key", re.compile(r"BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY")),
    ("github token", re.compile(r"\b(ghp|gho|github_pat)_[A-Za-z0-9_]{16,}")),
    ("api key shape", re.compile(r"\b(sk|hf|AKIA)[-_A-Za-z0-9]{16,}")),
    ("assigned secret", re.compile(r"(?i)(password|secret|token|api[_-]?key)\s*[:=]\s*['\"][^'\"]{8,}['\"]")),
    ("email address", re.compile(r"[A-Za-z0-9._%+-]+@(?!example\.com)[A-Za-z0-9.-]+\.[A-Za-z]{2,}")),
    ("windows drive path", re.compile(r"\b[A-Za-z]:\\")),
    ("home path", re.compile(r"(/home/[a-z]|/Users/[A-Za-z]|C:/Users)")),
    ("bearer token", re.compile(r"(?i)bearer\s+[A-Za-z0-9._-]{16,}")),
]
SKIP = {"scripts/security_scan.py"}  # the patterns themselves

def tracked():
    out = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"],
                         cwd=ROOT, capture_output=True, text=True).stdout
    return [l for l in out.splitlines() if l]

def scan(files=None):
    problems = []
    for rel in files if files is not None else tracked():
        p = ROOT / rel
        if rel.startswith("data/") or "/data/" in rel: problems.append(f"{rel}: data/ must never be tracked")
        if p.suffix.lower() in MEDIA: problems.append(f"{rel}: media/weights/db files must never be tracked")
        if rel.endswith(("config.local.json", ".env")): problems.append(f"{rel}: local config must never be tracked")
        if rel in SKIP or not p.is_file() or p.stat().st_size > 2_000_000: continue
        try: text = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError): problems.append(f"{rel}: binary file in a text-only repo"); continue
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
