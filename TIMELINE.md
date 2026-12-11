# TIMELINE.md — AI Local Tools
Newest on top. Raw output in `_logs/`; curated critique in `_history/`.

## Unreleased
### Added
- GPU spike pending: ComfyUI version/nodes, model hashes, one timed frame, look check, BiRefNet, edit templates. Nothing GPU is claimed until then.
- Kaggle live proof pending: drop in the live-proven consolidated kernel template, configure the owner's reviewed transport/auth in local config, one real dispatch/poll/pull with hashes and quota cost recorded here. Background/expand/object-remove eligibility waits for its own live evidence.

## 2026-12-11
### Added
- v1 built off-machine with no GPU contact: core, queue, chaining, nine recipes, CPU tools, Ren'Py adapter, true-black UI, API v1 with parity, MCP, CLI client, launchers and install snippets (F-001..F-020, DECISIONS 0001-0007).
### Added (routing)
- Auto / Local only / Kaggle only: persisted switch on every page, per-job override, per-project upload policy (ask/allow/never, never wins), GPU busy detection with honest unknown, Kaggle eligibility + quota planning estimate, 409 guidance with exact payloads, run routing reason, internal Kaggle engine seam + contract (F-021..F-024, DECISIONS 0009). Engine package not installed yet: Kaggle jobs fail plainly, nothing uploads, no quota spent.
### Added (Kaggle engine package)
- Overflow lane merged in as `ai_local_tools/kaggle/`: quota gate, pre-push validators, kernel metadata, dataset cache helpers, smoke/batch templates, engine implementing the interface contract (idempotent dispatch, upload-safe renamed allowlist, kernel-template injection + summary hash verification, no partial success), docs/kaggle.md (F-025..F-026, DECISIONS 0011). Measured SeedVR2 rate (~40s/frame + ~3.6 min setup) replaces the planning allowance. Code present, live dispatch not wired yet: consolidated template is a marked placeholder and no transport is configured, so Kaggle jobs fail plainly, nothing uploads, no quota spent, eligibility unchanged (enhance/upscale only).
### Fixed
- Audit UI pass: plain names/labels, queue and QA thumbnails, human time-left, idle vs running queue state, folder-drop batching, mask drag, parallel-read regression test (F-001, F-003, F-008, F-013, F-015, F-016).
### Security
- Public-repo fail-closed scanner, hook, CI; sandbox, token, CSRF/Host tests (F-020).
