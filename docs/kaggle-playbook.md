# Kaggle free tier — playbook

Checked December 2026. Official Kaggle/Google sources first; secondary
only where Kaggle's own pages are stale or silent, and labelled. Warning
up front: Kaggle's documentation lags its product. Its GPU tips page
still mentions the retired P100 and 9-hour sessions, while current
notebook docs and the CLI say 12 hours. Trust, in order: what the
account/editor actually shows, the quota API, staff announcements, docs
pages, blogs. Limits move; verify before planning around any number.

## 1. The weekly hours — the exact reset

**Fixed weekly reset, not rolling.** Kaggle staff, in the floating-quota
announcement: it resets weekly on Saturday morning, midnight UTC, the
same way it always has [1]. So: **Saturday 00:00 UTC**, every week.
Convert to local time with real timezone math (DST moves the local
clock, never the UTC boundary) — `ai_local_tools.kaggle.quota` does this.
Unused hours do not roll over.

- **Amount: about 30 GPU hours/week, sometimes more.** "Floating" quota:
  Kaggle may raise it when demand and resources allow, the same for
  everyone that week [1][6][7]. Plan on 30; treat extra as a bonus. No
  paid Kaggle tier buys more.
- **Wall-clock session time counts, idle included.** Quota burns while
  an accelerator session is open, not only while code executes. Stop
  interactive sessions explicitly; closing a tab is not stopping [2].
- **T4 x2 = 1 quota-hour per clock hour, not 2** [3][9]. Claims of a
  rolling 7-day window or halved T4 x2 hours appear in no official
  source found.
- **TPU is a separate pool: up to 20 h/week, up to 9 h per session**
  [6][7]. The quota API returns one refresh time for both pools [5],
  strong evidence for a shared reset, though Kaggle has not stated the
  TPU reset in prose found here.
- **CPU: no weekly quota published** — only the per-session cap. This is
  underused: 4-core/30 GB CPU batch work costs no accelerator hours.
- **Check before every long run.** The quota API
  (`GetAcceleratorQuotaStatistics`) returns used, reserved, total, and
  the refresh time for both pools; that refresh time is ground truth.
- **Availability is not guaranteed.** Free accelerators queue at busy
  times [7][10]. Budget queue time; do not start a must-finish run at
  the end of the quota week.

## 2. Hardware (December 2026)

| | CPU | GPU T4 x2 | TPU v5e-8 |
|---|---|---|---|
| Accelerator | — | 2x NVIDIA T4, 16 GB each | 8 chips, 16 GB HBM each, 128 GB total |
| CPU cores / RAM | 4 / 30 GB | 4 / 29 GB | not published for v5e-8 |
| Max session | 12 h | 12 h | 9 h |
| Weekly quota | none published | ~30 h | 20 h |
| Saved disk | 20 GB `/kaggle/working` | 20 GB | 20 GB |

Sources: notebook docs as read in late 2026 [6][7][11]; TPU memory from
Google Cloud v5 specs via [12].

- **The P100 is gone** (retired September 2026; notebooks requesting it
  run on T4 x2) and **TPU v3-8 was replaced by v5e-8** [6][9][12]. Any
  guide offering a P100 choice is stale. Expect hardware to change
  again; do not hard-code assumptions.
- **2x16 GB is not 32 GB.** No NVLink. A model fits 16 GB per card or is
  deliberately split. Single-GPU code silently uses half the machine.
- **T4 is Turing (2018): FP16 tensor cores, but no BF16, no TF32, no
  FP8, no FlashAttention-2** (Ampere and later). The biggest practical
  gotcha for modern stacks: BF16-trained models run FP16 (overflow
  risk) or quantized, with SDPA/eager attention. A modern local GPU is
  several times faster before counting those features — Kaggle's win is
  parallelism, not speed.
