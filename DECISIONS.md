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


## 0013 — Off-runner evidence: a time cliff, a cleaner cutout, Klein is not an inpaint model
- Date: 2026-12-11 · Status: Accepted (evidence folded in; no gate moves)
### Context
A duplicate consolidated session the same day, since retired — the one runner in 0012 stays canonical and its verdicts stand — ran the probes 0012 left open (session 1580s, 9/9 items, 0 errors, every hash verified; downloads BiRefNet 5.8s, SeedVR2 50s, Klein 193.9s, pip 35.2s). Full BiRefNet on GPU against the runner's BiRefNet_lite CPU: 10.1s first frame at 2.3 GB, a game frame 3.3s, clean ponytail/mask edges, a motion-blurred hair tip soft, a foreground pole kept as a salient object (a cutout is not subject-only), foreground 57.55% against lite's 57.96% on the same portrait. SeedVR2 small inputs: 720p2x 12.9s, 480p4x 23.8s, 1080p2x 30.5s/10.3 GB, enhance 2x-down 30.1s — but 720p4x to 5120x2880 took 813.7s at 12.1 GB with no OOM, where the runner's 3x/5760px dark frame took 78.2s. True masked Klein inpaint (VAEEncodeForInpaint noise_mask, 20 steps, daylight): expand failed again, differently (sharp but wrong panels, hard seams, colour mismatch, 176.8s), and pole removal failed (visible patched strip, worse than the conditional dark pass, 119.5s, 14.9 GB peak).
### Decision
Text follows evidence, gates do not move. Background stays CPU BiRefNet_lite at zero GPU quota by default; full BiRefNet GPU is recorded as a proven-cleaner future variant, and eligibility and rates change only when it is integrated into the runner and re-proven there. Upscale stays refused past 3x/5760px, now on stronger grounds than 0012's guess: "4x untested and may OOM" was wrong — 4x ran off-runner without OOM into a ~14-minute cliff even at 5120px, with no quality case (3x already gained nothing over 2x), and 8192px alone stays untested. The cliff is content/size dependent, not a clean limit, so planning rates keep the measured slow end (40s/80s + 3.6 min; five off-runner points do not make an honest per-megapixel curve) and an explicit time-cliff warning rides in the eligibility reason, the estimate basis and the refusal, where a user or AI actually plans. Expand has quality-failed both approaches and object removal's daylight case has failed, not "untested": Klein is not an inpaint model either way, so both wait for a different, real inpaint/edit model — not another Klein template, masked or otherwise. The test that asserted "untested and may OOM" was updated as an intentional change to assert the cliff wording, not weakened.
### Consequences
Nobody plans a near-ceiling upscale on a 78-second promise, and nobody re-tries Klein inpaint hoping a mask was the missing piece. F-028 unchanged as a feature; its evidence is now 0012 plus this.

## 0014 — Transport blocker, exactly: a legacy attestation check, and one owner decision
- Date: 2026-12-11 · Status: Resolved by the owner 2026-12-11 (voice) — see Resolution below
### Context
0011/0012 left one seam. Inspected closely, the missing piece is exactly this: an owner-local `kaggle_transport` module:factory (push/status/pull) plus `kaggle_kernel_id` and `kaggle_enable_internet` in local config; the engine job already carries script, metadata, manifest, files and config. A reviewed helper outside this repo already does push/poll/pull through a secure surrogate, token never in the repo — but its job loader hard-requires a legacy `sfw_attestation=true` manifest field, while this app's seam deliberately asserts no attestation (docs/kaggle.md, dispatch.py, and a test that the repo signs nothing) and carries no submitter-provided field for one. Wiring it today would mean either auto-asserting an attestation inside an adapter, or bypassing the reviewed helper's own gate. Both are refused: an attestation nobody made is a lie in a manifest, and a reviewed gate bypassed by its own caller was never a gate.
### Decision
Record it, do not route around it. One decision is the owner's: remove the legacy check in his local helper (already noted there as pending removal; content policy is a separate railguard, not this manifest) OR add a submitter-provided attestation field to the app seam, set out loud by whoever submits, never defaulted. Either way the adapter after it is a thin local module, and one CPU background run through the app is the recorded proof that follows. Health stays generic and honest until then; a proven runner is still never claimed as a proven app path.
### Consequences
Live dispatch stays unwired, nothing uploads, no quota is spent, and the next step is a named owner choice instead of an agent quietly signing something.
### Resolution — owner decisions, 2026-12-11 (voice)
The owner decided all three open items in one call: (1) the merged Kaggle code sitting under this repo's MIT licence is fine ("I don't care"); (2) "we don't need the old safe for work thing" — the legacy sfw_attestation check is removed from his local helper (done same day, helper tests green; content safety stays with his separate railguard, not this manifest); (3) the old kaggle-overflow repo may be deleted now that the merge is tested. He also approved the public GitHub push, noting it was only on hold for these nods, and deferred the 4090 GPU spike until the GPU frees up. With the check gone, the transport adapter in local config is unblocked and one recorded CPU background run through the app is the proof that follows.
### Proof — same day
Transport configured owner-locally (module:factory + kernel id + internet flag, all outside this repo; auth only through the secure credential route). One app-API run: background, CPU, zero GPU quota, synthetic image — done in 68.0s, pulled back and hash-verified, QA recorded (alpha present, 70.39% transparent), routing reason stored. Live quota snapshot read through the same route at dispatch (22.93 GPU h remaining). The app path is now proven for the background recipe; GPU recipes through the app remain untested until the spike.

