# Desert Stalker background image enhancement — batch plan

Status: pilot chunk done (written 2026-12-11, the owner's ask on the evening call). chunk-001-day1-scenea ran 2026-12-11: all 132 Day1 SceneA images enhanced, QA-passed, and installed (see the project folder's chunk summary). The rest of the gallery awaits its inventory and later chunks.
Tool: AI Local Tools (this repo), project name in the app: "Desert Stalker background image enhancement".
This is the in-repo copy of the owner's working plan, adapted for the public repo (owner language, layout-relative paths). The mechanics, numbers, and gates are identical.
Engine: local 4090 only for this project — HARD restriction (the owner, 2026-12-11 evening): the app project is set to upload policy never (it overrides every routing mode and every per-job override) and routing preference local. Local only — the game's mature content would breach Kaggle's policies, so nothing from this project is ever uploaded.
Source images: AI-Workspace\Projects\DesertStalkerTracker\Gallery\AllImages — the inventory source for this project (the two projects stay separate: sources are read from the tracker gallery; all work, evidence, and the checklist live in DesertStalkerBackgroundEnhancement). That gallery folder is READ-ONLY source material: enumerate and copy out, never modify, move, rename, or delete anything in it; the originals actually enhanced are this project's own copies under the chunk folders.
Master checklist: MASTER-CHECKLIST.md in the project root is the single progress source of truth — one row per image, checked off automatically as each image is enhanced, QA-passed, and installed (see Guardrails).
Ownership of execution (the owner, 2026-12-11 evening): the owner does NOT verify or approve anything on this project. Whichever AI runs a batch does ALL verification itself, proactively (see the checklist), installs passing images itself, and only reports results and flagged exceptions. There is no owner-approval gate anywhere in this plan. One exception already spent: at the owner's live instruction on 2026-12-11, the assistant who set this up ran the first chunk (chunk-001-day1-scenea) herself as the test/debug pilot; chunks after that are another AI's, using the plan + checklist.
Install mechanic: ADD, never swap. Enhanced files are added as a loose override in the game's mod folder (APK untouched, originals untouched); the in-game 'AI Enhanced Images' toggle (Options → System → Custom Options) switches between added enhanced and original live.
Evidence root: AI-Workspace\Projects\DesertStalkerBackgroundEnhancement\<chunk-id>\ (originals\, enhanced-1920x1080\, qa\, ledger).

## Goal

Enhance every flat background image in Desert Stalker to the approved look, install the results behind the game's existing 'AI Enhanced Images' toggle, originals untouched.

- Backgrounds only: scenes are a single flat background image — no sprites or layered elements (the owner's rule, 2026-12-11).
- The approved look (settled Dec 11): SeedVR2 2x, then Pillow Lanczos downscale to 1920x1080. NOT the Nova 2K look (mixed accuracy, rejected), NOT RealESRGAN.
- d2e-67 through d2e-71 are already enhanced and installed — the batch skips them by hash, never redoes them.

## Measured basis (4090 spike, 2026-12-11, DECISIONS 0016)

- SeedVR2 warm: 7.98 s/frame at 3840x2160 native out, downscaled to 1920x1080; cold start 17.8 s once per session.
- Peak VRAM ~7.4 GB for the job — fits alongside nothing else heavy; GPU window rules below still apply.
- Fidelity vs the Kaggle winner: PSNR 47.16, 93.94% unchanged, mean delta 0.774 — inside the consistency pair's own variance (92.38% unchanged, 0.47/255).
- Recipe is deterministic (seed 1234, 1 step, lab colour): cold and warm outputs were byte-identical.

## Steps

1. Inventory (no GPU) — the running AI's FIRST job, before any batch work: enumerate every image in the source folder AI-Workspace\Projects\DesertStalkerTracker\Gallery\AllImages (read-only — enumerate and copy out, never modify anything in it) into MASTER-CHECKLIST.md as one pending row per image (name, source location, size, dimensions, sha256). Separate backgrounds from character/CG/sprite assets by folder and naming; anything ambiguous goes on a review list for the owner, never guessed into the batch. A plain listing on 2026-12-11 counted 19,512 image files in that folder (every gallery image, not only backgrounds) — the inventory turns that count into real rows and the real background total; the time estimate below is per-frame, multiplied by the real count.
2. Dedupe: drop exact-hash duplicates and the already-done d2e-67–71 set. The app's hash-idempotent jobs make re-runs safe.
3. Pilot chunk (first 10 backgrounds, one game day/chapter): run it, then the RUNNING AI verifies every pilot image itself against the full checklist (visual same-scene + numbers in the proven band + determinism proof). Only if every pilot image passes does the full batch proceed — the gate is the checklist, not the owner. The owner gets the pilot report and evidence paths, informational only.
4. Full batch in day/chapter chunks through the app (project jobs, resumable, each run records engine + routing reason). One chunk per GPU window:
   - Announce the window, check the ComfyUI queue is empty, unload the Ollama model behind SillyTavern if it is resident, run the chunk, reload + verify SillyTavern if it was up at window start.
   - Cold start paid once per window (~18 s), then ~8 s/frame warm. Rough guide: 100 frames ≈ 15 min of GPU time per window, plus copy/QA overhead.
5. QA per chunk (automated, in the app): output dimensions 1920x1080, hash recorded, metrics vs original (mean delta, unchanged %, PSNR). Flag outliers beyond the d2e pair's variance band for visual review instead of installing them blind.
6. Install per chunk behind the toggle: enhanced files land alongside originals exactly as the Dec 11 d2e install did — toggle ON shows enhanced, OFF is byte-identical to original (already proven pixel-exact both ways). Originals are never modified or moved.
7. Close-out: counts (inventoried / enhanced / installed / flagged) taken from MASTER-CHECKLIST.md (a chunk report may only claim images that are checked off there), flagged list with reasons, timings per chunk, and the evidence folder path delivered as collage preview in chat + the exact copy-paste path (the owner's image-delivery rule).

## Guardrails

- No full batch starts until the pilot chunk passes the full checklist verification in step 3 — verified by the running AI, never by the owner.
- Test saves and test-mode play are never touched; his real saves are never touched.
- A failed or flagged frame stays on the original — the toggle never shows a half-processed image.
- Rollback is the toggle itself (OFF = originals) plus the untouched original files; no restore job needed.
- GPU windows follow the standing time-share rule; no constant background running — ComfyUI starts for a window and stops after.
- Master checklist discipline: checking off MASTER-CHECKLIST.md is a step of the pipeline itself, not a separate chore — the moment an image passes QA and its override is installed, its row is checked off (status + date + chunk) in the same pass, before the next image starts. A chunk is not done while its rows are unmarked. Every chunk begins with a read-only re-scan of the source folder: any image with no row yet gets a new pending row marked with the date found, and the header counts are updated — so images added to the gallery later join the queue automatically. The header always shows: total rows, checked-off count, needs-review count, pending count, last re-scan date.

## Open items the inventory will answer

- Total background count (drives the real schedule).
- Whether any backgrounds exceed 1920x1080 native or the 8192 longest-edge limit in the v1 recipe (those get listed, not forced).
- Whether menu/UI images count as backgrounds for this project — default: no, scenes only, unless the owner says otherwise.
