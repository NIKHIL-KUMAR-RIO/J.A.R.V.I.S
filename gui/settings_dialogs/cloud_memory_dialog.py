"""Cloud Memory Status Dialog & Google Drive Sync Protocol for JARVIS.

Matches Torvis 'Cloud memory' screen:
- Cloud memory modal explaining encrypted sync
- Local AES-256-GCM encryption key generation & vault verification
- Google Drive cloud storage connection & status
- Asynchronous non-blocking Backup (Push) & Restore (Pull)
"""

from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import Qt, pyqtSignal, QObject
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QFrame, QMessageBox, QApplication, QFileDialog
)

from gui.settings_dialogs.theme_bridge import T
from core import gdrive_vault


_BTN_STYLE = """
QPushButton {
    background-color: #072535;
    color: #c8f5ff;
    border: 1px solid #145575;
    border-radius: 4px;
    padding: 6px 12px;
    font-size: 11px;
    font-weight: bold;
}
QPushButton:hover {
    background-color: #0c3952;
    border-color: #00d4ff;
    color: #ffffff;
}
QPushButton:disabled {
    color: #4a7585;
    border-color: #0d2a38;
    background-color: #04141c;
}
"""


class _SyncWorkerSignals(QObject):
    status_msg = pyqtSignal(str, str)  # (message, color)
    finished = pyqtSignal(bool, str)   # (success, message)