## 0015 — Dedicated UI audit: paused means paused, choices survive a refusal, phone gets its screen back
- Date: 2026-12-11 · Status: Accepted
### Context
A fresh UI-only pass at the owner's word (no GPU, no Kaggle): synthetic instance, 127 assets across four projects (one 120-frame stress grid, long filenames, a failed run, a paused queue), every page and state at 1680/900/390/360, click-throughs for the routing switch in all three modes, a blocked ineligible submit, the never-upload project, mask painting, compare flip/1:1, and a 14-stop keyboard pass. Zero console errors and zero page-level horizontal overflow at every width, before and after. Full critique: _history/2026-12-11-ui-audit-critique.md.
### Decision
Six defects, all fixed in the same pass and pinned by tests where they are logic: (1) a paused queue still promised a countdown — the library pill said "Time left under a minute" and the queue page said "safe to walk away" in the same breath as "Paused"; paused now says paused in both places, and the per-image rate is human ("under a second", not "0.092s"). (2) A blocked form submit threw away the tool and routing the user had picked, then advised "run it locally below" on a form reset to the default tool; the 409 redirect now carries recipe+routing back and the library re-selects them. (3) Every <summary> disclosure was 32px tall, under the 44px touch floor in DESIGN.md — now 44px+. (4) On phone the top block (nav, projects, new-project form, routing bar) ate ~600px before content on every page and grew with the project count; the project list is height-capped with internal scroll at <=820px and the routing bar compacts at <=640px (label hidden, buttons one row). (5) Two different long filenames truncated to the identical string with no way to tell them apart; card names now carry the full path as their title, in the library and on the duplicates page, whose card thumbnails also used a raw #111 instead of the surface token. (6) The empty-library copy said "create one on the left" — on phone the form is above, not left; the copy is now true at every width.
### Consequences
Nothing visual changed on desktop beyond the taller disclosures and the paused pill. F-030. Unchecked, named in the critique: axe scan (no tooling), the busy-state routing bar re-shot at phone width in this pass (text/dot only differ; the bar was verified in the routing pass and re-verified in unknown state here), loading state (server-rendered pages).

## 0016 — 4090 GPU spike: local SeedVR2 and BiRefNet are live-proven; edit tools still wait for a real inpaint model
- Date: 2026-12-11 · Status: Accepted
### Context
The deferred spike (design step 1) ran on the owner's 4090 with his go-ahead, GPU probed free first (only a short on-demand job from another session was resident; nothing was unloaded or fought). Starting state recorded and restored: ComfyUI/Ollama/SillyTavern off (on-demand rule), InvokeAI up, the other session's API server finished its own work and exited on its own during the spike.
### Decision
Local GPU claims are now earned, narrowly: faithful-enhance and upscale (SeedVR2) and background (BiRefNet lite ONNX) are working-local-gpu, with the measured rates and QA in docs/models.md. Weights were downloaded from the pinned official revisions into quarantine, sha256-verified against the repo pins, Defender-scanned, and installed in the shared store (SeedVR2 UNET + VAE, BiRefNet lite). The status-label change is an intentional behaviour change: the capabilities test that pinned "gpu-untested" now pins "working-local-gpu" (classification: intentional/expected, this ADR is the decision it protects). Edit tools (expand, object removal, old photo) stay template-needed: the Klein stack exists on the machine, but 0013 already proved Klein fails both jobs — the missing piece is a real inpaint/edit model passing the daylight test locally, not files or nodes.
### Consequences
Local rates replace "unknown until the spike" in the engine estimate (8s warm at 1080p 2x). Kaggle routing and its T4 rates are unchanged — they were always labelled by source. Remaining install work (app install on the box, services panel row, site tile) is a separate step, not part of this spike.

