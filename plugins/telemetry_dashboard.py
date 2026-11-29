"""
plugins/telemetry_dashboard.py — Web Telemetry & Cost Dashboard Plugin for JARVIS.

Allows user to open or inspect the live web telemetry and API cost dashboard.
Shows real-time token counts, estimated API cost (USD), latency gauges,
and active tool distributions.

Follows AGENTS.md strictly:
- Catches all exceptions, returns short spoken string
- Never touches Qt widgets directly
- Uses player.show_content and player.write_log safely
"""

from __future__ import annotations

import traceback
import webbrowser
from typing import Any, Dict

from core import telemetry
from dashboard.telemetry_server import start_server, get_server_url

PLUGIN = {
    "name": "telemetry_dashboard",
    "description": (
        "Opens or queries the live web telemetry and API cost dashboard. "
        "Use when user asks to see telemetry, view the dashboard, check API usage, "
        "check token count, response latency, or API expenses."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "enum": ["open", "status", "start"],
                "description": "Action: 'open' to launch dashboard in browser, 'status' to report cost and token metrics, or 'start' to ensure server is active."
            }
        },
        "required": ["action"],
    }
}


def run(parameters: Dict[str, Any], player=None, session_memory=None) -> str:
    """Run telemetry dashboard plugin."""
    try:
        action = str(parameters.get("action", "open")).strip().lower()
        url = start_server(port=8088)
        summary = telemetry.get_summary()
        s = summary.get("summary", {})

        calls = s.get("calls", 0)
        tokens = s.get("total_tokens", 0)
        cost_str = s.get("cost_formatted", "$0.0000")
        latency = s.get("avg_latency_ms", 0.0)

        if action in ("open", "launch", "view"):
            # Open browser
            try:
                webbrowser.open(url)
            except Exception as e:
                print(f"[TelemetryDashboard] Could not open browser: {e}")

            if player is not None:
                try:
                    hud_text = (
                        f"Dashboard URL: {url}\n\n"
                        f"Today's Neural Telemetry:\n"
                        f"• Total API Calls: {calls:,}\n"
                        f"• Tokens Consumed: {tokens:,}\n"
                        f"• Estimated API Cost: {cost_str}\n"
                        f"• Avg Round-Trip Latency: {latency:.1f} ms\n"
                        f"• Success Rate: {s.get('success_rate', 100.0)}%"
                    )
                    player.show_content("⚡ LIVE TELEMETRY & COST MONITOR", hud_text)
                    player.write_log(f"TELEMETRY: Launched dashboard at {url}")
                except Exception:
                    pass

            return (
                f"Opening the telemetry dashboard at {url}. "
                f"Today's usage is {tokens:,} tokens across {calls} calls, "
                f"estimated at {cost_str}."
            )

        else:  # status or start
            if player is not None:
                try:
                    hud_text = (
                        f"Telemetry Status Report:\n\n"
                        f"• Total Calls Today: {calls:,}\n"
                        f"• Prompt Tokens: {s.get('prompt_tokens', 0):,}\n"
                        f"• Completion Tokens: {s.get('completion_tokens', 0):,}\n"
                        f"• Total Tokens: {tokens:,}\n"
                        f"• Estimated API Cost: {cost_str}\n"
                        f"• Avg Latency: {latency:.1f} ms\n"
                        f"• Live Dashboard: {url}"
                    )
                    player.show_content("⚡ TELEMETRY REPORT", hud_text)
                    player.write_log("TELEMETRY: Reported status metrics.")
                except Exception:
                    pass

            return (
                f"Today you have made {calls} API calls consuming {tokens:,} tokens. "
                f"Estimated API cost is {cost_str} with an average response time of {latency:.0f} milliseconds."
            )

    except Exception as e:
        traceback.print_exc()
        return f"Could not access telemetry dashboard: {e}"
