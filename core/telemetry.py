"""
core/telemetry.py — Live Neural Telemetry & Cost Tracker for JARVIS.

Tracks per-call LLM metrics:
  - Input tokens, output tokens, total tokens
  - Round-trip latency (ms)
  - Model tier and target model
  - Tool invocations and durations
  - Estimated API cost (USD)
  - Success/error rates

Stores in-memory circular history for live HUD and persists daily logs
to memory/telemetry.json. Safe across multiple threads.
"""

from __future__ import annotations

import collections
import datetime
import json
import os
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

_BASE_DIR = Path(__file__).resolve().parent.parent
_LOG_FILE = _BASE_DIR / "memory" / "telemetry.json"
_LOCK = threading.RLock()

# Token pricing per 1,000,000 tokens (USD)
# Updated for Google Gemini Flash / Pro / Live tiers
PRICING_PER_1M = {
    # model pattern -> (prompt_cost_per_1m, candidate_cost_per_1m)
    "gemini-3.5-flash-lite": (0.0375, 0.15),
    "gemini-3.1-flash-lite": (0.0375, 0.15),
    "gemini-flash-lite-latest": (0.0375, 0.15),
    "gemini-3.5-flash": (0.075, 0.30),
    "gemini-3.8-flash": (0.075, 0.30),
    "gemini-2.5-flash": (0.075, 0.30),
    "gemini-flash-latest": (0.075, 0.30),
    "gemini-3.1-flash-live": (0.15, 0.60),
    "live": (0.15, 0.60),
    "default": (0.075, 0.30),
}

_RECENT_CALLS = collections.deque(maxlen=200)
_TOOL_STATS: Dict[str, Dict[str, Any]] = collections.defaultdict(
    lambda: {"calls": 0, "total_ms": 0.0, "errors": 0}
)
_START_TIME = time.time()


def _estimate_cost(model_name: str, prompt_tokens: int, completion_tokens: int) -> float:
    """Calculate estimated cost in USD for a given token count."""
    low_model = (model_name or "").lower()
    rates = PRICING_PER_1M["default"]
    for pattern, r in PRICING_PER_1M.items():
        if pattern in low_model:
            rates = r
            break
    
    prompt_cost = (prompt_tokens / 1_000_000.0) * rates[0]
    cand_cost = (completion_tokens / 1_000_000.0) * rates[1]
    return round(prompt_cost + cand_cost, 7)


def _load_persisted_stats() -> Dict[str, Any]:
    with _LOCK:
        if not _LOG_FILE.exists():
            return {"days": {}}
        try:
            data = json.loads(_LOG_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
        return {"days": {}}


def _save_persisted_stats(data: Dict[str, Any]) -> None:
    with _LOCK:
        try:
            _LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
            tmp = _LOG_FILE.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
            tmp.replace(_LOG_FILE)
        except Exception as e:
            print(f"[Telemetry] Failed to persist telemetry log: {e}")


def record_call(
    caller: str,
    model: str,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    latency_ms: float = 0.0,
    status: str = "ok",
    error: str = "",
) -> Dict[str, Any]:
    """Record an LLM API call."""
    total_tokens = prompt_tokens + completion_tokens
    cost = _estimate_cost(model, prompt_tokens, completion_tokens)
    now = datetime.datetime.now()
    today_str = now.strftime("%Y-%m-%d")

    entry = {
        "timestamp": now.strftime("%H:%M:%S"),
        "datetime": now.isoformat(),
        "caller": caller or "gemini",
        "model": model,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": total_tokens,
        "latency_ms": round(latency_ms, 1),
        "cost_usd": cost,
        "status": status,
        "error": error[:160] if error else "",
    }

    with _LOCK:
        _RECENT_CALLS.appendleft(entry)

        # Update persisted daily aggregation
        store = _load_persisted_stats()
        days = store.setdefault("days", {})
        day_stats = days.setdefault(today_str, {
            "calls": 0,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
            "cost_usd": 0.0,
            "total_latency_ms": 0.0,
            "errors": 0,
            "models": {},
            "callers": {},
        })

        day_stats["calls"] += 1
        day_stats["prompt_tokens"] += prompt_tokens
        day_stats["completion_tokens"] += completion_tokens
        day_stats["total_tokens"] += total_tokens
        day_stats["cost_usd"] = round(day_stats["cost_usd"] + cost, 6)
        day_stats["total_latency_ms"] += latency_ms
        if status != "ok":
            day_stats["errors"] += 1

        # Model breakdown
        m_counts = day_stats.setdefault("models", {})
        m_counts[model] = m_counts.get(model, 0) + 1

        # Caller breakdown
        c_counts = day_stats.setdefault("callers", {})
        c_counts[caller] = c_counts.get(caller, 0) + 1

        _save_persisted_stats(store)

    return entry


def record_tool_call(tool_name: str, duration_ms: float, success: bool = True) -> None:
    """Record a tool invocation duration and status."""
    with _LOCK:
        stats = _TOOL_STATS[tool_name]
        stats["calls"] += 1
        stats["total_ms"] += duration_ms
        if not success:
            stats["errors"] += 1


def get_summary() -> Dict[str, Any]:
    """Return live summary stats for the dashboard web UI."""
    now = datetime.datetime.now()
    today_str = now.strftime("%Y-%m-%d")

    with _LOCK:
        store = _load_persisted_stats()
        today = store.get("days", {}).get(today_str, {
            "calls": 0,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
            "cost_usd": 0.0,
            "total_latency_ms": 0.0,
            "errors": 0,
            "models": {},
            "callers": {},
        })

        calls_count = today["calls"]
        avg_latency = round(today["total_latency_ms"] / calls_count, 1) if calls_count > 0 else 0.0
        success_rate = (
            round(((calls_count - today["errors"]) / calls_count) * 100, 1)
            if calls_count > 0
            else 100.0
        )

        tool_list = []
        for tname, tdata in sorted(_TOOL_STATS.items(), key=lambda x: x[1]["calls"], reverse=True):
            avg_ms = round(tdata["total_ms"] / tdata["calls"], 1) if tdata["calls"] > 0 else 0.0
            tool_list.append({
                "name": tname,
                "calls": tdata["calls"],
                "avg_ms": avg_ms,
                "errors": tdata["errors"],
            })

        recent = list(_RECENT_CALLS)[:60]

        return {
            "date": today_str,
            "uptime_seconds": round(time.time() - _START_TIME, 0),
            "summary": {
                "calls": calls_count,
                "prompt_tokens": today["prompt_tokens"],
                "completion_tokens": today["completion_tokens"],
                "total_tokens": today["total_tokens"],
                "cost_usd": round(today["cost_usd"], 5),
                "cost_formatted": f"${today['cost_usd']:.4f}",
                "avg_latency_ms": avg_latency,
                "success_rate": success_rate,
                "errors": today["errors"],
            },
            "models": today.get("models", {}),
            "callers": today.get("callers", {}),
            "tools": tool_list[:15],
            "recent_calls": recent,
        }


def reset_session() -> None:
    """Clear in-memory recent calls buffer."""
    with _LOCK:
        _RECENT_CALLS.clear()
        _TOOL_STATS.clear()
