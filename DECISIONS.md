# DECISIONS.md — AI Local Tools
ADR-lite. Numbered, never renumbered, never edited after the fact.

## 0001 — Library-first platform, ComfyUI as hidden engine
- Date: 2026-12-11 · Status: Accepted
### Context
Existing upscalers are one-image-at-a-time; queue managers track jobs, not a library; ESRGAN-class tools failed dark frames. A hands-on canvas app already covers generation.
### Decision
Own small local app: generic core, pluggable recipes/engines/adapters, ComfyUI over HTTP, app never imports torch.
### Consequences
Grows for years without a rewrite; engine upgrades cannot break the app env. F-001..F-020.

## 0002 — Why not a Fooocus-style generator fork
- Date: 2026-12-11 · Status: Accepted
### Context
Fooocus-class apps are SDXL/Gradio single-image generation: no library, queue, QA, hash resume, or SeedVR2, and a fork diverges forever.
### Decision
Not a fork and not a generator. Generation/canvas stays in the dedicated canvas app; this tool makes existing images better, in batches, tracked.
### Consequences
No generation UI in v1; edit tools are recipes, not a canvas clone.

## 0003 — Name and home
- Date: 2026-12-11 · Status: Accepted
### Context
Scope grew from one enhancer to a tools platform the same day; renamed once, on 2026-12-11, before anything shipped.
### Decision
AI Local Tools everywhere (UI, API, CLI, MCP, launchers). Installed with the owner's other custom tools despite the slight naming redundancy, because family consistency (one panel, one launcher pattern, one backup rule) beats a tidy name.
### Consequences
Port 8912, config-driven; outputs in their own Outputs folder.

## 0004 — Public repo, fail-closed
- Date: 2026-12-11 · Status: Accepted
### Context
Public for practical reasons; the data is not public.
### Decision
Code/docs only; gitignore + scanner + hook + CI reject media, data, weights, secrets, emails, local paths. Synthetic fixtures only. MIT.
### Consequences
Examples use `<workspace>`; screenshots live outside the repo.

## 0005 — API-first parity
- Date: 2026-12-11 · Status: Accepted
### Context
The owner's AIs are first-class users; a UI with a bolted-on API drifts.
### Decision
Every capability is `/api/v1` first; UI forms post to those routes; CLI and MCP are HTTP clients. No UI-only or API-only features except health/docs/capabilities. Parity test enforces recipes.
### Consequences
One implementation, four surfaces; OpenAPI + llms.txt + AI guide are deliverables.

## 0006 — Models and licences
- Date: 2026-12-11 · Status: Accepted
### Context
See docs/models.md. Code licence and weights licence differ where people get caught.
### Decision
SeedVR2 native ComfyUI; BiRefNet (MIT) over RMBG-2.0 (CC BY-NC); one Apache-2.0 edit model class (FLUX.2 Klein 4B, not the non-commercial 9B) via owner-exported graph templates; GFPGAN (Apache-2.0, third-party parts noted) over CodeFormer (non-commercial S-Lab).
### Consequences
Edit/face GPU paths wait for verified templates in the spike; mocks work today and say so.

## 0007 — Local security shape
- Date: 2026-12-11 · Status: Accepted
### Context
Localhost tool that reads folders and serves AIs.
### Decision
127.0.0.1, Host check, CSRF cookie, optional token (required off-localhost, constant-time), allowed_roots sandbox with symlink resolution, upload limits, local-only callbacks, no shell route. Open-folder takes its path from the database only.
### Consequences
Importing outside the roots is a clear 403 with a hint, not a silent failure.

