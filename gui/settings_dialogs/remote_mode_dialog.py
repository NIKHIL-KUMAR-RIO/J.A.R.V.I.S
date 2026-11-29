"""Remote Mode & Power Management Dialog for JARVIS.

Matches Screenshots (469) and the Wake-on-LAN Advanced Settings screen:
Page 0 (Main):
- "Stays ready (recommended)": Never sleeps, screen turns off after 3 min, desktop uses ~40-80W while idle
- "Behaves as usual": Windows' own sleep settings apply
- "What your phone may do on this computer: [Phone control]"
- "Lock the computer when its screen turns off" checkbox
- Smart plug integration note & modal
- Auto-start registry toggle & status
- "Advanced settings" button (transitions to Page 1)
- "Turn the screen off now" action button

Page 1 (Advanced / Wake-on-LAN):
- "Waking this computer when it is off"
- Host/DDNS IP, Port (9), and physical MAC address configuration + Save
- "Get it ready" elevated PowerShell script (configures network card, wake timers, disables Fast Startup)
- UAC permission denied detection ("Windows' permission was not given, so nothing was changed.")
- "Back" button to return to Page 0
"""

from __future__ import annotations

import sys
import json
import uuid
import socket
import ctypes
import psutil
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QRadioButton,
    QCheckBox, QPushButton, QFrame, QButtonGroup, QMessageBox,
    QComboBox, QLineEdit, QApplication, QStackedWidget, QWidget,
)

from gui.settings_dialogs.theme_bridge import (
    T, COLOR_BG, COLOR_PANEL_BG, COLOR_BORDER, COLOR_ACCENT,
    COLOR_ACCENT_DIM, COLOR_TEXT, COLOR_TEXT_DIM, COLOR_ORANGE, COLOR_GREEN
)

# Windows Power API Flags
ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
ES_AWAYMODE_REQUIRED = 0x00000040

HWND_BROADCAST = 0xFFFF
WM_SYSCOMMAND = 0x0112
SC_MONITORPOWER = 0xF170


def prevent_sleep(enable: bool = True):
    """Keep system awake while allowing monitor to turn off."""
    if sys.platform == "win32":
        try:
            if enable:
                ctypes.windll.kernel32.SetThreadExecutionState(
                    ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_AWAYMODE_REQUIRED
                )
            else:
                ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS)
        except Exception:
            pass


def turn_screen_off():
    """Turn off monitor/display immediately via Windows API."""
    if sys.platform == "win32":
        try:
            ctypes.windll.user32.SendMessageW(HWND_BROADCAST, WM_SYSCOMMAND, SC_MONITORPOWER, 2)
        except Exception:
            pass


def lock_workstation():
    """Lock Windows workstation screen."""
    if sys.platform == "win32":
        try:
            ctypes.windll.user32.LockWorkStation()
        except Exception:
            pass


def set_autostart(enable: bool = True):
    """Configure Windows Run registry key for automatic startup."""
    if sys.platform == "win32":
        try:
            import winreg
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Run",
                0,
                winreg.KEY_ALL_ACCESS
            )
            val_name = "JARVIS_AI"
            if enable:
                script = str(Path(__file__).resolve().parent.parent.parent / "main.py")
                pythonw = Path(sys.executable).parent / "pythonw.exe"
                exe = str(pythonw if pythonw.exists() else sys.executable)
                winreg.SetValueEx(key, val_name, 0, winreg.REG_SZ, f'"{exe}" "{script}"')
            else:
                try:
                    winreg.DeleteValue(key, val_name)
                except FileNotFoundError:
                    pass
            winreg.CloseKey(key)
        except Exception:
            pass


def get_mac_address() -> str:
    """Detect primary physical MAC address."""
    try:
        raw = uuid.getnode()
        mac = ':'.join(['{:02x}'.format((raw >> ele) & 0xff) for ele in range(0, 8*6, 8)][::-1])
        return mac.upper()
    except Exception:
        return "CC:47:40:EB:6C:CB"


def check_runs_on_battery() -> bool:
    """Returns True if this machine has a battery (e.g. laptop)."""
    try:
        batt = psutil.sensors_battery()
        return batt is not None
    except Exception:
        return False


def run_wol_setup_elevated() -> tuple[bool, str]:
    """Runs elevated PowerShell script to prepare Windows for Wake-on-LAN."""
    if sys.platform != "win32":
        return False, "Wake-on-LAN configuration is only supported on Windows."

    # Script configures network adapter power management, wake timers, and disables fast startup
    ps_commands = (
        "$ErrorActionPreference = 'SilentlyContinue'; "
        "Get-NetAdapter -Physical | ForEach-Object { "
        "Enable-NetAdapterPowerManagement -Name $_.Name -WakeOnMagicPacket -ErrorAction SilentlyContinue; "
        "Set-NetAdapterAdvancedProperty -Name $_.Name -DisplayName '*Wake*Magic*' -DisplayValue 'Enabled' -ErrorAction SilentlyContinue; "
        "}; "
        "Set-ItemProperty -Path 'HKLM:\\SYSTEM\\CurrentControlSet\\Control\\Session Manager\\Power' -Name 'HiberbootEnabled' -Value 0 -Force -ErrorAction SilentlyContinue; "
        "powercfg /setacvalueindex scheme_current sub_sleep bd3b718a-0680-4d9d-8ab2-e1d2b4f550f1 1; "
        "powercfg /setdcvalueindex scheme_current sub_sleep bd3b718a-0680-4d9d-8ab2-e1d2b4f550f1 1; "
        "powercfg /setactive scheme_current"
    )

    try:
        from ctypes import wintypes
        class SHELLEXECUTEINFO(ctypes.Structure):
            _fields_ = [
                ('cbSize', wintypes.DWORD),
                ('fMask', wintypes.ULONG),
                ('hwnd', wintypes.HWND),
                ('lpVerb', wintypes.LPCWSTR),
                ('lpFile', wintypes.LPCWSTR),
                ('lpParameters', wintypes.LPCWSTR),
                ('lpDirectory', wintypes.LPCWSTR),
                ('nShow', ctypes.c_int),
                ('hInstApp', wintypes.HINSTANCE),
                ('lpIDList', wintypes.LPVOID),
                ('lpClass', wintypes.LPCWSTR),
                ('hkeyClass', wintypes.HKEY),
                ('dwHotKey', wintypes.DWORD),
                ('hIconOrMonitor', wintypes.HANDLE),
                ('hProcess', wintypes.HANDLE)
            ]

        SEE_MASK_NOCLOSEPROCESS = 0x00000040
        sei = SHELLEXECUTEINFO()
        sei.cbSize = ctypes.sizeof(SHELLEXECUTEINFO)
        sei.fMask = SEE_MASK_NOCLOSEPROCESS
        sei.hwnd = None
        sei.lpVerb = "runas" # Prompts Windows UAC
        sei.lpFile = "powershell.exe"
        sei.lpParameters = f"-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -Command \"{ps_commands}\""
        sei.nShow = 0 # SW_HIDE

        success = ctypes.windll.shell32.ShellExecuteExW(ctypes.byref(sei))
        if not success:
            # User clicked 'No' on UAC or denied permission
            return False, "Windows' permission was not given, so nothing was changed."

        if sei.hProcess:
            ctypes.windll.kernel32.WaitForSingleObject(sei.hProcess, 10000)
            ctypes.windll.kernel32.CloseHandle(sei.hProcess)

        return True, "✓ Windows settings configured: network card, wake timers, and Fast Startup are ready."
    except Exception:
        return False, "Windows' permission was not given, so nothing was changed."


