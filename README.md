# AI Local Tools

A local AI image tools platform: drop in single images or whole folders, pick a tool in plain words, walk away, come back to tracked results with full-quality before/after and QA numbers. Library-first, resumable by hash, originals never modified. ComfyUI is a hidden engine; this is not a generation canvas (use a dedicated canvas app for hands-on generation) and not a node editor.

API-first: every capability is a versioned REST route under `/api/v1`; the human UI, CLI, and MCP server are all clients of it. AIs are first-class users — start at [docs/AI_GUIDE.md](docs/AI_GUIDE.md) or `GET /api/v1/capabilities`.

## Tools, honestly

| Tool | Status |
|---|---|
| Make it cleaner (faithful enhance, SeedVR2) | **Working (local GPU, live-tested 2026-12-11)** |
| Make it bigger (upscale 2x/3x/4x/longest edge, SeedVR2) | **Working (local GPU, live-tested 2026-12-11)** |
| Cut the background (BiRefNet: transparent/black/white/custom) | **Working (local, live-tested 2026-12-11)** |
| Expand the canvas (outpaint) | Mock working · edit graph template needed |
| Object removal (paint a mask) | Mask UI + mock working · edit graph template needed |
| Fix faces (GFPGAN) | Mock working · interface only |
| Clean a document (deskew/crop/whiten/contrast) | **Working (CPU)** |
| Restore an old photo | Mock working · edit graph template needed |
| Convert format (EXIF stripped) | **Working (CPU)** |
| Near-duplicates, contact sheets, rename plan | **Working (CPU)** |
| Video | Later, docs only |

Local GPU status was earned on the target machine on 2026-12-11 (DECISIONS 0016): SeedVR2 enhance/upscale and BiRefNet background ran live on the owner's 4090 with hash-verified weights — a 1920x1080 frame at 2x took 7.98s warm / 17.8s cold, output inside the Kaggle reference pair's own variance (PSNR 47.16). The edit tools still honestly say "template needed": no inpaint/edit model has passed the quality gate yet (DECISIONS 0013). Rates and pins: [docs/models.md](docs/models.md).

## Where jobs run

A switch at the top of every page: Auto (local GPU first, Kaggle free quota when it is busy), Local only, or Kaggle only — saved, with GPU busy/free and quota beside it, plus a per-job override and a per-project upload policy (ask by default / allow / never; never-upload beats everything). Every run says where it ran and why. The internal Kaggle engine package (`ai_local_tools/kaggle/`: quota gate, validators, the one runner kernel live-proven 2026-12-11, measured per-recipe rates) is in, and the app path through it was proven end to end on the owner's machine (DECISIONS 0014). Live dispatch goes through one owner-local transport seam named in local config only ([docs/kaggle.md](docs/kaggle.md)); an install without that seam configured fails Kaggle jobs plainly and uploads nothing. The contract is [docs/kaggle-engine-interface.md](docs/kaggle-engine-interface.md).

## Installed on the owner's machine (for other AIs)

Since 2026-12-11 this app is installed on the owner's 4090 PC at `AI-Workspace\Programs\CustomTools\AILocalTools` (layout-relative; the same folder holds a short `README.install.md` — read it first if you are standing in that folder). It is also public here: github.com/hneilpro/ai-local-tools.

- Start/stop: the owner's local services panel (127.0.0.1:8911, row "AI Local Tools") or the `start-ai-local-tools.ps1` / `stop-ai-local-tools.ps1` launchers in the install folder. Port 8912, 127.0.0.1 only, no login. On-demand only: no autostart, no service — start it when you need it, stop it when you finish, and leave it stopped.
- Use it API-first: `GET /api/v1/capabilities` before claiming any tool works, dry-run before big batches, submit + poll, jobs are hash-idempotent. Full guide: [docs/AI_GUIDE.md](docs/AI_GUIDE.md).
- Measured on that machine (2026-12-11): SeedVR2 2x on a 1920x1080 frame ≈ 8s warm (≈18s cold, once per ComfyUI session); BiRefNet background ≈ 11.5s per 1080p frame. Models live in the shared store (`AI-Models`: SeedVR2 under `diffusion_models` + `vae`, BiRefNet lite under `background_removal`) — never re-download or copy weights into this repo.
- GPU manners on that box: it is shared and on-demand. Check the queue/GPU state first (the routing endpoint reports it), never kill another program's process, and restore whatever you found (e.g. reload a resident Ollama model you unloaded, verify the app that uses it) when your window ends.
- One standing project already exists in the installed app: "Desert Stalker background image enhancement" (local routing only, upload policy ask). Its plan and per-image checklist live in this repo: [docs/desert-stalker-background-enhancement-plan.md](docs/desert-stalker-background-enhancement-plan.md) and [docs/desert-stalker-background-enhancement-checklist.md](docs/desert-stalker-background-enhancement-checklist.md) — read both before touching that project.
- Never put the owner's name, credentials, tokens (the Kaggle token above all), generated images, or machine data files in this repo — the scanner fails closed on all of them.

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