## 0008 — GFPGAN licence correction, and the pre-public security pass
- Date: 2026-12-11 · Status: Accepted
### Context
Independent review before the public push. 0006 called GFPGAN "Apache-2.0, third-party parts noted"; the parts matter (StyleGAN2 under NVIDIA non-commercial terms, DFDNet CC BY-NC-SA), so it is not commercially clean. The same pass proved, with running exploits, that a freely-issued CSRF cookie stood in for the API token on a non-localhost bind, symlinked files and a caller-set Ren'Py images_subdir escaped allowed_roots, and a history manifest could point rollback at an arbitrary file and delete it. The repo scanner also skipped files over 2 MB and missed JSON/.env secrets, JWTs, and archives/keys.
### Decision
GFPGAN stays interface-only until its licence is settled. Non-localhost binds are API-only behind the token (UI included); CSRF cookies are process-signed; every resolved file path, manifest path, and rollback target is checked against allowed_roots; history installs are never deleted; recipe tool/label are immutable and enums validated; default roots are the data/output folders only, never home. Scanner fails on oversized/binary files and covers JSON/.env/YAML secrets, JWTs, private IPs, UNC and forward-slash drive paths, archives, and keys. Regression tests cover each exploit.
### Consequences
Setting allowed_roots is now required to import real folders. A non-localhost bind no longer serves the human UI.

## 0009 — Kaggle merged in as an engine, with a manual switch and Auto
- Date: 2026-12-11 · Status: Accepted (routing live; engine package landing next)
### Context
The local GPU is often busy with other work, and free Kaggle quota (30 GPU h/week, 2x T4 15 GiB, reset Saturday 00:00 UTC, no rollover) sat in a separate overflow repo. A separate repo meant two trackers, two QA paths, and an adapter seam across a repo boundary. The owner asked for both: an Auto mode and a visible manual toggle to switch and choose.
### Decision
Kaggle becomes internal: `ai_local_tools/kaggle/` (quota gate, validators, templates, generation modes, one parameterized notebook) behind the contract in docs/kaggle-engine-interface.md; the separate overflow repo is retired only after the merge is tested and the owner says so — not deleted on assumption. Routing now: persisted global Auto / Local only / Kaggle only with a segmented switch at the top of every page (GPU busy/free/unknown + quota hint beside it), per-job override at submit in UI and API, per-project upload policy (ask default / allow / never). Precedence: never-upload > per-job > global. Auto tries the local GPU first and overflows only allowed, Kaggle-eligible projects when it is busy; unknown GPU state never triggers an upload, and "ask" projects get a 409 with the exact explicit-Kaggle payload. Busy detection is nvidia-smi VRAM/occupants + ComfyUI queue, injectable, honest off-machine. Every run stores where it ran and why. Estimates are labelled planning allowances until measured. Mock stays a separate test/dev engine. No content ceiling is coded here: eligibility is hardware/recipe proof, privacy is the project flag, owner policy lives outside.
### Consequences
One tracker and QA path for local and Kaggle results. Until `ai_local_tools.kaggle` lands, Kaggle jobs queue with their reason and fail plainly ("not installed yet", nothing uploaded) — dispatch is never faked. F-021..F-024.

## 0010 — AIs submit GPU jobs freely; safeguards are mechanical
- Date: 2026-12-11 · Status: Accepted, owner's explicit pick
### Context
Open question from the routing design: may the owner's AIs start GPU jobs through the API freely, or do big batches need his OK first?
### Decision
Freely. No approval state, no batch-size gate, local or Kaggle-routed, dry-run available but never mandatory. What refuses work is mechanical only: the GPU lease and queue (one local GPU job at a time; the rest queue or overflow per mode), the Kaggle quota gate when quota is genuinely insufficient (estimate, remaining and reset in the error), per-project never-upload, tool eligibility, and hash idempotency so re-submits never redo finished work. Every job is visible in the queue with its routing reason and submitter where known (`submitted_by` / `X-Submitted-By`), and the owner can pause or cancel anything at any time.
### Consequences
An AI that gets a 409 got a mechanical answer with exact alternatives, not a request to go ask a human. F-024.