class RemoteModeDialog(QDialog):
    """PyQt6 Modal matching Torvis 'REMOTE MODE' screen and Advanced WOL sub-screen."""

    def __init__(self, parent=None, config_path: Path | None = None):
        super().__init__(parent)
        self.setWindowTitle("REMOTE MODE")
        self.setFixedSize(540, 580)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.config_path = config_path or Path("config") / "api_keys.json"
        self.detected_mac = get_mac_address()

        self._init_ui()
        self._load_settings()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)

        self.frame = QFrame(self)
        self.frame.setObjectName("MainFrame")
        self.frame.setStyleSheet(T.frame_style())
        panel_layout = QVBoxLayout(self.frame)
        panel_layout.setContentsMargins(24, 20, 24, 20)
        panel_layout.setSpacing(10)

        # Header (Common to all pages)
        header = QHBoxLayout()
        title_lbl = QLabel("🌙  Remote Mode", self)
        title_lbl.setStyleSheet(T.title_style())
        header.addWidget(title_lbl)
        header.addStretch()

        close_btn = QPushButton("✕", self)
        close_btn.setFixedSize(30, 26)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setStyleSheet(T.close_btn_style())
        close_btn.clicked.connect(self.reject)
        header.addWidget(close_btn)
        panel_layout.addLayout(header)

        # Stacked Widget for Page 0 (Main), Page 1 (Advanced WOL), Page 2 (Smart Plug)
        self.stack = QStackedWidget(self)
        self.stack.setStyleSheet("background: transparent; border: none;")

        self._build_page_main()
        self._build_page_wol()
        self._build_page_smart_plug()

        panel_layout.addWidget(self.stack, 1)
        main_layout.addWidget(self.frame)

    # ── Page 0: Main Remote Mode ──────────────────────────────────────────────
    def _build_page_main(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(10)

        sub = QLabel("Reach this computer from your phone while you are away.", page)
        sub.setStyleSheet(f"color: {COLOR_TEXT_DIM}; font-size: 12px; border: none;")
        lay.addWidget(sub)

        # Section: While I am away...
        lay.addWidget(self._make_section_title("While I am away, my computer..."))

        self.radio_group = QButtonGroup(page)
        self.radio_stays_ready = QRadioButton("Stays ready (recommended)", page)
        self.radio_behaves_usual = QRadioButton("Behaves as usual", page)
        self._style_radio(self.radio_stays_ready)
        self._style_radio(self.radio_behaves_usual)
        self.radio_group.addButton(self.radio_stays_ready)
        self.radio_group.addButton(self.radio_behaves_usual)
        self.radio_stays_ready.setChecked(True)

        lay.addWidget(self.radio_stays_ready)
        desc_ready = QLabel(
            "It never goes to sleep. Left alone for 3 minutes, its screen turns off and it "
            "locks; your phone is answered within seconds. No extra device or setting. A desktop "
            "uses roughly 40-80 W while idle.", page
        )
        desc_ready.setWordWrap(True)
        desc_ready.setStyleSheet(f"color: {COLOR_TEXT_DIM}; font-size: 11px; margin-left: 20px; border: none;")
        lay.addWidget(desc_ready)

        lay.addWidget(self.radio_behaves_usual)
        desc_usual = QLabel(
            "Windows' own sleep settings apply; your phone may not reach it while it sleeps.", page
        )
        desc_usual.setWordWrap(True)
        desc_usual.setStyleSheet(f"color: {COLOR_TEXT_DIM}; font-size: 11px; margin-left: 20px; border: none;")
        lay.addWidget(desc_usual)

        # Phone control row (matching Screenshot 469)
        phone_ctrl_row = QHBoxLayout()
        phone_ctrl_lbl = QLabel("What your phone may do on this computer:", page)
        phone_ctrl_lbl.setStyleSheet(f"color: {COLOR_TEXT}; font-size: 11px; font-weight: bold; border: none;")
        phone_ctrl_row.addWidget(phone_ctrl_lbl, 1)

        phone_ctrl_btn = QPushButton("Phone control", page)
        self._style_button(phone_ctrl_btn, width=110)
        phone_ctrl_btn.clicked.connect(self._open_phone_control)
        phone_ctrl_row.addWidget(phone_ctrl_btn)
        lay.addLayout(phone_ctrl_row)

        # Lock option
        self.lock_cb = QCheckBox("Lock the computer when its screen turns off", page)
        self.lock_cb.setChecked(True)
        self.lock_cb.setStyleSheet(T.checkbox_style())
        lay.addWidget(self.lock_cb)

        desc_lock = QLabel(
            "After 3 minutes alone, or when you turn it off from your phone. Nobody at home can use it "
            "then; things done ON the screen (clicks, typing) do not work while it is locked.", page
        )
        desc_lock.setWordWrap(True)
        desc_lock.setStyleSheet(f"color: {COLOR_TEXT_DIM}; font-size: 11px; margin-left: 20px; border: none;")
        lay.addWidget(desc_lock)

        # Smart plug note & button
        plug_row = QHBoxLayout()
        plug_lbl = QLabel("· After a full shutdown your phone cannot switch it on — a smart plug can.", page)
        plug_lbl.setStyleSheet(f"color: {COLOR_TEXT_DIM}; font-size: 11px; border: none;")
        plug_row.addWidget(plug_lbl, 1)

        smart_plug_btn = QPushButton("Smart plug...", page)
        self._style_button(smart_plug_btn, width=90)
        smart_plug_btn.clicked.connect(lambda: self.stack.setCurrentIndex(2))
        plug_row.addWidget(smart_plug_btn)
        lay.addLayout(plug_row)

        # Auto-start notice & toggle
        autostart_row = QHBoxLayout()
        self.autostart_lbl = QLabel("Auto-start is off: after a restart, assistant does not come back by itself.", page)
        self.autostart_lbl.setWordWrap(True)
        self.autostart_lbl.setStyleSheet(f"color: #ffaa55; font-size: 11px; border: none;")
        autostart_row.addWidget(self.autostart_lbl, 1)

        self.autostart_btn = QPushButton("Turn auto-start on", page)
        self._style_button(self.autostart_btn, width=130)
        self.autostart_btn.clicked.connect(self._toggle_autostart)
        autostart_row.addWidget(self.autostart_btn)
        lay.addLayout(autostart_row)

        # Bottom actions
        action_row = QHBoxLayout()
        adv_btn = QPushButton("Advanced settings", page)
        self._style_button(adv_btn)
        adv_btn.clicked.connect(lambda: self.stack.setCurrentIndex(1))
        action_row.addWidget(adv_btn)

        action_row.addStretch()

        screen_off_btn = QPushButton("Turn the screen off now", page)
        self._style_button(screen_off_btn, highlight=True)
        screen_off_btn.clicked.connect(self._turn_screen_off_action)
        action_row.addWidget(screen_off_btn)
        lay.addLayout(action_row)

        self.stack.addWidget(page)

    # ── Page 1: Advanced Wake-on-LAN (Matching User's Screenshot) ──────────────
    def _build_page_wol(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(10)

        # Title
        t_lbl = QLabel("Waking this computer when it is off", page)
        t_lbl.setStyleSheet(f"color: {COLOR_ACCENT}; font-size: 15px; font-weight: bold; border: none;")
        lay.addWidget(t_lbl)

        # Subtitle
        sub_lbl = QLabel("Normally set up by itself where your internet line allows it. Fill this in only to set it up by hand.", page)
        sub_lbl.setWordWrap(True)
        sub_lbl.setStyleSheet(f"color: {COLOR_TEXT_DIM}; font-size: 11px; border: none;")
        lay.addWidget(sub_lbl)

        # Subheading: Wake-on-LAN
        wol_lbl = QLabel("Wake-on-LAN", page)
        wol_lbl.setStyleSheet(f"color: {COLOR_ACCENT}; font-size: 13px; font-weight: bold; border: none; margin-top: 4px;")
        lay.addWidget(wol_lbl)

        # Description
        wol_desc = QLabel(
            "Your router must forward a UDP port to this computer, and Wake-on-LAN must be on in its "
            "network adapter (and often in the BIOS). Your home's public address changes on many "
            "connections — a dynamic DNS name keeps it findable.", page
        )
        wol_desc.setWordWrap(True)
        wol_desc.setStyleSheet(f"color: {COLOR_TEXT_DIM}; font-size: 11px; border: none;")
        lay.addWidget(wol_desc)

        # Input 1: Host / DDNS
        self.wol_host_input = QLineEdit(page)
        self.wol_host_input.setPlaceholderText("Your home's public IP address or dynamic DNS name")
        self._style_line_edit(self.wol_host_input)
        lay.addWidget(self.wol_host_input)

        # Row: Port (9) + MAC Address
        port_mac_row = QHBoxLayout()
        port_mac_row.setSpacing(8)

        self.wol_port_input = QLineEdit(page)
        self.wol_port_input.setText("9")
        self.wol_port_input.setFixedWidth(65)
        self._style_line_edit(self.wol_port_input)
        port_mac_row.addWidget(self.wol_port_input)

        self.wol_mac_input = QLineEdit(page)
        self.wol_mac_input.setPlaceholderText(f"MAC address (empty = this one: {self.detected_mac})")
        self._style_line_edit(self.wol_mac_input)
        port_mac_row.addWidget(self.wol_mac_input, 1)

        lay.addLayout(port_mac_row)

        # Save Button (right aligned)
        save_row = QHBoxLayout()
        save_row.addStretch()
        self.wol_save_btn = QPushButton("Save", page)
        self._style_button(self.wol_save_btn, width=80)
        self.wol_save_btn.clicked.connect(self._save_wol_inputs)
        save_row.addWidget(self.wol_save_btn)
        lay.addLayout(save_row)

        # Divider line
        div = QFrame(page)
        div.setFixedHeight(1)
        div.setStyleSheet(f"background-color: {COLOR_BORDER}; border: none;")
        lay.addWidget(div)

        # Get it ready section
        ready_desc = QLabel(
            "Getting this computer ready for Wake-on-LAN changes a few Windows settings "
            "(network card, Fast Startup, wake timers). Windows asks for your permission once.", page
        )
        ready_desc.setWordWrap(True)
        ready_desc.setStyleSheet(f"color: {COLOR_TEXT_DIM}; font-size: 11px; border: none;")
        lay.addWidget(ready_desc)

        ready_row = QHBoxLayout()
        ready_row.addStretch()
        self.wol_ready_btn = QPushButton("Get it ready", page)
        self._style_button(self.wol_ready_btn, width=110)
        self.wol_ready_btn.clicked.connect(self._run_get_it_ready)
        ready_row.addWidget(self.wol_ready_btn)
        lay.addLayout(ready_row)

        lay.addStretch()

        # Status text & Back button
        bottom_row = QHBoxLayout()
        self.wol_status_lbl = QLabel("", page)
        self.wol_status_lbl.setWordWrap(True)
        self.wol_status_lbl.setStyleSheet(f"color: {COLOR_ORANGE}; font-size: 11px; border: none;")
        bottom_row.addWidget(self.wol_status_lbl, 1)

        self.wol_back_btn = QPushButton("Back", page)
        self._style_button(self.wol_back_btn, width=80)
        self.wol_back_btn.clicked.connect(lambda: self.stack.setCurrentIndex(0))
        bottom_row.addWidget(self.wol_back_btn)
        lay.addLayout(bottom_row)

        self.stack.addWidget(page)

    # ── WOL Actions ───────────────────────────────────────────────────────────
    def _save_wol_inputs(self):
        host = self.wol_host_input.text().strip()
        port = self.wol_port_input.text().strip() or "9"
        mac = self.wol_mac_input.text().strip()
        try:
            from memory.config_manager import update_config
            fields = {"wake_host": host, "wake_port": port}
            if mac:
                fields["wake_mac"] = mac
            update_config(**fields)
            self.wol_status_lbl.setText("✓ Wake-on-LAN settings saved.")
            self.wol_status_lbl.setStyleSheet(f"color: {COLOR_ACCENT}; font-size: 11px; border: none;")
        except Exception as e:
            self.wol_status_lbl.setText(f"ERR: Failed to save — {e}")
            self.wol_status_lbl.setStyleSheet(f"color: {COLOR_ORANGE}; font-size: 11px; border: none;")

    def _run_get_it_ready(self):
        self.wol_status_lbl.setText("Requesting Windows permission...")
        self.wol_status_lbl.setStyleSheet(f"color: {COLOR_TEXT_DIM}; font-size: 11px; border: none;")
        QApplication.processEvents()

        ok, msg = run_wol_setup_elevated()
        self.wol_status_lbl.setText(msg)
        if ok:
            self.wol_status_lbl.setStyleSheet(f"color: {COLOR_GREEN}; font-size: 11px; border: none;")
        else:
            self.wol_status_lbl.setStyleSheet(f"color: {COLOR_ORANGE}; font-size: 11px; border: none;")

    # ── Page 2: Smart Plug (Matching User's Screenshot) ───────────────────────
    def _build_page_smart_plug(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(10)

        # Title
        t_lbl = QLabel("Smart plug — for a desktop switched fully off", page)
        t_lbl.setStyleSheet(f"color: {COLOR_ACCENT}; font-size: 15px; font-weight: bold; border: none;")
        lay.addWidget(t_lbl)

        # Intro
        intro = QLabel(
            "Switches a desktop that was shut down completely back on while you are away: "
            "the plug gives it power, and the computer starts.", page
        )
        intro.setWordWrap(True)
        intro.setStyleSheet(f"color: {COLOR_TEXT_DIM}; font-size: 11px; border: none;")
        lay.addWidget(intro)

        # Battery warning (shown if machine runs on battery)
        runs_on_batt = check_runs_on_battery()
        if runs_on_batt:
            batt_warn = QLabel("This computer runs on a battery: a smart plug cannot switch a laptop on.", page)
            batt_warn.setWordWrap(True)
            batt_warn.setStyleSheet(f"color: {COLOR_ORANGE}; font-size: 11px; font-weight: bold; border: none;")
            lay.addWidget(batt_warn)

        # BIOS Instruction
        bios_lbl = QLabel(
            "1. Once, in this computer's BIOS/UEFI: set \"Restore on AC power loss\" "
            "(also called \"AC Power Recovery\" or \"After Power Failure\") to \"Power On\". "
            "The computer then starts whenever the plug gives it power.", page
        )
        bios_lbl.setWordWrap(True)
        bios_lbl.setStyleSheet(f"color: {COLOR_TEXT_DIM}; font-size: 11px; border: none;")
        lay.addWidget(bios_lbl)

        # Divider line
        div = QFrame(page)
        div.setFixedHeight(1)
        div.setStyleSheet(f"background-color: {COLOR_BORDER}; border: none;")
        lay.addWidget(div)

        # Subheading: Which plug do you have?
        which_lbl = QLabel("Which plug do you have?", page)
        which_lbl.setStyleSheet(f"color: {COLOR_ACCENT}; font-size: 13px; font-weight: bold; border: none; margin-top: 2px;")
        lay.addWidget(which_lbl)

        # Dropdown & Set up button row
        plug_row = QHBoxLayout()
        plug_row.setSpacing(8)

        self.plug_combo = QComboBox(page)
        self.plug_combo.addItems([
            "From the plug's own app — nothing to set up",
            "Wipro / Syska / Helea / Tuya (Smart Life / local key)",
            "Qubo Smart Plug (Hero Electronix)",
            "Oakter Smart Plug",
            "Home Assistant (REST API)",
            "Tasmota / Sonoff (HTTP Webhook)",
            "TP-Link Kasa / Tapo"
        ])
        self._style_combo(self.plug_combo)
        plug_row.addWidget(self.plug_combo, 1)

        self.plug_setup_btn = QPushButton("Set up", page)
        self._style_button(self.plug_setup_btn, width=80)
        self.plug_setup_btn.clicked.connect(self._run_plug_setup)
        plug_row.addWidget(self.plug_setup_btn)
        lay.addLayout(plug_row)

        # Description label that updates with dropdown selection
        self.plug_desc_lbl = QLabel(page)
        self.plug_desc_lbl.setWordWrap(True)
        self.plug_desc_lbl.setStyleSheet(f"color: {COLOR_TEXT_DIM}; font-size: 11px; border: none;")
        self.plug_combo.currentIndexChanged.connect(self._on_plug_combo_changed)
        self._update_plug_desc(0)
        lay.addWidget(self.plug_desc_lbl)

        lay.addStretch()

        # Bottom row with Back button
        bottom_row = QHBoxLayout()
        bottom_row.addStretch()

        self.plug_back_btn = QPushButton("Back", page)
        self._style_button(self.plug_back_btn, width=80)
        self.plug_back_btn.clicked.connect(lambda: self.stack.setCurrentIndex(0))
        bottom_row.addWidget(self.plug_back_btn)
        lay.addLayout(bottom_row)

        self.stack.addWidget(page)

    def _on_plug_combo_changed(self, idx: int):
        self._update_plug_desc(idx)

    def _update_plug_desc(self, idx: int):
        descs = [
            "Any smart plug (Wipro, Qubo, Syska, Oakter, etc.). You switch it from the app you set it up with; your assistant tells you when the computer is back.",
            "Wipro Next, Syska, Helea, and Tuya plugs. Built on Tuya IoT: pair to Smart Life app or enter local key for automatic cycling via /wake.",
            "Hero Qubo 16A/10A Smart Plug. Switched via Qubo app or mapped through Alexa / Home Assistant webhook.",
            "Oakter Wi-Fi Smart Plug (16A/10A). Switched via Oakter app or Oakter cloud API.",
            "Home Assistant switch entity. The assistant triggers switch.turn_off and turn_on over your local network API.",
            "Tasmota Wi-Fi plug. Switched via direct local HTTP commands (e.g. http://<ip>/cm?cmnd=Power%20TOGGLE).",
            "TP-Link Kasa or Tapo plug. Switched over local Python python-kasa protocol."
        ]
        if 0 <= idx < len(descs):
            self.plug_desc_lbl.setText(descs[idx])

    def _run_plug_setup(self):
        idx = self.plug_combo.currentIndex()
        if idx == 0:
            QMessageBox.information(
                self, "From Plug's Own App",
                "How to wake this computer using Indian or global smart plug apps:\n\n"
                "1. Open your plug's mobile app (Wipro Next, Qubo, Syska Smart Home, Oakter, Smart Life, Tapo) on your phone.\n"
                "2. Turn the plug OFF, wait 10 seconds, then turn it back ON.\n"
                "3. Your computer will detect AC power return and cold-boot automatically.\n"
                "4. JARVIS will start on Windows boot and notify your phone once online."
            )
        elif idx == 2:  # Qubo
            QMessageBox.information(
                self, "Qubo Smart Plug Setup",
                "Qubo Smart Plug (Hero Electronix):\n\n"
                "• Method 1 (Easiest): Open the Qubo app on your phone, turn off the plug, wait 10s, and turn it back on.\n"
                "• Method 2 (Automated): If connected to Home Assistant or an Alexa routine, configure webhook in JARVIS to cycle it automatically."
            )
        elif idx == 3:  # Oakter
            QMessageBox.information(
                self, "Oakter Smart Plug Setup",
                "Oakter Smart Plug:\n\n"
                "• Method 1: Use the Oakter mobile app to power cycle the plug whenever you want to turn on your PC.\n"
                "• Method 2: Configure OakWeb integration in Home Assistant or configure webhook in JARVIS."
            )
        else:
            dlg = SmartPlugConfigDialog(self.plug_combo.currentText(), parent=self)
            dlg.exec()

    # ── Helpers & Styling ─────────────────────────────────────────────────────
    def _make_section_title(self, text: str) -> QLabel:
        lbl = QLabel(text, self)
        lbl.setStyleSheet(T.section_title_style())
        return lbl

    def _style_line_edit(self, edit: QLineEdit):
        edit.setFixedHeight(30)
        edit.setStyleSheet(T.input_style())

    def _style_radio(self, radio: QRadioButton):
        radio.setStyleSheet(T.radio_style())

    def _style_combo(self, combo: QComboBox):
        combo.setFixedHeight(30)
        combo.setStyleSheet(T.combo_style())

    def _style_button(self, btn: QPushButton, width: int | None = None, highlight: bool = False):
        if width:
            btn.setFixedWidth(width)
        btn.setFixedHeight(30)
        btn.setStyleSheet(T.button_style(highlight=highlight, width=width))

    def _toggle_autostart(self):
        cur_text = self.autostart_btn.text()
        if "on" in cur_text:
            set_autostart(True)
            self.autostart_btn.setText("Turn auto-start off")
            self.autostart_lbl.setText("Auto-start is ON: assistant starts when you sign in.")
            self.autostart_lbl.setStyleSheet(f"color: {COLOR_ACCENT}; font-size: 11px; border: none;")
        else:
            set_autostart(False)
            self.autostart_btn.setText("Turn auto-start on")
            self.autostart_lbl.setText("Auto-start is off: assistant does not come back by itself.")
            self.autostart_lbl.setStyleSheet(f"color: {COLOR_ORANGE}; font-size: 11px; border: none;")

    def _turn_screen_off_action(self):
        if self.lock_cb.isChecked():
            lock_workstation()
        turn_screen_off()

    def _show_smart_plug_info(self):
        QMessageBox.information(
            self, "Smart Plug Integration",
            "To turn on a fully powered-down PC remotely:\n1. Enable 'Restore on AC Power Loss' in your computer BIOS.\n2. Plug PC power supply into a Tuya / Smart Life Wi-Fi smart plug.\n3. Cycle smart plug power via JARVIS phone bot to trigger cold boot."
        )

    def _open_phone_control(self):
        dlg = PhoneControlDialog(parent=self)
        dlg.exec()

    def _load_settings(self):
        try:
            from memory.config_manager import load_api_keys
            cfg = load_api_keys()
            power_mode = cfg.get("remote_power_mode", "stays_ready")
            if power_mode == "usual":
                self.radio_behaves_usual.setChecked(True)
            else:
                self.radio_stays_ready.setChecked(True)
                prevent_sleep(True)

            lock_val = cfg.get("lock_on_screen_off", True)
            self.lock_cb.setChecked(bool(lock_val))

            is_on = self._check_autostart()
            if is_on:
                self.autostart_btn.setText("Turn auto-start off")
                self.autostart_lbl.setText("Auto-start is ON: assistant starts when you sign in.")
                self.autostart_lbl.setStyleSheet(f"color: {COLOR_ACCENT}; font-size: 11px; border: none;")
            else:
                self.autostart_btn.setText("Turn auto-start on")
                self.autostart_lbl.setText("Auto-start is off: assistant does not come back by itself.")
                self.autostart_lbl.setStyleSheet(f"color: {COLOR_ORANGE}; font-size: 11px; border: none;")

            self.radio_stays_ready.toggled.connect(self._save_power_mode)
            self.lock_cb.toggled.connect(self._save_lock_pref)

            # Load WOL fields
            self.wol_host_input.setText(cfg.get("wake_host", ""))
            self.wol_port_input.setText(str(cfg.get("wake_port", "9") or "9"))
            if cfg.get("wake_mac"):
                self.wol_mac_input.setText(cfg.get("wake_mac", ""))
        except Exception:
            pass

    def _save_power_mode(self, checked: bool):
        try:
            from memory.config_manager import update_config
            if checked:
                update_config(remote_power_mode="stays_ready")
                prevent_sleep(True)
            else:
                update_config(remote_power_mode="usual")
                prevent_sleep(False)
        except Exception:
            pass

    def _save_lock_pref(self, checked: bool):
        try:
            from memory.config_manager import update_config
            update_config(lock_on_screen_off=checked)
        except Exception:
            pass

    def _check_autostart(self) -> bool:
        if sys.platform == "win32":
            try:
                import winreg
                key = winreg.OpenKey(
                    winreg.HKEY_CURRENT_USER,
                    r"Software\Microsoft\Windows\CurrentVersion\Run",
                    0,
                    winreg.KEY_READ
                )
                try:
                    winreg.QueryValueEx(key, "JARVIS_AI")
                    return True
                except FileNotFoundError:
                    return False
                finally:
                    winreg.CloseKey(key)
            except Exception:
                pass
        return False


class PhoneControlDialog(QDialog):
    """Phone Control Permissions & Safety Boundaries.
    
    Matches Screenshot 1 (media_1795802982780_e323f8eb.jpg):
    - Asking before a step from the phone: "Only important steps (recommended)" vs "Every step that changes something"
    - Master switch: "Let my phone control this computer"
    - "Requests from the phone run on this computer"
    - "Screen and webcam pictures to the phone"
    - "Files from the phone to this computer" (Downloads path)
    - "Files from this computer to the phone"
    - Confirming risky steps on the phone: 1x, 2x (recommended), 3x
    - Buttons: "[ Connect / disconnect the phone ]" and "[ ⛔ Stop everything now ]"
    - "Recent steps from the phone" with "[ Show ]"
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("PHONE CONTROL")
        self.setFixedSize(520, 680)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.checkboxes: dict[str, QCheckBox] = {}
        self._init_ui()
        self._load_settings()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)

        frame = QFrame(self)
        frame.setObjectName("MainFrame")
        frame.setStyleSheet(T.frame_style())
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(22, 16, 22, 16)
        lay.setSpacing(9)

        # Header
        hdr = QHBoxLayout()
        t = QLabel("📱  Phone control", self)
        t.setStyleSheet(T.title_style())
        hdr.addWidget(t)
        hdr.addStretch()

        close_btn = QPushButton("✕", self)
        close_btn.setFixedSize(30, 26)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setStyleSheet(T.close_btn_style())
        close_btn.clicked.connect(self.reject)
        hdr.addWidget(close_btn)
        lay.addLayout(hdr)

        # Section 1: Asking before a step from the phone
        lay.addWidget(self._make_section_title("Asking before a step from the phone"))

        desc1 = QLabel(
            "For what you ask from your phone. Steps that cannot be undone (deleting, "
            "shutting down, running code) are always asked first. At the computer itself, what "
            "you ask for is done at once; only steps that cannot be undone are asked.", self
        )
        desc1.setWordWrap(True)
        desc1.setStyleSheet(f"color: {COLOR_TEXT_DIM}; font-size: 11px; border: none;")
        lay.addWidget(desc1)

        # Radios: Only important steps vs Every step
        self.ask_group = QButtonGroup(self)
        self.radio_important = QRadioButton("Only important steps (recommended)", self)
        self.radio_every = QRadioButton("Every step that changes something", self)
        self._style_radio(self.radio_important)
        self._style_radio(self.radio_every)
        self.ask_group.addButton(self.radio_important)
        self.ask_group.addButton(self.radio_every)
        self.radio_important.setChecked(True)
        lay.addWidget(self.radio_important)
        lay.addWidget(self.radio_every)

        # Subheading for permissions
        perm_intro = QLabel(
            "Choose what your phone (your Telegram bot) may do on this computer. A change applies to the next message from the phone.",
            self
        )
        perm_intro.setWordWrap(True)
        perm_intro.setStyleSheet(f"color: {COLOR_TEXT_DIM}; font-size: 11px; border: none; margin-top: 3px;")
        lay.addWidget(perm_intro)

        # Download directory
        try:
            dl_dir = str(Path.home() / "Downloads" / "JARVIS")
        except Exception:
            dl_dir = r"C:\Users\ASUS\Downloads\JARVIS"

        # Checkboxes list
        items = [
            ("enabled", "Let my phone control this computer",
             "Off: nothing from the phone reaches this computer — no request, file or picture. Your assistant still answers on the phone, without this computer."),
            ("allow_commands", "Requests from the phone run on this computer",
             "What you write or say to your bot is done here: open apps, find files, work through programs..."),
            ("allow_screen", "Screen and webcam pictures to the phone",
             "The phone may be sent what is on this screen, or a webcam picture, when you ask for it."),
            ("allow_download", "Files from the phone to this computer",
             f"Files you send to your bot are saved in: {dl_dir}"),
            ("allow_upload", "Files from this computer to the phone",
             "When you ask (\"send me the report on my desktop\"), the file is sent to your phone.")
        ]

        for key, title, sub in items:
            row_lay = QVBoxLayout()
            row_lay.setSpacing(2)
            cb = QCheckBox(f"  {title}", self)
            cb.setChecked(True)
            self._style_checkbox(cb)
            cb.toggled.connect(self._auto_save)
            self.checkboxes[key] = cb
            row_lay.addWidget(cb)

            sub_lbl = QLabel(sub, self)
            sub_lbl.setWordWrap(True)
            sub_lbl.setStyleSheet(f"color: {COLOR_TEXT_DIM}; font-size: 10px; margin-left: 20px; border: none;")
            row_lay.addWidget(sub_lbl)
            lay.addLayout(row_lay)

        # Section 2: Confirming risky steps on the phone
        lay.addWidget(self._make_section_title("Confirming risky steps on the phone"))

        desc2 = QLabel(
            "Shutting the computer down, deleting or creating a file, running a command and the like are asked on your phone first, with buttons — this many times:",
            self
        )
        desc2.setWordWrap(True)
        desc2.setStyleSheet(f"color: {COLOR_TEXT_DIM}; font-size: 11px; border: none;")
        lay.addWidget(desc2)

        # Radios 1x, 2x, 3x
        times_row = QHBoxLayout()
        times_row.setSpacing(16)
        self.confirm_group = QButtonGroup(self)
        self.radio_1x = QRadioButton("1×", self)
        self.radio_2x = QRadioButton("2× (recommended)", self)
        self.radio_3x = QRadioButton("3×", self)
        self._style_radio(self.radio_1x)
        self._style_radio(self.radio_2x)
        self._style_radio(self.radio_3x)
        self.confirm_group.addButton(self.radio_1x)
        self.confirm_group.addButton(self.radio_2x)
        self.confirm_group.addButton(self.radio_3x)
        self.radio_2x.setChecked(True)
        times_row.addWidget(self.radio_1x)
        times_row.addWidget(self.radio_2x)
        times_row.addWidget(self.radio_3x)
        times_row.addStretch()
        lay.addLayout(times_row)

        desc3 = QLabel(
            "Every step asked for from the phone is checked first. Ordinary ones run at once; "
            "sending a message or e-mail, running code and deleting files are always asked, "
            "like other risky steps; steps that could do serious harm (wiping a drive, switching "
            "off security) are never done from the phone.", self
        )
        desc3.setWordWrap(True)
        desc3.setStyleSheet(f"color: {COLOR_TEXT_DIM}; font-size: 10px; border: none;")
        lay.addWidget(desc3)

        lay.addSpacing(6)

        # Button Row: [Connect / disconnect the phone] and [Stop everything now]
        btn_row = QHBoxLayout()
        btn_row.setSpacing(12)

        self.conn_btn = QPushButton("Connect / disconnect the phone", self)
        self._style_button(self.conn_btn, width=220)
        self.conn_btn.clicked.connect(self._open_connect_phone)
        btn_row.addWidget(self.conn_btn)

        btn_row.addStretch()

        self.stop_btn = QPushButton("⛔  Stop everything now", self)
        self._style_stop_button(self.stop_btn, width=170)
        self.stop_btn.clicked.connect(self._stop_everything_now)
        btn_row.addWidget(self.stop_btn)
        lay.addLayout(btn_row)

        # Bottom row: Recent steps from the phone + [Show]
        recent_row = QHBoxLayout()
        recent_lbl = QLabel("Recent steps from the phone", self)
        recent_lbl.setStyleSheet(f"color: {COLOR_ACCENT}; font-size: 12px; font-weight: bold; border: none;")
        recent_row.addWidget(recent_lbl)

        recent_row.addStretch()

        show_btn = QPushButton("Show", self)
        self._style_button(show_btn, width=80)
        show_btn.clicked.connect(self._show_recent_steps)
        recent_row.addWidget(show_btn)
        lay.addLayout(recent_row)

        main_layout.addWidget(frame)

    def _make_section_title(self, text: str) -> QLabel:
        lbl = QLabel(text, self)
        lbl.setStyleSheet(T.section_title_style())
        return lbl

    def _style_radio(self, radio: QRadioButton):
        radio.setStyleSheet(T.radio_style())

    def _style_checkbox(self, cb: QCheckBox):
        cb.setStyleSheet(T.checkbox_style())

    def _style_button(self, btn: QPushButton, width: int | None = None):
        btn.setStyleSheet(T.button_style(width=width))

    def _style_stop_button(self, btn: QPushButton, width: int | None = None):
        btn.setStyleSheet(T.button_style(destructive=True, width=width))

    def _open_connect_phone(self):
        from gui.settings_dialogs.connect_phone_dialog import ConnectYourPhoneDialog
        dlg = ConnectYourPhoneDialog(parent=self)
        dlg.exec()

    def _stop_everything_now(self):
        if "enabled" in self.checkboxes:
            self.checkboxes["enabled"].setChecked(False)
        self._auto_save()
        QMessageBox.warning(
            self, "Phone Control Stopped",
            "⛔ Phone control has been stopped.\n\nNothing sent from your phone will reach this computer until you re-enable it."
        )

    def _show_recent_steps(self):
        try:
            from memory.config_manager import load_api_keys
            cfg = load_api_keys()
            recent = cfg.get("phone_recent_steps", [])
            if not recent:
                content = "No recent steps recorded from phone yet.\n\nCommands sent to your Telegram bot will be logged here."
            else:
                lines = []
                for entry in recent[-15:]:
                    ts = entry.get("time", "")
                    cmd = entry.get("command", "")
                    res = entry.get("result", "")
                    lines.append(f"[{ts}] {cmd} → {res}")
                content = "\n".join(lines)
        except Exception:
            content = "No recent steps logged."

        QMessageBox.information(self, "Recent Steps from the Phone", content)

    def _load_settings(self):
        try:
            from memory.config_manager import load_api_keys
            cfg = load_api_keys()
            p_cfg = cfg.get("phone_control", {})
            for k, cb in self.checkboxes.items():
                cb.setChecked(p_cfg.get(k, True))

            if p_cfg.get("ask_mode") == "every":
                self.radio_every.setChecked(True)
            else:
                self.radio_important.setChecked(True)

            cnt = p_cfg.get("confirm_count", 2)
            if cnt == 1:
                self.radio_1x.setChecked(True)
            elif cnt == 3:
                self.radio_3x.setChecked(True)
            else:
                self.radio_2x.setChecked(True)
        except Exception:
            pass

    def _auto_save(self):
        try:
            from memory.config_manager import update_config
            p_cfg = {}
            for k, cb in self.checkboxes.items():
                p_cfg[k] = cb.isChecked()

            p_cfg["ask_mode"] = "every" if self.radio_every.isChecked() else "important"
            if self.radio_1x.isChecked():
                p_cfg["confirm_count"] = 1
            elif self.radio_3x.isChecked():
                p_cfg["confirm_count"] = 3
            else:
                p_cfg["confirm_count"] = 2

            update_config(phone_control=p_cfg)
        except Exception:
            pass


# Alias for backwards compatibility
class AdvancedSettingsDialog(RemoteModeDialog):
    """Opens RemoteModeDialog directly to the Wake-on-LAN screen."""
    def __init__(self, parent=None, config_path=None):
        super().__init__(parent=parent, config_path=config_path)
        self.stack.setCurrentIndex(1)


class SmartPlugConfigDialog(QDialog):
    """Configuration modal for smart plug device connections."""

    def __init__(self, plug_type: str, parent=None):
        super().__init__(parent)
        self.plug_type = plug_type
        self.setWindowTitle("SMART PLUG CONFIGURATION")
        self.setFixedSize(480, 420)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._init_ui()
        self._load_settings()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)

        frame = QFrame(self)
        frame.setObjectName("MainFrame")
        frame.setStyleSheet(T.frame_style())
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(10)

        # Header
        hdr = QHBoxLayout()
        t = QLabel(f"🔌  {self.plug_type}", self)
        t.setStyleSheet(T.title_style())
        hdr.addWidget(t)
        hdr.addStretch()

        close_btn = QPushButton("✕", self)
        close_btn.setFixedSize(30, 26)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setStyleSheet(T.close_btn_style())
        close_btn.clicked.connect(self.reject)
        hdr.addWidget(close_btn)
        lay.addLayout(hdr)

        desc = QLabel(f"Configure connection credentials for your {self.plug_type}.", self)
        desc.setStyleSheet(f"color: {COLOR_TEXT_DIM}; font-size: 11px; border: none;")
        lay.addWidget(desc)

        # Fields
        lay.addWidget(QLabel("Device IP / Host Address:", self))
        self.host_input = QLineEdit(self)
        self.host_input.setPlaceholderText("e.g. 192.168.1.150 or http://homeassistant.local:8123")
        self._style_input(self.host_input)
        lay.addWidget(self.host_input)

        lay.addWidget(QLabel("Device ID / Entity ID:", self))
        self.id_input = QLineEdit(self)
        self.id_input.setPlaceholderText("e.g. switch.desktop_plug or tuya_device_id")
        self._style_input(self.id_input)
        lay.addWidget(self.id_input)

        lay.addWidget(QLabel("Local Key / API Access Token (Optional):", self))
        self.key_input = QLineEdit(self)
        self.key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_input.setPlaceholderText("Device key or Long-Lived Access Token")
        self._style_input(self.key_input)
        lay.addWidget(self.key_input)

        lay.addStretch()

        btn_row = QHBoxLayout()
        btn_row.addStretch()

        save_btn = QPushButton("Save Plug Settings", self)
        save_btn.setFixedHeight(30)
        save_btn.setStyleSheet(T.button_style(highlight=True))
        save_btn.clicked.connect(self._save)
        btn_row.addWidget(save_btn)
        lay.addLayout(btn_row)

        main_layout.addWidget(frame)

    def _style_input(self, edit: QLineEdit):
        edit.setFixedHeight(30)
        edit.setStyleSheet(T.input_style())

    def _load_settings(self):
        try:
            from memory.config_manager import load_api_keys
            cfg = load_api_keys().get("smart_plug", {})
            self.host_input.setText(cfg.get("host", ""))
            self.id_input.setText(cfg.get("device_id", ""))
            self.key_input.setText(cfg.get("token", ""))
        except Exception:
            pass

    def _save(self):
        try:
            from memory.config_manager import update_config
            plug_cfg = {
                "type": self.plug_type,
                "host": self.host_input.text().strip(),
                "device_id": self.id_input.text().strip(),
                "token": self.key_input.text().strip(),
                "enabled": True,
            }
            update_config(smart_plug=plug_cfg)
            self.accept()
        except Exception:
            self.accept()
