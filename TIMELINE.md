# TIMELINE.md — AI Local Tools
Newest on top. Raw output in `_logs/`; curated critique in `_history/`.

## Unreleased
### Added
- GPU spike pending: ComfyUI version/nodes, model hashes, one timed frame, look check, BiRefNet, edit templates. Nothing GPU is claimed until then.
- Kaggle app-path proof pending: configure the owner's reviewed transport/auth in local config, one real dispatch/poll/pull through the app with hashes and quota cost recorded here. The runner itself is live-proven (below); expand and object removal wait for a real masked inpaint/outpaint template, locally proven first.

## 2026-12-11
### Added
- v1 built off-machine with no GPU contact: core, queue, chaining, nine recipes, CPU tools, Ren'Py adapter, true-black UI, API v1 with parity, MCP, CLI client, launchers and install snippets (F-001..F-020, DECISIONS 0001-0007).
### Added (routing)
- Auto / Local only / Kaggle only: persisted switch on every page, per-job override, per-project upload policy (ask/allow/never, never wins), GPU busy detection with honest unknown, Kaggle eligibility + quota planning estimate, 409 guidance with exact payloads, run routing reason, internal Kaggle engine seam + contract (F-021..F-024, DECISIONS 0009). Engine package not installed yet: Kaggle jobs fail plainly, nothing uploads, no quota spent.
### Added (Kaggle engine package)
- Overflow lane merged in as `ai_local_tools/kaggle/`: quota gate, pre-push validators, kernel metadata, dataset cache helpers, smoke/batch templates, engine implementing the interface contract (idempotent dispatch, upload-safe renamed allowlist, kernel-template injection + summary hash verification, no partial success), docs/kaggle.md (F-025..F-026, DECISIONS 0011). Measured SeedVR2 rate (~40s/frame + ~3.6 min setup) replaces the planning allowance. Code present, live dispatch not wired yet: consolidated template is a marked placeholder and no transport is configured, so Kaggle jobs fail plainly, nothing uploads, no quota spent, eligibility unchanged (enhance/upscale only).
### Added (Kaggle runner, live evidence)
- The one runner kernel (`ai-tools-runner`) was live-tested on Kaggle in four runs and reconciled into the package the same day (F-027..F-028, DECISIONS 0012), replacing the placeholder and the manifest shape guessed for it — the engine now assembles the runner verbatim plus JOB_CONFIG/EMBEDDED_INPUTS and reads its real `images` summary. Background, CPU kernel: pass with caveats (67.7s, three modes, one portrait, zero GPU quota; fringe on white, one wedge kept). Upscale: pass with the limit probe (2x 34.9s, PSNR 43.54; 3x/5760px 18.7 MP 78.2s, no OOM, no gain over 2x; 4x untested and refused). Expand: quality failed, blurred smear — not a tool, not eligible. Object removal: conditional (small, soft, dark; patch is blur) — not eligible until it can be gated and the seam carries a mask. First live run also found and fixed a real bug: raw JSON embedded as Python (`NameError: 'false'`), now `json.loads` of a string with a regression test that executes the assembled script. No quota was spent by the reconciliation itself; the app path through a transport is still unproven and health() says so.
### Fixed
- Audit UI pass: plain names/labels, queue and QA thumbnails, human time-left, idle vs running queue state, folder-drop batching, mask drag, parallel-read regression test (F-001, F-003, F-008, F-013, F-015, F-016).
### Security
- Public-repo fail-closed scanner, hook, CI; sandbox, token, CSRF/Host tests (F-020).
