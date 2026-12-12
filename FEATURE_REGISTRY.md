# FEATURE_REGISTRY.md — AI Local Tools

Permanent IDs; removed rows stay, marked Removed.

| ID | Feature | Decided | Source | Re-check | Critical |
|---|---|---|---|---|---|
| F-001 | Drag in single images and whole folders; folder path import in place | 2026-12-11 | DECISIONS 0001-0007 | Drop images + a folder; counts rise, originals unchanged | Yes |
| F-002 | Projects/collections library, grid, status dot+label, search/filter | 2026-12-11 | DECISIONS 0001-0007 | Filter by name and status; grid matches | Yes |
| F-003 | Plain-language tool cards with honest status and options | 2026-12-11 | DECISIONS 0001-0007 | Every recipe card visible with status | Yes |
| F-004 | Faithful enhance recipe (SeedVR2 graph, same-size default) | 2026-12-11 | DECISIONS 0001-0007 | Mock run done; graph snapshot test | Yes |
| F-005 | Upscale 2x/3x/4x/longest edge, 8192 tiling refusal | 2026-12-11 | DECISIONS 0001-0007 | Size math tests; mock output dimensions | Yes |
| F-006 | Background transparent/black/white/custom + feather | 2026-12-11 | DECISIONS 0001-0007 | Alpha and solid tests; checkerboard in compare | Yes |
| F-007 | Expand canvas direction/amount/aspect | 2026-12-11 | DECISIONS 0001-0007 | Mock dimensions test | Yes |
| F-008 | Object removal mask UI: brush/erase/undo/clear/zoom | 2026-12-11 | DECISIONS 0001-0007 | Paint, undo, queue; mock result done | Yes |
| F-009 | Face restore and old photo recipes | 2026-12-11 | DECISIONS 0001-0007 | Mock runs; status labelled | Yes |
| F-010 | Document cleanup CPU: deskew/crop/whiten/contrast | 2026-12-11 | DECISIONS 0001-0007 | Synthetic tilted doc test | Yes |
| F-011 | Convert CPU with EXIF stripped; rename plan | 2026-12-11 | DECISIONS 0001-0007 | WebP has no EXIF; plan only | Yes |
| F-012 | Near-duplicates and contact sheets CPU, never auto-delete | 2026-12-11 | DECISIONS 0001-0007 | Group found; sheet written | Yes |
| F-013 | Queue: pause/resume/cancel/retry, crash recovery, measured ETA, inline logs | 2026-12-11 | DECISIONS 0001-0007 | Kill-state restart test; queue screen | Yes |
| F-014 | Chaining across tools | 2026-12-11 | DECISIONS 0001-0007 | Enhance->upscale->background test | Yes |
| F-015 | Compare: slider, flip, 1:1, checkerboard, dimensions, QA, exact path, Open folder | 2026-12-11 | DECISIONS 0001-0007 | Open a finished image | Yes |
| F-016 | QA outliers first: delta, shift, PSNR, unchanged, flicker | 2026-12-11 | DECISIONS 0001-0007 | QA screen + metric tests | Yes |
| F-017 | Ren'Py adapter, history recognition, install/rollback | 2026-12-11 | DECISIONS 0001-0007 | 11-frame fixture test | Yes |
| F-018 | API v1 parity: capabilities, dry-run, idempotency, bulk, SSE, callbacks, errors | 2026-12-11 | DECISIONS 0001-0007 | API contract tests | Yes |
| F-019 | MCP server and CLI as API clients | 2026-12-11 | DECISIONS 0001-0007 | MCP smoke test | Yes |
| F-020 | Security: sandbox, token, CSRF/Host, repo scanner | 2026-12-11 | DECISIONS 0001-0007 | Escape/token/scan tests | Yes |
| F-021 | Routing switch on every page: Auto / Local only / Kaggle only, persisted, GPU + quota hint | 2026-12-11 | DECISIONS 0009 | Flip it, reload, mode sticks; phone no overflow | Yes |
| F-022 | GPU busy detection (VRAM, occupants, ComfyUI queue), honest unknown; Auto overflow | 2026-12-11 | DECISIONS 0009 | Busy/free/unknown tests; busy+allowed routes Kaggle | Yes |
| F-023 | Per-project upload policy ask/allow/never; never beats job and global; per-job override | 2026-12-11 | DECISIONS 0009 | Precedence tests; never-upload 409 | Yes |
| F-024 | Kaggle eligibility, quota estimate, 409 guidance payload, run reason, internal engine seam | 2026-12-11 | DECISIONS 0009 | Capabilities/dry-run/409 tests; fake package test | Yes |
| F-025 | Internal Kaggle package: quota gate, validators, metadata, dataset cache, templates, measured rates | 2026-12-11 | DECISIONS 0011 | Ported unit tests; quota estimate 0.39 h/30 frames | Yes |
| F-026 | Kaggle engine contract: health/quota/estimate/dispatch/poll/pull_verify/run/cancel, template + transport seams, hash-verified landing | 2026-12-11 | DECISIONS 0011 | Fake-transport contract tests; unwired health names the missing seam | Yes |
| F-027 | One Kaggle runner kernel (ai-tools-runner): parameterized tools, pinned hash-verified models, run-folder builder, examples, playbook | 2026-12-11 | DECISIONS 0012 | Runner tests; assembled script executes --dry-run; validator clean on CPU and GPU | Yes |
| F-028 | Eligibility and rates from live verdicts: background CPU with caveats, upscale to proven 3x/5760px, expand quality-failed and object removal conditional kept out | 2026-12-11 | DECISIONS 0012 | Gate tests: CPU needs no GPU snapshot, 4x/8192px refused, ineligible reasons named | Yes |
| F-029 | Eligibility where the choice is made: generated busy-note tool list, "What can run on Kaggle, and why" disclosure, short stored run reasons, per-refusal next steps | 2026-12-11 | DECISIONS 0013, _history/2026-12-11-merge-ui-critique.md | Busy override: three tools named, disclosure opens, ineligible submit says run locally | Yes |
| F-030 | UI audit invariants: paused queue never shows a countdown, blocked submit preserves tool+routing choices, summaries >=44px, phone top block capped/compact, long names titled with the full path | 2026-12-11 | DECISIONS 0015, _history/2026-12-11-ui-audit-critique.md | Paused+queued: pill says paused, queue page has no walk-away line; blocked Kaggle submit returns with the same tool/routing checked; summary height >=44px in the rendered page | Yes |
| F-031 | Installed on the target machine: app in the custom-tools folder (port 8912, engine local, on-demand, left stopped), services panel row with inline logs, homepage tile in the 4090 Local section (owner-only by the local-grid rule), install-folder README for cold-start AIs | 2026-12-11 | DECISIONS 0017, docs/install/README.md | Panel start/stop cycle with real pid + port free after; rendered homepage as owner (tile present) and as the restricted identity (tile + section absent); CPU smoke job done with output hash on disk | Yes |
| F-032 | Import row as three parallel blocks: one shared label baseline, every control pinned to one height (48px), grid widths instead of content sizing, path block spans at mid width and stacks on phone | 2026-12-11 | DECISIONS 0019, _history/2026-12-11-import-layout-critique.md | Rendered before/after at 1920/1100/390: labels on one baseline, control tops and bottoms aligned at all three widths, rest of page unchanged, zero console errors | Yes |