class CloudMemoryDialog(QDialog):
    """PyQt6 Modal matching Torvis 'Cloud memory' screen with Google Drive Sync."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Cloud memory")
        self.setFixedSize(580, 560)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        self._signals = _SyncWorkerSignals()
        self._signals.status_msg.connect(self._set_status_text)
        self._signals.finished.connect(self._on_operation_finished)

        self._init_ui()
        self._refresh_status()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)

        frame = QFrame(self)
        frame.setObjectName("MainFrame")
        frame.setStyleSheet(T.frame_style())
        panel_layout = QVBoxLayout(frame)
        panel_layout.setContentsMargins(24, 20, 24, 20)
        panel_layout.setSpacing(14)

        # Header
        header = QHBoxLayout()
        title_lbl = QLabel("☁  Cloud memory & Vault", self)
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

        # Body explanation
        body = QLabel(
            "Your cloud memory backs up your personal context, preferences, and routines "
            "to Google Drive. All data is encrypted locally with AES-256-GCM before "
            "leaving your computer — only your device holds the encryption key.",
            self
        )
        body.setWordWrap(True)
        body.setStyleSheet(f"color: {T.TEXT}; font-size: 12px; line-height: 1.4; border: none; background: transparent;")
        panel_layout.addWidget(body)

        # Section 1: Local Encryption Key
        key_box = QFrame(self)
        key_box.setStyleSheet(f"background: {T.PANEL_BG}; border: 1px solid {T.BORDER}; border-radius: 4px; padding: 6px;")
        key_box_layout = QVBoxLayout(key_box)
        key_box_layout.setContentsMargins(10, 8, 10, 8)
        key_box_layout.setSpacing(6)

        key_title = QLabel("LOCAL ENCRYPTION VAULT", self)
        key_title.setStyleSheet(T.section_title_style())
        key_box_layout.addWidget(key_title)

        key_row = QHBoxLayout()
        self.key_status_lbl = QLabel("Checking vault key...", self)
        self.key_status_lbl.setStyleSheet(f"color: {T.ACCENT}; font-size: 11px; border: none; background: transparent;")
        key_row.addWidget(self.key_status_lbl, 1)

        self.facts_lbl = QLabel("19 facts stored", self)
        self.facts_lbl.setStyleSheet(T.label_style(dim=True))
        key_row.addWidget(self.facts_lbl)
        key_box_layout.addLayout(key_row)

        panel_layout.addWidget(key_box)

        # Section 2: Google Drive Cloud Sync
        drive_box = QFrame(self)
        drive_box.setStyleSheet(f"background: {T.PANEL_BG}; border: 1px solid {T.BORDER}; border-radius: 4px; padding: 6px;")
        drive_box_layout = QVBoxLayout(drive_box)
        drive_box_layout.setContentsMargins(10, 8, 10, 8)
        drive_box_layout.setSpacing(8)

        drive_title = QLabel("GOOGLE DRIVE CLOUD SYNC", self)
        drive_title.setStyleSheet(T.section_title_style())
        drive_box_layout.addWidget(drive_title)

        drive_status_row = QHBoxLayout()
        self.drive_status_lbl = QLabel("Checking Google Drive...", self)
        self.drive_status_lbl.setStyleSheet(T.label_style(dim=True))
        drive_status_row.addWidget(self.drive_status_lbl, 1)

        self.creds_btn = QPushButton("Select OAuth JSON…", self)
        self.creds_btn.setStyleSheet(_BTN_STYLE)
        self.creds_btn.clicked.connect(self._select_oauth_json)
        drive_status_row.addWidget(self.creds_btn)

        self.connect_btn = QPushButton("Sign In with Google", self)
        self.connect_btn.setStyleSheet(_BTN_STYLE)
        self.connect_btn.clicked.connect(self._toggle_google_connect)
        drive_status_row.addWidget(self.connect_btn)
        drive_box_layout.addLayout(drive_status_row)

        self.creds_info_lbl = QLabel("", self)
        self.creds_info_lbl.setWordWrap(True)
        self.creds_info_lbl.setStyleSheet(T.label_style(dim=True))
        drive_box_layout.addWidget(self.creds_info_lbl)

        # Action Buttons Row
        action_row = QHBoxLayout()
        self.backup_btn = QPushButton("⬆  Backup to Drive", self)
        self.backup_btn.setStyleSheet(_BTN_STYLE)
        self.backup_btn.clicked.connect(self._backup_to_drive)
        action_row.addWidget(self.backup_btn)

        self.restore_btn = QPushButton("⬇  Restore from Drive", self)
        self.restore_btn.setStyleSheet(_BTN_STYLE)
        self.restore_btn.clicked.connect(self._restore_from_drive)
        action_row.addWidget(self.restore_btn)

        self.refresh_btn = QPushButton("Refresh", self)
        self.refresh_btn.setStyleSheet(_BTN_STYLE)
        self.refresh_btn.clicked.connect(self._refresh_status)
        action_row.addWidget(self.refresh_btn)
        drive_box_layout.addLayout(action_row)

        panel_layout.addWidget(drive_box)

        # Live Status Message
        self.op_status_lbl = QLabel("", self)
        self.op_status_lbl.setWordWrap(True)
        self.op_status_lbl.setOpenExternalLinks(True)
        self.op_status_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        self.op_status_lbl.setStyleSheet(f"color: {T.TEXT_DIM}; font-size: 11px; border: none; background: transparent;")
        panel_layout.addWidget(self.op_status_lbl)

        panel_layout.addStretch()

        # Footer note
        footer_note = QLabel(
            "🔒 Zero-Knowledge: Your vault is encrypted before upload. Google cannot inspect your memories.",
            self
        )
        footer_note.setWordWrap(True)
        footer_note.setStyleSheet(f"color: {T.ORANGE}; font-size: 11px; font-weight: bold; border: none; background: transparent;")
        panel_layout.addWidget(footer_note)

        main_layout.addWidget(frame)

    def _set_status_text(self, text: str, color: str = ""):
        color = color or T.TEXT
        self.op_status_lbl.setText(text)
        self.op_status_lbl.setStyleSheet(f"color: {color}; font-size: 11px; border: none; background: transparent;")

    def _refresh_status(self):
        """Update display with current vault and Google Drive status."""
        fp = gdrive_vault.get_key_fingerprint()
        if fp == "No key generated":
            self.key_status_lbl.setText("○  AES-256 Key not generated yet (created on first backup)")
            self.key_status_lbl.setStyleSheet(T.label_style(dim=True))
        else:
            self.key_status_lbl.setText(f"🔒  AES-256 Key Active (SHA256: {fp})")
            self.key_status_lbl.setStyleSheet(f"color: {T.ACCENT}; font-size: 11px; border: none; background: transparent;")

        status = gdrive_vault.get_sync_status()
        facts_cnt = status.get("total_local_facts", 0)
        self.facts_lbl.setText(f"{facts_cnt} facts stored locally")

        if status.get("connected"):
            email = status.get("email") or "Connected"
            self.drive_status_lbl.setText(f"✔ Connected: {email}")
            self.drive_status_lbl.setStyleSheet(f"color: {T.GREEN}; font-size: 11px; border: none; background: transparent;")
            self.connect_btn.setText("Disconnect")
            self.backup_btn.setEnabled(True)
            self.restore_btn.setEnabled(True)
        else:
            self.drive_status_lbl.setText("○ Google Drive not connected")
            self.drive_status_lbl.setStyleSheet(T.label_style(dim=True))
            self.connect_btn.setText("Sign In with Google")
            self.backup_btn.setEnabled(False)
            self.restore_btn.setEnabled(False)

        cred_path = gdrive_vault.find_credentials_file()
        if cred_path:
            self.creds_info_lbl.setText(f"OAuth Client JSON: {cred_path.name} (shared with Drive / Calendar / Gmail)")
            self.creds_info_lbl.setStyleSheet(T.label_style(dim=True))
        else:
            self.creds_info_lbl.setText(
                "Setup: 1) In Google Cloud Console, enable Google Drive API and create a "
                "Desktop App OAuth Client ID. 2) Download the JSON and click 'Select OAuth JSON…' above."
            )
            self.creds_info_lbl.setStyleSheet(f"color: {T.ORANGE}; font-size: 10px; border: none; background: transparent;")

    def _select_oauth_json(self) -> bool:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Google OAuth Client JSON",
            str(Path.home()),
            "JSON Files (*.json);;All Files (*)",
        )
        if not path:
            return False
        try:
            saved = gdrive_vault.import_credentials_file(path)
            self._set_status_text(f"OAuth credentials saved to {saved.name}. Ready to sign in.", T.GREEN)
            self._refresh_status()
            return True
        except Exception as e:
            self._set_status_text(f"Invalid OAuth JSON: {e}", T.ORANGE)
            return False

    def _toggle_google_connect(self):
        if gdrive_vault.is_connected():
            if gdrive_vault.disconnect():
                self._set_status_text("Google Drive disconnected.", T.TEXT_DIM)
            self._refresh_status()
            return

        if not gdrive_vault.has_credentials_file():
            reply = QMessageBox.information(
                self,
                "Google OAuth Setup Required",
                "No Google OAuth client JSON was found.\n\n"
                "Quick setup:\n"
                "1. Open Google Cloud Console → APIs & Services → Library and enable Google Drive API.\n"
                "2. Go to Credentials → Create Credentials → OAuth client ID → Desktop app.\n"
                "3. Download the JSON file, then select it now (shared with Drive, Calendar, and Gmail).",
                QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel,
            )
            if reply != QMessageBox.StandardButton.Ok or not self._select_oauth_json():
                return

        self._set_status_text("Opening browser for Google authorization...", T.ACCENT)
        self.connect_btn.setEnabled(False)

        def _auth_worker():
            try:
                creds = gdrive_vault.get_drive_credentials(interactive=True)
                if creds and creds.valid:
                    self._signals.finished.emit(True, "Successfully authorized with Google Drive!")
                else:
                    self._signals.finished.emit(False, "Authorization was cancelled or failed.")
            except Exception as e:
                self._signals.finished.emit(False, f"Sign-in error: {e}")

        threading.Thread(target=_auth_worker, daemon=True).start()

    def _backup_to_drive(self):
        self._set_status_text("Encrypting and uploading vault to Google Drive...", T.ACCENT)
        self.backup_btn.setEnabled(False)

        def _backup_worker():
            ok, msg = gdrive_vault.push_to_drive()
            self._signals.finished.emit(ok, msg)

        threading.Thread(target=_backup_worker, daemon=True).start()

    def _restore_from_drive(self):
        self._set_status_text("Downloading and decrypting vault from Google Drive...", T.ACCENT)
        self.restore_btn.setEnabled(False)

        def _restore_worker():
            ok, msg = gdrive_vault.pull_from_drive()
            self._signals.finished.emit(ok, msg)

        threading.Thread(target=_restore_worker, daemon=True).start()

    def _on_operation_finished(self, success: bool, msg: str):
        self.connect_btn.setEnabled(True)
        self.backup_btn.setEnabled(True)
        self.restore_btn.setEnabled(True)
        color = T.GREEN if success else T.ORANGE
        self._set_status_text(msg, color)
        self._refresh_status()
