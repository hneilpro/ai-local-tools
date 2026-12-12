# AI Local Tools — guide for AI agents

Base: `http://127.0.0.1:8912` (config-driven). OpenAPI: `/api/openapi.json`, docs UI `/api/docs`, committed schema `docs/openapi.json`. MCP: `python -m ai_local_tools.mcp_server` (stdio). CLI: `ai-local-tools --help`. All four surfaces share one implementation.

Auth: localhost, no token by default. Browser CSRF applies to posts: either GET `/api/v1/health` first, keep the `alt_csrf` cookie, and send it as `X-CSRF` (the bundled client/CLI/MCP do this), or set `api_token` in local config and send `X-API-Token`. Errors are always `{"error":{"code","message","hint"}}`.

First call, always: `GET /api/v1/capabilities` — per-tool status (working-cpu / working-local-gpu / interface-only), engines, models, GPU state. Never tell the owner a GPU tool works while its status says untested.

## On the owner's machine (installed copy)

Installed 2026-12-11 on the owner's 4090 PC at `AI-Workspace\Programs\CustomTools\AILocalTools` (layout-relative), port 8912 as above. Start it via the local services panel (127.0.0.1:8911, row "AI Local Tools") or the `start-ai-local-tools.ps1` launcher in the install folder; stop it the same way (`stop-ai-local-tools.ps1`) and leave it stopped — on-demand only, no autostart. The install folder's `README.install.md` is the short local brief. Local config there: engine `local`, ComfyUI at 127.0.0.1:8188, models from the shared store (`AI-Models`: `diffusion_models\seedvr2_3b_int8_convrot.safetensors`, `vae\seedvr2_ema_vae_fp16.safetensors`, `background_removal\birefnet_lite.onnx` — pins and hashes in docs/models.md). Measured on that GPU (2026-12-11, DECISIONS 0016): SeedVR2 2x at 1920x1080 ≈ 7.98s warm / 17.8s cold; BiRefNet ≈ 11.45s per 1080p frame. GPU is shared: read `GET /api/v1/routing` for busy/free before queueing, never kill another program's process to free it, and restore the state you found when your window ends. One standing project exists: "Desert Stalker background image enhancement" (routing preference local, upload policy never — hard local-only rule, set 2026-12-11) — its plan and checklist are docs/desert-stalker-background-enhancement-plan.md and docs/desert-stalker-background-enhancement-checklist.md in this repo; read both before doing anything in that project.

## Typical workflow (Python)
```python
from ai_local_tools.client import Client
c = Client()  # or Client("http://127.0.0.1:8912", token="...")
print(c.get("/api/v1/capabilities")["gpu"])
pid = c.post("/api/v1/projects", {"name": "Random media"})["id"]
c.post(f"/api/v1/projects/{pid}/import", {"path": "<workspace>/images"})
print(c.post("/api/v1/dry-run", {"project_id": pid, "recipe": "faithful-enhance"}))  # before any batch
c.post("/api/v1/queue", {"project_id": pid, "recipe": "faithful-enhance"},
       headers={"Idempotency-Key": "my-batch-1"})
# poll GET /api/v1/queue, or stream GET /api/v1/events/stream (SSE)
runs = c.get(f"/api/v1/runs?project_id={pid}&status=done")["items"]
for r in runs: print(r["output"]["path"], r["output"]["sha256"], r["output"]["qa"])
```

## curl
```bash
curl -s localhost:8912/api/v1/capabilities
curl -s -H "X-API-Token: $TOKEN" -H "Content-Type: application/json" \
  -d '{"project_id":1,"recipe":"background","params":{"mode":"black"}}' localhost:8912/api/v1/queue
curl -s localhost:8912/api/v1/queue
curl -N localhost:8912/api/v1/events/stream
```

