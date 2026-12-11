# DESIGN.md — AI Local Tools

Visual truth. Tokens normative; one source (CSS `@layer tokens` mirrors this table).

## Overview
One owner, one machine, visual first: big thumbnails, plain words, walk-away queue. Comfortable density. Presets first ("Make it cleaner / Make it bigger / Cut the background"); model names and settings are secondary text, never the headline.

## Colors
| Token | Value | Use |
|---|---|---|
| --color-bg | #000 | True-black OLED page |
| --color-surface | #0a0a0a | Panels, cards |
| --color-surface-raised | #141414 | Raised / open |
| --color-border | #2b2b2b | Borders (elevation on black) |
| --color-text | #ededed | Primary (17:1 on black) |
| --color-text-muted | #a8a8a8 | Secondary (8.6:1) |
| --color-accent | #e9b44c | Primary action, slider, focus family |
| --color-success / warning / danger / info | #5fce8a / #e9b44c / #ff7a6b / #6ec3e8 | Status, always with a text label |
| --color-focus | #ffd479 | 3px outline, 2px offset |

## Typography
Segoe UI / system sans, 16px base, 1.5 line height, 1.2 dashboard scale; Consolas/mono for paths, hashes, logs.

## Layout
232px sidebar + full-width main; below 820px the sidebar becomes a top bar; grid min 190px (140px phone). No horizontal scroll at 320px. Spacing scale 4/8/12/16/24/32/48 only.

## Elevation / Shapes / Motion
Surface lightening + border, never shadow alone on black. Radius 6/10/14. Transitions <=160ms; reduced-motion honoured.

## Voice
Plain and specific. Errors say what happened and what to do next. Status words: original, queued, running, done, failed, installed. Honest tool status on every card.

## Components
Tool card (radio, icon, plain title, status line, options), image card (thumb, name, collection, dimensions, dot+label), drop panel, compare slider (drag + range + flip + 1:1 + checkerboard), mask stage, queue item with inline `<details>` log, stat, pill, progress bar, empty state, routing bar (segmented Auto/Local only/Kaggle only at the top of every page, current mode filled, GPU dot+words and quota hint beside it, wraps on phone — never buried in settings), busy note (plain choice, quota estimate with its time-cliff warning, eligible tools generated from the gate, project policy, honest engine state), eligibility disclosure (plain name, can-run/local-only, full reason muted, generated from the same gate — never a hand-list), per-job routing fieldset (inline labels, 44px). Stored run reasons are headlines, never evidence paragraphs. Touch targets >=44px; keyboard reachable; labels on every control.

## Budgets
CSS <= 14 KB, JS <= 8 KB, zero CDN, zero webfonts. LCP <= 1s locally.

## Do's and Don'ts
Do: one primary action per screen, exact paths, measured ETAs only. Don't: gradients as decoration, emoji icons, cards in cards, invented stats, shared log dumps below the fold, model jargon as headlines.
