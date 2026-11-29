"""
Quick Interactive Verification Script for Fridge Chef (plugins/fridge_chef.py)
Run: python test_interactive_fridge_chef.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))


class MockPlayer:
    """Mock player to catch and print HUD output for terminal testing."""
    def show_content(self, title: str, text: str):
        print(f"\n┌── [HUD PANEL DISPLAY: {title}] " + "─" * max(0, 50 - len(title)) + "┐")
        for line in text.strip().splitlines()[:20]:
            print(f"│ {line:<70} │")
        if len(text.strip().splitlines()) > 20:
            print(f"│ ... and {len(text.strip().splitlines()) - 20} more lines ...{' ':38} │")
        print("└──" + "─" * 68 + "┘\n")

    def write_log(self, text: str):
        print(f"[HUD ACTIVITY LOG] {text}")


player = MockPlayer()

print("=" * 72)
print("  J.A.R.V.I.S — FRIDGE CHEF LIVE VERIFICATION")
print("=" * 72)

import plugins.fridge_chef as fc

# 1. Test Recipe Instructions
print("\n[1/3] Testing Step-by-Step Recipe Guide:")
print("  • Requesting cooking instructions for 'Mediterranean Omelette'...")
recipe_reply = fc.run({
    "action": "recipe",
    "recipe_name": "Mediterranean Omelette",
}, player=player)
print(f"  🗣️ Spoken Overview: \"{recipe_reply}\"")

# 2. Test Ingredient Substitutions
print("\n[2/3] Testing Ingredient Substitution:")
print("  • Asking for substitutes for 'heavy cream'...")
sub_reply = fc.run({
    "action": "substitute",
    "ingredient": "heavy cream",
}, player=player)
print(f"  🗣️ Spoken Substitution: \"{sub_reply}\"")

# 3. Test Fridge Inventory
print("\n[3/3] Testing Fridge Inventory Storage:")
# Seed test inventory
fc._save_inventory(
    ingredients=["Eggs", "Spinach", "Feta Cheese", "Bell Peppers", "Greek Yogurt", "Garlic"],
    perishables=["Spinach (best used within 2 days)", "Open Milk"],
    recipes=[
        {
            "name": "Mediterranean Spinach & Feta Omelette",
            "time": "12 mins",
            "difficulty": "Easy",
            "summary": "Fluffy pan omelette with wilted greens and salty feta.",
        }
    ],
)
inv_reply = fc.run({"action": "inventory"}, player=player)
print(f"  🗣️ Spoken Inventory: \"{inv_reply}\"")

print("\n" + "=" * 72)
print("  VERIFICATION COMPLETE — FRIDGE CHEF OPERATIONAL!")
print("  When you point your webcam at your fridge, say: 'Look at my fridge and suggest a recipe'")
print("=" * 72)
