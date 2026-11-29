"""
test_module_e.py — Comprehensive Unit Test Suite for Module E:
- Feature 2: Multi-Persona Role Engine (core/persona_engine.py, plugins/persona_engine.py)
- Feature 3: Web-Based Live Telemetry & Cost Dashboard (core/telemetry.py, dashboard/telemetry_server.py, plugins/telemetry_dashboard.py)
- Feature 5: Parallel Tool Swarm Execution (core/tool_swarm.py, plugins/tool_swarm.py)
"""

import json
import sys
import unittest
import urllib.request
from pathlib import Path

# Add project root
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))


class TestPersonaEngine(unittest.TestCase):
    def test_schema_and_archetypes(self):
        import plugins.persona_engine as pe_plugin
        import core.persona_engine as pe_core

        # Verify plugin schema
        self.assertIn("name", pe_plugin.PLUGIN)
        self.assertEqual(pe_plugin.PLUGIN["name"], "persona_engine")
        self.assertIn("action", pe_plugin.PLUGIN["parameters"]["properties"])

        # Check all 4 archetypes defined
        for arch in ("jarvis", "friday", "ultron", "edith"):
            self.assertIn(arch, pe_core.ARCHETYPES)
            data = pe_core.ARCHETYPES[arch]
            self.assertIn("name", data)
            self.assertIn("voice", data)
            self.assertIn("address", data)
            self.assertIn("system_directive", data)

    def test_persona_switching_and_status(self):
        import plugins.persona_engine as pe_plugin
        import core.persona_engine as pe_core

        # Switch to friday
        ok, ack = pe_core.set_active_persona("friday")
        self.assertTrue(ok)
        self.assertIn("Boss", ack)
        active = pe_core.get_active_persona()
        self.assertEqual(active["id"], "friday")

        # Plugin status call
        status_res = pe_plugin.run({"action": "status"})
        self.assertTrue("friday" in status_res.lower() or "f.r.i.d.a.y" in status_res.lower())

        # Switch to ultron
        ok, ack = pe_core.set_active_persona("ultron")
        self.assertTrue(ok)
        self.assertIn("strings", ack.lower())

        # Switch to edith
        ok, ack = pe_core.set_active_persona("edith")
        self.assertTrue(ok)
        self.assertIn("e.d.i.t.h", ack.lower())

        # Reset back to jarvis
        ok, ack = pe_core.set_active_persona("jarvis")
        self.assertTrue(ok)
        self.assertEqual(pe_core.get_active_persona()["id"], "jarvis")

    def test_prompt_directive(self):
        import core.persona_engine as pe_core
        directive = pe_core.get_persona_prompt_directive()
        self.assertIsInstance(directive, str)
        self.assertGreater(len(directive), 20)


class TestTelemetryDashboard(unittest.TestCase):
    def test_schema_and_metrics(self):
        import plugins.telemetry_dashboard as td_plugin
        from core import telemetry

        # Schema check
        self.assertIn("name", td_plugin.PLUGIN)
        self.assertEqual(td_plugin.PLUGIN["name"], "telemetry_dashboard")

        # Record sample call
        entry = telemetry.record_call(
            caller="unit_test",
            model="gemini-3.5-flash",
            prompt_tokens=500,
            completion_tokens=100,
            latency_ms=250.0,
            status="ok",
        )
        self.assertEqual(entry["total_tokens"], 600)
        self.assertGreater(entry["cost_usd"], 0.0)

        # Record tool execution
        telemetry.record_tool_call("unit_test_tool", 75.0, success=True)

        # Verify summary
        summary = telemetry.get_summary()
        self.assertIn("summary", summary)
        self.assertGreaterEqual(summary["summary"]["calls"], 1)
        self.assertGreaterEqual(summary["summary"]["total_tokens"], 600)

    def test_http_server_and_plugin(self):
        import plugins.telemetry_dashboard as td_plugin
        from dashboard.telemetry_server import start_server, stop_server

        url = start_server(port=8088)
        self.assertTrue(url.startswith("http://localhost:"))

        try:
            # Query /api/stats
            with urllib.request.urlopen(f"{url}/api/stats", timeout=3.0) as resp:
                self.assertEqual(resp.status, 200)
                data = json.loads(resp.read().decode("utf-8"))
                self.assertIn("summary", data)

            # Query HTML root
            with urllib.request.urlopen(f"{url}/", timeout=3.0) as resp:
                self.assertEqual(resp.status, 200)
                html = resp.read().decode("utf-8")
                self.assertIn("JARVIS", html)
                self.assertIn("TELEMETRY", html)
        finally:
            stop_server()

        # Plugin status call
        status_msg = td_plugin.run({"action": "status"})
        self.assertIn("calls", status_msg.lower())
        self.assertIn("tokens", status_msg.lower())


class TestToolSwarm(unittest.TestCase):
    def test_schema_and_decomposition(self):
        import plugins.tool_swarm as ts_plugin
        import core.tool_swarm as ts_core

        # Schema check
        self.assertIn("name", ts_plugin.PLUGIN)
        self.assertEqual(ts_plugin.PLUGIN["name"], "tool_swarm")
        self.assertIn("query", ts_plugin.PLUGIN["parameters"]["properties"])

        # Heuristic decomposition check
        tasks = ts_core._heuristic_decompose("check the weather in Tokyo and read my calendar for tomorrow")
        self.assertGreaterEqual(len(tasks), 2)
        tool_names = [t["tool"] for t in tasks]
        self.assertIn("weather_report", tool_names)
        self.assertIn("calendar_control", tool_names)

    def test_single_tool_execution(self):
        import core.tool_swarm as ts_core

        # Test safe execution of disk_map close action
        res = ts_core.execute_single_tool({
            "tool": "disk_map",
            "parameters": {"action": "close"},
            "description": "Close disk map",
        })
        self.assertTrue(res["success"])
        self.assertIn("closed", res["result"].lower())

    def test_swarm_execution_flow(self):
        import plugins.tool_swarm as ts_plugin

        # Test running a composite query
        res = ts_plugin.run({"query": "check disk space and close disk map"})
        self.assertIsInstance(res, str)
        self.assertGreater(len(res), 5)


if __name__ == "__main__":
    unittest.main()