## Recipes and params
- `faithful-enhance` {size_policy: same|keep_2x}
- `upscale` {scale: 2|3|4} or {longest_edge: 3840}
- `background` {mode: transparent|black|white|custom, color: "#101820", feather: 1}
- `expand-canvas` {direction: all|sides|left|right|top|bottom, amount_pct: 25, aspect: "16:9", prompt}
- `object-remove`: multipart `POST /api/v1/assets/{id}/object-remove` with `mask` PNG (white = remove) + optional `prompt`
- `face-restore` {strength: 0.7} · `old-photo` {colorize: 0|1}
- `document-cleanup` {contrast: 1.15} · `convert` {format: webp|png|jpg, quality: 90, longest_edge}
- Chain: `{"project_id":1,"chain":[{"recipe":"document-cleanup"},{"recipe":"faithful-enhance"},{"recipe":"background","params":{"mode":"transparent"}}]}`
- Scope: `project_id` (+ optional `q`, `status`, `collection`), or `asset_ids`, or `asset_id`. The same scope fields apply to `/dry-run` (which echoes the applied scope in its response) and `/queue`. Optional local `callback_url`; `engine`: auto|local|kaggle|mock (mock is test/dev only), or `routing` for the same per-job override. Default comes from the persisted global mode.

## Routing (read this before queueing GPU work)
`GET /api/v1/routing` = mode + GPU busy/free/unknown with evidence + quota + Kaggle adapter state. `POST /api/v1/routing {"mode":"auto|local|kaggle"}` sets the global switch the human sees. Precedence: per-project never-upload > per-job override > global. Project policy: `POST /api/v1/projects/{id}/upload-policy {"upload_policy":"ask|allow|never"}` (default ask — Auto never uploads an ask project silently). Capabilities carry per-tool `kaggle` eligibility; dry-run carries the routing decision, why, and the quota estimate (per-recipe measured rate, source labelled; background is a CPU kernel and spends no GPU quota). Eligible today: faithful-enhance, upscale to the proven 3x/5760px (near that ceiling SeedVR2 time can cliff — an off-runner 5120px 4x took 813.7s; the estimate basis warns, relay it), background with its edge caveats in the reason. Expand quality-failed live both as a reference edit and under true masked Klein inpaint, and object removal is conditional with daylight failed — Klein is not an inpaint model; do not route either to Kaggle or call them proven. A busy/ask/ineligible/never 409 carries `error.guidance`: decision, quota, eligibility, policy, and the exact Kaggle and queue-anyway local payloads — use those, do not guess. Every run stores `engine`, `routing_mode`, `routing_reason` ("Kaggle — local GPU busy"). `routing.kaggle_adapter` says whether live dispatch is wired on this install and names the missing seam if not (the reviewed owner-local transport; the owner resolved the legacy-check decision in DECISIONS 0014 and the app path was proven end to end through the wired transport on his machine the same day — but the seam is per-install local config, never in this repo, so check the adapter state instead of assuming); if it is not wired, say so: Kaggle jobs fail plainly and nothing uploads. Contract: docs/kaggle-engine-interface.md, security, evidence and the seam: docs/kaggle.md.

## Other routes
Projects/assets CRUD-read with pagination (`limit`, `offset`, `total`), upload (multipart), Ren'Py import (`adapter:"renpy"`), history recognition, export, duplicates, rename-plan, contact-sheet, installs + rollback, QA, events, queue pause/resume, run retry/cancel, before/after image URLs on every asset/output.

You may submit GPU jobs freely, big batches included — there is no approval gate and dry-run is optional. Send `submitted_by` (or `X-Submitted-By`) so the queue shows who asked. Only mechanical things refuse you: GPU lease/queue, genuinely insufficient Kaggle quota, never-upload projects, ineligible tools, and hash idempotency. The owner can pause or cancel anything; a cancelled job stays cancelled, do not resubmit around it.

## Meanings and manners
Statuses: original, queued, running, done, failed, cancelled, installed. Re-submitting identical work returns the existing run (hash idempotency) — safe to retry. Dry-run before big batches; report already-done and the estimate basis, never invent a rate. Paths must be under `allowed_roots` (403 with a hint otherwise). Originals are never modified; duplicates are review-only. Mock outputs are labelled mock — never present one as an AI result.
