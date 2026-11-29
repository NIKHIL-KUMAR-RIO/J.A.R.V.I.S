"""
test_persona_voice_switch.py — Unit test for dynamic voice switching on persona change.
"""

import time
import unittest

from core import persona_engine as pe_core
from plugins import persona_engine as pe_plugin
from memory.config_manager import get_voice, save_voice


class MockPlayer:
    def __init__(self):
        self.logs = []
        self.contents = []
        self.voice_changed_called = False

    def write_log(self, text: str):
        self.logs.append(text)

    def show_content(self, title: str, text: str):
        self.contents.append((title, text))

    def trigger_voice_change(self):
        self.voice_changed_called = True

    @property
    def on_voice_change(self):
        return self.trigger_voice_change


class TestPersonaVoiceSwitch(unittest.TestCase):

    def setUp(self):
        self.orig_voice = get_voice()
        self.orig_persona = pe_core.get_active_persona()["id"]
        self.player = MockPlayer()

    def tearDown(self):
        pe_core.set_active_persona(self.orig_persona)
        save_voice(self.orig_voice)

    def test_01_archetypes_voice_mapping(self):
        """Verify each persona maps to its designated Live voice."""
        self.assertEqual(pe_core.ARCHETYPES["jarvis"]["voice"], "Charon")
        self.assertEqual(pe_core.ARCHETYPES["friday"]["voice"], "Aoede")
        self.assertEqual(pe_core.ARCHETYPES["ultron"]["voice"], "Fenrir")
        self.assertEqual(pe_core.ARCHETYPES["edith"]["voice"], "Kore")
        self.assertNotIn("karen", pe_core.ARCHETYPES)

    def test_02_voice_updates_in_config_on_switch(self):
        """Verify that switching persona saves the corresponding voice."""
        # Ensure starting at jarvis
        pe_core.set_active_persona("jarvis")
        self.assertEqual(get_voice(), "Charon")

        # Switch to Friday
        ok, ack = pe_core.set_active_persona("friday", player=self.player)
        self.assertTrue(ok)
        self.assertEqual(get_voice(), "Aoede")

        # Switch to Ultron
        ok, ack = pe_core.set_active_persona("ultron", player=self.player)
        self.assertTrue(ok)
        self.assertEqual(get_voice(), "Fenrir")

        # Switch to Edith
        ok, ack = pe_core.set_active_persona("edith", player=self.player)
        self.assertTrue(ok)
        self.assertEqual(get_voice(), "Kore")

        # Switch to unknown persona (karen) fails cleanly
        ok, ack = pe_core.set_active_persona("karen", player=self.player)
        self.assertFalse(ok)
        self.assertIn("Unknown persona archetype", ack)

        # Switch back to Jarvis
        ok, ack = pe_core.set_active_persona("jarvis", player=self.player)
        self.assertTrue(ok)
        self.assertEqual(get_voice(), "Charon")

    def test_03_plugin_switch_action(self):
        """Verify plugin run handles switch and reports proper response."""
        resp = pe_plugin.run({"action": "switch", "persona": "friday"}, player=self.player)
        self.assertIn("Boss", resp)
        self.assertEqual(get_voice(), "Aoede")
        self.assertTrue(len(self.player.contents) > 0)
        self.assertTrue(len(self.player.logs) > 0)


if __name__ == "__main__":
    unittest.main()