## 0018 — Missing source files answer a clean 404, never a 500; the install smoke project is removed from the installed copy
- Date: 2026-12-11 · Status: Accepted
### Context
Live find on the installed copy the same evening as 0017: the owner started the app from the panel, opened it, and the one imported asset (the install pass's own synthetic smoke image) rendered a broken thumbnail and a 500 on its image view. Root cause chain, all evidenced in the app's own logs: the smoke import pointed at a file inside the install pass's temp pile, the temp pile was trashed at close (correctly, per the one-temp-pile rule), and the thumbnail/asset-image/output-image endpoints had no existence check, so a missing file threw an unhandled FileNotFoundError — 500 with a traceback, which also lit the panel row's error flag. A second, earlier confusion the same evening traced to timing, not code: an agent verification cycle stopped the app seconds after the owner's own start click, so his start appeared to fail; his next start (20:55 EST) succeeded and stayed up.
### Decision
Two fixes. (1) Code: `/thumb/{id}`, `/api/v1/assets/{id}/image`, and `/api/v1/outputs/{id}/image` check the file exists and answer a clean 404 (`file_missing` on the API routes) instead of throwing. Pinned by a regression test that fails on the old code. Classification of the new test: regression — it restores the honest-error behaviour the API contract already promised. (2) Data: the "Install smoke test" project is removed from the installed copy's database (rows only; its output file in the outputs folder is a keeper record and stays on disk) — a synthetic test shell with a dead source file has no place in the owner's library. The Desert Stalker project is untouched.
### Consequences
An asset whose file is later moved or deleted now degrades to a plain 404 in the UI instead of breaking pages and flagging the panel row. Install/smoke procedures should import from a keeper location, not a temp pile, until a project-delete route exists; noted for the install docs. No status labels change; no new feature ID (hardening of F-001/F-013 surfaces).

## 0019 — Import row rebuilt as three parallel blocks at one control height
- Date: 2026-12-11 · Status: Accepted
### Context
The owner opened the installed app the evening of 0017 and reported the Add images panel's layout "a little bit off": the three import options did not line up. Harsh rendered review (1920/1100/390, headless Chromium, plus the owner's own Windows screenshot, which shows it strongest) confirmed six defects, all in the import row: the third label sat on a lower baseline (flex row, align-items:end, unequal group heights); the file-pick boxes were taller than the path input and button (file input height is driven by the selector button's 44px min-height plus the input's own padding and border, >=62px against 44px controls); the third option had no block structure of its own; the selector button was cramped in its box; the path width came from an arbitrary size attribute; the row left dead space at full width. The rest of the page checked clean at all three widths. Full critique: _history/2026-12-11-import-layout-critique.md.
### Decision
The import row is a three-column grid of parallel blocks (path block spans both columns at mid width, single column stack on phone). Every control in the grid is pinned to one height (48px) and the file-selector button is sized to fit inside it with the standard token padding, so the three labels share one baseline and the three controls share top and bottom edges at every width. Markup and CSS only: no wording, behaviour, route, or API change; the global file-selector rule is untouched (the sizing override is scoped to the import grid).
### Consequences
F-032. Verified rendered before/after at full, half and phone widths with a second critique pass against the defect list (all six closed, nothing else on the page moved), zero console errors, 128 tests green, security scan clean. The code itself was swept into the 0018 commit and its publish snapshot by the parallel pass running the same evening (working tree was shared); the installed copy received the two changed files in this pass (hash-verified against the repo), was restarted through the panel, and was verified serving the new markup with the fixed row rendered in the box's own browser — left running, as the owner had started it.

