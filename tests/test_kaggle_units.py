"""Ported with the merge (DECISIONS 0011) from the former standalone
overflow lane: quota math and gate, pre-push validator, metadata,
dataset cache, client guards, upload allowlist, archive safety.
Pure and synthetic; CI never touches Kaggle, a token, or quota.
"""


import unittest
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from ai_local_tools.kaggle.quota import (
    gate_run,
    next_reset,
    parse_protobuf_duration,
    parse_quota_response,
    previous_reset,
    reset_in_timezone,
    time_until_reset,
)

UTC = timezone.utc


def snapshot(gpu_used="36000s", gpu_total="108000s", tpu_used="0s", tpu_total="72000s"):
    # 10 h of 30 h GPU used; 0 of 20 h TPU. Illustrative numbers only.
    return parse_quota_response(
        {
            "quotaRefreshTime": "2026-12-12T00:00:00Z",
            "gpuQuota": {
                "timeUsed": gpu_used,
                "timeReserved": "0s",
                "totalTimeAllowed": gpu_total,
                "minimumTimeAllowed": "3600s",
                "isPayToScaleEnabled": False,
            },
            "tpuQuota": {
                "timeUsed": tpu_used,
                "timeReserved": "1800s",
                "totalTimeAllowed": tpu_total,
            },
        }
    )


class ResetMath(unittest.TestCase):
    def test_midweek(self):
        now = datetime(2026, 12, 10, 15, 0, tzinfo=UTC)  # Thursday
        self.assertEqual(previous_reset(now), datetime(2026, 12, 5, tzinfo=UTC))
        self.assertEqual(next_reset(now), datetime(2026, 12, 12, tzinfo=UTC))
        self.assertEqual(time_until_reset(now), timedelta(days=1, hours=9))

    def test_exact_reset_instant_starts_new_week(self):
        now = datetime(2026, 12, 12, 0, 0, tzinfo=UTC)  # Saturday 00:00
        self.assertEqual(previous_reset(now), now)
        self.assertEqual(next_reset(now), datetime(2026, 12, 19, tzinfo=UTC))

    def test_saturday_later_and_friday_night(self):
        saturday = datetime(2026, 12, 12, 23, 59, tzinfo=UTC)
        self.assertEqual(next_reset(saturday), datetime(2026, 12, 19, tzinfo=UTC))
        friday = datetime(2026, 12, 11, 23, 59, tzinfo=UTC)
        self.assertEqual(next_reset(friday), datetime(2026, 12, 12, tzinfo=UTC))

    def test_year_boundary(self):
        now = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)  # Thursday
        self.assertEqual(next_reset(now), datetime(2026, 1, 3, tzinfo=UTC))
        self.assertEqual(previous_reset(now), datetime(2025, 12, 27, tzinfo=UTC))

    def test_non_utc_input(self):
        # Friday 20:00 in New York in winter is already Saturday 01:00 UTC.
        now = datetime(2026, 12, 11, 20, 0, tzinfo=ZoneInfo("America/New_York"))
        self.assertEqual(previous_reset(now), datetime(2026, 12, 12, tzinfo=UTC))

    def test_dst_shifts_local_clock_not_utc(self):
        winter = reset_in_timezone(
            datetime(2026, 12, 10, tzinfo=UTC), "America/New_York"
        )
        summer = reset_in_timezone(
            datetime(2026, 7, 9, tzinfo=UTC), "America/New_York"
        )
        # Same Saturday 00:00 UTC; 19:00 EST in winter, 20:00 EDT in summer.
        self.assertEqual((winter.hour, winter.tzname()), (19, "EST"))
        self.assertEqual((summer.hour, summer.tzname()), (20, "EDT"))
        self.assertEqual(winter.astimezone(UTC).weekday(), 5)
        self.assertEqual(summer.astimezone(UTC).weekday(), 5)

    def test_naive_datetime_refused(self):
        with self.assertRaises(ValueError):
            next_reset(datetime(2026, 12, 10, 12, 0))


