"""
Comprehensive test suite for Module D Plugins:
- posture_guard.py (Posture and eye guard)
- disk_map.py (Interactive disk space map)
- obsidian_vault.py (Obsidian vault notes & task tracking)
- paper_reminders.py (Visual paper to reminders OCR)
"""

import sys
import unittest
import tempfile
from pathlib import Path

# Add project root
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))


class TestPostureGuard(unittest.TestCase):
    def test_schema_and_status(self):
        import plugins.posture_guard as pg
        self.assertIn("name", pg.PLUGIN)
        self.assertEqual(pg.PLUGIN["name"], "posture_guard")
        self.assertIn("action", pg.PLUGIN["parameters"]["properties"])

        # Status check
        status = pg.run({"action": "status"}, player=None)
        self.assertIsInstance(status, str)

        # Stop check
        stop_res = pg.run({"action": "stop"}, player=None)
        self.assertIsInstance(stop_res, str)


class TestDiskMap(unittest.TestCase):
    def test_disk_map_operations(self):
        import plugins.disk_map as dm
        self.assertIn("name", dm.PLUGIN)
        self.assertEqual(dm.PLUGIN["name"], "disk_map")

        # Scan temp directory
        tmp_dir = tempfile.gettempdir()
        res = dm.run({"action": "scan", "path": tmp_dir}, player=None)
        self.assertIn("takes", res.lower())

        # Close
        close_res = dm.run({"action": "close"}, player=None)
        self.assertIn("closed", close_res.lower())


class TestObsidianVault(unittest.TestCase):
    def test_obsidian_lifecycle(self):
        import plugins.obsidian_vault as ov
        self.assertIn("name", ov.PLUGIN)
        self.assertEqual(ov.PLUGIN["name"], "obsidian_vault")

        # Create a test note
        import time
        test_title = f"Test_Note_{time.time_ns()}"
        create_res = ov.run({"action": "create", "note": test_title, "content": "Sample content with - [ ] Buy milk\n- [ ] Clean desk"}, player=None)
        self.assertIn("created", create_res.lower())

        # Search
        search_res = ov.run({"action": "search", "query": test_title}, player=None)
        self.assertIn("found", search_res.lower())

        # Read
        read_res = ov.run({"action": "read", "note": test_title}, player=None)
        self.assertIn("opened", read_res.lower())

        # Tasks
        tasks_res = ov.run({"action": "tasks"}, player=None)
        self.assertIn("pending tasks", tasks_res.lower())

        # Daily
        daily_res = ov.run({"action": "daily", "content": "Completed Module D tests."}, player=None)
        self.assertIn("daily note", daily_res.lower())


class TestPaperReminders(unittest.TestCase):
    def test_schema_and_missing_file(self):
        import plugins.paper_reminders as pr
        self.assertIn("name", pr.PLUGIN)
        self.assertEqual(pr.PLUGIN["name"], "paper_reminders")

        # Non-existent file error handling
        res = pr.run({"source": "file", "path": "non_existent_file.pdf"}, player=None)
        self.assertIn("could not read", res.lower())


if __name__ == "__main__":
    unittest.main()