## 0017 — Installed on the 4090: app, panel row, site tile; first real project shelled
- Date: 2026-12-11 · Status: Accepted
### Context
The spike (0016) passed and the owner unparked the install the same evening, asking live where his homepage tile was. Placement and port were already decided (0003: custom-tools home, port 8912 in the 8910–8919 block); 8912 was verified free on the box before install.
### Decision
Install exactly as recorded in docs/install/README.md: repo copy (with .git, origin = the public repo) in the custom-tools folder, uv-managed CPython 3.12 venv (the numpy 2.5.5 pin has no wheel for the box's Python 3.11 — the venv interpreter is part of the install contract), requirements + onnxruntime, local config with engine `local` against the verified model store and ComfyUI, no Kaggle transport configured on this install. Panel row in the local services panel (win-port, repo launcher, app log files inline) and a homepage tile in the 4090 Local section, both worded to explain the tool in one line. The app is left stopped, on-demand, matching every other tool on that panel. A first real project shell was created in the installed app at the owner's word — "Desert Stalker background image enhancement", routing preference local, upload policy ask, plan + checklist copied into docs/ of this repo and referenced from the project config; no images imported, no jobs run.
### Consequences
Verification is rendered, not asserted: panel start/stop cycle with the real pid and inline logs, the app's own UI, a real CPU job hash-verified on disk, and the homepage rendered as both the owner and the restricted household identity (tile present for one, absent with its whole section for the other). Other-AI operating instructions now live in three synced places: README (repo), docs/AI_GUIDE.md, and the install folder's README.install.md. Remaining roadmap is unchanged: a real inpaint/edit model for the template tools, tiled upscale, WebP policy, video.

## 0020 — Desert Stalker project is local-only by hard setting; progress lives in a master checklist
- Date: 2026-12-11 · Status: Accepted
### Context
The first real project (0017) was shelled with upload policy ask and routing preference local. The owner then made local-only a hard restriction, with the reason stated plainly: the game's mature content would breach Kaggle's policies, so an upload would put the account at risk. He also asked for a master tracking checklist of every image to be enhanced — checked off automatically as work completes, and kept current as new images appear in the source folder — and for the on-disk project folder to exist where he can see it.
### Decision
The installed app's project (id 2) is set to upload policy never through the API (the never-upload setting that overrides every routing mode and per-job override), routing preference local; its config notes state the rule and the reason verbatim. The inventory source is the tracker project's gallery folder, declared read-only for this project (enumerate and copy out; the projects stay separate and nothing is written into the tracker folder). Progress is tracked in MASTER-CHECKLIST.md in the project root: one row per image, checked off in the same pass that enhances, QA-passes, and installs it; every chunk starts with a read-only re-scan of the source folder so new images gain pending rows automatically; the header always carries total rows, checked-off, needs-review, pending, and last re-scan date. Plan and checklist updated in both copies (docs/ and the owner's working docs).
### Consequences
Seeded honestly: the 11 verified d2e-67–71 frames are rows marked installed, and the header carries the enumerated count (19,512 image files, plain listing) marked as a count, not rows — the running AI's first job is the full inventory that turns the count into rows before any batch work. No app code changed; no status labels change; no new feature ID (project policy and docs only).

## 0021 — Dry-run honours queue scope; Desert Stalker QA band anchored on the local app output
- Date: 2026-12-11 · Status: Accepted
### Context
Two finds from the chunk-001 pilot (Day1 SceneA, run live on the installed copy at the owner's instruction). (1) POST /api/v1/dry-run silently ignored the scope fields /queue accepts (asset_id, asset_ids, q, status, collection) and always reported whole-project counts: a one-image dry-run for a 132-image project answered total 132. (2) The Desert Stalker checklist's QA band said "mean shift within ±1"; that bound came from the Kaggle batch's metric script, whose signed mean for its winner was −0.51. The proven local output of the same reference frame (d2e-67) measures mean_shift −1.07 in the app's own QA — the old band would flag the approved local reference itself.
### Decision
(1) dry_run takes the same scope fields as /queue and counts only the scoped assets; the response echoes the applied scope. Regression test pins asset_id, asset_ids, and q scoping (fails on the old code). Classification: regression — the guide documents one scope model for queue and dry-run alike, and the endpoint silently answered a different question than the one asked. (2) The checklist band (both copies) is re-anchored on the local app output every batch actually produces: PSNR ≥ 40 and mean delta 0.8–2.0 unchanged; mean shift within ±0.6 of the local reference −1.07. The pilot re-verified the anchor live: an app run on d2e-67 reproduced the spike's local output byte-for-byte (sha256 match) with QA PSNR 42.14 / mean delta 1.37 / mean shift −1.07 / unchanged 82.01%.
### Consequences
Scoped dry-runs now agree with scoped queues (the MCP dry_run tool forwards arguments, so it gains the fix for free). The QA band no longer condemns the reference frame it was built from; the calibration note is written into the checklist itself so the next reader sees why the number moved. No status labels change; no new feature ID (hardening of the dry-run surface + project docs).

## 0022 — Desert Stalker QA gates are mean shift + SSIM + visual; PSNR/delta demoted to reference numbers
- Date: 2026-12-11 · Status: Accepted
### Context
The chunk-001 pilot ran all 132 Day1 SceneA frames through the approved recipe. Against the checklist's original numeric band (PSNR ≥ 40, mean delta 0.8–2.0, calibrated on the single d2e-67 reference frame), 125 of 132 frames "failed" — while every frame passed the full visual check (full frame plus zoomed texture crop), the relight invariant (mean shift) sat at −1.36..−1.02 on all 133 pilot runs against the reference's −1.07, and SSIM global held 0.9875–0.9992. A controlled re-run isolated the cause: the tracker gallery's own, more heavily compressed copy of d2e-67 enhances to the same metric family as the reference (PSNR 41.43, delta 1.367), so input compression is not the driver. Input texture is: across the 132 frames, mean-gradient texture correlates −0.92 with PSNR and +0.97 with mean delta (reference texture 0.25–0.31; SceneA median 0.88). PSNR and mean delta against the original measure how much fine detail the input carries — the recipe rebuilds that detail — not whether the enhancement stayed faithful.
### Decision
The checklist's QA gates (both copies) are now the two invariants that detect the failure modes the band exists for — mean shift within ±0.6 of the local reference −1.07 (relight/colour) and SSIM global ≥ 0.98 (structure) — plus the unchanged full-size visual check and zoomed crop. PSNR, mean delta, and unchanged % stay in every ledger row as reference numbers, not gates. The recipe, seed, model, and thresholds of the enhancement itself are untouched; this corrects the measuring stick, with the evidence written into the checklist itself.
### Consequences
All 132 pilot frames pass the corrected gates and install; their ledger rows carry the full metric set either way, so the record does not hide the numbers that prompted the change. Future chunks gate on shift + SSIM + visual; a frame failing those is a genuine flag for NeedsReview. No app code changed; no status labels change; no new feature ID (project QA documentation).

## 0023 — Install layout converted: real copy is the Repos clone, Programs entry is a junction
- Date: 2026-12-11 · Status: Accepted
### Context
The 0017 install put a full git copy of this repo in the owner's custom-tools folder under Programs, while the canonical clone also lived under Repos — two diverging copies of the same repo on one machine, with the fixes from 0018/0019/0021 committed in one and carried as uncommitted changes in the other. The owner's standing layout rule (2026-12-11) is that all GitHub repos live under Repos first, and a Programs entry for a repo is only a shortcut link (directory junction) pointing at it. The conversion was deliberately deferred until the Desert Stalker chunk-001 pilot finished, so the running pilot was never disturbed mid-run.
### Decision
The conversion is done, in the order the risk demanded: (1) the Programs copy's uncommitted changes were diffed against the current repo tree and every code difference was confirmed already committed in the repo before anything moved — only local-only state differed; (2) the app was stopped through the services panel and the database (with WAL) and local config backed up into `_backups\` under the dated-name convention; (3) the Repos clone was pulled current on the published main, the install's local-only state (`data\`, `_backups\`, `README.install.md`) migrated into it at the same relative locations (all git-ignored; clone status stayed clean), and the venv recreated inside the clone per the install contract (uv-managed CPython 3.12.16, requirements pins + onnxruntime) — the venv physically lives in the clone and the launcher reaches it through the Programs path; (4) the old Programs folder was renamed to a dated holding name in the same folder, not deleted, and a directory junction was created at the Programs path pointing at the clone, so the panel row, launchers, site tile, and every recorded path work unchanged.
### Consequences
Verified through the Programs path: panel start with the real pid, HTTP 200 on `/` and `/api/v1/health`, project id 2 read back through the API with upload policy `never` and its 134 assets / 134 done runs intact, and one real CPU convert job on a synthetic image completed through the API with its output verified on disk (the smoke project's rows were then removed from the database, foreign-key check clean). There is now exactly one real copy of the repo on the machine; the sync-the-install step in every future fix pass is gone. The held pre-conversion folder stays until the owner calls for its removal; its location is recorded in the machine's program linkage map, which was updated in the same pass. No app code changed; no status labels change; no new feature ID (install layout + records).
