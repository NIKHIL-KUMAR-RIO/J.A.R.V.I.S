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


if __name__ == "__main__":
    unittest.main()
