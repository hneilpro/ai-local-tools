# Kaggle engine — one runner, security, limits, and the one seam

`ai_local_tools/kaggle/` is the former standalone overflow lane merged in
(DECISIONS 0009, 0011), reconciled with the live runner (0012), with
the off-runner probes and the transport blocker folded in (0013, 0014): quota
gate, pre-push validators, kernel metadata, dataset cache helpers, the
one runner kernel, its run-folder builder, and the engine behind
[kaggle-engine-interface.md](kaggle-engine-interface.md). Stdlib only; the
app never imports torch. Status, honestly: **the runner is live-proven on
Kaggle (2026-12-11); this app's path through a configured transport is
not yet.** `health()` names the missing piece; until the transport seam is
present every Kaggle job fails plainly and nothing uploads. No
authenticated call has been made through this package. Platform limits and
reset math: [kaggle-playbook.md](kaggle-playbook.md).

## The one runner

Every Kaggle image job goes through the ONE private script kernel
`ai-tools-runner` (`ai_local_tools/kaggle/runner.py`) with a job config —
no one-off kernels, no copied job scripts, no per-experiment slugs. A new
capability is a new tool in the runner plus tests, or it does not run on
Kaggle. The repo file is the source of truth; the kernel on Kaggle is a
deployed copy of it plus one config. The slug is generic and lives here;
the account name never does — `kaggle_kernel_id` is local config only.
Script, not notebook, deliberately: the API push sends one text file,
scripts diff and run identically locally, notebooks add cell/JSON churn
and hidden state. `kaggle-runner.ipynb` beside this file is a thin
human-browsing wrapper, never the source.

A run is runner.py verbatim plus `JOB_CONFIG` and hash-pinned
`EMBEDDED_INPUTS`, assembled by `dispatch.assemble_script` — the same
function for the app engine and the manual run-folder builder
(`python -m ai_local_tools.kaggle.dispatch examples/kaggle/<tool>.json
--dest <run-folder> --input-root <folder>`, `--dry-run` for the plan
alone), so the two paths cannot drift. Config: `job_id`, `tool`, optional
`params`/`seed`/`self_deadline_minutes`, `items[]` of
`{name, input, mask, prompt, seed, params}`; unknown param keys are
refused. The kernel hash-checks inputs, downloads only the pinned models
the tool needs (revision + sha256 + size, safetensors/ONNX), runs a
loopback ComfyUI child it terminates before exit where one is needed,
keeps a hard self-deadline, and writes `<name>.png` per item (plus
`<name>-mask.png` for background) and `summary.json` — config, pins,
`images` rows with per-image hash, seconds and pixel QA, `errors`,
`finished`. The engine reads that summary and hash-verifies every expected
frame; no partial success. Honest limit: the script gate is about 1 MB
total, so embedded inputs suit a few small frames (a same-dimension JPEG
derivative is the proven trick); oversize is refused plainly with the fix
named, and `dataset_sources` is runner-wired for the day a reviewed
private-dataset upload exists. No attestation is asserted by this repo:
legacy fields a local helper requires come from the submitter, out loud,
via `--manifest-extra`.

| runner tool | stack | where | live status (2026-12-11) |
|---|---|---|---|
| enhance | SeedVR2 3B INT8, 2x then Lanczos back | GPU | proven |
| upscale | SeedVR2, keep the larger frame | GPU | proven to 3x/5760px; 4x off-runner hit an 813.7s cliff |
| background | BiRefNet_lite ONNX standalone | CPU, no GPU quota | proven, one portrait, edge caveats; full BiRefNet GPU cleaner off-runner, not wired |
| expand | Klein reference + prepared canvas, original back | GPU | **quality failed both ways** — smear, then wrong masked panels |
| object-removal | Klein reference + greyed mask, mask only composited in | GPU | conditional — small, soft, dark only; daylight failed |
| generate-nova / generate-qwen / klein-reference | reference edits | GPU | proven (qwen research licence only); not app recipes |

## The one seam (owner-local, never committed)

