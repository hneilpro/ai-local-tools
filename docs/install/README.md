# Install — done on the owner's 4090 PC, 2026-12-11 (DECISIONS 0017)

The app is installed and verified on the target machine. This file is the record of how, so any AI can maintain, move, or reinstall it identically.

## Where

- Install folder: `AI-Workspace\Programs\CustomTools\AILocalTools` (layout-relative — the owner's custom-tools home, DECISIONS 0003). It is a git copy of this repo; the installed commit is recorded in DECISIONS/TIMELINE for each install pass.
- The folder also holds `README.install.md` (install-local, not tracked): the short brief for an AI standing in that folder.
- Outputs: `AI-Workspace\Outputs\AILocalTools`. Models stay in the shared store (`AI-Models`), never in the install folder or this repo.

## How it was built

1. Copy of this repo at the recorded commit into the install folder (`.git` included, origin set to the public GitHub repo).
2. `.venv` created with a uv-managed CPython 3.12 — the pinned `numpy==2.5.5` has no wheel for the box's system Python 3.11, so do not rebuild the venv with 3.11 or 3.10. Recreate with: `uv venv --python 3.12 .venv`, then `uv pip install --python .venv\Scripts\python.exe -r requirements.txt onnxruntime`. (`onnxruntime` is the one install-time extra beyond requirements.txt: the BiRefNet worker subprocess needs it; the app itself never imports it.)
3. `data/config.local.json` from `config.example.json` with the real values: host 127.0.0.1, port 8912 (verified free; the custom-tools block is 8910–8919), engine `local`, `comfyui_url` http://127.0.0.1:8188, `birefnet_model` pointing at the shared store's `background_removal\birefnet_lite.onnx`, `output_dir` as above, `allowed_roots` covering the workspace and the model store, routing mode `auto`, no Kaggle transport configured on this install (Kaggle jobs fail plainly until an owner-local seam is added — by design, DECISIONS 0014).
4. GPU gate passed before the engine was set to `local`: `scripts/spike_local_gpu.py` ran on that machine 2026-12-11 (DECISIONS 0016) — ComfyUI 0.47.0 native SeedVR2 nodes present, weights sha256-verified, one timed frame matched the reference look.

## Panel row and site tile

- Services panel (local-only, 127.0.0.1:8911): row "AI Local Tools" added to the panel's service allowlist, `win-port` kind on 8912, start via the repo launcher `start-ai-local-tools.ps1`, stop by port-owner kill (the app's own process only), logs = the app's `data\_logs` files, shown inline under the row. Snippet: `panel-row.json` beside this file. Verified in the rendered panel 2026-12-11: start → running/HTTP 200 with the real pid, inline job log under the row, stop → port free and row back to stopped.
- Site tile: added to the owner's homepage 4090 Local section (one object in its local-apps list, snippet `site-tile.html`): "AI Local Tools — Enhance, upscale, cut backgrounds, clean documents", linking http://127.0.0.1:8912. Local-section tiles carry no household tag, so the restricted household view never shows it — verified by rendering the page as both identities 2026-12-11.

## Smoke test (install day, all passed)

Panel start → health OK → capabilities report the local engine with honest per-tool statuses and a live GPU reading → UI loads → one real CPU job (convert, synthetic image) done in under a second with its output hash-verified on disk → panel stop → port 8912 free, row stopped. No GPU job in the install pass; GPU behaviour is the spike's evidence (0016), not this pass.

## Standing rules for this install

- On-demand only: no autostart, no Windows service. Leave the app stopped when nobody is using it.
- The first real project already exists in the installed app: "Desert Stalker background image enhancement" (shell only at install time — no images imported, no jobs run). Its plan + checklist: `docs/desert-stalker-background-enhancement-plan.md`, `docs/desert-stalker-background-enhancement-checklist.md`.
- Updates: pull the new commit in the install folder, rebuild the venv only if requirements changed, re-run the smoke test, record the new commit here and in TIMELINE.md.
