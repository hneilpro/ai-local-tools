# v1 UI harsh critique — 2026-12-11
Synthetic demo data only. Viewports 1600 / 900 / 390. States: empty, populated, error banner, compare, mask painted, queue paused+queued+failed+done, QA, duplicates, settings. Click-through: queue form -> queue page with the run visible. Console: two favicon 404s, fixed; re-capture clean.
Scores: hierarchy 4/5, spacing 4/5, type 4/5, contrast 5/5, state coverage 5/5, feedback placement 5/5, consistency 4/5, anti-generic 5/5.
Defects found and fixed same pass:
1. Card thumbnails stretched tall (height attribute beat aspect-ratio) -> height:auto.
2. Native blue radios/sliders fought the amber system -> accent-color token.
3. Transparency checkerboard sat under the Before image, invisible -> checkerboard on the After layer itself.
4. Phone header ate half the screen before content -> tag/engine note hidden, compact project row.
5. Sidebar input/button touched the divider -> full-width, min-width 0.
6. Favicon 404 console errors -> inline SVG icon.
Unchecked: live GPU states (no GPU by design), axe scan (no tooling installed; keyboard labels/focus built in, manual pass via tab order in markup), real Windows launcher.

## Audit closeout pass — 2026-12-11
Independent-audit fixes reviewed against rendered screenshots (library, queue with inline log open, QA, compare full+phone, mask phone painted, settings): plain tool names and QA labels everywhere, queue/QA thumbnails, human time-left, disabled preview tools before a project exists, raw engine JSON behind Advanced, folder-drop readEntries batching (big folders no longer truncate), mask paint no longer drags/selects the image, parallel-read regression test.
Defects found in this pass and fixed same pass:
1. Queue pill claimed "Running by itself" with 0 queued/0 running -> "Idle — starts by itself" when idle, running label only when busy.
2. File-picker button 36px, under the 44px touch floor in DESIGN.md -> 44px.
3. Queue thumbnail placeholder used a raw colour -> surface-raised token.
Re-captured library and queue (inline detail open) on the fixed code: zero console errors, zero horizontal overflow. CSS/JS still inside budget.
Unchecked, unchanged: live GPU states, real Windows launcher, axe scan.
