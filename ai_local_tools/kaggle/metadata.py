"""kernel-metadata.json generation for script kernels.

Defaults are the safe ones: private, internet off, CPU unless an
accelerator is named. Field names follow the official CLI's
``kernels init`` output as documented; CLI versions move, so verify
against the live API before the first live push (see docs/kaggle.md).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from .quota import ACCELERATORS

# Published machine shapes. Hardware offerings change (the P100 was
# retired in 2026); keep this table, not job code, as the one place
# that names shapes.
MACHINE_SHAPES: dict[str, str] = {
    "gpu": "NvidiaTeslaT4",
    "tpu": "TpuV5E8",
}

_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*/[A-Za-z0-9][A-Za-z0-9_-]*$")
_SOURCE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*(/[A-Za-z0-9][A-Za-z0-9_.-]*)+$")


def check_kernel_id(kernel_id: str) -> str:
    """Validate an ``account/slug`` id. Never hard-code a real account
    name in this package; callers pass it in at runtime."""
    if not _ID_RE.match(kernel_id or ""):
        raise ValueError(f"kernel id must look like 'account/slug': {kernel_id!r}")
    return kernel_id


def _check_sources(name: str, sources: list[str] | None) -> list[str]:
    sources = list(sources or [])
    for source in sources:
        if not _SOURCE_RE.match(source):
            raise ValueError(f"invalid {name} source: {source!r}")
    return sources


def kernel_metadata(
    kernel_id: str,
    title: str,
    code_file: str = "job.py",
    accelerator: str = "cpu",
    is_private: bool = True,
    enable_internet: bool = False,
    dataset_sources: list[str] | None = None,
    model_sources: list[str] | None = None,
    kernel_sources: list[str] | None = None,
) -> dict:
    """Build metadata for a Python script kernel.

    Scripts beat notebooks for batch work: diffable, lintable, and the
    same file runs locally for a smoke test.
    """
    check_kernel_id(kernel_id)
    if accelerator not in ACCELERATORS:
        raise ValueError(f"unknown accelerator: {accelerator!r}")
    if not title.strip():
        raise ValueError("title must not be empty")
    code_path = Path(code_file)
    if code_path.name != code_file or code_path.suffix != ".py":
        raise ValueError("code_file must be a plain .py filename in the job folder")

    metadata: dict = {
        "id": kernel_id,
        "title": title,
        "code_file": code_file,
        "language": "python",
        "kernel_type": "script",
        "is_private": is_private,
        "enable_gpu": accelerator == "gpu",
        "enable_tpu": accelerator == "tpu",
        "enable_internet": enable_internet,
        "dataset_sources": _check_sources("dataset", dataset_sources),
        "model_sources": _check_sources("model", model_sources),
        "kernel_sources": _check_sources("kernel", kernel_sources),
        "competition_sources": [],
    }
    shape = MACHINE_SHAPES.get(accelerator)
    if shape:
        metadata["machine_shape"] = shape
    return metadata


def write_kernel_metadata(folder: str | Path, metadata: dict) -> Path:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "kernel-metadata.json"
    path.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    return path
