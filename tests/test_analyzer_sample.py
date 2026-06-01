#!/usr/bin/env python3
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "slay-the-spire-run-coach" / "scripts" / "analyze_sts_runs.py"
SAMPLES = ROOT / "samples"

result = subprocess.run(
    [sys.executable, str(SCRIPT), "--path", str(SAMPLES), "--json"],
    check=True,
    text=True,
    stdout=subprocess.PIPE,
)
payload = json.loads(result.stdout)
summary = payload["summary"]
assert summary["run_count"] == 1, summary
assert summary["losses_non_abandon"] == 1, summary
assert summary["wins"] == 0, summary
assert summary["metrics"]["losses_non_abandon"]["held_any_final_potion"] == 1, summary
assert summary["top_cards_picked"][0][0] == "POMMEL_STRIKE", summary["top_cards_picked"]
print("sample analyzer test passed")
