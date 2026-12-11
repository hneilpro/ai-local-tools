# Kaggle engine interface — the contract ai_local_tools.kaggle must provide

Kaggle is internal to AI Local Tools (DECISIONS 0009): one package,
`ai_local_tools/kaggle/` (quota gate, validators, the one parameterized
runner kernel and its run-folder builder), beside the flat `engines.py`.
The contract below is unchanged since it was written; what landed under
it is the runner live-proven on Kaggle 2026-12-11 (DECISIONS 0012),
speaking its real config and summary shape, and one runtime seam remains
— the owner's reviewed transport/auth (docs/kaggle.md). Until that is
configured, health() names it and every Kaggle run fails plainly with
nothing uploaded. A proven kernel is not a proven app path.

## Required surface

`ai_local_tools.kaggle.KaggleEngine(cfg)` with:

- `health() -> dict` — at least `{"engine": "kaggle", "ok": bool,
  "dispatch_wired": bool, "token_configured": bool, "detail": str}`.
  Never a token value, account name, or local path.
- `quota(frames=0) -> dict` — real remaining hours when readable, same
  keys as `routing.quota()` (`frames`, `estimated_quota_hours`,
  `quota_hours_remaining`, `weekly_quota_hours`, `reset_at_utc`,
  `estimate_basis`, `enough`). Unknown stays `None`, never invented.
- `estimate(asset, params) -> dict` — `{"seconds": float|None, ...}`.
- `dispatch(manifest) -> job_id (str)` — re-checks real quota first and
  refuses over-quota work. Manifest: `{"recipe", "params", "frames":
  [{"asset_id", "rel_path", "sha256", "path"}], "quota_estimate"}`.
  Uploads only the listed frames. No token in the manifest, ever.
- `poll(job_id) -> dict` — `{"status": "queued|running|done|failed",
  "detail": str, "quota_hours_used": float|None}`.
- `pull_verify(job_id, dest) -> {"path": str, "sha256": str}` — pulls
  the result to `dest`, verifies its hash against the job record, and
  raises on any mismatch or missing frame. No partial success.
- `run(source, params, dest) -> dict` — one frame end to end
  (dispatch + poll + pull_verify), returns at least
  `{"engine": "kaggle", "job_id", "sha256"}`. This is what the queue
  calls today; batching many frames per session is an optimisation
  behind this same surface, recorded before it changes behaviour.
- `cancel() -> bool`

## Rules the package inherits

- Token from secure local config / the owner's credential store only.
  Never in this repo, logs, events, manifests, or notebook source.
  `scripts/security_scan.py` stays fail-closed over the package too.
- One Kaggle account, no serving or tunnels, quota gate before every
  dispatch (30 GPU h/week, 2x T4 15 GiB, reset Saturday 00:00 UTC, no
  rollover; CPU kernels spend no GPU quota). Estimates in `routing.py`
  are per recipe and measured (SeedVR2 ~36-40s/frame + ~3.6 min setup,
  3x at its own 78.2s; background ~15-20s/frame on CPU; live runs
  2026-12-11); a new eligible recipe brings its own measured rate or
  says unknown, and a size past the proven limit is refused, not tried
  inside a user's job. Near the 3x/5760px ceiling the estimate warns
  out loud: SeedVR2 time is content/size dependent and an off-runner
  5120px 4x took 813.7s where a 5760px dark frame took 78.2s (0013).
- Eligibility stays hardware + recipe proof (`routing.KAGGLE`); privacy
  stays the per-project upload policy. No content ceiling is coded in
  this repo — an owner policy hook may add its own rules outside it.
- Results land through the normal pipeline: temp-then-rename,
  hash-verified, same QA metrics, `runs.engine='kaggle'` plus the
  stored routing reason. Originals are never modified.
- Tests use a fake module (`cfg["_kaggle_module"]`); CI never touches
  Kaggle, spends quota, or needs a token.
