"""Settings & Hardware Dialogs for JARVIS."""
from __future__ import annotations

from gui.settings_dialogs.audio_camera_dialog import AudioCameraDialog
from gui.settings_dialogs.connected_apps_dialog import ConnectedAppsDialog
from gui.settings_dialogs.customize_assistant_dialog import CustomizeAssistantDialog, ColorWheelWidget
from gui.settings_dialogs.remote_mode_dialog import RemoteModeDialog, AdvancedSettingsDialog, PhoneControlDialog, SmartPlugConfigDialog
from gui.settings_dialogs.connect_phone_dialog import ConnectYourPhoneDialog
from gui.settings_dialogs.cloud_memory_dialog import CloudMemoryDialog
from gui.settings_dialogs.user_guide_dialog import UserGuideDialog, SafetyConfirmDialog

__all__ = [
    "AudioCameraDialog",
    "ConnectedAppsDialog",
    "CustomizeAssistantDialog",
    "ColorWheelWidget",
    "RemoteModeDialog",
    "AdvancedSettingsDialog",
    "PhoneControlDialog",
    "ConnectYourPhoneDialog",
    "SmartPlugConfigDialog",
    "CloudMemoryDialog",
    "UserGuideDialog",
    "SafetyConfirmDialog",
]