**Reviewed transport + auth.** This repo holds no credential and has no way
to ask for one. A Kaggle personal token is effectively full-account,
long-lived, with no read-only scope — a password. It lives only in the
owner's credential store. Local config names owner-local factories outside
this repo as `"module:factory"`: `kaggle_auth` (a callable that adds
authentication to a prepared request; used only for the read-only live
quota snapshot in `client.py`) and `kaggle_transport` (an object with
`push(job) -> remote_id`, `status(remote_id)`, `pull(remote_id, dest_dir)`,
optional `cancel(remote_id)`). The job carries the assembled script,
private metadata, the upload-safe manifest, the runner config and the
explicit allowlist. The transport must upload exactly that, keep the
kernel explicitly private and read visibility back
(`client.require_private`), allowlist its hosts, bound its reads, and
never log signed URLs, query strings or headers. The official CLI stays
unauthenticated and is never wrapped: as reviewed, authenticated use
auto-authenticates at import with the raw token, prints authorization
headers under a generic verbose flag, can write a live key into a cwd
`.env`, and folder uploads ship hidden files and symlink targets unasked.
Health never returns the kernel id, a token, or a local path. The runner
downloads pinned models, so a configured kernel needs
`kaggle_enable_internet` set in local config, out loud — dispatch refuses
without it instead of failing inside a paid session.

Where that stands, exactly (DECISIONS 0014, inspected, no live attempt):
the missing piece is an owner-local `kaggle_transport` module:factory
(push/status/pull) plus `kaggle_kernel_id` and `kaggle_enable_internet`
in local config; the engine job already carries script, metadata,
manifest, files and config. A reviewed helper outside this repo already
does push/poll/pull through a secure surrogate, token never here — but
its job loader hard-requires a legacy `sfw_attestation=true` manifest
field, and this seam deliberately asserts no attestation (above,
dispatch.py, and a test) and carries no submitter-provided field for one.
Wiring it today would require auto-asserting an attestation in an
adapter or bypassing the reviewed helper's gate; both are refused. One
decision is the owner's: remove the legacy check in his local helper
(already noted there as pending removal; the railguard is separate) OR
add a submitter-provided attestation field to the app seam, never
defaulted. Then the adapter is a thin local module and one CPU
background run through the app can be recorded. Until then health stays
generic, nothing uploads, and the app path is not claimed proven.

## Quota, rates, eligibility

- About 30 GPU h/week (2x T4 15 GiB, no NVLink — 2 cards are not one big
  card; Turing, so FP16/INT8, no BF16/TF32/FP8, no FlashAttention-2),
  20 TPU h/week, reset Saturday 00:00 UTC, fixed boundary, no rollover,
  wall-clock session time counts. CPU kernels have no published weekly
  quota. 20 GB saved disk, roughly 200 GB of private datasets.
  Availability is not guaranteed; free accelerators queue.
- Estimates are measured per recipe, never borrowed (`routing._RATES`,
  live 2026-12-11). SeedVR2 on a T4: ~36–40 s a frame after ~3.6 min of
  setup in the batch runs; through the runner, 2x took 34.9 s (PSNR 43.54
  against the original — the proven one-off recipe reproduced exactly) and
  3x/5760px, 18.7 MP on one T4 with no OOM, took 78.2 s after ~108 s of
  setup, and was no better than 2x at matched size. Planning keeps the
  slow end (40 s + 3.6 min; 80 s past 2x). Off-runner probes the same day
  (0013) say why the slow end and a warning, not a curve: small inputs
  were fast (720p2x 12.9 s, 480p4x 23.8 s, 1080p2x 30.5 s/10.3 GB,
  enhance 2x-down 30.1 s) but 720p4x to 5120x2880 took 813.7 s at
  12.1 GB, no OOM — a ~14-minute cliff even below the runner's 5760px
  frame, so time near the ceiling is content/size dependent, not a clean
  limit, and the estimate basis carries that warning out loud. Session
  setup there: downloads BiRefNet 5.8 s, SeedVR2 50 s, Klein 193.9 s,
  pip 35.2 s; 1580 s total, 9/9 items, hashes verified. Background is
  CPU: 67.7 s of
  kernel time for three modes of one 1024x2048 portrait (~15–20 s an item,
  model download included), zero GPU quota; queue/startup outside the
  kernel is not measured and not claimed. Full BiRefNet on GPU, off-runner:
  10.1 s first frame at 2.3 GB, a game frame 3.3 s, clean ponytail/mask
  edges, a motion-blurred hair tip soft, a foreground pole kept as salient
  (a cutout, not subject-only), foreground 57.55% against lite's 57.96% —
  a cleaner GPU option exists and is proven, recorded as a future runner
  variant; CPU lite at zero quota stays the default, and no eligibility or
  rate moves without runner integration.
