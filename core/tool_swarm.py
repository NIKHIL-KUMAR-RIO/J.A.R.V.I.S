"""
core/tool_swarm.py — Parallel Tool Swarm Execution Engine for JARVIS.

Decomposes compound or multi-part user requests into discrete tool invocations,
executes them concurrently across background worker threads using ThreadPoolExecutor,
and synthesizes the parallel outputs into a unified, coherent response.

Adheres strictly to AGENTS.md:
- Thread-safe execution
- Independent timeout guards per task
- Non-blocking HUD updates via player methods
"""

from __future__ import annotations

import concurrent.futures
import importlib
import json
import re
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from core import gemini, telemetry

_BASE_DIR = Path(__file__).resolve().parent.parent
_TOOLS_LOCK = threading.RLock()
_CACHED_REGS: Optional[Tuple[Any, Any]] = None


def get_registries() -> Tuple[Any, Any]:
    """Retrieve and cache action and plugin registries for tool discovery and execution."""
    global _CACHED_REGS
    with _TOOLS_LOCK:
        if _CACHED_REGS is not None:
            return _CACHED_REGS

        from core.action_loader import discover_actions
        from core.plugin_loader import PluginRegistry, _validate

        action_reg = discover_actions(
            actions_dir=_BASE_DIR / "actions",
            reserved_names=set(),
            logger=lambda _m: None,
        )
        core_names = set(action_reg.names())
        plugins_dir = _BASE_DIR / "plugins"
        valid_plugins = {}
        for path in sorted(plugins_dir.glob("*.py"), key=lambda p: p.name):
            if path.name.startswith("_") or path.stem == "tool_swarm":
                continue
            try:
                mod = importlib.import_module(f"plugins.{path.stem}")
                rec = _validate(mod, path.name)
                if rec.valid and rec.name not in core_names and rec.name not in valid_plugins:
                    valid_plugins[rec.name] = rec
            except Exception:
                continue

        plugin_reg = PluginRegistry(valid_plugins, logger=lambda _m: None)
        _CACHED_REGS = (action_reg, plugin_reg)
        return _CACHED_REGS


def get_available_tool_names() -> List[str]:
    """Return all discovered tool names (actions + plugins)."""
    try:
        action_reg, plugin_reg = get_registries()
        action_names = list(action_reg.names())
        plugin_names = [p.name for p in plugin_reg.all()]
        return sorted(action_names + plugin_names)
    except Exception:
        return []


def _heuristic_decompose(query: str) -> List[Dict[str, Any]]:
    """Fast regex-based fallback to split common compound requests when offline."""
    q_lower = query.lower()
    tasks = []

    # Weather checks
    m_weather = re.search(r"weather (?:in|for|at)?\s*([a-zA-Z\s]+?)(?:and|as well|then|,|$)", q_lower)
    if m_weather:
        city = m_weather.group(1).strip()
        tasks.append({"tool": "weather_report", "parameters": {"city": city or "current location"}, "description": f"Check weather for {city}"})

    # Calendar checks
    if any(k in q_lower for k in ("calendar", "events", "schedule", "appointments")):
        tasks.append({"tool": "calendar_control", "parameters": {"action": "list"}, "description": "Check calendar schedule"})

    # System status / diagnostics
    if any(k in q_lower for k in ("system status", "diagnostics", "cpu", "ram", "performance", "system monitor")):
        tasks.append({"tool": "system_status", "parameters": {}, "description": "Check system metrics"})

    # Disk space / map
    if any(k in q_lower for k in ("disk space", "disk map", "storage", "drive space")):
        tasks.append({"tool": "disk_map", "parameters": {"action": "scan"}, "description": "Check disk storage usage"})

    # Daily tasks / to-do
    if any(k in q_lower for k in ("daily tasks", "todo", "to-do", "tasks")):
        tasks.append({"tool": "daily_tasks", "parameters": {"action": "list"}, "description": "Check daily tasks"})

    # News / Web search
    m_news = re.search(r"(?:news on|news about|latest news|search for)\s*([a-zA-Z0-9\s]+?)(?:and|as well|then|,|$)", q_lower)
    if m_news:
        topic = m_news.group(1).strip()
        tasks.append({"tool": "web_search", "parameters": {"query": topic or "top headlines"}, "description": f"Search news on {topic}"})

    # Obsidian vault notes
    if any(k in q_lower for k in ("vault", "obsidian", "notes")):
        tasks.append({"tool": "obsidian_vault", "parameters": {"action": "tasks"}, "description": "Check vault task list"})

    return tasks[:4]


