# TIMELINE.md — AI Local Tools
Newest on top. Raw output in `_logs/`; curated critique in `_history/`.

## Unreleased
### Added
- GPU spike pending: ComfyUI version/nodes, model hashes, one timed frame, look check, BiRefNet, edit templates. Nothing GPU is claimed until then.

## 2026-12-11
### Added
- v1 built off-machine with no GPU contact: core, queue, chaining, nine recipes, CPU tools, Ren'Py adapter, true-black UI, API v1 with parity, MCP, CLI client, launchers and install snippets (F-001..F-020, DECISIONS 0001-0007).
### Added (routing)
- Auto / Local only / Kaggle only: persisted switch on every page, per-job override, per-project upload policy (ask/allow/never, never wins), GPU busy detection with honest unknown, Kaggle eligibility + quota planning estimate, 409 guidance with exact payloads, run routing reason, internal Kaggle engine seam + contract (F-021..F-024, DECISIONS 0009). Engine package not installed yet: Kaggle jobs fail plainly, nothing uploads, no quota spent.
### Fixed
- Audit UI pass: plain names/labels, queue and QA thumbnails, human time-left, idle vs running queue state, folder-drop batching, mask drag, parallel-read regression test (F-001, F-003, F-008, F-013, F-015, F-016).
### Security
- Public-repo fail-closed scanner, hook, CI; sandbox, token, CSRF/Host tests (F-020).
