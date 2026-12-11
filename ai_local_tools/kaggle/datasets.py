"""Private dataset cache helpers: metadata and prune planning.

Datasets are the cache layer -- base weights, wheels, preprocessed
data attached near-instantly instead of re-downloaded on quota. The
budget is roughly 200 GB across all private datasets, 50 top-level
files per dataset (use folders/archives), private by default.

Only the pure, local parts live here and are tested. Creating or
versioning a dataset is a reviewed-transport job (see engine.py and
docs/kaggle.md); the authenticated official CLI is never wrapped.
"""

from __future__ import annotations

from dataclasses import dataclass

from .metadata import check_kernel_id

PRIVATE_TOTAL_GB = 200
MAX_TOP_LEVEL_FILES = 50


def dataset_metadata(dataset_id: str, title: str, is_private: bool = True) -> dict:
    """dataset-metadata.json content. Private unless said otherwise,
    out loud, on purpose."""
    check_kernel_id(dataset_id)
    if not title.strip():
        raise ValueError("title must not be empty")
    return {
        "id": dataset_id,
        "title": title,
        "licenses": [{"name": "other"}],
        "isPrivate": is_private,
    }


def check_top_level(names: list[str]) -> list[str]:
    """Problems with a dataset folder's top level, before upload."""
    problems = []
    if len(names) > MAX_TOP_LEVEL_FILES:
        problems.append(
            f"{len(names)} top-level entries exceeds the {MAX_TOP_LEVEL_FILES} "
            "limit; group into folders or archives"
        )
    if not names:
        problems.append("dataset folder is empty")
    return problems


@dataclass(frozen=True)
class CachedDataset:
    slug: str
    size_gb: float
    days_since_used: int
    pinned: bool = False


def total_gb(datasets: list[CachedDataset]) -> float:
    return round(sum(item.size_gb for item in datasets), 3)


def prune_plan(
    datasets: list[CachedDataset],
    incoming_gb: float = 0.0,
    budget_gb: float = PRIVATE_TOTAL_GB,
) -> list[CachedDataset]:
    """Oldest-first list of unpinned datasets to drop so the cache,
    plus an incoming dataset, fits the budget. A plan only -- deleting
    anything is a separate, explicit, human-visible step.
    """
    overflow = total_gb(datasets) + incoming_gb - budget_gb
    if overflow <= 0:
        return []
    candidates = sorted(
        (item for item in datasets if not item.pinned),
        key=lambda item: (-item.days_since_used, -item.size_gb),
    )
    plan: list[CachedDataset] = []
    freed = 0.0
    for item in candidates:
        if freed >= overflow:
            break
        plan.append(item)
        freed += item.size_gb
    return plan
