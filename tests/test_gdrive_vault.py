"""Unit tests for Encrypted Google Drive Vault and Cloud Memory Dialog."""
import os
import sys
from pathlib import Path

# Ensure repo root is on sys.path
HERE = Path(__file__).resolve().parent.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

def test_vault_encryption():
    from core import gdrive_vault
    
    # Test key generation
    key = gdrive_vault.get_or_create_key()
    assert len(key) == 32, f"Expected 32-byte key, got {len(key)}"
    
    fp = gdrive_vault.get_key_fingerprint()
    assert len(fp) == 12, f"Expected 12-char fingerprint, got '{fp}'"
    print(f"✓ Key fingerprint verified: {fp}")

    # Test pack & encrypt
    blob = gdrive_vault.pack_and_encrypt_memory()
    assert len(blob) > 30, "Ciphertext blob too small"
    assert blob[:4] == gdrive_vault.MAGIC_HEADER, "Magic header mismatch"
    print(f"✓ Memory pack & encrypt successful ({len(blob)} bytes).")

    # Test decrypt & unpack
    unpacked = gdrive_vault.decrypt_and_unpack_memory(blob)
    assert unpacked.get("format") == "jarvis_vault"
    assert "long_term" in unpacked
    assert "routines" in unpacked
    print("✓ Vault decrypt & unpack successful.")

    # Test merge simulation
    sample_remote = {
        "long_term": {
            "preferences": {
                "test_cloud_fact": {"value": "cloud_sync_working", "updated": "2026-11-30"}
            }
        },
        "routines": {
            "test_routine": {"time": "08:00", "action": "test"}
        }
    }
    lt_up, rt_up = gdrive_vault.merge_memory_into_local(sample_remote)
    assert lt_up >= 1, "Expected at least 1 merged memory entry"
    print(f"✓ Merge verified: {lt_up} memories merged.")

    # Clean up test fact from local memory
    from memory.memory_manager import load_memory, save_memory
    mem = load_memory()
    if "preferences" in mem and "test_cloud_fact" in mem["preferences"]:
        del mem["preferences"]["test_cloud_fact"]
        save_memory(mem)
    print("✓ Test cleanup completed.")


def test_dialog_ui():
    from PyQt6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication(sys.argv)
    
    from gui.settings_dialogs.cloud_memory_dialog import CloudMemoryDialog
    dlg = CloudMemoryDialog()
    assert dlg is not None
    assert dlg.windowTitle() == "Cloud memory"
    assert dlg.key_status_lbl.text().startswith("🔒")
    print("✓ CloudMemoryDialog instantiated and rendered successfully.")
    dlg.close()


if __name__ == "__main__":
    print("=" * 60)
    print(" RUNNING GDRIVE ENCRYPTED VAULT & UI TESTS")
    print("=" * 60)
    test_vault_encryption()
    test_dialog_ui()
    print("\n🎉 ALL TESTS PASSED SUCCESSFULLY!")
