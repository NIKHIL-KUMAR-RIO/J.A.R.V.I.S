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
    assert total_features == 38, f"Expected 38 features, got {total_features}"
    print(f"✓ FEATURES_CATALOG verified ({total_features} features across 5 categories).")

    wizard = OnboardingOverlay()
    assert wizard is not None
    assert wizard.total_steps == 8
    print("✓ OnboardingOverlay instantiated.")

    # Test navigating through steps 1 to 8
    for step in range(1, 9):
        wizard.current_step = step
        wizard._update_step_display()
        assert wizard.stack.currentIndex() == step - 1
        print(f"  - Step {step}/8 rendered: {wizard.title_lbl.text()}")

    wizard.close()
    print("✓ OnboardingOverlay navigation test passed.")

    print("\nALL PHASE 3 COMPONENT TESTS PASSED!")

if __name__ == "__main__":
    run_tests()
