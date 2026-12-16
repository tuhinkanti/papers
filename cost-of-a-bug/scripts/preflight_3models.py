#!/usr/bin/env python3
"""Operational preflight for TraceCR-Bench's 3-model cohort.

Tests each model on a tiny synthetic diff (outside the evaluation corpus) at
`none` and `high` effort (plus `low` for Claude) to verify:
  - tool-free delivery & reported model ID
  - exact reasoning_tokens / reasoning_content telemetry
  - whether `none` truly achieves 0 reasoning tokens and `high` produces > 0
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT.parent) not in sys.path:
    sys.path.insert(0, str(ROOT.parent))

from tracecr_bench.transport import call_model, write_json

SYSTEM = (
    "You are a code reviewer. Return ONLY a valid JSON object matching "
    '{"findings": [{"path": "...", "start_line": 1, "end_line": 1, "side": "right", '
    '"category": "Code Defect", "severity": "high", "comment": "..."}]}. '
    "Return {\"findings\": []} if there are no defects. Do not use tools."
)

SYNTHETIC_PROMPT = """Review this synthetic diff for bugs:
```diff
--- a/math_util.py
+++ b/math_util.py
@@ -1,3 +1,5 @@
 def avg(values):
-    return sum(values) / len(values)
+    if values is None:
+        return 0
+    return sum(values) / len(values)
```
"""


def main() -> None:
    out_dir = ROOT / "runs" / "preflight_3models"
    out_dir.mkdir(parents=True, exist_ok=True)

    matrix = [
        ("deepseek-v4.1-flash", "none"),
        ("deepseek-v4.1-flash", "high"),
        ("gpt-6.2-sol", "none"),
        ("gpt-6.2-sol", "high"),
        ("claude-sonnet-5-5", "none"),
        ("claude-sonnet-5-5", "low"),
        ("claude-sonnet-5-5", "high"),
    ]

    summary = []
    for model, effort in matrix:
        cell_dir = out_dir / model.replace(".", "_") / effort
        print(f"Probing {model:22s} | effort={effort:6s} ...", end=" ", flush=True)
        try:
            res = call_model(
                cell_dir,
                model,
                SYSTEM,
                SYNTHETIC_PROMPT,
                effort=effort,
                max_output_tokens=2048,
            )
        except Exception as exc:
            res = {"status": "EXCEPTION", "reason": f"{type(exc).__name__}: {exc}", "model": model, "effort": effort}
        row = {
            "model": model,
            "effort": effort,
            "status": res.get("status"),
            "reason": res.get("reason"),
            "reported_model": res.get("reported_model"),
            "input_tokens": res.get("input_tokens"),
            "output_tokens": res.get("output_tokens"),
            "reasoning_tokens": res.get("reasoning_tokens"),
            "reasoning_text_chars": res.get("reasoning_text_chars"),
            "elapsed_seconds": res.get("elapsed_seconds"),
            "cost_usd_reported": res.get("cost_usd_reported"),
        }
        summary.append(row)
        print(
            f"status={row['status']} | in={row['input_tokens']} out={row['output_tokens']} "
            f"reason_tok={row['reasoning_tokens']} trace_chars={row['reasoning_text_chars']} "
            f"({row['elapsed_seconds']}s)"
            + (f" [{row['reason']}]" if row.get("reason") else "")
        )

    write_json(out_dir / "preflight_summary.json", summary)
    print(f"\nSaved {out_dir / 'preflight_summary.json'}")


if __name__ == "__main__":
    main()
