#!/usr/bin/env python3
"""Synthetic fixture preflight for all available signed-in SIWC GPT models."""
from __future__ import annotations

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
    "Do not use tools."
)

PROMPT = """Review this synthetic Go concurrency diff:
```diff
--- a/pool.go
+++ b/pool.go
@@ -12,9 +12,18 @@ func (p *Pool) Close() {
-    p.mu.Lock()
-    defer p.mu.Unlock()
-    close(p.stop)
+    p.mu.Lock()
+    if p.closed { p.mu.Unlock(); return }
+    p.closed = true
+    close(p.stop)
+    p.mu.Unlock()
+    p.wg.Wait()
 }
 func (p *Pool) Submit(fn func()) bool {
+    p.mu.Lock()
+    if p.closed { p.mu.Unlock(); return false }
+    p.mu.Unlock()
+    p.wg.Add(1)
+    go func() { defer p.wg.Done(); fn() }()
+    return true
 }
```"""


def main() -> None:
    out = ROOT / "runs" / "preflight_gpt_models"
    rows = []
    for model in ("gpt-6.2-sol", "gpt-6-luna", "gpt-6.1-terra"):
        for eff in ("low", "high"):
            r = call_model(
                out / model.replace(".", "_") / eff,
                model,
                SYSTEM,
                PROMPT,
                effort=eff,
                max_output_tokens=2048,
            )
            row = {
                k: r.get(k)
                for k in (
                    "model",
                    "reported_model",
                    "effort",
                    "status",
                    "reason",
                    "input_tokens",
                    "output_tokens",
                    "reasoning_tokens",
                    "elapsed_seconds",
                )
            }
            rows.append(row)
            print(
                f"{model:15s} | {eff:4s} | status={row['status']} | reported={row['reported_model']} | "
                f"in={row['input_tokens']} out={row['output_tokens']} reason={row['reasoning_tokens']} "
                f"({row['elapsed_seconds']}s) {row['reason'] or ''}",
                flush=True,
            )
    write_json(out / "summary.json", rows)


if __name__ == "__main__":
    main()
