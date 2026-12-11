"""Quota math and the pre-run gate.

Kaggle's accelerator quota resets on a fixed weekly boundary:
Saturday 00:00 UTC. It is not a rolling 7-day window, and unused
hours do not roll over. Wall-clock session time counts, idle included.

Everything here is pure and unit-tested. Fetching a live snapshot is
in :mod:`ai_local_tools.kaggle.client` and is marked untested there.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

# Published per-session caps. Kaggle's pages have conflicted on the GPU
# cap (a stale tips page says 9 h; current notebook/CLI docs say 12 h).
# Jobs should carry their own self-deadline well under either number.
SESSION_CAPS: dict[str, timedelta] = {
    "cpu": timedelta(hours=12),
    "gpu": timedelta(hours=12),
    "tpu": timedelta(hours=9),
}

ACCELERATORS = tuple(SESSION_CAPS)

_SATURDAY = 5  # datetime.weekday(): Monday=0 ... Saturday=5
_DURATION_RE = re.compile(r"^(-?\d+)(?:\.(\d+))?s$")


def _as_utc(moment: datetime) -> datetime:
    if moment.tzinfo is None:
        raise ValueError("datetime must be timezone-aware")
    return moment.astimezone(timezone.utc)


def previous_reset(now: datetime) -> datetime:
    """Most recent Saturday 00:00 UTC at or before ``now``."""
    now_utc = _as_utc(now)
    midnight = now_utc.replace(hour=0, minute=0, second=0, microsecond=0)
    days_since_saturday = (now_utc.weekday() - _SATURDAY) % 7
    return midnight - timedelta(days=days_since_saturday)


def next_reset(now: datetime) -> datetime:
    """First Saturday 00:00 UTC strictly after ``now``.

    At the exact reset instant the new week has already begun, so the
    next reset is seven days later.
    """
    return previous_reset(now) + timedelta(days=7)


def time_until_reset(now: datetime) -> timedelta:
    return next_reset(now) - _as_utc(now)


def reset_in_timezone(now: datetime, tz_name: str) -> datetime:
    """Next reset expressed in an IANA timezone (DST-correct via zoneinfo)."""
    return next_reset(now).astimezone(ZoneInfo(tz_name))


def parse_protobuf_duration(value: object) -> timedelta:
    """Parse a protobuf JSON duration such as ``"151.500s"``.

    The Kaggle API encodes durations as ``"<seconds>.<fraction>s"``.
    Plain numbers are accepted as seconds, defensively; anything else
    raises ``ValueError`` rather than guessing.
    """
    if isinstance(value, bool):
        raise ValueError(f"not a duration: {value!r}")
    if isinstance(value, (int, float)):
        return timedelta(seconds=value)
    if not isinstance(value, str):
        raise ValueError(f"not a duration: {value!r}")
    match = _DURATION_RE.match(value.strip())
    if match is None:
        raise ValueError(f"not a protobuf duration: {value!r}")
    seconds = int(match.group(1))
    fraction = match.group(2) or ""
    # Fraction may carry nanosecond precision; timedelta keeps microseconds.
    micros = int((fraction + "000000")[:6]) if fraction else 0
    if seconds < 0 or value.strip().startswith("-"):
        return -timedelta(seconds=abs(seconds), microseconds=micros)
    return timedelta(seconds=seconds, microseconds=micros)


def _parse_datetime(value: object) -> datetime | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"not a datetime: {value!r}")
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


@dataclass(frozen=True)
class AcceleratorQuota:
    """One pool (GPU or TPU) from the quota API response."""

    time_used: timedelta
    time_reserved: timedelta
    total_time_allowed: timedelta
    minimum_time_allowed: timedelta | None = None
    is_pay_to_scale_enabled: bool | None = None

    @property
    def remaining(self) -> timedelta:
        left = self.total_time_allowed - self.time_used - self.time_reserved
        return max(left, timedelta(0))


@dataclass(frozen=True)
class QuotaSnapshot:
    refresh_time: datetime | None
    gpu: AcceleratorQuota | None
    tpu: AcceleratorQuota | None

    def pool(self, accelerator: str) -> AcceleratorQuota | None:
        if accelerator == "gpu":
            return self.gpu
        if accelerator == "tpu":
            return self.tpu
        return None


def _parse_pool(data: object) -> AcceleratorQuota | None:
    if not isinstance(data, dict) or not data:
        return None
    minimum = data.get("minimumTimeAllowed")
    return AcceleratorQuota(
        time_used=parse_protobuf_duration(data.get("timeUsed", "0s")),
        time_reserved=parse_protobuf_duration(data.get("timeReserved", "0s")),
        total_time_allowed=parse_protobuf_duration(data.get("totalTimeAllowed", "0s")),
        minimum_time_allowed=(
            parse_protobuf_duration(minimum) if minimum is not None else None
        ),
        is_pay_to_scale_enabled=data.get("isPayToScaleEnabled"),
    )


def parse_quota_response(data: dict) -> QuotaSnapshot:
    """Parse the ``GetAcceleratorQuotaStatistics`` response body.

    Wire field names (camelCase) come from the official SDK's field
    metadata: ``quotaRefreshTime``, ``gpuQuota``, ``tpuQuota``, each pool
    carrying ``timeUsed`` / ``timeReserved`` / ``totalTimeAllowed`` /
    ``minimumTimeAllowed`` / ``isPayToScaleEnabled``.

    ``minimumTimeAllowed`` is surfaced but deliberately not gated on:
    its exact semantics are not documented, and this code does not
    invent rules from field names.
    """
    if not isinstance(data, dict):
        raise ValueError("quota response must be a JSON object")
    return QuotaSnapshot(
        refresh_time=_parse_datetime(data.get("quotaRefreshTime")),
        gpu=_parse_pool(data.get("gpuQuota")),
        tpu=_parse_pool(data.get("tpuQuota")),
    )


@dataclass(frozen=True)
class GateDecision:
    allowed: bool
    reasons: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()

    def explain(self) -> str:
        lines = ["ALLOWED" if self.allowed else "REFUSED"]
        lines += [f"  - {reason}" for reason in self.reasons]
        lines += [f"  ! {warning}" for warning in self.warnings]
        return "\n".join(lines)


def _hours(delta: timedelta) -> str:
    return f"{delta.total_seconds() / 3600:.2f} h"


def gate_run(
    accelerator: str,
    estimated: timedelta,
    snapshot: QuotaSnapshot | None = None,
    now: datetime | None = None,
    safety_margin: timedelta = timedelta(minutes=30),
) -> GateDecision:
    """Decide whether a run may start. Refuses by default on unknowns.

    A GPU/TPU run is refused when the quota is unknown, when the estimate
    (plus a safety margin for queue/startup/save time) exceeds what
    remains, when it exceeds the per-session cap, or when it would still
    be running at the weekly reset -- which pool a session crossing the
    reset draws from is undocumented, so this code does not plan tricks
    around it. CPU has no published weekly quota, so only the session
    cap applies.
    """
    reasons: list[str] = []
    warnings: list[str] = []
    now = _as_utc(now) if now is not None else datetime.now(timezone.utc)

    if accelerator not in SESSION_CAPS:
        return GateDecision(False, (f"unknown accelerator: {accelerator!r}",))
    if estimated <= timedelta(0):
        return GateDecision(False, ("estimated runtime must be positive",))

    cap = SESSION_CAPS[accelerator]
    if estimated > cap:
        reasons.append(
            f"estimate {_hours(estimated)} exceeds the {accelerator} "
            f"session cap of {_hours(cap)}; split it into resumable chunks"
        )
    elif estimated > cap - timedelta(hours=1):
        warnings.append(
            f"estimate {_hours(estimated)} is close to the {_hours(cap)} "
            "session cap; the job's self-deadline must leave save time"
        )

    if accelerator in ("gpu", "tpu"):
        pool = snapshot.pool(accelerator) if snapshot is not None else None
        if pool is None:
            reasons.append(
                f"{accelerator} quota is unknown (no live snapshot); "
                "check quota before spending it"
            )
        else:
            needed = estimated + safety_margin
            if needed > pool.remaining:
                reasons.append(
                    f"needs {_hours(needed)} including a "
                    f"{_hours(safety_margin)} safety margin, but only "
                    f"{_hours(pool.remaining)} of {accelerator} quota remains"
                )
        until_reset = time_until_reset(now)
        if estimated + safety_margin > until_reset:
            reasons.append(
                f"run would cross the weekly reset "
                f"({next_reset(now).isoformat()}); only "
                f"{_hours(until_reset)} remain in this quota week and "
                "cross-reset behaviour is undocumented"
            )

    return GateDecision(not reasons, tuple(reasons), tuple(warnings))
