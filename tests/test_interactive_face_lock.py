"""
Quick Interactive Verification Script for Face Lock & Biometrics (plugins/face_lock.py)
Run: python test_interactive_face_lock.py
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
print("  J.A.R.V.I.S — FACE LOCK & BIOMETRICS INTERACTIVE VERIFICATION")
print("=" * 72)

import plugins.face_lock as fl
import core.face_engine as fe

# 1. Status Check
print("\n[1/3] Testing Security & Presence Status:")
status_reply = fl.run({"action": "status"}, player=player)
print(f"  🗣️ Spoken Status: \"{status_reply}\"")

# 2. Test Live Face Enrollment
print("\n[2/3] Testing Biometric Face Enrollment:")
print("  • Looking at webcam to register your face profile (takes 2 seconds)...")
enroll_reply = fl.run({"action": "enroll", "name": "Sir"}, player=player)
print(f"  🗣️ Spoken Enrollment Result: \"{enroll_reply}\"")

# 3. Test Biometric Recognition
print("\n[3/3] Testing Biometric Recognition / Identification:")
print("  • Verifying who is currently in front of the camera...")
verify_reply = fl.run({"action": "verify"}, player=player)
print(f"  🗣️ Spoken Verification: \"{verify_reply}\"")

print("\n" + "=" * 72)
print("  VERIFICATION COMPLETE!")
print("  Voice triggers available in JARVIS:")
print("    • 'Enroll my face'")
print("    • 'Who is at the desk?' / 'Verify my identity'")
print("    • 'Start presence guard' (Auto-locks PC when you walk away)")
print("    • 'Stop presence guard'")
print("    • 'Lock workstation now'")
print("=" * 72)