class Durations(unittest.TestCase):
    def test_protobuf_strings(self):
        self.assertEqual(parse_protobuf_duration("151.500s"), timedelta(seconds=151.5))
        self.assertEqual(parse_protobuf_duration("0s"), timedelta(0))
        self.assertEqual(parse_protobuf_duration("108000s"), timedelta(hours=30))
        self.assertEqual(parse_protobuf_duration("-3.250s"), -timedelta(seconds=3.25))
        self.assertEqual(
            parse_protobuf_duration("1.123456789s"),
            timedelta(seconds=1, microseconds=123456),
        )

    def test_numbers_and_junk(self):
        self.assertEqual(parse_protobuf_duration(90), timedelta(seconds=90))
        for junk in ("90", "1h30m", "", None, True, {"seconds": 1}):
            with self.assertRaises(ValueError):
                parse_protobuf_duration(junk)

    def test_response_parsing(self):
        snap = snapshot()
        self.assertEqual(snap.refresh_time, datetime(2026, 12, 12, tzinfo=UTC))
        self.assertEqual(snap.gpu.remaining, timedelta(hours=20))
        self.assertEqual(snap.tpu.remaining, timedelta(hours=19, minutes=30))
        self.assertEqual(snap.gpu.minimum_time_allowed, timedelta(hours=1))
        self.assertFalse(snap.gpu.is_pay_to_scale_enabled)


class Gate(unittest.TestCase):
    # Monday of a quota week: plenty of week left.
    NOW = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)

    def test_allows_fitting_gpu_run(self):
        decision = gate_run("gpu", timedelta(hours=4), snapshot(), now=self.NOW)
        self.assertTrue(decision.allowed, decision.explain())

    def test_refuses_unknown_quota(self):
        decision = gate_run("gpu", timedelta(hours=1), None, now=self.NOW)
        self.assertFalse(decision.allowed)
        self.assertIn("unknown", decision.reasons[0])

    def test_refuses_more_than_remaining(self):
        snap = snapshot(gpu_used="100800s")  # 2 h left of 30
        decision = gate_run("gpu", timedelta(hours=4), snap, now=self.NOW)
        self.assertFalse(decision.allowed)
        self.assertTrue(any("remains" in r for r in decision.reasons))

    def test_safety_margin_counts(self):
        snap = snapshot(gpu_used="100800s")  # exactly 2 h left
        decision = gate_run("gpu", timedelta(hours=2), snap, now=self.NOW)
        self.assertFalse(decision.allowed)

    def test_refuses_over_session_cap(self):
        self.assertFalse(gate_run("gpu", timedelta(hours=13), snapshot(), now=self.NOW).allowed)
        self.assertFalse(gate_run("tpu", timedelta(hours=10), snapshot(), now=self.NOW).allowed)
        self.assertFalse(gate_run("cpu", timedelta(hours=13), now=self.NOW).allowed)

    def test_refuses_crossing_reset(self):
        friday_night = datetime(2026, 12, 11, 22, 0, tzinfo=UTC)
        decision = gate_run("gpu", timedelta(hours=4), snapshot(), now=friday_night)
        self.assertFalse(decision.allowed)
        self.assertTrue(any("reset" in r for r in decision.reasons))

    def test_cpu_needs_no_snapshot(self):
        self.assertTrue(gate_run("cpu", timedelta(hours=6), now=self.NOW).allowed)

    def test_bad_inputs(self):
        self.assertFalse(gate_run("gpu", timedelta(0), snapshot(), now=self.NOW).allowed)
        self.assertFalse(gate_run("quantum", timedelta(hours=1), now=self.NOW).allowed)

    def test_close_to_cap_warns(self):
        decision = gate_run("cpu", timedelta(hours=11, minutes=30), now=self.NOW)
        self.assertTrue(decision.allowed)
        self.assertTrue(decision.warnings)



import json
import unittest
from pathlib import Path