- **Session cap conflict:** the GPU tips page still says 9 h [2];
  current docs say 12 h CPU/GPU, 9 h TPU [6][7]. Plan self-deadlines
  well under either. **Idle timeout conflict:** 20 vs 60 minutes; plan
  for 20. A running batch commit does not idle out.
- **Concurrency:** multiple concurrent batch sessions are confirmed,
  no cap published [2]. Parallel sessions each burn quota — parallelism
  buys wall-clock, not total compute.
- **Disk:** 20 GB saved in `/kaggle/working`; inputs mount read-only;
  everything else is scratch, wiped at session end [7][11].
- **Internet:** a session toggle, on by default in some flows — this
  repo defaults it off. Phone verification is required for GPUs [9].

## 3. Persistence and workflow mechanics

- **`/kaggle/working` (20 GB) is the only saved disk.** A background
  commit (Save & Run All) runs top-to-bottom in a fresh session, saves
  code, logs, and outputs as a new version, must finish inside the cap,
  and keeps running with the tab closed [7]. Treat the committed
  version as the durable artifact; output can be attached as input to
  later jobs, which is how resume works [11].
- **Versioning** records code, logs, outputs, data sources, accelerator,
  and image [3][14]. Name versions with what changed.
- **Datasets:** roughly 200 GB total across private datasets, 50
  top-level files per dataset, versioned, private by default [13][15].
  This is the cache layer: base models, wheels, preprocessed data
  attach near-instantly instead of re-downloading on quota.
- **Models hub:** check for common weights before uploading your own.
- **Scheduled notebooks are CPU-only**, with run-count limits [16].
  Useful for data refresh, useless for scheduled training.
- **Benchmarks** (kaggle.com/benchmarks) rerun major research benchmarks
  themselves and offer custom evals on separate infrastructure
  [21][22] — good model-selection evidence. Custom evals send prompts
  and data to Kaggle and the selected provider, so public or synthetic
  data only (SECURITY.md).

## 4. Rules — what gets an account banned

Terms of Use, Acceptable Use Policy, Community Guidelines [17][18][19].
The binding local version is AGENTS.md; the headlines:

- **One account per person.** Duplicates mean bans without notice.
- **Resource abuse is named explicitly:** cryptomining, DDoS, server
  farming, malware, excessive crawling, activity unrelated to ML data
  science [18].
- **No hosting or serving.** Personal, non-commercial use only [17]. A
  persistent model API, a tunnelled endpoint, or an app backend on free
  quota is server farming regardless of who calls it [20]. Batch work
  that runs, writes outputs, and ends is normal; an endpoint waiting
  for requests is not.
- **Content:** Kaggle publishes Community Guidelines covering content
  whether private or public [19]. Content guardrails here are handled
  by the owner's separate railguard, not this repo/docs. Do not upload
  data violating others' IP or privacy rights.
- **Private vs public:** private is private from other users, not from
  Kaggle/Google. No secrets or personal data in notebooks or datasets.

## 5. Efficiency (quota is the currency)

1. Develop locally or on CPU; accelerators only for the heavy step.
2. Batch commits over interactive sessions. Stop sessions explicitly;
   cancel superseded runs [2].
3. Smoke-test the exact job first at tiny scale. A crash at hour six
   from a path typo is six hours gone.
4. Checkpoint early and often to `/kaggle/working`, keep the last two,
   resume from a checkpoint attached as input. Resumable chunks, not
   one twelve-hour prayer.
5. Cache weights, wheels, and preprocessed data as private datasets.
   Mind the total; prune.
6. Pin versions, set seeds, print the config. The platform image updates
   under you.
7. Use both cards or admit you are using one: DDP, split batches, or one
   independent experiment per card — often the simplest 2x.
8. Respect T4 limits: FP16/quantized, SDPA/eager, 16 GB per card, 4 CPU
   cores. Dataloading is often the real bottleneck; pre-encode data.
