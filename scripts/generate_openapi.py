#!/usr/bin/env python3
"""Regenerate docs/openapi.json from the live app definition."""
import json, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ai_local_tools.app import create_app
with tempfile.TemporaryDirectory() as t:
    app = create_app({"host": "127.0.0.1", "port": 8912, "engine": "mock",
                      "data_dir": t, "output_dir": t + "/out"}, start_worker=False)
    out = Path(__file__).resolve().parent.parent / "docs" / "openapi.json"
    out.write_text(json.dumps(app.openapi(), indent=2) + "\n")
    print(f"wrote {out} ({len(app.openapi()['paths'])} paths)")
