"""
Unit tests for Computer Automation plugins:
- excel_writer
- screen_recorder
- screenshot_annotate
- notification_reader
- youtube_control
"""

import sys
import os
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

# Ensure project root is in sys.path
BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))


class MockPlayer:
    def __init__(self):
        self.logs = []
        self.contents = []
        self.spoken = []

    def write_log(self, text: str):
        self.logs.append(text)

    def show_content(self, title: str, text: str):
        self.contents.append((title, text))

    def request_say(self, text: str):
        self.spoken.append(text)


class TestAutomationPlugins(unittest.TestCase):

    def setUp(self):
        self.player = MockPlayer()

    # ── 1. Excel Writer ────────────────────────────────────────────────────────
    def test_excel_writer_schema_and_logic(self):
        from plugins import excel_writer

        self.assertIn("name", excel_writer.PLUGIN)
        self.assertEqual(excel_writer.PLUGIN["name"], "excel_writer")
        self.assertIn("parameters", excel_writer.PLUGIN)

        # Empty request
        res = excel_writer.run({"request": ""}, player=self.player)
        self.assertIn("Tell me what the spreadsheet should contain", res)

        # Mock spec and file generation
        test_dir = BASE_DIR / "temp_test_output"
        test_dir.mkdir(exist_ok=True)
        test_spec = {
            "title": "Weekly Expenses",
            "filename": "test_expenses",
            "headers": ["Item", "Cost"],
            "rows": [["Groceries", 50], ["Transport", 20]],
            "total_columns": [1],
            "chart": {"type": "bar", "category_col": 0, "value_col": 1, "title": "Expenses"}
        }

        test_path = test_dir / "test_output_expenses.xlsx"
        try:
            info = excel_writer._build_xlsx(test_spec, test_path)
            self.assertTrue(test_path.exists())
            self.assertEqual(info["rows"], 2)
            self.assertEqual(info["cols"], 2)
            self.assertTrue(info["total"])
            self.assertTrue(info["chart"])

            # Test run() with patched _build_spec and _output_dir
            with patch("plugins.excel_writer._build_spec", return_value=test_spec), \
                 patch("plugins.excel_writer._output_dir", return_value=test_dir):
                out = excel_writer.run({"request": "expenses table", "filename": "test_run_expenses"}, player=self.player)
                self.assertIn("Done — I've created", out)
                self.assertIn("Desktop", out)
                self.assertTrue(any("EXCEL CREATED" in c[0] for c in self.player.contents))
        finally:
            import shutil
            shutil.rmtree(test_dir, ignore_errors=True)

    # ── 2. Screen Recorder ─────────────────────────────────────────────────────
    def test_screen_recorder_schema_and_status(self):
        from plugins import screen_recorder

        self.assertIn("name", screen_recorder.PLUGIN)
        self.assertEqual(screen_recorder.PLUGIN["name"], "screen_recorder")

        # Check output directory is Desktop
        self.assertEqual(screen_recorder._output_dir(), Path.home() / "Desktop")

        # Status check when inactive
        status_res = screen_recorder.run({"action": "status"}, player=self.player)
        self.assertIn("not currently recording", status_res)

        # Invalid action
        unknown_res = screen_recorder.run({"action": "dance"}, player=self.player)
        self.assertIn("Should I start, stop, pause", unknown_res)

    # ── 3. Screenshot Annotate ─────────────────────────────────────────────────
    def test_screenshot_annotate_schema_and_drawing(self):
        from plugins import screenshot_annotate
        from PIL import Image

        self.assertIn("name", screenshot_annotate.PLUGIN)
        self.assertEqual(screenshot_annotate.PLUGIN["name"], "screenshot_annotate")

        # Check output directory is Desktop
        self.assertEqual(screenshot_annotate._output_dir(), Path.home() / "Desktop")

        # Empty query
        res = screenshot_annotate.run({"query": ""}, player=self.player)
        self.assertIn("What are you trying to find", res)

        # Draw annotations unit test
        img = Image.new("RGB", (400, 300), color=(200, 200, 200))
        steps = [
            {"instruction": "Click here", "_px_box": (50, 50, 100, 100)}
        ]
        annotated, drawn = screenshot_annotate._draw_annotations(img, steps)
        self.assertEqual(drawn, 1)
        self.assertEqual(annotated.size, (400, 300))

    # ── 4. Notification Reader ─────────────────────────────────────────────────
    def test_notification_reader_schema_and_watches(self):
        from plugins import notification_reader

        self.assertIn("name", notification_reader.PLUGIN)
        self.assertEqual(notification_reader.PLUGIN["name"], "notification_reader")

        # Watches check initially
        notification_reader._watches.clear()
        res = notification_reader.run({"action": "watches"}, player=self.player)
        self.assertIn("not watching", res)

        # Watch VIPs default
        res_watch = notification_reader.run({"action": "watch"}, player=self.player)
        self.assertIn("WhatsApp, Telegram, and Gmail", res_watch)

        # Watches check
        res_list = notification_reader.run({"action": "watches"}, player=self.player)
        self.assertIn("whatsapp", res_list.lower())

        # Unwatch
        res_unwatch = notification_reader.run({"action": "unwatch"}, player=self.player)
        self.assertIn("All watches cleared", res_unwatch)

        # Status
        status = notification_reader.run({"action": "status"}, player=self.player)
        self.assertTrue(isinstance(status, str))

    # ── 5. YouTube Control ─────────────────────────────────────────────────────
    def test_youtube_control_schema_and_seeks(self):
        from plugins import youtube_control

        self.assertIn("name", youtube_control.PLUGIN)
        self.assertEqual(youtube_control.PLUGIN["name"], "youtube_control")

        # URL extractor
        vid = youtube_control._extract_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
        self.assertEqual(vid, "dQw4w9WgXcQ")

        vid_short = youtube_control._extract_video_id("https://youtu.be/dQw4w9WgXcQ")
        self.assertEqual(vid_short, "dQw4w9WgXcQ")

        # Seek calculation
        keys_10 = youtube_control._calculate_seeks(10, forward=True)
        self.assertEqual(keys_10, ["l"])

        keys_15 = youtube_control._calculate_seeks(15, forward=True)
        self.assertEqual(keys_15, ["l", "right"])

        keys_rewind_20 = youtube_control._calculate_seeks(20, forward=False)
        self.assertEqual(keys_rewind_20, ["j", "j"])

        # No params
        res = youtube_control.run({}, player=self.player)
        self.assertIn("What would you like me to do with YouTube", res)


if __name__ == "__main__":
    unittest.main()