from ai_local_tools.kaggle.validate import errors, validate_job

ROOT = Path(__file__).resolve().parent.parent
CONFIG = {"accelerator": "gpu"}
CLEAN = (
    "import time\n"
    "SELF_DEADLINE_SECONDS = 3600\n"
    "start = time.monotonic()\n"
    "print('batch work, then exit')\n"
)

# Fake secrets are assembled at runtime so this repo never contains a
# scannable secret-shaped string, fake or otherwise.
FAKE_SECRETS = {
    "kaggle-token": "KGAT_" + "A1" * 12,
    "github-token": "ghp_" + "b2" * 12,
    "github-fine-grained-token": "github_" + "pat_" + "C3_" * 10,
    "aws-access-key": "AKIA" + "D4" * 8,
    "private-key": "-----BEGIN " + "PRIVATE KEY-----",
    "bearer-value": "Bearer " + "e5" * 12,
    "hardcoded-credential": 'password = "' + "not-a-real-one-123" + '"',
}


def codes(issues):
    return {issue.code for issue in issues}


class Secrets(unittest.TestCase):
    def test_each_planted_secret_is_caught(self):
        for code, planted in FAKE_SECRETS.items():
            with self.subTest(code=code):
                issues = validate_job(CLEAN + f"\nX = {planted!r}\n", CONFIG)
                self.assertIn(code, codes(errors(issues)))

    def test_secret_value_never_echoed(self):
        planted = FAKE_SECRETS["kaggle-token"]
        issues = validate_job(CLEAN + f"\nX = {planted!r}\n", CONFIG)
        self.assertNotIn(planted, " ".join(str(i) for i in issues))


class HardLines(unittest.TestCase):
    def test_tunnels_and_servers_refused(self):
        samples = [
            "import subprocess; subprocess.run(['ngrok', 'http', '8000'])",
            "subprocess.run(['cloudflared', 'tunnel'])",
            "import uvicorn; uvicorn.run(app)",
            "app.run(host='0.0.0.0')",
            "subprocess.run('ollama serve', shell=True)",
            "from http.server import HTTPServer",
            "# keep-alive loop so the session never idles out",
        ]
        for sample in samples:
            with self.subTest(sample=sample[:40]):
                self.assertTrue(errors(validate_job(CLEAN + sample + "\n", CONFIG)))

    def test_unsafe_loads_refused(self):
        for sample in ("import pickle; pickle.load(open('m.bin','rb'))",
                       "model = load(trust_remote_code=True)",
                       "subprocess.run('x', shell=True)"):
            with self.subTest(sample=sample[:40]):
                self.assertTrue(errors(validate_job(CLEAN + sample + "\n", CONFIG)))


    def test_missing_self_deadline_refused(self):
        issues = validate_job("print('runs until killed')\n", CONFIG)
        self.assertIn("missing-self-deadline", codes(errors(issues)))

    def test_oversized_output_refused(self):
        issues = validate_job(CLEAN, {**CONFIG, "estimated_output_gb": 40})
        self.assertIn("output-too-large", codes(errors(issues)))

    def test_write_to_input_refused(self):
        script = CLEAN + "open('/kaggle/input/data/x.txt', 'w')\n"
        self.assertIn("write-to-input", codes(errors(validate_job(script, CONFIG))))


class Warnings(unittest.TestCase):
    def test_t4_mismatches_warn_on_gpu_only(self):
        script = CLEAN + "dtype = torch.bfloat16\nattn = 'flash_attention_2'\n"
        gpu = codes(validate_job(script, CONFIG))
        self.assertIn("bf16-on-t4", gpu)
        self.assertIn("flash-attention-2-on-t4", gpu)
        cpu = codes(validate_job(script, {"accelerator": "cpu"}))
        self.assertNotIn("bf16-on-t4", cpu)

    def test_unbounded_loop_and_scratch_writes_warn(self):
        script = CLEAN + "while True:\n    pass\nopen('/scratch/out.bin', 'wb')\n"
        found = codes(validate_job(script, CONFIG))
        self.assertIn("unbounded-loop", found)
        self.assertIn("write-outside-working", found)


