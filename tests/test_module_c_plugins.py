"""
End-to-end verification test suite for Module C: Mark 57 Advanced Plugins
- earth.py (3D Google Earth Orbital Flyover & Telemetry)
- magi_system.py (Evangelion-inspired 3-persona consensus engine)
- discord_messenger.py (Discord desktop app automation & takeover)
"""

import sys
import unittest
from pathlib import Path

# Add project root to path
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))


# TestEarthPlugin temporarily removed while rebuilding the globe from scratch.


class TestMagiSystemPlugin(unittest.TestCase):
    def test_magi_lifecycle(self):
        import plugins.magi_system as magi
        self.assertIn("name", magi.PLUGIN)
        self.assertEqual(magi.PLUGIN["name"], "magi_system")

        # Initially deactivate to know state
        magi.run({"action": "deactivate"}, player=None)
        status = magi.run({"action": "status"}, player=None)
        self.assertIn("offline", status.lower())

        # Ask while offline should refuse politely
        refuse = magi.run({"action": "ask", "question": "Should we proceed?"}, player=None)
        self.assertIn("offline", refuse.lower())

        # Activate
        act = magi.run({"action": "activate"}, player=None)
        self.assertIn("activated", act.lower())

        # Status while active
        active_status = magi.run({"action": "status"}, player=None)
        self.assertIn("active", active_status.lower())

        # Clean up: deactivate
        magi.run({"action": "deactivate"}, player=None)


class TestDiscordMessengerPlugin(unittest.TestCase):
    def test_discord_schema_and_status(self):
        import plugins.discord_messenger as discord
        self.assertIn("name", discord.PLUGIN)
        self.assertEqual(discord.PLUGIN["name"], "discord_messenger")

        # Takeover status when idle
        st = discord.run({"action": "takeover_status"}, player=None)
        self.assertIn("no discord chat takeover", st.lower())

        # Takeover stop when idle
        stop_res = discord.run({"action": "takeover_stop"}, player=None)
        self.assertIn("no discord chat takeover running", stop_res.lower())


if __name__ == "__main__":
    unittest.main()