## 0011 — Overflow lane merged in; seams, not credentials
- Date: 2026-12-11 · Status: Accepted (code present, live dispatch not wired yet)
### Context
0009 decided the merge; the standalone lane held a tested quota gate, pre-push validators, kernel metadata, dataset cache helpers and job templates, with push/poll/pull deliberately unimplemented and no credential path. Separately, a consolidated parameterized kernel (one private reused kernel, run injected as manifest + embedded inputs, summary.json hashes back) is being live-proven, and SeedVR2 rates were measured live (~36-40s/frame + ~3.6 min setup on a T4).
### Decision
`ai_local_tools/kaggle/` now holds quota/validate/metadata/datasets/client/templates plus the engine implementing docs/kaggle-engine-interface.md, with the ported unit tests and a faked-transport contract suite. Two runtime seams, both owner-local and never committed: the consolidated kernel template (a marked placeholder until the live-proven copy drops in; the engine already speaks its injection and summary shape, and refuses a rendered kernel over the ~1 MB script gate) and the reviewed transport/auth named in local config as `module:factory` — this repo holds no token, account name, or local path, and the authenticated official CLI is never wrapped. The planning allowance (120s + 10 min) is replaced by the measured rate (40s + 3.6 min, source labelled); the routing test that asserted the allowance was updated as an intentional change, not weakened. Eligibility does not move: faithful-enhance and upscale only, until background/expand/object-remove have live-test evidence and their own rates. The standalone lane's own CLI was not merged (the app CLI is an HTTP client; parity, 0005), and its folder is not deleted — retirement waits for the tested merge and the owner's word (0009). No generation modes existed there to merge.
### Consequences
Health names the missing seam instead of "not installed"; nothing uploads and no quota is spent until template and transport are both present and a live run is recorded in TIMELINE.md. F-025..F-026.

## 0012 — The live runner replaces the placeholder; eligibility follows the verdicts
- Date: 2026-12-11 · Status: Accepted (runner live-proven; app transport still the seam)
### Context
0011 landed the package against a marked placeholder and said the engine "already speaks its injection and summary shape". It did not: that shape (`__MANIFEST_JSON__`/`__INPUTS_B64__`, summary `items[].outputs[]`) was guessed before the consolidated kernel existed. Separately the real kernel was built and live-tested the same day — one private script kernel, slug `ai-tools-runner`, a run being the file verbatim plus `JOB_CONFIG` and hash-pinned `EMBEDDED_INPUTS`, `summary.json` with `images` rows — and four verdicts came back. Background (BiRefNet_lite ONNX, CPU kernel): pass with caveats, 67.7s for three modes of one 1024x2048 portrait, zero GPU quota, transparent/black usable, thin dark fringe and faint halo on white, one soft background wedge kept, interior alpha 254. Upscale: pass including the limit probe, 2x 34.9s at PSNR 43.54 (the proven one-off recipe exactly), 3x/5760px 18.7 MP 78.2s with no OOM and no gain over 2x at matched size, 4x/8192px untested. Expand: mechanics pass, quality fail — blurred smear borders, because the reference is a blurred stretch and Klein is faithful to it. Object removal: conditional — one small object in a soft dark background gone, outside the mask pixel-identical, the patch blur not reconstruction, daylight/texture/large untested. The staged tree also held the run-folder builder, playbook, examples and runner tests; its core modules were byte-identical in code to what 0011 landed.
### Decision
`runner.py` and `dispatch.py` land as the one kernel and its builder; the placeholder and the smoke/batch templates are deleted, not kept just in case, and `kaggle_kernel_template` goes with them — one kernel means no second script to drift. The engine assembles through `dispatch.assemble_script` (the manual path's own function), filters app params to the tool's keys, reads the real `images` summary, gates quota per accelerator, and keeps the interface contract exact. The slug is generic and in the repo; the account stays in local config. No attestation is asserted by the repo — legacy helper fields come from the submitter via `--manifest-extra`, where the staged builder hard-coded one. Eligibility: background joins, on CPU at its own measured rate with the caveats in the reason the user sees; upscale is refused past 3x/5760px and 3x plans at its measured rate; expand stays out as quality-failed and object removal stays out, because "small, soft and dark only" cannot be gated by Auto and the app seam carries no mask yet — a caveat that cannot be gated in code keeps a recipe out. Tests that asserted the placeholder, the templates, background ineligibility and the guessed shape were updated as intentional changes, named in the tests, not weakened. The standalone overflow lane is still not deleted: the merge is tested, retirement waits for the owner's final word (0009).
### Consequences
Health names one missing piece, the reviewed transport, and a proven kernel is never claimed as a proven app path. Nothing uploads and no quota is spent until that transport is configured and a run through the app is recorded in TIMELINE.md. Expand and object removal need a real masked inpaint/outpaint template, locally proven first. F-027..F-028.

