"""CPU smoke test: prove the lane end to end before spending GPU quota.

Run this exact file locally first, then as a CPU kernel. It reports
the environment, writes a summary plus a DONE marker into the working
directory, and exits. Five minutes here saves a wasted long run.
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import sys
import time
from pathlib import Path

START = time.monotonic()
SELF_DEADLINE_SECONDS = 20 * 60  # hard stop, well under any session cap
WORKING = Path(os.environ.get("KAGGLE_WORKING_DIR", "/kaggle/working"))
CONFIG = {"job": "cpu_smoke_test", "seed": 1234}


def main() -> int:
    print("config:", json.dumps(CONFIG, sort_keys=True), flush=True)
    WORKING.mkdir(parents=True, exist_ok=True)
    disk = shutil.disk_usage(WORKING)
    summary = {
        "config": CONFIG,
        "python": sys.version,
        "platform": platform.platform(),
        "cpu_count": os.cpu_count(),
        "working_dir": str(WORKING),
        "working_free_gb": round(disk.free / 1e9, 2),
        "input_listing": sorted(os.listdir("/kaggle/input"))
        if Path("/kaggle/input").is_dir()
        else [],
        "elapsed_seconds": round(time.monotonic() - START, 3),
        "within_self_deadline": time.monotonic() - START < SELF_DEADLINE_SECONDS,
    }
    (WORKING / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    (WORKING / "DONE").write_text("cpu_smoke_test finished clean\n")
    print(json.dumps(summary, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
