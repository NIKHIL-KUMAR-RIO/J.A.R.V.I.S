"""Verify Reactor3D removal and Living Deck (Mk58) header/core centerline alignment."""

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))


class TestHudLayoutAndStyles(unittest.TestCase):
    def test_reactor_archived_and_removed_from_active_styles(self):
        from memory.config_manager import HUD_STYLES, get_hud_style, save_hud_style

        self.assertFalse((BASE_DIR / "gui" / "reactor.py").exists())
        self.assertTrue((BASE_DIR / "optional_files" / "reactor.py").is_file())
        self.assertEqual(HUD_STYLES, ("core", "face", "deck"))
        self.assertNotIn("reactor", HUD_STYLES)

        orig = get_hud_style()
        try:
            save_hud_style("reactor")
            self.assertNotEqual(get_hud_style(), "reactor")
            self.assertIn(get_hud_style(), HUD_STYLES)
        finally:
            save_hud_style(orig)

    def test_living_deck_header_chip_and_core_centered(self):
        from PyQt6.QtCore import QPoint
        from PyQt6.QtWidgets import QApplication
        from gui.window import MainWindow

        app = QApplication.instance() or QApplication([])
        win = MainWindow(str(BASE_DIR / "core" / "face_model.obj"))
        try:
            win.resize(1440, 900)
            win._set_hud_style("deck")
            win.show()
            app.processEvents()
            win._fit_side_columns()
            win._header._place_center()
            app.processEvents()

            W = win.width()
            chip = win._state_chip
            chip_center_x = chip.x() + chip.width() / 2.0
            self.assertAlmostEqual(chip_center_x, W / 2.0, delta=1.5)

            self.assertEqual(win._left_panel.width(), win._right_panel.width())

            gx, _gy, _r = win.hud.core_geometry()
            off_x = win.hud.mapTo(win.centralWidget(), QPoint(0, 0)).x()
            core_center_x = gx + off_x
            self.assertAlmostEqual(core_center_x, W / 2.0, delta=2.0)
        finally:
            win.close()


if __name__ == "__main__":
    unittest.main()
