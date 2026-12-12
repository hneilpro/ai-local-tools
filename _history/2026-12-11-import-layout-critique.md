# Import row layout critique — 2026-12-11 (owner feedback, same day as install)

Trigger: the owner opened the installed app, looked at the Add images panel and
reported the three import options' layout "a little bit off", asking for a
harsher review. His own screenshot (Windows browser) shows it strongest; the
defects reproduce in headless Chromium captures at 1920 / 1100 / 390
(before: import-layout-before-{full,half,phone}.png in the build-evidence
folder).

## Defects found (import section)

1. Label baselines are not shared. "Or a folder path on this machine" sits
   visibly lower than "Single images" / "Whole folder". Cause: the row is a
   flex row with align-items:end and the three groups have unequal heights,
   so the shortest group sinks and its label drops with it.
2. Control heights are unequal. The two file-pick boxes are taller than the
   path input and the Import folder button: a file input's height is driven
   by ::file-selector-button min-height 44px + the input's own vertical
   padding + border (>=62px), while text inputs and buttons sit at 44px.
3. The three options do not read as three equal, parallel choices. Options
   one and two are single boxed controls; option three is a bare label, an
   input and a detached button with no shared block structure. Widths are
   content-sized and all different, and at full width the row leaves dead
   space on the right of the panel.
4. The file-selector button nearly fills its box vertically, so its inner
   padding rhythm is cramped and uneven compared with every other button.
5. The path input's width comes from a size=28 attribute — arbitrary, and
   unrelated to the other two blocks.
6. The same faults persist at half width (third option wraps, still sunken)
   and at phone width (stacked, still unequal heights).

## Rest of the page (checked at all three widths, no layout defects)

Routebar wrap, header pills, upload-policy row, tool-card grid (equal-height
rows), queue button + chain checkbox, per-job routing fieldset, Images
filter row, export row, phone stacking and sidebar collapse all align.
Unchecked states, named: import error notice (server-rendered banner above
the panel, cannot affect the row layout), drag-over state (colour change
only).

## Fix (DECISIONS 0019)

The row becomes a three-column grid of parallel blocks (one column at phone
width, the path block spanning both columns at mid width). Every control in
the grid is pinned to one height (48px); the file-selector button is sized
to fit inside that height with the standard token padding, so the three
labels share one baseline and the three controls share top and bottom edges.
No wording, behaviour, or route changes.
