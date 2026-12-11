# Kaggle engine — security, limits, and the two seams

`ai_local_tools/kaggle/` is the former standalone overflow lane merged in
(DECISIONS 0009, 0011): quota gate, pre-push validators, kernel metadata,
dataset cache helpers, job templates, and the engine behind
[kaggle-engine-interface.md](kaggle-engine-interface.md). Stdlib only; the
app never imports torch. Status, honestly: **code present, live dispatch
not wired yet.** `health()` names the missing piece; until both seams below
are present every Kaggle job fails plainly and nothing uploads. No
authenticated call has been made through this package.

## The two seams (both owner-local, never committed)

1. **Consolidated kernel template.** One private, reused, parameterized
   script kernel — a run is data, not new code, and there are no one-off
   notebooks. It lands at `ai_local_tools/kaggle/templates/consolidated/job.py`
   (today a marked placeholder that makes the engine refuse dispatch), or a
   local copy is named by `kaggle_kernel_template` in local config while it
   is being proven. Shape the engine already speaks: the clean template
   carries `__MANIFEST_JSON__` and `__INPUTS_B64__`; dispatch injects
   `{job_id, self_deadline_minutes, inputs: {frame-0001: {bytes, sha256}},
   items: [{id, recipe, input, params}]}` plus the allowlisted frames
   base64-embedded, renamed, with no local path or credential anywhere.
   The kernel hash-checks inputs, downloads only the pinned models the
   manifest needs (revision + sha256 + size, safetensors), runs a loopback
   ComfyUI child it terminates before exit (batch work, not a server),
   keeps a hard self-deadline, and writes PNGs plus `summary.json` with
   per-item seconds, peak VRAM, sizes and output hashes. The engine reads
   that summary and hash-verifies every expected frame — no partial
   success. Honest limit: the script gate is about 1 MB total, so embedded
   inputs suit a few small frames; the engine refuses a larger rendered
   kernel plainly, and a private-dataset route for large batches is not
   built yet.
2. **Reviewed transport + auth.** This repo holds no credential and has no
   way to ask for one. A Kaggle personal token is effectively full-account,
   long-lived, with no read-only scope — a password. It lives only in the
   owner's credential store. Local config names owner-local factories
   outside this repo as `"module:factory"`: `kaggle_auth` (a callable that
   adds authentication to a prepared request; used only for the read-only
   live quota snapshot in `client.py`) and `kaggle_transport` (an object
   with `push(job) -> remote_id`, `status(remote_id)`, `pull(remote_id,
   dest_dir)`, optional `cancel(remote_id)`). The transport must upload
   exactly the explicit allowlist, keep the kernel explicitly private and
   read visibility back (`client.require_private`), allowlist its hosts,
   bound its reads, and never log signed URLs, query strings or headers.
   The official CLI stays unauthenticated and is never wrapped: as reviewed,
   authenticated use auto-authenticates at import with the raw token,
   prints authorization headers under a generic verbose flag, can write a
   live key into a cwd `.env`, and folder uploads ship hidden files and
   symlink targets unasked. `kaggle_kernel_id` (account/slug) also lives in
   local config only; health never returns it, a token, or a local path.

## Quota, rates, eligibility

- About 30 GPU h/week (2x T4 15 GiB, no NVLink — 2 cards are not one big
  card; Turing, so FP16/INT8, no BF16/TF32/FP8, no FlashAttention-2),
  20 TPU h/week, reset Saturday 00:00 UTC, fixed boundary, no rollover,
  wall-clock session time counts. 20 GB saved disk, roughly 200 GB of
  private datasets. Availability is not guaranteed; free accelerators queue.
- Estimates are measured, not allowed for: SeedVR2 INT8 on a T4 ran about
  36–40 s per frame after about 3.6 min of session setup in the owner's
  live runs of 2026-12-11. `routing.quota()` plans with the slow end
  (40 s/frame + 3.6 min), labelled with that source. A recipe that has not
  earned a rate does not borrow one.
- Dispatch re-checks real quota through `gate_run`: unknown quota refuses
  (never guessed), the estimate plus a safety margin (30 min default,
  `kaggle_quota_safety_minutes`) must fit what remains, the per-session
  cap, and the quota week — a run crossing the reset is refused, because
  cross-boundary behaviour is undocumented and this code does not plan
  tricks around it.
- Eligibility is hardware + recipe proof (`routing.KAGGLE`): today only
  faithful-enhance and upscale (SeedVR2 INT8, proven on a T4). Background,
  expand-canvas and object-remove stay ineligible until live-test evidence
  exists, whatever modes a kernel template may carry; flipping one is a
  decision recorded with its evidence and measured rate, never a refactor.
  Face-restore and old-photo are not in the kernel at all (licence/graph
  unsettled).
- Refusals are mechanical only: GPU lease/queue, quota unknown or genuinely
  insufficient, per-project never-upload (routing, before the engine),
  eligibility, validator errors, hash mismatches, the script size gate, a
  missing seam. No content ceiling is coded in this repo; an owner policy
  hook may add its own rules outside it. AIs submit freely (DECISIONS 0010).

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

`tests/test_kaggle_units.py` (ported pure logic) and `tests/test_kaggle.py`
(contract end to end against a synthetic fake transport, template injection
and summary hashes included). CI never touches Kaggle, spends quota, or
needs a token. Fake secrets are assembled at runtime; `scripts/security_scan.py`
stays fail-closed over the package.
