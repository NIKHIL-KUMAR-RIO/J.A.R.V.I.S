"""Headless test script for Phase 3 Setup & Interface Controls."""
import sys
import os

from PyQt6.QtWidgets import QApplication

def run_tests():
    app = QApplication.instance() or QApplication(sys.argv)

    print("Testing settings_dialogs imports...")
    from gui.settings_dialogs import (
        AudioCameraDialog,
        ConnectedAppsDialog,
        CustomizeAssistantDialog,
        RemoteModeDialog,
        CloudMemoryDialog,
        UserGuideDialog,
        SafetyConfirmDialog,
    )
    print("✓ All settings_dialogs imported successfully.")

    print("\nTesting Dialog instantiations (offscreen)...")
    acd = AudioCameraDialog()
    assert acd is not None
    print("✓ AudioCameraDialog instantiated.")
    acd.close()

    cad = ConnectedAppsDialog()
    assert cad is not None
    print("✓ ConnectedAppsDialog instantiated.")
    cad.close()

    cust = CustomizeAssistantDialog()
    assert cust is not None
    print("✓ CustomizeAssistantDialog instantiated.")
    cust.close()

    rmd = RemoteModeDialog()
    assert rmd is not None
    print("✓ RemoteModeDialog instantiated.")
    rmd.close()

    from gui.settings_dialogs import AdvancedSettingsDialog, PhoneControlDialog, SmartPlugConfigDialog, ConnectYourPhoneDialog
    adv = AdvancedSettingsDialog()
    assert adv is not None
    print("✓ AdvancedSettingsDialog instantiated.")
    adv.close()

    pcd = PhoneControlDialog()
    assert pcd is not None
    print("✓ PhoneControlDialog instantiated.")
    pcd.close()

    cyp = ConnectYourPhoneDialog()
    assert cyp is not None
    print("✓ ConnectYourPhoneDialog instantiated.")
    cyp.close()

    spc = SmartPlugConfigDialog("Tuya / Smart Life")
    assert spc is not None
    print("✓ SmartPlugConfigDialog instantiated.")
    spc.close()

    cmd = CloudMemoryDialog()
    assert cmd is not None
    print("✓ CloudMemoryDialog instantiated.")
    cmd.close()

    ugd = UserGuideDialog()
    assert ugd is not None
    print("✓ UserGuideDialog instantiated.")
    ugd.close()

    scd = SafetyConfirmDialog("Confirm Test", "Is this safe?")
    assert scd is not None
    print("✓ SafetyConfirmDialog instantiated.")
    scd.close()

    print("\nTesting OnboardingOverlay...")
    from gui.onboarding import OnboardingOverlay, FEATURES_CATALOG
    assert len(FEATURES_CATALOG) == 5
    total_features = sum(len(c["items"]) for c in FEATURES_CATALOG)
    assert total_features == 36, f"Expected 36 real plugins, got {total_features}"
    print(f"✓ FEATURES_CATALOG verified ({total_features} plugins across 5 categories).")

    wizard = OnboardingOverlay()
    assert wizard is not None
    assert wizard.total_steps == 6
    print("✓ OnboardingOverlay instantiated (6 steps, Terms removed).")

    # Test navigating through steps 1 to 6
    for step in range(1, 7):
        wizard.current_step = step
        wizard._update_step_display()
        assert wizard.stack.currentIndex() == step - 1
        print(f"  - Step {step}/6 rendered: {wizard.title_lbl.text()}")

    wizard.close()
    print("✓ OnboardingOverlay navigation test passed.")

    print("\nTesting MainWindow setup -> onboarding wizard trigger...")
    from unittest.mock import patch
    from PyQt6.QtCore import QTimer
    from gui.window import MainWindow

    win = MainWindow("face.png")
    orig_single_shot = QTimer.singleShot
    scheduled = []
    try:
        QTimer.singleShot = lambda ms, fn: scheduled.append((ms, fn))

        # Case 1: Fresh install + API key entered -> still schedules onboarding wizard
        with patch("memory.config_manager.update_config"), \
             patch("gui.window._read_full_config", return_value={
                 "os_system": "windows",
                 "gemini_api_key": "test-key",
                 "onboarding_completed": False,
             }):
            win._on_setup_done("test-key", "windows")
            assert len(scheduled) == 1, f"Expected wizard scheduled with API key, got {scheduled}"
            assert not win._ready, "Expected _ready=False until onboarding wizard finishes"

        scheduled.clear()

        # Case 2: Fresh install + NO key (local setup) -> schedules onboarding wizard
        with patch("memory.config_manager.update_config"), \
             patch("gui.window._read_full_config", return_value={
                 "os_system": "windows",
                 "local_only": True,
                 "onboarding_completed": False,
             }):
            win._on_setup_done("", "windows")
            assert len(scheduled) == 1, f"Expected wizard scheduled without API key, got {scheduled}"
            assert not win._ready, "Expected _ready=False until onboarding wizard finishes"

        scheduled.clear()

        # Case 3: Re-config after onboarding already completed -> does NOT re-run wizard
        with patch("memory.config_manager.update_config"), \
             patch("gui.window._read_full_config", return_value={
                 "os_system": "windows",
                 "gemini_api_key": "new-key",
                 "onboarding_completed": True,
             }):
            win._on_setup_done("new-key", "windows")
            assert len(scheduled) == 0, f"Did not expect wizard when already completed, got {scheduled}"
            assert win._ready, "Expected _ready=True when onboarding already completed"
    finally:
        QTimer.singleShot = orig_single_shot
        win.close()
    print("✓ MainWindow setup -> onboarding trigger verified (both API key and local paths).")

    print("\nALL PHASE 3 COMPONENT TESTS PASSED!")

if __name__ == "__main__":
    run_tests()
