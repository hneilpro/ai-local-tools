# Kaggle engine interface — the contract ai_local_tools.kaggle must provide

Kaggle is internal to AI Local Tools (DECISIONS 0009): one package,
`ai_local_tools/kaggle/` (quota gate, validators, templates, generation
modes, one consolidated parameterized notebook), beside the flat
`engines.py`. Routing, busy detection, estimates, guidance, tracking
and QA already exist and do not change when the package lands. Until it
exists, `engines.KaggleEngine` reports "Kaggle engine not installed
yet" and every Kaggle run fails plainly with nothing uploaded.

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
  rollover). Planning estimates in `routing.py` are allowances; the
  package replaces them with measured rates as it earns them.
- Eligibility stays hardware + recipe proof (`routing.KAGGLE`); privacy
  stays the per-project upload policy. No content ceiling is coded in
  this repo — an owner policy hook may add its own rules outside it.
- Results land through the normal pipeline: temp-then-rename,
  hash-verified, same QA metrics, `runs.engine='kaggle'` plus the
  stored routing reason. Originals are never modified.
- Tests use a fake module (`cfg["_kaggle_module"]`); CI never touches
  Kaggle, spends quota, or needs a token.
