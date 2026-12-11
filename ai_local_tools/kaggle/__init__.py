"""Kaggle, internal to AI Local Tools (DECISIONS 0009, 0011).

Quota gate, pre-push validators, kernel metadata, dataset cache
helpers, job templates and the engine behind
docs/kaggle-engine-interface.md, merged in from the former standalone
overflow lane. Stdlib only; the app never imports torch and this
package never holds a credential — auth and the reviewed
push/poll/pull transport are runtime seams from the owner's secure
local config (engine.py, docs/kaggle.md). Code present is not live
proof: health() names what is still missing.
"""
from .engine import KaggleEngine, KaggleRefused

__all__ = ["KaggleEngine", "KaggleRefused"]
