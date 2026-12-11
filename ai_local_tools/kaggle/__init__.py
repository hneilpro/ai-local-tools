"""Kaggle, internal to AI Local Tools (DECISIONS 0009, 0011).

Quota gate, pre-push validators, kernel metadata, dataset cache
helpers, the one live-proven runner kernel (runner.py, slug
ai-tools-runner), its run-folder builder (dispatch.py) and the engine
behind docs/kaggle-engine-interface.md, merged in from the former
standalone overflow lane and reconciled with the live runs of
2026-12-11 (DECISIONS 0012). Stdlib only; the app never imports torch
and this package never holds a credential — auth and the reviewed
push/poll/pull transport are the one runtime seam, from the owner's
secure local config (engine.py, docs/kaggle.md). The runner is proven;
the app path through a transport is not yet, and health() says so.
"""
__all__ = ["KaggleEngine", "KaggleRefused"]


def __getattr__(name):
    # Lazy, so `python -m ai_local_tools.kaggle.dispatch` does not find
    # itself half-imported through the engine first.
    if name in __all__:
        from . import engine
        return getattr(engine, name)
    raise AttributeError(name)
