# Install — done on the owner's 4090 PC, 2026-12-11 (DECISIONS 0017)

The app is installed and verified on the target machine. This file is the record of how, so any AI can maintain, move, or reinstall it identically.

## Where

- Real location (since the layout conversion, DECISIONS 0023): the repo clone at `AI-Workspace\Repos\ai-local-tools` (layout-relative — the owner's repos home). That clone is the one real copy on the machine: code, `.venv`, `data\` (config + database), `_backups\`, and `README.install.md` (install-local, not tracked) all live inside it, in the same relative places this record describes.
- The Programs entry `AI-Workspace\Programs\CustomTools\AILocalTools` is a directory junction pointing at the clone — the panel row, launchers, and every recorded path use the Programs path and resolve through the junction unchanged. There is no second copy to sync any more: fixes are made in the clone and are live at the Programs path the moment they land.
- The pre-conversion install folder was not deleted; it is held beside the junction under a dated holding name (recorded in the machine's program linkage map) until the owner calls for its removal.
- Outputs: `AI-Workspace\Outputs\AILocalTools`. Models stay in the shared store (`AI-Models`), never in the install folder or this repo.

## How it was built

1. Originally (0017) a copy of this repo at the recorded commit into the install folder (`.git` included, origin set to the public GitHub repo). Superseded by the 0023 conversion: the running copy is now the Repos clone itself (see Where), pulled current on the published main, with the install's local-only data migrated into it at the same relative locations.
2. `.venv` created with a uv-managed CPython 3.12 — the pinned `numpy==2.5.5` has no wheel for the box's system Python 3.11, so do not rebuild the venv with 3.11 or 3.10. Recreate with: `uv venv --python 3.12 .venv`, then `uv pip install --python .venv\Scripts\python.exe -r requirements.txt onnxruntime`. (`onnxruntime` is the one install-time extra beyond requirements.txt: the BiRefNet worker subprocess needs it; the app itself never imports it.)
3. `data/config.local.json` from `config.example.json` with the real values: host 127.0.0.1, port 8912 (verified free; the custom-tools block is 8910–8919), engine `local`, `comfyui_url` http://127.0.0.1:8188, `birefnet_model` pointing at the shared store's `background_removal\birefnet_lite.onnx`, `output_dir` as above, `allowed_roots` covering the workspace and the model store, routing mode `auto`, no Kaggle transport configured on this install (Kaggle jobs fail plainly until an owner-local seam is added — by design, DECISIONS 0014).
4. GPU gate passed before the engine was set to `local`: `scripts/spike_local_gpu.py` ran on that machine 2026-12-11 (DECISIONS 0016) — ComfyUI 0.47.0 native SeedVR2 nodes present, weights sha256-verified, one timed frame matched the reference look.

## Panel row and site tile

- Services panel (local-only, 127.0.0.1:8911): row "AI Local Tools" added to the panel's service allowlist, `win-port` kind on 8912, start via the repo launcher `start-ai-local-tools.ps1`, stop by port-owner kill (the app's own process only), logs = the app's `data\_logs` files, shown inline under the row. Snippet: `panel-row.json` beside this file. Verified in the rendered panel 2026-12-11: start → running/HTTP 200 with the real pid, inline job log under the row, stop → port free and row back to stopped.
- Site tile: added to the owner's homepage 4090 Local section (one object in its local-apps list, snippet `site-tile.html`): "AI Local Tools — Enhance, upscale, cut backgrounds, clean documents", linking http://127.0.0.1:8912. Local-section tiles carry no household tag, so the restricted household view never shows it — verified by rendering the page as both identities 2026-12-11.

## Smoke test (install day, all passed)

Panel start → health OK → capabilities report the local engine with honest per-tool statuses and a live GPU reading → UI loads → one real CPU job (convert, synthetic image) done in under a second with its output hash-verified on disk → panel stop → port 8912 free, row stopped. No GPU job in the install pass; GPU behaviour is the spike's evidence (0016), not this pass.

## Layout conversion (2026-12-11, DECISIONS 0023)

The owner's layout rule — all repos live under Repos first; a Programs entry for a repo is only a junction link to it — was applied to this install once the Desert Stalker pilot (the reason for the delay) finished:

1. Pre-checks: the old Programs copy's uncommitted changes were diffed against the current repo tree first; every code change in them (the 0018 missing-file hardening, the 0019 import-layout fix, the 0021 dry-run scope fix, plus their tests) was confirmed already committed in the repo before anything moved. Only local-only state differed, as expected.
2. The app was stopped through the panel; the database (with WAL) and `config.local.json` were backed up into `_backups\` under the dated-name convention before anything was touched.
3. The Repos clone was pulled current on the published main; the install's local-only state (`data\` whole, `_backups\`, `README.install.md`) was migrated into the clone at the same relative locations — all of it git-ignored, clone status stayed clean — and the `.venv` was recreated inside the clone per the install contract below (uv-managed CPython 3.12.16, requirements pins + onnxruntime 1.32.0). The venv physically lives in the clone; the launcher reaches it through the Programs junction path, which resolves to the same files.
4. The old Programs folder was renamed to a dated holding name in the same folder (not deleted), and the junction was created at the Programs path pointing at the clone.
5. Verified through the Programs path, the way the owner uses it: panel start → row running with the real pid → HTTP 200 on `/` and `/api/v1/health` → project id 2 read back through the API with upload policy `never` and its 134 assets / 134 done runs intact → one real CPU convert job on a synthetic image done through the API (local engine, "CPU tool, no GPU needed") with its output verified on disk. The smoke project's rows were removed from the database afterwards (foreign-key check clean; the project list is back to the one standing project) and the app was left running.

## Standing rules for this install

- On-demand only: no autostart, no Windows service. Leave the app stopped when nobody is using it.
- The first real project already exists in the installed app: "Desert Stalker background image enhancement" (shell only at install time — no images imported, no jobs run). Its plan + checklist: `docs/desert-stalker-background-enhancement-plan.md`, `docs/desert-stalker-background-enhancement-checklist.md`.
- Updates: pull the new commit in the Repos clone (the Programs path is the same folder through the junction), rebuild the venv only if requirements changed, re-run the smoke test, record the new commit here and in TIMELINE.md.