class Templates(unittest.TestCase):
    def test_shipped_runner_passes_clean(self):
        # Intentional change (DECISIONS 0012): cpu_smoke_test/gpu_batch and
        # the placeholder are superseded by the one live runner, whose
        # self-deadline, markers and checkpoint shape they existed to prove.
        script = (ROOT / "ai_local_tools" / "kaggle" / "runner.py").read_text()
        for accelerator in ("cpu", "gpu"):
            with self.subTest(accelerator=accelerator):
                issues = validate_job(script, {"accelerator": accelerator})
                self.assertEqual(issues, [], [str(i) for i in issues])



import tempfile
import unittest
import zipfile
from pathlib import Path
from ai_local_tools.kaggle import client
from ai_local_tools.kaggle.datasets import (
    CachedDataset,
    check_top_level,
    dataset_metadata,
    prune_plan,
    total_gb,
)
from ai_local_tools.kaggle.metadata import kernel_metadata
from ai_local_tools.kaggle.validate import check_kernel_metadata, check_upload_files

ROOT = Path(__file__).resolve().parent.parent


class Metadata(unittest.TestCase):
    def test_cpu_defaults_are_safe(self):
        meta = kernel_metadata("some-account/smoke", "Smoke")
        self.assertTrue(meta["is_private"])
        self.assertFalse(meta["enable_internet"])
        self.assertFalse(meta["enable_gpu"])
        self.assertFalse(meta["enable_tpu"])
        self.assertEqual(meta["kernel_type"], "script")
        self.assertNotIn("machine_shape", meta)

    def test_gpu_and_tpu_shapes(self):
        gpu = kernel_metadata("some-account/job", "Job", accelerator="gpu",
                              dataset_sources=["some-account/cache"])
        self.assertTrue(gpu["enable_gpu"])
        self.assertEqual(gpu["machine_shape"], "NvidiaTeslaT4")
        self.assertEqual(gpu["dataset_sources"], ["some-account/cache"])
        tpu = kernel_metadata("some-account/job", "Job", accelerator="tpu")
        self.assertTrue(tpu["enable_tpu"])
        self.assertEqual(tpu["machine_shape"], "TpuV5E8")

    def test_bad_inputs_refused(self):
        for call in (
            lambda: kernel_metadata("no-slash", "T"),
            lambda: kernel_metadata("a/b", "  "),
            lambda: kernel_metadata("a/b", "T", accelerator="quantum"),
            lambda: kernel_metadata("a/b", "T", code_file="../job.py"),
            lambda: kernel_metadata("a/b", "T", code_file="job.ipynb"),
            lambda: kernel_metadata("a/b", "T", dataset_sources=["not a source"]),
        ):
            with self.assertRaises(ValueError):
                call()


class Datasets(unittest.TestCase):
    def test_metadata_private_by_default(self):
        self.assertTrue(dataset_metadata("some-account/cache", "Cache")["isPrivate"])

    def test_top_level_limit(self):
        self.assertEqual(check_top_level(["a", "b"]), [])
        self.assertTrue(check_top_level([str(n) for n in range(51)]))
        self.assertTrue(check_top_level([]))

    def test_prune_plan_oldest_first_pinned_kept(self):
        cache = [
            CachedDataset("fresh", 50, days_since_used=1),
            CachedDataset("stale", 80, days_since_used=90),
            CachedDataset("older", 60, days_since_used=120),
            CachedDataset("pinned", 40, days_since_used=365, pinned=True),
        ]
        self.assertEqual(total_gb(cache), 230)
        plan = prune_plan(cache, budget_gb=200)
        self.assertEqual([item.slug for item in plan], ["older"])
        plan = prune_plan(cache, incoming_gb=60, budget_gb=200)
        self.assertEqual([item.slug for item in plan], ["older", "stale"])
        self.assertEqual(prune_plan(cache[:1], budget_gb=200), [])


