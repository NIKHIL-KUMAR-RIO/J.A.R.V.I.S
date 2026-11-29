"""
plugins/tool_swarm.py — Parallel Tool Swarm Execution Plugin for JARVIS.

Allows executing compound, multi-part requests concurrently across parallel
worker threads, uniting outputs into a single cohesive spoken answer and HUD report.

Adheres strictly to AGENTS.md:
- Thread-safe execution
- Catches all exceptions and returns short spoken string
- Uses player.show_content and player.write_log safely
"""

from __future__ import annotations

import traceback
from typing import Any, Dict

from core.tool_swarm import run_swarm

PLUGIN = {
    "name": "tool_swarm",
    "description": (
        "Executes compound or multi-part user requests concurrently in parallel using a worker swarm. "
        "Use when user asks multiple tasks in one command, such as checking weather and calendar together, "
        "checking disk space and system performance, or searching news and checking notifications simultaneously."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "query": {
                "type": "STRING",
                "description": "The composite multi-part user request to execute in parallel (e.g. 'check weather in Tokyo and list my calendar events')."
            },
            "tasks": {
                "type": "ARRAY",
                "items": {"type": "STRING"},
                "description": "Optional explicit list of sub-tasks to run simultaneously."
            }
        },
        "required": ["query"],
    }
}


def run(parameters: Dict[str, Any], player=None, session_memory=None) -> str:
    """Run parallel tool swarm execution."""
    try:
        query = str(parameters.get("query", "")).strip()
        tasks = parameters.get("tasks")

        if not query and tasks:
            query = " and ".join(str(t) for t in tasks)

        if not query:
            return "Please specify the tasks you would like me to run in parallel."

        explicit_tasks = None
        if isinstance(tasks, list) and tasks:
            explicit_tasks = [
                {"tool": str(t).strip(), "parameters": {}, "description": str(t).strip()}
                for t in tasks if t
            ]

        spoken_reply, results = run_swarm(
            query=query,
            explicit_tasks=explicit_tasks,
            player=player,
            session_memory=session_memory,
        )

        return spoken_reply

    except Exception as e:
        traceback.print_exc()
        return f"Tool swarm encountered an issue: {e}"
