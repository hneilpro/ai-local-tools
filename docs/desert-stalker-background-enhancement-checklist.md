# Desert Stalker background enhancement — full walkthrough and per-image checklist for the AI running the batch

Companion to: desert-stalker-background-enhancement-plan.md (same docs folder). Read BOTH before starting.
Audience: whichever AI takes over this project. The owner does NOT verify anything and does NOT approve steps — you verify every image yourself, proactively, and you only report results and flagged exceptions. If this document and what you find on the machine disagree, STOP and record the disagreement in the ledger — do not improvise around it.

## 0. How the game side works — adding, never swapping

- Desert Stalker runs as the Pie64 0.22.3 Android port (in BlueStacks on the 4090 box). The APK is NEVER modified.
- Enhanced images are ADDED as a loose override file in the same folder the game's mods load from. The original game files are never overwritten, moved, renamed, or deleted.
- The game already has the toggle: Options → System → Custom Options → 'AI Enhanced Images'. It switches live, no restart. ON = the game serves the enhanced override; OFF = byte-identical original. This was built and pixel-verified on 2026-12-11 with the d2e-67–71 frames.
- Rollback for any image = delete its override entry/file. Nothing else needs restoring, ever.
- First task on takeover, before any batch: locate the existing override file from the Dec 11 d2e-67–71 install (the 11 frames d2e-67.png … d2e-71.png are already enhanced and live behind the toggle), open it, learn its exact format and folder, and write that exact path + format into the ledger header (section 6). Every later install follows that exact same mechanism. If you cannot find it, stop and report — do not invent a new mechanism.

## 1. Exact locations (4090 box, Windows side)

