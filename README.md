# AI Local Tools

A local AI image tools platform: drop in single images or whole folders, pick a tool in plain words, walk away, come back to tracked results with full-quality before/after and QA numbers. Library-first, resumable by hash, originals never modified. ComfyUI is a hidden engine; this is not a generation canvas (use a dedicated canvas app for hands-on generation) and not a node editor.

API-first: every capability is a versioned REST route under `/api/v1`; the human UI, CLI, and MCP server are all clients of it. AIs are first-class users — start at [docs/AI_GUIDE.md](docs/AI_GUIDE.md) or `GET /api/v1/capabilities`.

## Tools, honestly

| Tool | Status |
|---|---|
| Make it cleaner (faithful enhance, SeedVR2) | Mock working · GPU untested |
| Make it bigger (upscale 2x/3x/4x/longest edge, SeedVR2) | Mock working · GPU untested |
| Cut the background (BiRefNet: transparent/black/white/custom) | Mock working · GPU untested |
| Expand the canvas (outpaint) | Mock working · edit graph template needed |
| Object removal (paint a mask) | Mask UI + mock working · edit graph template needed |
| Fix faces (GFPGAN) | Mock working · interface only |
| Clean a document (deskew/crop/whiten/contrast) | **Working (CPU)** |
| Restore an old photo | Mock working · edit graph template needed |
| Convert format (EXIF stripped) | **Working (CPU)** |
| Near-duplicates, contact sheets, rename plan | **Working (CPU)** |
| Video | Later, docs only |

"GPU untested" means exactly that: code complete, tested against mocks and a fake ComfyUI server, never run on the target GPU yet. `scripts/spike_local_gpu.py` is the deferred verification (version, nodes, model hashes, one timed frame, look comparison) and refuses to run while the GPU queue is busy. No speed or quality claim before it runs.

## Where jobs run

A switch at the top of every page: Auto (local GPU first, Kaggle free quota when it is busy), Local only, or Kaggle only — saved, with GPU busy/free and quota beside it, plus a per-job override and a per-project upload policy (ask by default / allow / never; never-upload beats everything). Every run says where it ran and why. The internal Kaggle engine package (`ai_local_tools/kaggle/`: quota gate, validators, templates, measured SeedVR2 rates) is in, but live dispatch is not wired yet — the consolidated kernel template and the owner's reviewed transport are the two seams in [docs/kaggle.md](docs/kaggle.md) — so Kaggle jobs fail plainly today and nothing uploads; the contract is [docs/kaggle-engine-interface.md](docs/kaggle-engine-interface.md).

## Run

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
cp config.example.json data/config.local.json   # edit paths; data/ is git-ignored
.venv/bin/python -m ai_local_tools.app          # http://127.0.0.1:8912
```

127.0.0.1 only, no login, no autostart, works offline (no CDN). Optional `api_token` in local config; required automatically if the bind is ever non-localhost. API paths are sandboxed to `allowed_roots`.

## Shape

Generic core (projects, collections, assets, versioned recipes, runs with chaining, outputs, QA, targets, installs, events) in SQLite; engines (mock, ComfyUI HTTP, BiRefNet subprocess, graph templates); adapters (folder, drag-drop, Ren'Py with history import and install/rollback); CPU tools in Pillow/numpy. The app never imports torch.

Records: [DESIGN.md](DESIGN.md) · [DECISIONS.md](DECISIONS.md) · [FEATURE_REGISTRY.md](FEATURE_REGISTRY.md) · [TIMELINE.md](TIMELINE.md) · [AGENTS.md](AGENTS.md) · [docs/models.md](docs/models.md)

## Security

Public repo, code and docs only. `.gitignore`, `scripts/security_scan.py`, a pre-commit hook, and CI fail closed on media, data, databases, weights, secrets, emails, and local paths. Test fixtures are generated in code. Enable the hook: `git config core.hooksPath .githooks`.

MIT licence. Model weights keep their own licences — see docs/models.md; none are bundled.