def decompose_query(query: str) -> List[Dict[str, Any]]:
    """
    Decompose a composite query into 2-4 structured tool execution tasks.
    Uses FAST Gemini reasoning with heuristic fallback.
    """
    tools = get_available_tool_names()
    tools_str = ", ".join(tools[:40])

    prompt = (
        f"You are JARVIS's parallel tool swarm dispatcher.\n"
        f"The user issued a compound multi-part voice request: '{query}'\n"
        f"Decompose this into 2 to 4 independent tool calls that should run simultaneously in parallel.\n"
        f"Available tool names: {tools_str}\n\n"
        f"Output ONLY a JSON list of objects matching this exact schema:\n"
        f"[\n"
        f"  {{\"tool\": \"<exact_tool_name>\", \"parameters\": {{<kwargs>}}, \"description\": \"<short task description>\"}}\n"
        f"]\n"
        f"If the query cannot be split, return a list with 1 tool item."
    )

    try:
        data = gemini.as_json(prompt, tier=gemini.FAST)
        if isinstance(data, list) and data:
            valid_tasks = []
            for item in data:
                if isinstance(item, dict) and "tool" in item:
                    valid_tasks.append({
                        "tool": str(item["tool"]).strip(),
                        "parameters": item.get("parameters") or {},
                        "description": item.get("description", item["tool"]),
                    })
            if valid_tasks:
                return valid_tasks
    except Exception as e:
        print(f"[ToolSwarm] Gemini decomposition fallback: {e}")

    # Fallback to heuristic decomposition
    heuristic = _heuristic_decompose(query)
    if heuristic:
        return heuristic

    return [{"tool": "web_search", "parameters": {"query": query}, "description": f"Search '{query}'"}]


_SWARM_BLOCKED_TOOLS = frozenset({
    "tool_swarm",
    "dev_agent",
    "code_helper",
    "shutdown_jarvis",
    "telegram_remote",
    "discord_messenger",
    "chat_takeover",
    "whatsapp_call",
    "whatsapp_guard",
    "send_message",
    "gmail_control",
    "computer_control",
    "computer_settings",
})


def _swarm_subtask_blocked_reason(tool_name: str, params: Dict[str, Any]) -> Optional[str]:
    """Enforce confirmation and security boundaries for swarm sub-tasks."""
    from core import confirm as confirm_gate
    from core.security_gate import get_security_gate

    name = str(tool_name or "").strip().lower()
    action = str((params or {}).get("action") or "").strip().lower()

    if name in _SWARM_BLOCKED_TOOLS:
        # Allow pure read-only queries on gmail_control
        if not (name == "gmail_control" and action in ("read", "list", "list_unread", "list_recent", "search", "status")):
            return f"Blocked: '{tool_name}' cannot run inside tool_swarm; invoke it directly so confirmation and safety checks apply."

    if name == "file_controller" and action not in ("list", "read", "find", "largest", "disk_usage", "info"):
        return f"Blocked: file mutation '{action}' cannot run unattended inside tool_swarm; call file_controller directly."

    if name == "calendar_control" and action not in ("list", "read", "today", "upcoming", "search", "status"):
        return f"Blocked: calendar mutation '{action}' cannot run inside tool_swarm; call calendar_control directly."

    if name == "connected_apps" and action not in ("status", "search", "list_repos", "get_issues"):
        return f"Blocked: connected_apps '{action}' cannot run inside tool_swarm; call connected_apps directly."

    blocked = confirm_gate.gate_tool_call(tool_name, params)
    if blocked:
        return blocked

    gate = get_security_gate()
    if gate.should_gate_tool(tool_name, params) and not gate.is_trusted():
        return f"[AUTH_REQUIRED] Security verification required before running '{tool_name}'."

    return None


