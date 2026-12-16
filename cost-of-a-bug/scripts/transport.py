#!/usr/bin/env python3
"""Unified, fail-closed, tool-free transport for TraceCR-Bench's 3-model cohort.

Supported models:
  1. `deepseek-v4.1-flash`  -> OpenCode Go direct HTTP (exposed raw `reasoning_content`)
  2. `gpt-6.2-sol`          -> Signed-in tool-free SIWC Responses transport
                               (`study36.autonomous_probe.transport.client`)
  3. `claude-sonnet-5-5`    -> Isolated tool-free Claude CLI in `.empty_cwd` (`--tools ""`)

Contract guarantees:
  - Separate immutable receipt directory per logical call.
  - Zero tools in every route; any tool event fails closed.
  - Exact reasoning-token telemetry recorded; `effort="none"` fails closed if
    `reasoning_tokens > 0` or any emitted reasoning text is present.
  - Credential values are never written to receipts.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
import threading
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
WORKSPACE_ROOT = ROOT.parent
CODEMAP_ROOT = WORKSPACE_ROOT / "codemap_verification"
EMPTY_CWD = ROOT / ".empty_cwd"

OPENCODE_GO_URL = "https://opencode.ai/zen/go/v1/chat/completions"
OPENCODE_AUTH = Path.home() / ".local/share/opencode/auth.json"
RETRY_HTTP = {408, 429, 500, 502, 503, 504}
BACKOFF = (15, 30)
_SIWC_WIRE_LOCK = threading.Lock()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")


def _load_opencode_go_key() -> str:
    if not OPENCODE_AUTH.is_file():
        raise RuntimeError(f"Missing OpenCode auth file at {OPENCODE_AUTH}")
    auth = json.loads(OPENCODE_AUTH.read_text(encoding="utf-8"))
    for k in ("opencode-go", "opencode", "zen"):
        entry = auth.get(k)
        if isinstance(entry, dict) and entry.get("key"):
            return str(entry["key"])
        if isinstance(entry, str) and entry:
            return entry
    raise RuntimeError("No opencode-go API key found in auth.json")


def call_deepseek_direct(
    call_dir: Path,
    model: str,
    system: str,
    prompt: str,
    *,
    effort: str,
    max_output_tokens: int = 8192,
    timeout: int = 300,
    temperature: float | None = None,
) -> dict[str, Any]:
    """Direct stateless HTTP call to OpenCode Go chat/completions (no tools, no SDK retries)."""
    call_dir.mkdir(parents=True, exist_ok=True)
    body: dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
        "max_tokens": max_output_tokens,
        "stream": False,
    }
    if temperature is not None:
        body["temperature"] = temperature
    if effort in ("none", "low", "medium", "high"):
        body["reasoning_effort"] = effort
    raw_req = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    req_sha = sha256_bytes(raw_req)
    write_json(call_dir / "request.json", {"transport": "opencode-go-http", "request_sha256": req_sha, "body": body})

    api_key = _load_opencode_go_key()
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
        "User-Agent": "TraceCR-Bench/1.0",
        "x-opencode-session": f"tracecr-{req_sha[:16]}",
    }

    t0 = time.time()
    last_err: str | None = None
    http_status: int | None = None
    raw_resp_text = ""

    for attempt in range(1, 4):
        req = urllib.request.Request(OPENCODE_GO_URL, data=raw_req, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                http_status = resp.status
                raw_resp_text = resp.read().decode("utf-8", errors="replace")
            (call_dir / f"attempt_{attempt}_raw.json").write_text(raw_resp_text, encoding="utf-8")
            break
        except urllib.error.HTTPError as exc:
            http_status = exc.code
            raw_resp_text = exc.read().decode("utf-8", errors="replace")
            (call_dir / f"attempt_{attempt}_error.txt").write_text(raw_resp_text, encoding="utf-8")
            last_err = f"HTTP {exc.code}"
            if exc.code in RETRY_HTTP and attempt < 3:
                time.sleep(BACKOFF[attempt - 1])
                continue
            break
        except (OSError, TimeoutError) as exc:
            last_err = f"{type(exc).__name__}: {exc}"
            if attempt < 3:
                time.sleep(BACKOFF[attempt - 1])
                continue
            break

    elapsed = round(time.time() - t0, 3)
    if not raw_resp_text:
        res = {
            "status": "TRANSPORT_FAILURE",
            "error": last_err or "empty response",
            "model": model,
            "effort": effort,
            "transport": "opencode-go-http",
            "elapsed_seconds": elapsed,
            "http_status": http_status,
        }
        write_json(call_dir / "result.json", res)
        return res

    try:
        obj = json.loads(raw_resp_text)
    except json.JSONDecodeError as exc:
        res = {
            "status": "PROTOCOL_FAILURE",
            "error": f"invalid JSON: {exc}",
            "model": model,
            "effort": effort,
            "transport": "opencode-go-http",
            "elapsed_seconds": elapsed,
            "http_status": http_status,
        }
        write_json(call_dir / "result.json", res)
        return res

    if isinstance(obj.get("error"), dict):
        err_type = obj["error"].get("type", "api_error")
        status = "QUOTA_BLOCKED" if err_type in {"GoUsageLimitError", "FreeUsageLimitError"} else "PROVIDER_ERROR"
        res = {
            "status": status,
            "error": obj["error"].get("message") or err_type,
            "error_type": err_type,
            "model": model,
            "effort": effort,
            "transport": "opencode-go-http",
            "elapsed_seconds": elapsed,
            "http_status": http_status,
        }
        write_json(call_dir / "result.json", res)
        return res

    choices = obj.get("choices") or []
    choice = choices[0] if choices else {}
    msg = choice.get("message") or {}
    text = msg.get("content") or ""
    reasoning_text = msg.get("reasoning_content") or msg.get("reasoning") or msg.get("analysis") or ""
    tool_calls = msg.get("tool_calls") or []
    usage = obj.get("usage") or {}
    comp_details = usage.get("completion_tokens_details") or {}
    reasoning_tokens = comp_details.get("reasoning_tokens")
    input_tokens = usage.get("prompt_tokens")
    output_tokens = usage.get("completion_tokens")
    reported_model = obj.get("model")
    finish = choice.get("finish_reason")

    status = "DELIVERED"
    reason = None
    if reported_model != model:
        status, reason = "MODEL_IDENTITY_FAILURE", f"requested {model}, got {reported_model}"
    elif tool_calls:
        status, reason = "TOOL_CONTRACT_FAILURE", "unexpected tool_calls"
    elif finish == "length":
        status, reason = "OUTPUT_BUDGET_EXHAUSTED", "finish_reason=length"
    elif not text.strip():
        status, reason = "EMPTY_COMPLETION", "empty visible text"
    elif effort == "none" and (reasoning_tokens != 0 or bool(reasoning_text.strip())):
        status, reason = "REASONING_CONTRACT_FAILURE", f"effort=none returned reasoning_tokens={reasoning_tokens}, trace_chars={len(reasoning_text)}"

    res = {
        "status": status,
        "reason": reason,
        "model": model,
        "reported_model": reported_model,
        "effort": effort,
        "transport": "opencode-go-http",
        "trace_visibility": "exposed",
        "elapsed_seconds": elapsed,
        "http_status": http_status,
        "finish_reason": finish,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "reasoning_tokens": reasoning_tokens,
        "cost_usd_reported": (usage.get("opencode") or {}).get("list_cost"),
        "reasoning_text_chars": len(reasoning_text),
        "text": text,
        "reasoning_text": reasoning_text,
        "usage_raw": usage,
        "recorded_at": utc_now(),
    }
    write_json(call_dir / "result.json", res)
    return res


def _load_siwc_client(model: str = "gpt-6.2-sol") -> Any:
    if str(CODEMAP_ROOT) not in sys.path:
        sys.path.insert(0, str(CODEMAP_ROOT))
    if model in ("gpt-6-luna", "gpt-6-sol"):
        from study36.convergence import provider as client  # type: ignore
        return client
    from study36.autonomous_probe.transport import client  # type: ignore
    return client


def call_gpt_sol(
    call_dir: Path,
    model: str,
    system: str,
    prompt: str,
    *,
    effort: str,
    max_output_tokens: int = 8192,
) -> dict[str, Any]:
    """Signed-in, tool-free SIWC Responses transport for GPT models (`gpt-6.2-sol`, `gpt-6.1-terra`, `gpt-6-luna`)."""
    call_dir.mkdir(parents=True, exist_ok=True)
    client = _load_siwc_client(model)

    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": prompt},
    ]

    # Non-invasively support optional `reasoning: {"effort": effort}` if requested
    t0 = time.time()
    with _SIWC_WIRE_LOCK:
        orig_wire = client._wire
        if effort in ("none", "low", "medium", "high"):
            def _wire_with_effort(m: str, msgs: list[dict[str, str]], cap: int) -> dict[str, Any]:
                w = orig_wire(m, msgs, cap)
                w["reasoning"] = {"effort": effort}
                return w
            client._wire = _wire_with_effort

        try:
            raw = client.call(
                model=model,
                messages=messages,
                max_output_tokens=max_output_tokens,
                call_dir=call_dir / "siwc_receipt",
            )
        finally:
            client._wire = orig_wire

    elapsed = round(time.time() - t0, 3)
    usage = raw.get("usage") or {}
    reasoning_tokens = usage.get("reasoning_tokens")
    text = raw.get("text") or ""

    status = "DELIVERED" if raw.get("status") == "ok" else str(raw.get("status", "FAILED")).upper()
    reason = raw.get("code")
    if status == "DELIVERED" and raw.get("model") != model:
        status, reason = "MODEL_IDENTITY_FAILURE", f"Expected {model}, received {raw.get('model')}"
    if status == "DELIVERED" and effort == "none" and reasoning_tokens != 0:
        status = "REASONING_CONTRACT_FAILURE"
        reason = f"effort=none returned reasoning_tokens={reasoning_tokens}"

    res = {
        "status": status,
        "reason": reason,
        "model": model,
        "reported_model": raw.get("model"),
        "effort": effort,
        "transport": "siwc_responses",
        "trace_visibility": "hidden_provider_reported",
        "elapsed_seconds": raw.get("elapsed_seconds") or elapsed,
        "http_status": raw.get("http_status"),
        "response_id": raw.get("response_id"),
        "input_tokens": usage.get("input_tokens"),
        "output_tokens": usage.get("output_tokens"),
        "reasoning_tokens": reasoning_tokens,
        "reasoning_text_chars": 0,
        "text": text,
        "reasoning_text": "",
        "usage_raw": usage,
        "recorded_at": utc_now(),
    }
    write_json(call_dir / "result.json", res)
    return res


def call_claude_isolated_cli(
    call_dir: Path,
    model: str,
    system: str,
    prompt: str,
    *,
    effort: str,
    timeout: int = 420,
) -> dict[str, Any]:
    """Isolated tool-free Claude CLI in `.empty_cwd` (`--tools ""`)."""
    call_dir.mkdir(parents=True, exist_ok=True)
    EMPTY_CWD.mkdir(parents=True, exist_ok=True)

    (call_dir / "system.txt").write_text(system, encoding="utf-8")
    (call_dir / "prompt.txt").write_text(prompt, encoding="utf-8")

    cmd = [
        "claude", "-p",
        "--tools", "",
        "--model", model,
        "--output-format", "json",
        "--system-prompt", system,
    ]
    env = dict(os.environ)
    if effort in ("low", "medium", "high", "xhigh", "max"):
        cmd += ["--effort", effort]
    elif effort == "none":
        # Test explicit thinking disable via env; fail closed if reasoning still occurs
        env["MAX_THINKING_TOKENS"] = "0"

    write_json(call_dir / "request.json", {
        "transport": "claude-isolated-cli-v1",
        "model": model,
        "effort": effort,
        "cwd": str(EMPTY_CWD),
        "tools_disabled": True,
        "cmd_flags": [c for c in cmd if c != system],
    })

    t0 = time.time()
    try:
        proc = subprocess.run(
            cmd,
            input=prompt,
            text=True,
            capture_output=True,
            timeout=timeout,
            cwd=EMPTY_CWD,
            env=env,
        )
    except subprocess.TimeoutExpired:
        res = {
            "status": "TIMEOUT",
            "reason": f"timeout after {timeout}s",
            "model": model,
            "effort": effort,
            "transport": "claude-isolated-cli-v1",
            "elapsed_seconds": round(time.time() - t0, 3),
        }
        write_json(call_dir / "result.json", res)
        return res

    elapsed = round(time.time() - t0, 3)
    (call_dir / "stdout.json").write_text(proc.stdout, encoding="utf-8")
    (call_dir / "stderr.txt").write_text(proc.stderr, encoding="utf-8")

    obj: dict[str, Any] = {}
    if proc.stdout.strip().startswith("{"):
        try:
            obj = json.loads(proc.stdout)
        except json.JSONDecodeError:
            obj = {}

    text = obj.get("result") or ""
    usage = obj.get("usage") or {}
    model_usage = obj.get("modelUsage") or {}
    reported_models = list(model_usage.keys())
    reported_model = reported_models[0] if reported_models else None
    num_turns = obj.get("num_turns")
    out_details = usage.get("output_tokens_details") or {}
    thinking_tokens = out_details.get("thinking_tokens")
    if thinking_tokens is None and reported_model and isinstance(model_usage.get(reported_model), dict):
        thinking_tokens = model_usage[reported_model].get("thinkingTokens")

    status = "DELIVERED"
    reason = None
    if proc.returncode != 0 or obj.get("is_error"):
        status, reason = "PROVIDER_ERROR", (obj.get("result") or proc.stderr or f"rc={proc.returncode}")[:400]
    elif reported_models != [model]:
        status, reason = "MODEL_IDENTITY_FAILURE", f"Expected {model}, received {reported_models}"
    elif num_turns != 1:
        status, reason = "TOOL_CONTRACT_FAILURE", f"num_turns={num_turns} (expected 1)"
    elif not text.strip():
        status, reason = "EMPTY_COMPLETION", "empty result field"
    elif effort == "none" and thinking_tokens != 0:
        status, reason = "REASONING_CONTRACT_FAILURE", f"effort=none returned thinking_tokens={thinking_tokens}"

    res = {
        "status": status,
        "reason": reason,
        "model": model,
        "reported_model": reported_model,
        "effort": effort,
        "transport": "claude-isolated-cli-v1",
        "trace_visibility": "hidden_provider_reported",
        "elapsed_seconds": elapsed,
        "num_turns": num_turns,
        "input_tokens": (
            (usage.get("input_tokens") or 0)
            + (usage.get("cache_creation_input_tokens") or 0)
            + (usage.get("cache_read_input_tokens") or 0)
        ) if usage else None,
        "output_tokens": usage.get("output_tokens"),
        "reasoning_tokens": thinking_tokens,
        "cost_usd_reported": obj.get("total_cost_usd"),
        "reasoning_text_chars": 0,
        "text": text,
        "reasoning_text": "",
        "usage_raw": usage,
        "recorded_at": utc_now(),
    }
    write_json(call_dir / "result.json", res)
    return res


def call_model(
    call_dir: Path,
    model: str,
    system: str,
    prompt: str,
    *,
    effort: str,
    max_output_tokens: int = 8192,
    temperature: float | None = None,
) -> dict[str, Any]:
    if model.startswith("deepseek-"):
        return call_deepseek_direct(
            call_dir,
            model,
            system,
            prompt,
            effort=effort,
            max_output_tokens=max_output_tokens,
            temperature=temperature,
        )
    if model in ("gpt-6.2-sol", "gpt-6.1-terra", "gpt-6-luna", "gpt-6-sol"):
        return call_gpt_sol(
            call_dir, model, system, prompt, effort=effort, max_output_tokens=max_output_tokens
        )
    if model.startswith("claude-"):
        return call_claude_isolated_cli(
            call_dir, model, system, prompt, effort=effort
        )
    raise ValueError(f"Unsupported model: {model}")
