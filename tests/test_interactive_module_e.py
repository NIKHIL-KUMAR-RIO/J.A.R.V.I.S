"""
Quick Interactive Verification Script for Module E:
- Feature 3: Web-Based Live Telemetry & Cost Dashboard
- Feature 5: Parallel Tool Swarm Execution

Run: python test_interactive_module_e.py
"""

import sys
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))


class MockPlayer:
    """Mock player to catch and print HUD output for terminal testing."""
    def show_content(self, title: str, text: str):
        print(f"\n┌── [HUD PANEL DISPLAY: {title}] " + "─" * max(0, 50 - len(title)) + "┐")
        for line in text.strip().splitlines()[:16]:
            print(f"│ {line:<70} │")
        if len(text.strip().splitlines()) > 16:
            print(f"│ ... and {len(text.strip().splitlines()) - 16} more lines ...{' ':38} │")
        print("└──" + "─" * 68 + "┘\n")

    def write_log(self, text: str):
        print(f"[HUD ACTIVITY LOG] {text}")


player = MockPlayer()

print("=" * 72)
print("  J.A.R.V.I.S — MODULE E INTERACTIVE VERIFICATION")
print("=" * 72)

# ── 1. TELEMETRY & COST DASHBOARD ─────────────────────────────────────────────
print("\n[1/2] Testing Live Telemetry & Cost Dashboard...")
from core import telemetry
from dashboard.telemetry_server import start_server
import plugins.telemetry_dashboard as td

# Inject a few realistic telemetry entries so the dashboard has rich data to show
print("  • Recording sample model calls and tool latencies into telemetry...")
telemetry.record_call(caller="voice_session", model="gemini-3.5-flash", prompt_tokens=420, completion_tokens=180, latency_ms=310.2, status="ok")
telemetry.record_call(caller="screen_agent", model="gemini-3.5-flash", prompt_tokens=850, completion_tokens=220, latency_ms=540.8, status="ok")
telemetry.record_call(caller="dev_agent", model="gemini-3.8-flash", prompt_tokens=1200, completion_tokens=450, latency_ms=890.0, status="ok")
telemetry.record_tool_call("disk_map", 185.0, success=True)
telemetry.record_tool_call("obsidian_vault", 45.0, success=True)
telemetry.record_tool_call("system_status", 22.0, success=True)

# Start server
url = start_server(port=8088)
print(f"  • Telemetry HTTP server active at: {url}")

# Run plugin status
status_reply = td.run({"action": "status"}, player=player)
print(f"  🗣️ Spoken Status: \"{status_reply}\"")

# Launch in browser
print(f"\n  🌐 Launching Cyberpunk Telemetry HUD in your web browser ({url})...")
try:
    webbrowser.open(url)
except Exception as e:
    print(f"  (Please navigate to {url} in your browser: {e})")


# ── 2. PARALLEL TOOL SWARM EXECUTION ─────────────────────────────────────────
print("\n[2/2] Testing Parallel Tool Swarm Execution...")
import plugins.tool_swarm as ts

print("  • Executing compound multi-intent request in parallel:")
print("    Request: 'check disk space and close disk map'")
t0 = time.monotonic()
swarm_reply = ts.run({"query": "check disk space and close disk map"}, player=player)
dur = (time.monotonic() - t0) * 1000.0

print(f"  ⚡ Parallel execution completed in {dur:.0f} ms!")
print(f"  🗣️ Synthesized Spoken Output: \"{swarm_reply}\"")

print("\n" + "=" * 72)
print("  VERIFICATION COMPLETE!")
print(f"  Keep the telemetry page open at {url} to watch live token/cost tracking.")
print("=" * 72)
