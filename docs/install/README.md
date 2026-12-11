# Install (later step, not done in v1 build)
1. Copy this repo to the custom-tools home (see DECISIONS 0003); create `.venv`, install requirements.
2. `data/config.local.json` from the example: real output folder, allowed roots, engine stays `mock` until the spike passes.
3. Check port 8912 is free; if taken, next free in the custom-tools block, config only.
4. Run `scripts/spike_local_gpu.py --dry-run`, then one frame when the GPU is free. Record results in TIMELINE.md before switching engine to `local`.
5. Add the panel row and site tile from the snippets beside this file. On-demand only: no autostart, no service. Start opens nothing; Open goes to a new tab.
6. Trial: one random-media batch + one game scene, owner verdict before any whole-library run.