9. Schedule around the reset. Risky work early in the quota week;
   spend-it-or-lose-it batch jobs late; never start a long run on
   unverified quota. Cross-reset behaviour is undocumented — do not
   plan tricks around it.
10. Log like you will debug blind: config, versions, device report,
    metrics to a file, a final DONE/summary. The commit log is all you
    get back.
11. Outputs discipline: adapters and metrics, not full optimizer states
    per epoch. Pull outputs home promptly; Kaggle is not the archive.
12. CPU quota is free real estate: cleaning, dedup, small-model
    labelling, eval scoring, scheduled refresh.

## Unverified / conflicts (do not build on these)

- Session cap 9 h (stale tips [2]) vs 12 h (current docs [6][7]);
  idle 20 vs 60 minutes.
- TPU v5e-8 cores/RAM, total scratch disk, exact concurrency cap, quota
  behaviour across the reset, commit notifications, custom-benchmark
  limits, reported partner bonus hours [8]: not in official sources.
- Floating quota means the weekly total can change; queues mean hours
  owned are not always hours usable at peak times [10].
- This repo's live paths: untested. See client.py.

## Sources

1. Kaggle staff, floating GPU quota (Saturday midnight UTC reset): https://www.kaggle.com/discussions/product-feedback/173129
2. Kaggle, Efficient GPU Usage Tips (stale on P100/9 h; tips current): https://www.kaggle.com/page/GPU-tips-and-tricks
3. Kaggle staff, T4 x2 launch + shared quota: https://www.kaggle.com/discussions/product-feedback/361104
4. Kaggle staff, original 30 h/week limit: https://www.kaggle.com/discussions/general/108481
5. Kaggle CLI, quota reference: https://github.com/kaggle/kaggle-cli/blob/main/skills/references/quota.md
6. Fastero, Kaggle GPU 2026 (CLI docs + announcements): https://fastero.com/blog/kaggle-gpu
7. Fastero, Kaggle Notebooks limits: https://fastero.com/blog/kaggle-notebooks
8. AgentDeals, Kaggle free tier (partner promotion claim): https://agentdeals.dev/vendor/kaggle
9. Nandigam, Kaggle free GPUs (staff-post based): https://nandigamharikrishna.substack.com/p/kaggles-free-gpus-for-ai-experiments
10. Kaggle forum, server-tutorial wave / availability (user report): https://www.kaggle.com/discussions/product-feedback/743895
11. Scholay, quotas/limits from official docs: https://study.scholay.com/en/news/draft-253d5efd-56a5-43cf-8bea-2fd9200b9548/
12. GabruBuilds, TPU v5e-8: https://gabrubuilds.com/guides/kaggle-free-tpu/
13. Fastero, Kaggle Datasets limits: https://fastero.com/blog/kaggle-datasets
14. FruitPunch, Kaggle Notebooks review: https://fruitpunch.ai/review/kaggle-notebooks
15. DataDriven, Kaggle limits from docs: https://datadriven.io/kaggle-for-data-engineering
16. Kaggle, scheduled/triggered notebooks (CPU only): https://www.kaggle.com/discussions/getting-started/293861
17. Kaggle Terms of Use: https://www.kaggle.com/terms
18. Kaggle Acceptable Use Policy: https://www.kaggle.com/aup
19. Kaggle Community Guidelines: https://www.kaggle.com/community-guidelines
20. Maborak, Kaggle quotas/terms vs serving: https://www.maborak.com/blog/kaggle-free-gpu-ai-server
21. Kaggle, Introducing Kaggle Benchmarks: https://www.kaggle.com/blog/announcing-kaggle-benchmarks
22. Kaggle Benchmarks: https://www.kaggle.com/benchmarks
23. Kaggle Privacy Policy: https://www.kaggle.com/privacy
24. Kaggle API/OAuth docs: https://www.kaggle.com/docs/api
25. Official CLI source (reviewed for SECURITY.md): https://github.com/Kaggle/kaggle-cli
