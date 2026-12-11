"""PLACEHOLDER — the one consolidated, parameterized Kaggle kernel.

This file is the seam, not the kernel. The live-tested consolidated
kernel (one script, recipe chosen by manifest, instead of one-off
notebooks) drops in here, replacing this whole file, and only then may
the engine dispatch: ``TEMPLATE_PLACEHOLDER = True`` below makes
``ai_local_tools.kaggle.engine`` refuse every dispatch plainly, with
nothing uploaded, for as long as this placeholder is what is on disk.
A local, uncommitted kernel can also be pointed at with the
``kaggle_kernel_template`` config key while it is being proven.

Contract the real kernel must keep (docs/kaggle.md):

- Inputs arrive as an explicit allowlist: ``manifest.json`` plus the
  listed frames, named ``frame-0001.<ext>`` and so on. The manifest
  carries ``recipe``, upload-safe ``params`` (no local paths, no
  credentials, ever), and per frame ``name``, ``sha256`` and the
  expected ``output`` name. Verify each input hash before use.
- Only recipes the engine calls eligible may run (today:
  faithful-enhance and upscale, SeedVR2 INT8). A new recipe mode lands
  here together with its live-test evidence, never ahead of it.
- A hard self-deadline well under the session cap, a checkpoint after
  each frame, pinned dependencies and seeds, config printed first
  (scrubbed), FP16/INT8 only on the T4, safetensors over pickle.
- Outputs: one PNG per frame under the working directory using the
  manifest's ``output`` names, a ``result.json`` listing every output
  with its sha256, and a DONE or PARTIAL marker. No partial success
  is reported as done; the engine hash-verifies every frame.
- Batch only: run, write outputs, end. Nothing that waits for
  requests, and no credentials of any kind in the script.
"""

from __future__ import annotations

TEMPLATE_PLACEHOLDER = True
SELF_DEADLINE_SECONDS = 60  # a placeholder has nothing to wait for


def main() -> int:
    print("consolidated Kaggle kernel not dropped in yet; see docs/kaggle.md")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
