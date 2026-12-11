# AGENTS.md — AI Local Tools

Read first: README.md, DESIGN.md, DECISIONS.md, FEATURE_REGISTRY.md, docs/AI_GUIDE.md.

## Hard rules
- API-first parity: every capability is an `/api/v1` route first. No UI-only features, no API-only features (except health/docs/capabilities). The UI posts to the API; CLI and MCP are HTTP clients. A parity test checks every recipe exists in capabilities and the UI — keep it passing.
- Honest status: working-cpu / mock-working-gpu-untested / interface-only, in UI, API, README, registry. Never upgrade a label without a live test on the target machine, recorded in TIMELINE.md.
- Originals are never modified, moved, renamed, or auto-deleted. Outputs are temp-then-rename, hash-verified, idempotent by hash.
- The app never imports torch. GPU work goes to ComfyUI over HTTP or a subprocess.
- Never invent ComfyUI node names. Verified graphs or owner-exported templates only.
- Public repo: no media, data, DBs, weights, secrets, names, emails, hostnames, or local paths in tracked files. Placeholders like `<workspace>`. Run `python scripts/security_scan.py` before every commit; hook and CI enforce it.
- 127.0.0.1 default, Host check, CSRF for browsers, token required off-localhost, paths sandboxed to allowed_roots, no shell/exec route ever.
- UI: true-black OLED, plain words before model jargon, one obvious primary action, detail inline under the item clicked, exact result path + Open folder. Every UI change: screenshots at phone/half/full, every state, harsh critique, defects fixed same pass, zero console errors.
- Records same run: DECISIONS.md (numbered, never renumbered), FEATURE_REGISTRY.md (permanent IDs), TIMELINE.md. Raw output in git-ignored `_logs/`; curated history in `_history/`. Backups: one `_backups/` per folder, two newest.
- Classify a broken test before touching it: intentional change, regression, or test bug. Never weaken an assertion silently.
- Tests: synthetic fixtures generated in code only. `python -m pytest -q` green before done.
