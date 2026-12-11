"""GPU batch template: checkpoint/resume, self-deadline, DONE marker.

Stdlib-only skeleton on purpose -- read it, then put real work in
``run_unit`` with pinned dependencies. Hardware facts that shape the
real job (see docs/kaggle.md):

- 2x T4, 16 GB per card, no NVLink: 2x16 GB is not 32 GB. Fit one
  card, split deliberately, or run one independent experiment per card.
- Turing: FP16 tensor cores only. Newer reduced-precision modes and
  Ampere-era attention kernels are unsupported; use FP16 (watch for
  overflow in models trained otherwise) or quantization, and SDPA or
  eager attention.
- 4 CPU cores: dataloading is often the real bottleneck. Pre-encode
  data into a private dataset instead of augmenting on the fly.
- /kaggle/working (20 GB) is the only saved disk. Save adapters and
  metrics, not full optimizer states for every epoch.

The shape that matters: small resumable units, a checkpoint after each,
a hard self-deadline that leaves save time, and a DONE marker so a
pulled output folder says for itself whether the run finished.
"""

from __future__ import annotations

import json
import os
import random
import subprocess
import time
from pathlib import Path

START = time.monotonic()
# Stop starting new units after this; always leave time to save and
# exit clean so outputs commit instead of being killed at the cap.
SELF_DEADLINE_SECONDS = 10.5 * 3600
WORKING = Path(os.environ.get("KAGGLE_WORKING_DIR", "/kaggle/working"))
# A previous run's output, attached as an input, is how resume works.
RESUME_FROM = os.environ.get("RESUME_FROM", "")
CONFIG = {
    "job": "gpu_batch",
    "seed": 1234,
    "total_units": 100,
    "precision": "fp16",
    # Pin every real dependency here and install exactly these, e.g.
    # "pinned_packages": ["some-lib==1.2.3"],
    "pinned_packages": [],
}


def load_checkpoint() -> dict:
    for candidate in (WORKING / "checkpoint.json", Path(RESUME_FROM) / "checkpoint.json"):
        if RESUME_FROM or candidate.parent == WORKING:
            if candidate.is_file():
                state = json.loads(candidate.read_text())
                print(f"resuming from {candidate}: unit {state['next_unit']}", flush=True)
                return state
    return {"next_unit": 0, "results": []}


def save_checkpoint(state: dict) -> None:
    # Write-then-rename: a kill mid-write must not corrupt the checkpoint.
    tmp = WORKING / "checkpoint.json.tmp"
    tmp.write_text(json.dumps(state, indent=2) + "\n")
    tmp.replace(WORKING / "checkpoint.json")


def run_unit(unit: int) -> dict:
    """One resumable chunk of real work. Replace the body, keep the shape."""
    return {"unit": unit, "note": "placeholder -- put the real step here"}


def main() -> int:
    random.seed(CONFIG["seed"])
    print("config:", json.dumps(CONFIG, sort_keys=True), flush=True)
    try:
        print(subprocess.run(["nvidia-smi"], capture_output=True, text=True,
                             timeout=30).stdout, flush=True)
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"nvidia-smi unavailable ({exc}); CPU or local run?", flush=True)

    WORKING.mkdir(parents=True, exist_ok=True)
    state = load_checkpoint()
    deadline = START + SELF_DEADLINE_SECONDS
    while state["next_unit"] < CONFIG["total_units"] and time.monotonic() < deadline:
        unit = state["next_unit"]
        state["results"].append(run_unit(unit))
        state["next_unit"] = unit + 1
        save_checkpoint(state)
        print(f"unit {unit} done, elapsed {time.monotonic() - START:.0f}s", flush=True)

    finished = state["next_unit"] >= CONFIG["total_units"]
    summary = {
        "config": CONFIG,
        "finished": finished,
        "units_done": state["next_unit"],
        "elapsed_seconds": round(time.monotonic() - START, 1),
    }
    (WORKING / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    marker = "DONE" if finished else "PARTIAL"
    (WORKING / marker).write_text(
        f"{marker}: {state['next_unit']}/{CONFIG['total_units']} units; "
        "re-run with this output attached to resume\n"
    )
    print(json.dumps(summary, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