class ClientGuards(unittest.TestCase):
    """Local guard rails only. Every live path is untested; see client.py."""

    def test_no_auth_injector_is_a_clear_error(self):
        with self.assertRaises(client.ClientError):
            client._post_json(client.QUOTA_URL, {}, auth=None)

    def test_host_allowlist(self):
        with self.assertRaises(client.ClientError):
            client._post_json("https://example.com/v1/x", {}, auth=lambda r: None)
        with self.assertRaises(client.ClientError):
            client._post_json("http://api.kaggle.com/v1/x", {}, auth=lambda r: None)

    def test_unreviewed_live_paths_refuse_honestly(self):
        for call in (client.push_kernel, client.kernel_status, client.pull_output):
            with self.assertRaises(client.NotYetReviewed):
                call("anything")

    def test_scrub_removes_secret_shapes(self):
        planted = "KGAT_" + "A1" * 12
        self.assertNotIn(planted, client.scrub(f"server echoed {planted} back"))

    def test_require_private_readback(self):
        client.require_private({"isPrivate": True})
        client.require_private({"is_private": True})
        for bad in ({"isPrivate": False}, {}, {"is_private": "true"}):
            with self.assertRaises(client.ClientError):
                client.require_private(bad)


class UploadAllowlist(unittest.TestCase):
    def staged(self, files):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for name, content in files.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
        return root

    def test_exact_allowlist_passes(self):
        root = self.staged({"job.py": "x", "job.json": "{}"})
        self.assertEqual(check_upload_files(root, ["job.py", "job.json"]), [])

    def test_hidden_env_git_and_extras_refused(self):
        root = self.staged({"job.py": "x", ".env": "x", ".git/config": "x",
                            "notes.txt": "x", "key.pem": "x"})
        found = {i.code for i in check_upload_files(root, ["job.py"])}
        self.assertIn("hidden-upload", found)
        self.assertIn("not-allowlisted", found)
        self.assertIn("forbidden-upload", found)

    def test_symlink_and_traversal_refused(self):
        root = self.staged({"job.py": "x"})
        (root / "link.py").symlink_to(root / "job.py")
        found = {i.code for i in check_upload_files(root, ["job.py", "../escape.py"])}
        self.assertIn("symlink-upload", found)
        self.assertIn("path-traversal", found)

    def test_metadata_gate(self):
        good = kernel_metadata("some-account/job", "Job")
        self.assertFalse(good["enable_internet"])  # default, always
        self.assertEqual(check_kernel_metadata(good), [])
        for mutate in ({"is_private": False}, {"enable_internet": True},
                       {"code_file": "../../etc/job.py"}):
            self.assertTrue(check_kernel_metadata({**good, **mutate}))
        del good["is_private"]  # absent is not private
        self.assertTrue(check_kernel_metadata(good))


class Downloads(unittest.TestCase):
    def test_hash_inspect_extract_and_traversal_refusal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            good = root / "out.zip"
            with zipfile.ZipFile(good, "w") as archive:
                archive.writestr("summary.json", "{}")
            self.assertEqual(len(client.sha256_file(good)), 64)
            self.assertEqual(client.safe_extract_zip(good, root / "dest"), ["summary.json"])
            bad = root / "bad.zip"
            with zipfile.ZipFile(bad, "w") as archive:
                archive.writestr("../escape.txt", "x")
            with self.assertRaises(client.ClientError):
                client.inspect_zip(bad)


class Gitignore(unittest.TestCase):
    def test_credential_and_weight_patterns_present(self):
        text = (ROOT / ".gitignore").read_text()
        for needle in (".kaggle/", "kaggle.json", "access_token", ".env",
                       "*.pem", "*.key", "*.safetensors", "*.gguf",
                       "checkpoints/", "outputs/", "datasets/"):
            self.assertIn(needle, text)