def execute_single_tool(task: Dict[str, Any], player=None, session_memory=None) -> Dict[str, Any]:
    """Execute a single tool with timing and exception isolation."""
    tool_name = str(task.get("tool", "")).strip()
    params = task.get("parameters") or {}
    desc = task.get("description", tool_name)
    t0 = time.monotonic()
    result_str = ""
    success = False

    try:
        guard_err = _swarm_subtask_blocked_reason(tool_name, params)
        if guard_err:
            duration_ms = (time.monotonic() - t0) * 1000.0
            return {
                "tool": tool_name,
                "description": desc,
                "parameters": params,
                "result": guard_err,
                "duration_ms": round(duration_ms, 1),
                "success": False,
            }

        action_reg, plugin_reg = get_registries()

        if action_reg.has(tool_name):
            ctx = {
                "player": player,
                "speak": None,
                "response": None,
                "session_memory": session_memory,
            }
            res = action_reg.run(tool_name, params, ctx)
            result_str = str(res or "Done.")
            success = not result_str.startswith("Action '") and not result_str.startswith("Error")

        elif plugin_reg.has(tool_name):
            res = plugin_reg.run(tool_name, params, player=player, session_memory=session_memory)
            result_str = str(res or "Done.")
            success = not result_str.startswith("Tool '") and not result_str.startswith("Error")

        else:
            result_str = f"Tool '{tool_name}' not found."
            success = False

    except Exception as e:
        result_str = f"Execution error: {e}"
        success = False

    duration_ms = (time.monotonic() - t0) * 1000.0
    try:
        telemetry.record_tool_call(tool_name, duration_ms, success=success)
    except Exception:
        pass

    return {
        "tool": tool_name,
        "description": desc,
        "parameters": params,
        "result": result_str,
        "duration_ms": round(duration_ms, 1),
        "success": success,
    }


def run_swarm(
    query: str,
    explicit_tasks: Optional[List[Dict[str, Any]]] = None,
    player=None,
    session_memory=None,
    timeout_per_tool: float = 8.0,
) -> Tuple[str, List[Dict[str, Any]]]:
    """
    Run parallel tool swarm for a compound user request.
    Returns (synthesized_speech, task_results).
    """
    t_start = time.monotonic()

    # Step 1: Decompose
    tasks = explicit_tasks if explicit_tasks else decompose_query(query)
    if not tasks:
        return "I could not identify any parallel actions to execute.", []

    if player is not None:
        try:
            player.write_log(f"SWARM: Decomposed request into {len(tasks)} parallel workers: {', '.join(t['tool'] for t in tasks)}")
        except Exception:
            pass

    # Step 2: Concurrent Worker Dispatch
    results: List[Dict[str, Any]] = []
    max_workers = min(4, len(tasks))

    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="tool-swarm") as executor:
        futures = {
            executor.submit(execute_single_tool, task, player, session_memory): task
            for task in tasks
        }

        for fut in concurrent.futures.as_completed(futures, timeout=timeout_per_tool + 4.0):
            try:
                res = fut.result()
                results.append(res)
            except Exception as e:
                task = futures[fut]
                results.append({
                    "tool": task.get("tool", "unknown"),
                    "description": task.get("description", ""),
                    "result": f"Execution timeout or failure: {e}",
                    "duration_ms": timeout_per_tool * 1000.0,
                    "success": False,
                })

    total_duration_ms = (time.monotonic() - t_start) * 1000.0

    # Step 3: Synthesis
    formatted_results = "\n".join(
        f"• [{r['tool'].upper()}]: {r['result']}" for r in results
    )

    synthesis_prompt = (
        f"You are JARVIS. The user asked: '{query}'\n"
        f"Here are the outputs from the parallel tool swarm execution:\n"
        f"{formatted_results}\n\n"
        f"Synthesize these results into a single, cohesive, refined 1-2 sentence spoken response. "
        f"Be direct, polite, articulate, and natural. Do not list raw json or error tracebacks."
    )

    spoken_summary = ""
    try:
        spoken_summary = gemini.text(synthesis_prompt, tier=gemini.FAST, timeout_ms=6000)
    except Exception:
        pass

    if not spoken_summary:
        # Fallback synthesis
        sentences = [r["result"] for r in results if r["success"]]
        spoken_summary = " ".join(sentences) if sentences else "The parallel tools have finished executing."

    # Step 4: Visual HUD presentation
    if player is not None:
        try:
            hud_body = (
                f"Query: \"{query}\"\n"
                f"Workers: {len(results)} Concurrent Tasks | Total Time: {total_duration_ms:.0f} ms\n\n"
                f"Task Breakdown:\n"
            )
            for r in results:
                status_icon = "✔" if r["success"] else "✖"
                hud_body += f"{status_icon} {r['tool']} ({r['duration_ms']:.0f}ms): {r['result'][:120]}\n"

            hud_body += f"\nSynthesized Spoken Response:\n{spoken_summary}"
            player.show_content("⚡ PARALLEL TOOL SWARM EXECUTION", hud_body)
            player.write_log(f"SWARM: Executed {len(results)} tools in {total_duration_ms:.0f} ms.")
        except Exception:
            pass

    return spoken_summary, results
