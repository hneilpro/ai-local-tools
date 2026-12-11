# Merge UI harsh critique — 2026-12-11

Scope: the text the Kaggle merge put in front of a person — routing bar, busy note, eligibility and reason text, blocked-submit error, queue headlines and inline log. Synthetic instance only (mock engine, configured busy-GPU override, six generated frames, queue paused with done/queued/failed runs), headless Chromium, viewports 1600 / 900 / 390. Baseline captured before any fix; states: library with tools, busy note, eligibility disclosure open (after it existed), ineligible error reached by actually clicking Expand + Kaggle only + Queue, queue with every inline log open, compare, empty filter. Zero console errors or warnings and zero horizontal overflow at every width, before and after. Keyboard: disclosure summary focusable and opens on Enter, routing switch focusable.

Scores after fixes: hierarchy 4/5, spacing 4/5, type 4/5, contrast 5/5, state coverage 5/5, feedback placement 4/5, consistency 4/5, anti-generic 5/5.

Defects found in the baseline and fixed same pass:
1. The busy note hand-listed "Eligible tools: Make it cleaner, Make it bigger" — background had been eligible since DECISIONS 0012 and the page never said so. A hand-list next to a gate always drifts. Now generated from routing.KAGGLE, and the note warns that big upscales near 3x can take far longer than the measured-rate estimate (0013 cliff), pointing at the disclosure.
2. Eligibility reasons were invisible in the UI until a submit was blocked — the API knew, the person found out by failing. New "What can run on Kaggle, and why" disclosure in the Where-this-project-may-run panel, generated from the same gate, plain name first, full reason muted underneath, measure capped, wraps cleanly on phone. First cut lost the summary triangle to display:flex; caught on re-capture and fixed.
3. Auto stored the entire eligibility paragraph as the run's routing_reason, so the queue showed a ~300-character bold headline that pushed Cancel/Compare off their row at full width. The stored reason is now a headline ("Local — 4090 busy, but this tool cannot run on Kaggle yet"); the evidence rides in kaggle_eligibility and the disclosure.
4. A blocked ineligible form ended "Pick Kaggle or queue locally anyway below" — advising the exact choice that just failed. The next step is now per refusal code (ineligible, never-upload, quota, chain), and each one exists.
5. Per-job routing radios floated centred above their labels (the grid label rule), reading as five unattached dots. Inline flex labels at the 44px floor.
6. "Queue 0 image(s)" stayed a live amber primary on an empty filter. Disabled when nothing is shown.

Not defects, checked: routing bar wraps without overflow on phone, current mode filled, dot plus words; long error banner wraps inside its border at 390; inline logs open under their own run; compare unchanged; true black and tokens throughout; CSS 11.3 KB of the 14 KB budget, JS untouched.

Regression: F-021..F-024, F-028 re-checked in the rendered page and by the full suite; F-003 tool cards, F-013 queue, F-015 compare viewed unchanged apart from the fixes above. New test pins defects 1-4. Cross-view: the routing bar and queue headline appear on every page — library, queue and compare all re-captured.

Unchecked, named: axe scan (no tooling installed, unchanged from v1); real GPU probe and real Kaggle dispatch (transport blocked, DECISIONS 0014); loading state (server-rendered pages, nothing async to load in these views); a project with no images at all (empty filter covered the empty state; the no-project preview was validated in v1 and untouched here). Performance: no measurable change — one disclosure of static text, no new request, no JS.