- AI Local Tools install: AI-Workspace\Programs\CustomTools\AILocalTools (start/stop via the local services panel at http://127.0.0.1:8911 or the launcher in that folder; app port per the install README in that folder — read it, do not assume).
- AI Local Tools project name (exact): "Desert Stalker background image enhancement" (app project id 2). Its upload policy is set to never and its routing preference to local (section 2).
- Project folder (this project, separate from Desert Stalker Tracker — do not put anything in the tracker folder): AI-Workspace\Projects\DesertStalkerBackgroundEnhancement\ — holds README.md (the project map), MASTER-CHECKLIST.md (the master tracking checklist, section 6), chunk folders, and NeedsReview\.
- Inventory source: AI-Workspace\Projects\DesertStalkerTracker\Gallery\AllImages — the tracker project's gallery is this project's source folder only. READ-ONLY: enumerate and copy out, never modify, move, rename, or delete anything in it. The originals you enhance are your own copies under the chunk folders (section 5).
- ComfyUI: AI-Workspace\Repos\ComfyUI, version 0.47.0, port 8188. Start it only for a GPU window; stop it when the window ends.
- Models (AI-Models, already downloaded and hash-verified 2026-12-11 — re-verify hashes before your first run):
  - diffusion_models\seedvr2_3b_int8_convrot.safetensors — sha256 c3dec8bcc5916843a8a858572970597462e1f2dc598d6dfd818f6cd40f53a157
  - vae\seedvr2_ema_vae_fp16.safetensors — sha256 20678548f420d98d26f11442d3528f8b8c94e57ee046ef93dbb7633da8612ca1
  - background_removal\birefnet_lite.onnx — sha256 5600024376f572a557870a5eb0afb1e5961636bef4e1e22132025467d0f03333 (not used by this project; listed so you do not re-download it)
- Project root for ALL evidence and outputs: AI-Workspace\Projects — one subfolder per chunk: AI-Workspace\Projects\DesertStalkerBackgroundEnhancement\<chunk-id>\ with subfolders originals\, enhanced-1920x1080\, qa\ (before/after pairs, zoomed crops, metrics), and the chunk ledger file.
- Prior work you must not redo (hash-skip set): AI-Workspace\Projects\KaggleImageEnhancement\Tests\2026-12-11-d2e-67-71-batch (the 11 installed frames + MANIFEST.json mapping source→enhanced with hashes) and AI-Workspace\Projects\KaggleImageEnhancement\Tests\2026-12-11-4090-spike (the local-run reference pair).
- Reference numbers come from: the d2e-67/68 pair VERDICT and the 4090 spike (repo DECISIONS 0016 in github.com/hneilpro/ai-local-tools).

## 2. Safety and privacy rules (hard, no exceptions)

- Local only, hard restriction (the owner's instruction, 2026-12-11). Local only — the game's mature content would breach Kaggle's policies, so nothing from this project is ever uploaded. This project's images never leave the 4090 box: no Kaggle, no cloud upload, no external API. The AI Local Tools project is set to upload policy = never — the never-upload setting that overrides every routing mode and every per-job override — and routing preference = local. If you find either setting changed, restore never/local and note it in the ledger before running anything.
- The source gallery AI-Workspace\Projects\DesertStalkerTracker\Gallery\AllImages is read-only source material for this project: enumerate and copy out only — never modify, move, rename, or delete anything in it.
- Never put the owner's name, personal paths from other machines, tokens, or credentials in any file, log, commit, or message about this project. In shared docs say "the owner".
- The game is adult content: handle the images as data, keep them only in the project folders above and the game override — never copy them into chat deliverables beyond the owner's own evidence collage, never into the public GitHub repo (the repo excludes generated images by rule; keep it that way).
- Originals are sacred: read-only treatment. Any step that would overwrite an original is a stop-the-line error.
- The owner's real game saves are never touched. If an in-game check needs a save, use a test save and delete it in the same pass, verified gone.
- One temp pile only for staging (AI-Workspace\_temp\desert-stalker-batch), trashed (Recycle Bin) at every chunk close.
- Do not disturb other work on the box: GPU windows follow section 4; never kill another program's process to free the GPU — wait or report.

## 3. The approved recipe (exact — changing anything changes the look and is not allowed)

- Tool: AI Local Tools, faithful-enhance (SeedVR2) recipe, project "Desert Stalker background image enhancement".
- Graph (ComfyUI native nodes): ResizeImageMaskNode → SeedVR2Preprocess → VAEEncode → SeedVR2Conditioning → KSampler (1 step, seed 1234, cfg 1, euler/simple) → VAEDecode → SeedVR2PostProcessing (lab colour) → SaveImage.
- Output: native 2x, then Pillow Lanczos downscale to exactly 1920x1080 PNG, game filename (e.g. d2e-67.png keeps its name).
- Deterministic: same input + this recipe = byte-identical output (proven cold vs warm, 2026-12-11). A different result means something drifted — investigate, do not ship it.
- Explicitly NOT approved: Nova, RealESRGAN, Klein, any denoise/relight/colour pass, any other seed.

## 4. GPU window protocol (every chunk)

1. Announce the window in the ledger (date/time, chunk id).
2. Check nvidia-smi (Windows side): note occupants and free VRAM. Check the ComfyUI queue (port 8188) is empty.
3. If the Ollama model behind SillyTavern is resident, unload the model only (not the service). Note what was resident.
4. Start ComfyUI if it is not running; run the chunk through the AI Local Tools app (never by hand around it — a run the app does not record did not happen).
5. Expected load: ~7.4 GB VRAM, ~8 s/frame warm (first frame ~18 s cold). Wildly different numbers = stop and diagnose before continuing.
6. When done: stop ComfyUI if you started it; reload the Ollama model and verify SillyTavern responds IF it was up when you arrived; if it was off, leave it off. Record the end state in the ledger.

## 5. Per-image checklist — every image, no sampling

### Before
- [ ] Identity: game-relative path, filename, dimensions, size, sha256 of the original — into the ledger.
- [ ] Confirmed a background: one flat scene image. Not a sprite, character/CG sheet, UI or menu art. Unsure = review list, never guessed in.
- [ ] Hash not in the skip set (d2e-67–71 + all prior chunks). In the set = skip, ledger notes the skip.
- [ ] Longest edge ≤ 8192; larger = owner-report list, not forced.
- [ ] Working copy placed in the chunk's originals\ folder; the game original itself is only read.

### Enhance
- [ ] Run through the app with the section-3 recipe; job id, engine = local, seconds — into the ledger.

### After (all must pass; you do this, not the owner)
- [ ] Output is 1920x1080 PNG, decodes cleanly, sha256 recorded.
- [ ] Visual same-scene check at full size, plus one zoomed crop (face/fine detail if present, else busiest texture): same composition, objects, lighting direction; nothing added, removed, warped, or relit; any text/signage unchanged.
- [ ] Numbers in the proven band, measured with the app QA fields (the numbers every app run records). Gates: mean shift within ±0.6 of the local reference −1.07 (that is, −1.67 to −0.47) — the relight/colour gate; SSIM global ≥ 0.98 — the structure gate (reference frame d2e-67 local app run: PSNR 42.14, mean delta 1.37, mean shift −1.07, unchanged 82.01%, SSIM 0.9923; byte-identical reproduction of the 2026-12-11 spike output, re-verified in the chunk-001 pilot). PSNR, mean delta, and unchanged % are recorded per image in the ledger as reference numbers, NOT gates. Outside the gates = flagged. Calibration notes (pilot corrections, 2026-12-11, DECISIONS 0021/0022): (a) an earlier band said "mean shift within ±1" — that bound came from the Kaggle batch's metric script and would flag the proven local reference itself (−1.07). (b) The same band gated on PSNR ≥ 40 and mean delta 0.8–2.0, both taken from the single d2e-67 reference frame; the chunk-001 pilot proved those two numbers measure the input's texture density, not faithfulness — across the 132 SceneA frames, correlation of input texture (mean gradient) with PSNR is −0.92 and with mean delta +0.97 (d2e-67 texture 0.25–0.31; SceneA median 0.88, max 1.87). The smoothest SceneA frames land inside the old band (PSNR 40.3–43.5) and the roughest at 31.3, with identical recipe behaviour throughout (mean shift −1.36..−1.02 on all 133 pilot runs, SSIM 0.9875–0.9992) and a full visual pass on every frame.
- [ ] Determinism spot-proof for the chunk's first image: re-run gives a byte-identical file (hash match). If not, halt the chunk and diagnose.

### Install (adding the override — never swapping)
- [ ] Add the verified enhanced file to the override using the exact Dec 11 mechanism and path you recorded in section 0. The original game file is not touched.
- [ ] Re-hash the original game file: identical to its before-hash.
- [ ] Toggle verification for the chunk: ON serves the enhanced file (hash match to your verified output), OFF serves the byte-identical original. Verify through the game's actual file path, not just folder listings.
- [ ] Ledger row completed (section 6) before the next image counts as done.
- [ ] MASTER-CHECKLIST row checked off in the same pass (status installed + chunk + date, section 6) — checking off is a pipeline step, not a later chore; the next image does not start until this row is marked.

## 6. Ledger (one row per image — a chunk is done only when every row is complete)

Columns: chunk id | game-relative path | original sha256 | dimensions | job id | seconds | output sha256 | PSNR vs original | unchanged % | mean delta | visual check pass/flag + checking AI name + date | override installed (yes/no) | original re-hash match (yes/no) | toggle verified (yes/no) | notes.
Ledger header (fill once, on takeover): override file exact path + format | ComfyUI version | model hashes verified (date) | app version/commit.

Master checklist (project level — the single progress source of truth): MASTER-CHECKLIST.md in the project root, one row per image (checkbox | image name | source location | status: pending / enhanced / QA passed / installed / needs-review | chunk id | date). The per-chunk ledgers above hold the detailed QA numbers; the master checklist is the progress record they feed, and a chunk report may only claim images that are checked off there.
- Auto check-off: updating MASTER-CHECKLIST.md is a step of the pipeline itself. The moment an image passes QA and its override is installed, check its row off (status + date + chunk) in the same pass, before the next image starts. A chunk is not done while its rows are unmarked.
- Auto-discovery: every chunk begins with a read-only re-scan of the source folder AI-Workspace\Projects\DesertStalkerTracker\Gallery\AllImages. Any image present there with no row yet gets a new pending row marked with the date found, and the header counts are updated — images added to the gallery later join the queue automatically and can never fall outside the checklist.
- The header always shows: total rows, checked-off count, needs-review count, pending count, last re-scan date — updated at every chunk close.
- Seeded state (2026-12-11): the 11 d2e-67–71 frames are rows marked installed; a plain listing counted 19,512 image files in the source folder (enumerated count — every gallery image, not only backgrounds). The running AI's first job is the full inventory that enumerates every remaining image into the master checklist before batch work starts; do not treat the count as rows.

## 7. Failures and flags — organise them for later review, never block on it

- A failed check = the image is NOT installed; the game keeps showing the original for it. Record the exact failed check and the numbers.
- One identical re-run is allowed for a crashed/interrupted job only. Never change settings, seed, model, or recipe to force a pass.
- Report flagged images to the owner as a list with evidence paths — that report is informational; do not wait for the owner to continue with the passing images.
- Review pile (standing, cumulative across all chunks): AI-Workspace\Projects\DesertStalkerBackgroundEnhancement\NeedsReview\
  - One subfolder per failed image, named <game-filename>__<chunk-id>, containing: the original, the failed output (if one was produced), the zoomed crop used in the visual check, a metrics.txt (every number measured + which check failed + the band it missed), and a one-line reason.txt in plain words (e.g. "PSNR 36.2, below the 40 floor — faces softened").
  - If generation itself failed (crash, OOM, model error, unsupported size): no output file — the subfolder holds the original, the job id, and reason.txt with the exact error and what was tried. A failure to generate is still a recorded failure, never a silent skip.
  - index.html at the NeedsReview root: a simple flip-through gallery, newest chunk first — one card per failure with the before/after side by side (or original only when generation failed), the one-line reason, and the chunk/date. Rebuild it at every chunk close so it always shows the full cumulative set. The owner may never open it; keep it current anyway — it is the project's failure memory.
  - failures-summary.md beside it: counts grouped by reason (below-band numbers / visual drift / generation error / oversize / not-a-background), per chunk and total. If one reason starts dominating, say so in the chunk report — that is a recipe or inventory problem, not a pile of individual bad luck.
- Nothing in this section waits on the owner. Review is there if he wants to flip through it; the batch proceeds on the passing images regardless.
- Work the problem, do not just file it: for every failure, diagnose WHY before moving on (classify: recipe limit / bad input / misclassification / infrastructure / unknown), and record the diagnosis in its metrics.txt.
  - Fix freely when the cause is yours or the environment's: a misclassified image gets reclassified correctly; a corrupt working copy gets re-copied from the untouched original; VRAM contention gets a re-run in a clean GPU window; a crashed job gets its one identical re-run. A fixed image then goes through the FULL checklist again like any other.
  - Never "fix" a quality failure by changing the approved recipe, seed, model, or thresholds — that changes the look the owner approved. Instead, experiment in NeedsReview\Solutions\<game-filename>\ on copies only: try the candidate approach, keep the outputs there (NEVER installed), and write solution.txt — what was tried, the resulting numbers vs the same checklist band, and whether it would pass if the owner approved the change.
  - Pattern-level solutions go in NeedsReview\solutions.md: when the summary shows one reason dominating (e.g. many oversize images, one scene type drifting), research the proper fix (tiling for oversize, a preprocessing step, a recipe variant), prototype it on 2–3 failed images in Solutions\, record measured results, and surface it in the chunk report as a proposal with evidence. Proposals are not applied to the game until the owner says yes — everything else in this project needs no such wait.

## 8. Organisation and cleanliness (standing, every chunk, no exceptions)

- The project root AI-Workspace\Projects\DesertStalkerBackgroundEnhancement\ holds ONLY: README.md (what this project is, the folder map below, current totals — kept current), MASTER-CHECKLIST.md (the master tracking checklist — the project-level progress record; per-chunk detail lives in each chunk's ledger-<chunk-id>.md), chunk folders named chunk-<NNN>-<game-day-or-area> (zero-padded, sequential, never renamed after creation), NeedsReview\, and _temp references in the ledger. Nothing else lives at the root — no loose images, no stray scripts, no "final2" files.
- Inside each chunk folder, exactly: originals\, enhanced-1920x1080\, qa\, ledger-<chunk-id>.md, summary-<chunk-id>.md. Files keep the game's own filenames; QA files are named <filename>__before-after.png and <filename>__crop.png so they sort beside their image.
- A README.md in the project root is the map: every folder explained in one line, where the ledger is, where failures live, where solutions live, and the current status (chunks done, images installed, failures pending). Any AI landing here cold should understand the whole project from that one file plus the ledger. Update it at every chunk close — a stale README is a defect.
- One temp pile for the whole project: AI-Workspace\_temp\desert-stalker-batch — all staging, downloads, and scratch go there and nowhere else; it is emptied to the Recycle Bin at every chunk close, and the close-out records that it was emptied.
- No duplicates: before copying any file into the project, hash-check whether it already exists there; exact duplicates are never copied twice. Backups of any file you must edit (ledger, README, override) go in that folder's _backups subfolder, named <file>.<YYYYMMDD-HHMM>.bak, keep at most the 2 newest.
- Scripts you write for the batch live in the AI Local Tools repo or the install folder's tools area — never loose in the project root or the game folders. Raw machine logs go in the chunk's qa\_logs, not in summaries.
- Closing sweep before any chunk is called done: list the project root and the chunk folder fresh, confirm the structure above exactly, confirm no temp files outside the pile, no duplicate hashes inside the chunk, and the game folders contain only the game + the override (no working copies left behind). Record the sweep result in the chunk summary. If the sweep finds a mess, clean it in the same pass — never hand over a dirty project.

## 9. Chunk close-out and handover

- Counts: inventoried / skipped / enhanced / installed / flagged, with the flagged list and reasons.
- MASTER-CHECKLIST.md updated: every image from this chunk checked off (or marked needs-review), header counts and last re-scan date refreshed. A chunk whose rows are unmarked is not closed.
- Evidence in the chunk folder (section 1): before/after pairs, crops, metrics file, ledger. Deliver to the owner: collage preview + the exact copy-paste H: chunk folder path.
- NeedsReview updated (section 7): every failure from this chunk filed, index.html rebuilt, failures-summary.md counts refreshed.
- Update the plan's status line and this project's notes in AI Local Tools with: last chunk id, totals, end GPU state (ComfyUI stopped/running, Ollama as found), temp pile trashed (yes/no).
- The next AI must be able to start from the ledger alone. If it cannot, your handover is not finished.
