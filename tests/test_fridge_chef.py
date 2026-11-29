"""
test_fridge_chef.py — Unit tests for Fridge Chef plugin (plugins/fridge_chef.py).
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))


class TestFridgeChef(unittest.TestCase):
    def test_schema(self):
        import plugins.fridge_chef as fc
        self.assertIn("name", fc.PLUGIN)
        self.assertEqual(fc.PLUGIN["name"], "fridge_chef")
        props = fc.PLUGIN["parameters"]["properties"]
        self.assertIn("action", props)
        self.assertIn("recipe_name", props)
        self.assertIn("ingredient", props)

    def test_recipe_generation(self):
        import plugins.fridge_chef as fc
        res = fc.run({"action": "recipe", "recipe_name": "Farmhouse Omelette"}, player=None)
        self.assertIsInstance(res, str)
        self.assertGreater(len(res), 10)

    def test_ingredient_substitution(self):
        import plugins.fridge_chef as fc
        res = fc.run({"action": "substitute", "ingredient": "heavy cream"}, player=None)
        self.assertIsInstance(res, str)
        self.assertTrue("heavy cream" in res.lower() or "alternative" in res.lower())

    def test_inventory_lifecycle(self):
        import plugins.fridge_chef as fc
        # Save dummy items
        fc._save_inventory(["Eggs", "Cheddar", "Bell Pepper"], ["Cheddar"], [])
        res = fc.run({"action": "inventory"}, player=None)
        self.assertIn("eggs", res.lower())

    def test_missing_image_file_handling(self):
        import plugins.fridge_chef as fc
        res = fc.run({"source": "file", "path": "non_existent_fridge_photo.jpg"}, player=None)
        self.assertIn("not found", res.lower())


if __name__ == "__main__":
    unittest.main()
