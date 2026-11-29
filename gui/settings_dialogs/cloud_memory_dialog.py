"""Cloud Memory Status Dialog & Sync Protocol for JARVIS.

Matches Screenshot (473) in 'cloud memory':
- Cloud memory modal explaining encrypted sync
- "Refresh" button to re-check memory sync status
- Local encryption key generation & vault verification
"""

from __future__ import annotations

import os
import json
import hashlib
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QFrame, QMessageBox
)

from gui.settings_dialogs.theme_bridge import T


def get_vault_key_status() -> tuple[bool, str]:
    """Check if local cloud memory encryption key is generated."""
    key_file = Path("memory") / "cloud_vault.key"
    if key_file.exists() and key_file.stat().st_size > 16:
        # Compute short key fingerprint
        h = hashlib.sha256(key_file.read_bytes()).hexdigest()[:8]
        return True, f"Key active: SHA256:{h}"
    return False, "No key generated yet"


def generate_local_vault_key() -> str:
    """Generate local 256-bit encryption key for cloud memory."""
    key_file = Path("memory") / "cloud_vault.key"
    key_file.parent.mkdir(parents=True, exist_ok=True)
    random_bytes = os.urandom(32)
    key_file.write_bytes(random_bytes)
    h = hashlib.sha256(random_bytes).hexdigest()[:8]
    return f"Key active: SHA256:{h}"


class CloudMemoryDialog(QDialog):
    """PyQt6 Modal matching Torvis 'Cloud memory' screen."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Cloud memory")
        self.setFixedSize(500, 320)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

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
        title_lbl = QLabel("☁  Cloud memory", self)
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

        # Body text
        body = QLabel(
            "Your cloud memory lets the assistant answer on your phone while this computer is "
            "off — with the same memory and the same conversation. It is stored encrypted; "
            "the key is made on this computer.", self
        )
        body.setWordWrap(True)
        body.setStyleSheet(f"color: {T.TEXT}; font-size: 12px; line-height: 1.4; border: none; background: transparent;")
        panel_layout.addWidget(body)

        # Key status row
        status_row = QHBoxLayout()
        self.key_status_lbl = QLabel("Checking encryption status...", self)
        self.key_status_lbl.setStyleSheet(T.label_style(dim=True))
        status_row.addWidget(self.key_status_lbl, 1)

        self.refresh_btn = QPushButton("Refresh", self)
        self.refresh_btn.setStyleSheet(T.button_style(width=80))
        self.refresh_btn.clicked.connect(self._refresh_status)
        status_row.addWidget(self.refresh_btn)
        panel_layout.addLayout(status_row)

        panel_layout.addStretch()

        # Footer warning note
        footer_note = QLabel(
            "The cloud memory keeps answering your phone with your saved journal and routines "
            "even while this computer is off.", self
        )
        footer_note.setWordWrap(True)
        footer_note.setStyleSheet(f"color: {T.ORANGE}; font-size: 11px; font-weight: bold; border: none; background: transparent;")
        panel_layout.addWidget(footer_note)

        main_layout.addWidget(frame)

    def _refresh_status(self):
        has_key, desc = get_vault_key_status()
        if not has_key:
            desc = generate_local_vault_key()
        self.key_status_lbl.setText(f"🔒  {desc}")
        self.key_status_lbl.setStyleSheet(f"color: {T.ACCENT}; font-size: 11px; border: none; background: transparent;")
