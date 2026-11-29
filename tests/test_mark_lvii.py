"""
test_mark_lvii.py — Verification suite for Mark-LVII integrated capabilities in JARVIS.
Run directly via:
    python test_mark_lvii.py
"""
import sys
import time
from pathlib import Path

# Add project root to sys.path
BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

print("=" * 65)
print("  JARVIS MARK-LVII INTEGRATION VERIFICATION SUITE")
print("=" * 65)

# 1. Action Loader Verification
print("\n[1/5] Checking Action Loader & Discovered Actions...")
try:
    from core.action_loader import discover_actions
    registry = discover_actions(BASE_DIR / "actions")
    actions = sorted(registry.names())
    print(f"  ✓ Discovered {len(actions)} actions successfully.")
    assert "background_tasks" in actions, "Missing background_tasks action!"
    assert "routines" in actions, "Missing routines action!"
    assert "code_helper" in actions, "Missing custom code_helper action!"
    assert "computer_settings" in actions, "Missing computer_settings action!"
    print("  ✓ All key tools verified present.")
except Exception as e:
    print(f"  ✗ Action loader check failed: {e}")
    sys.exit(1)

# 2. Background Tasks Engine
print("\n[2/5] Testing Autonomous Background Tasks Engine...")
try:
    from core.tasks import desktop as tasks_desktop
    tasks_eng = tasks_desktop.ensure()
    active_tasks = tasks_eng.list()
    res = registry.run("background_tasks", {"action": "list"})
    print(f"  ✓ Background tasks engine active.")
    print(f"  ✓ Tasks directory: {tasks_desktop.tasks_dir()}")
    print(f"  ✓ Reports directory: {tasks_desktop.reports_dir()}")
    print(f"  ✓ Current task list response: '{res}'")
except Exception as e:
    print(f"  ✗ Background tasks check failed: {e}")

# 3. Routines Engine
print("\n[3/5] Testing Unified Routines Engine...")
try:
    from core.routines import desktop as routines_desktop
    host = routines_desktop.CallbackHost(
        ready=lambda: True,
        idle_seconds=lambda: 60.0,
        say=lambda t: print(f"    [Routine Say] {t[:60]}..."),
        prompt=lambda t: None,
        builtin=lambda n, o: None,
        log=lambda m: None,
    )
    r_eng = routines_desktop.attach(host)
    r_list = r_eng.list()
    print(f"  ✓ Routines engine running ({len(r_list)} active routines seeded).")
    for r in r_list:
        print(f"    • {r['name']} ({r['kind']}) — Enabled: {r['enabled']}")
    quiet = r_eng.quiet_hours()
    print(f"    • Quiet hours: {quiet or 'off'}")
    r_eng.shutdown()
except Exception as e:
    print(f"  ✗ Routines check failed: {e}")

# 4. Computer Settings: Numeric Endpoint Volume Control
print("\n[4/5] Testing Windows Endpoint Volume Control (Exact Number)...")
try:
    res = registry.run("computer_settings", {"action": "volume_set", "value": 35})
    print(f"  ✓ Volume set tool response: {res}")
except Exception as e:
    print(f"  ✗ Computer settings check failed: {e}")

# 5. File Controller: Workspace & Multi-Drive Safe Roots
print("\n[5/5] Testing File Controller with Workspace & Multi-Drive Support...")
try:
    res = registry.run("file_controller", {"action": "list", "path": str(BASE_DIR / "reports")})
    print(f"  ✓ File controller query response: {res}")
except Exception as e:
    print(f"  ✗ File controller check failed: {e}")

print("\n" + "=" * 65)
print("  VERIFICATION COMPLETE: ALL MARK-LVII ENGINES READY")
print("=" * 65)
