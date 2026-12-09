"""
test_face_lock.py — Unit test suite for Face Lock & Biometrics (core/face_engine.py, plugins/face_lock.py).
"""

import sys
import unittest
import numpy as np
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))


class TestFaceLock(unittest.TestCase):
    def test_schema(self):
        import plugins.face_lock as fl
        self.assertIn("name", fl.PLUGIN)
        self.assertEqual(fl.PLUGIN["name"], "face_lock")
        props = fl.PLUGIN["parameters"]["properties"]
        self.assertIn("action", props)
        self.assertIn("timeout", props)

    def test_models_initialization(self):
        import core.face_engine as fe
        det, rec = fe._get_models()
        self.assertIsNotNone(det)
        self.assertIsNotNone(rec)

    def test_embedding_comparison_math(self):
        import core.face_engine as fe
        # Identical embeddings should yield match ~ 1.0
        v1 = np.random.randn(128).astype(np.float32)
        v1 = v1 / np.linalg.norm(v1)
        sim = fe.compare_embeddings(v1, v1)
        self.assertAlmostEqual(sim, 1.0, places=3)

        # Orthogonal/different embeddings should yield low similarity
        v2 = np.random.randn(128).astype(np.float32)
        v2 = v2 / np.linalg.norm(v2)
        diff_sim = fe.compare_embeddings(v1, v2)
        self.assertLess(diff_sim, 0.90)

    def test_plugin_status_and_guard(self):
        import plugins.face_lock as fl
        # Status check
        status_res = fl.run({"action": "status"}, player=None)
        self.assertIn("presence guard", status_res.lower())

        # Guard lifecycle check
        start_res = fl.run({"action": "start_guard", "timeout": 60}, player=None)
        self.assertIn("guard", start_res.lower())

        stop_res = fl.run({"action": "stop_guard"}, player=None)
        self.assertIn("deactivated", stop_res.lower())

    def test_no_hardcoded_developer_name_and_three_photo_enroll(self):
        from unittest.mock import patch
        import plugins.face_lock as fl

        class _Player:
            def __init__(self):
                self.logs = []
                self.frames = []
                self.contents = []

            def write_log(self, msg):
                self.logs.append(msg)

            def show_camera_frame(self, data):
                self.frames.append(data)

            def show_content(self, title, text):
                self.contents.append((title, text))

        player = _Player()
        dummy_frame = np.zeros((40, 40, 3), dtype=np.uint8)

        def _fake_enroll(name="User", samples_needed=3, camera_index=None, on_sample=None):
            self.assertEqual(samples_needed, 3)
            self.assertNotEqual(name.lower(), "nikhil")
            for idx in range(1, samples_needed + 1):
                if on_sample is not None:
                    on_sample(idx, samples_needed, dummy_frame)
            return True, f"Face enrollment complete for {name}."

        # 1) When no name or generic 'Sir' is passed and config user_name is blank -> 'User'
        with patch("plugins.face_lock.enroll_face", side_effect=_fake_enroll), \
             patch("memory.config_manager.get_user_name", return_value=""):
            res = fl.run({"action": "enroll", "name": "Sir"}, player=player)
            self.assertIn("User", res)
            self.assertNotIn("nikhil", res.lower())
            self.assertEqual(len(player.frames), 3)
            self.assertTrue(any("1/3" in m for m in player.logs))
            self.assertTrue(any("3/3" in m for m in player.logs))

        # 2) When config user_name is set -> uses configured user_name
        player.logs.clear()
        player.frames.clear()
        with patch("plugins.face_lock.enroll_face", side_effect=_fake_enroll), \
             patch("memory.config_manager.get_user_name", return_value="Alex"):
            res = fl.run({"action": "enroll"}, player=player)
            self.assertIn("Alex", res)
            self.assertEqual(len(player.frames), 3)

    def test_verify_requires_enrollment_when_empty(self):
        from unittest.mock import patch
        import core.face_engine as fe
        import plugins.face_lock as fl

        with patch.object(fe, "_load_profiles_data", return_value={"profiles": {}, "settings": {}}):
            res = fl.run({"action": "verify"}, player=None)
            self.assertEqual(res, "No enrolled biometric profiles found")


if __name__ == "__main__":
    unittest.main()