- Dispatch re-checks real quota through `gate_run` for the tool's own
  accelerator: unknown GPU quota refuses GPU work (never guessed) and does
  not block a CPU kernel; the estimate plus a safety margin (30 min
  default, `kaggle_quota_safety_minutes`) must fit what remains, the
  per-session cap, and the quota week — a run crossing the reset is
  refused, because cross-boundary behaviour is undocumented and this code
  does not plan tricks around it.
- Eligibility is hardware + recipe proof (`routing.KAGGLE`), and a caveat
  that cannot be gated in code keeps a recipe out. Eligible:
  faithful-enhance; upscale, refused past the proven 3x/5760px — 4x is
  no longer a guess: tested off-runner only to 5120px it ran without OOM
  into an 813.7 s cliff with no quality case (8192px alone untested),
  which strengthens the refusal; background, with its caveats in the
  reason the user sees (transparent/black usable, a thin dark fringe and
  faint halo on white, one soft background wedge kept between the legs,
  interior alpha 254 not 255, one portrait — not wispy hair, glass, groups
  or animals). Not eligible: expand-canvas, quality-failed live both
  approaches (the reference route's borders are a blurred smear, because
  the canvas is a blurred stretch and Klein is faithful to it; true masked
  Klein inpaint — VAEEncodeForInpaint noise_mask, 20 steps, daylight,
  176.8 s — gave sharp but wrong panels, hard seams, colour mismatch), and
  object-remove, a conditional pass only (one small object in a soft dark
  background, the patch blur rather than reconstruction; daylight failed
  under the same masked inpaint, a visible patched strip at 119.5 s,
  worse than the dark pass) whose mask the app seam does not carry yet —
  Auto cannot honestly gate "soft and dark only". Klein is not an inpaint
  model either way: both need a different, real inpaint/edit model, not a
  new Klein template and not a label change. Face-restore
  and old-photo are not in the runner at all (licence/graph unsettled).
  The runner keeps the failed and conditional tools as recorded
  experiments; a mode existing there is never eligibility.
- Refusals are mechanical only: GPU lease/queue, quota unknown or genuinely
  insufficient, per-project never-upload (routing, before the engine),
  eligibility, a size past the proven limit, validator errors, hash
  mismatches, the script size gate, a missing transport. No content
  ceiling is coded in this repo; an owner policy hook may add its own rules
  outside it. AIs submit freely (DECISIONS 0010).

## Hard lines the validators enforce

One account, ever. Batch only: a job runs, writes outputs, ends — no
endpoints, tunnels, live terminals, or loops that defeat idle timeouts, for
anyone, including just for an hour. (A loopback model child inside a batch
kernel, terminated before exit, is the job's own engine, not a service.)
No quota evasion, no mining/scraping services, personal non-commercial use.
`validate.py` refuses secret-shaped strings (value never echoed), serving
and tunnel patterns, pickle-family loads and remote code, a missing
self-deadline, writes to read-only input, and oversized output; it warns on
T4-impossible precision. Uploads are explicit allowlists: nothing hidden,
no symlinks, no traversal, nothing extra. Kernels and datasets are
explicitly private (`is_private` absent is not private), internet off
unless the job justifies it in writing (`kaggle_enable_internet` — pinned
model downloads are that justification, made in local config, out loud),
visibility read back after every push. Downloads are untrusted: hash,
inspect, then extract (`client.safe_extract_zip`); no blind unzip.

Private means not other users, never not the platform: content may be
scanned and deletion can leave backups for months. Disposable, non-sensitive
inputs only; originals stay home and are never modified. Results land
through the normal pipeline — temp-then-rename, hash-verified, same QA,
`runs.engine='kaggle'` with the stored routing reason.

## Tests

`tests/test_kaggle_units.py` (ported pure logic), `tests/test_kaggle_runner.py`
(config, dry-run per tool, proven graph shapes, run-folder build, and the
regression that executes the assembled script — compile() alone let raw JSON
kill the first live run) and `tests/test_kaggle.py` (contract end to end
against a synthetic fake transport, real runner assembly and summary shape,
CPU/GPU gates and the proven-size refusal included). CI never touches Kaggle, spends quota, or
needs a token. Fake secrets are assembled at runtime; `scripts/security_scan.py`
stays fail-closed over the package.
