"""Connect Your Phone Dialog for JARVIS.

Matches Screenshot 2 (media_1795803397437_39746572.png):
- Title: "Connect your phone" with box [ ✕ ] close button
- Subtitle: "Connected to @<bot_name> — owner: <user_name>."
- Instruction: "To open it on your phone, scan this code."
- Live QR Code generated using the `qrcode` library pointing to the Telegram bot deep link
- "Your requests already work. Screen pictures and files start off — choose what else the phone may do on this computer:"
- "[ Phone control ]" button navigating to PhoneControlDialog
- "[ Connect again ]" button to re-poll and refresh bot credentials
- Security guidance: Two-Step Verification reminder
- "[ Disconnect this phone ]" button to revoke pairing immediately
"""

from __future__ import annotations

import io
import json
import threading
from pathlib import Path
from typing import Any

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QMessageBox, QApplication, QWidget
)

from gui.settings_dialogs.theme_bridge import T
from gui.theme import C


def generate_qr_pixmap(data: str, size: int = 180) -> QPixmap:
    """Generate high-contrast QR code QPixmap from data string."""
    try:
        import qrcode
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=6,
            border=2,
        )
        qr.add_data(data)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        buf.seek(0)
        qimg = QImage.fromData(buf.getvalue(), "PNG")
        pix = QPixmap.fromImage(qimg)
        return pix.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    except Exception:
        # Fallback empty pixmap
        pix = QPixmap(size, size)
        pix.fill(Qt.GlobalColor.white)
        return pix


class ConnectYourPhoneDialog(QDialog):
    """PyQt6 Modal matching Torvis 'Connect your phone' screen."""

    def __init__(self, parent=None, config_path: Path | None = None):
        super().__init__(parent)
        self.setWindowTitle("CONNECT YOUR PHONE")
        self.setFixedSize(480, 560)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.config_path = config_path or Path("config") / "api_keys.json"

        self.bot_username = ""
        self.owner_name = "Sir"
        self.bot_token = ""
        self.bot_link = "https://t.me/jarvis_assistant_bot"

        self._load_bot_details()
        self._init_ui()

    def _load_bot_details(self):
        try:
            from memory.config_manager import load_api_keys
            cfg = load_api_keys()
            self.owner_name = cfg.get("user_name", "Sir") or "Sir"
            tg_cfg = cfg.get("plugin_config", {}).get("telegram_remote", {})
            self.bot_token = tg_cfg.get("bot_token", "").strip()
            self.bot_username = tg_cfg.get("bot_username", "").strip()

            if not self.bot_username and self.bot_token:
                # Try to parse or fetch bot username
                self._fetch_bot_username_background()
            elif self.bot_username:
                self.bot_link = f"https://t.me/{self.bot_username}"
            else:
                self.bot_username = "jarvis_telegram_bot"
                self.bot_link = f"https://t.me/{self.bot_username}"
        except Exception:
            self.bot_username = "jarvis_telegram_bot"
            self.bot_link = f"https://t.me/{self.bot_username}"

    def _fetch_bot_username_background(self):
        def _fetch():
            if not self.bot_token:
                return
            try:
                import requests
                r = requests.get(f"https://api.telegram.org/bot{self.bot_token}/getMe", timeout=5)
                if r.status_code == 200:
                    d = r.json()
                    if d.get("ok"):
                        uname = d["result"].get("username", "")
                        if uname:
                            self.bot_username = uname
                            self.bot_link = f"https://t.me/{uname}"
                            try:
                                from memory.config_manager import update_plugin_config
                                update_plugin_config("telegram_remote", bot_username=uname)
                            except Exception:
                                pass
                            if hasattr(self, "_update_qr_display"):
                                QApplication.instance().postEvent(self, None)
            except Exception:
                pass
        threading.Thread(target=_fetch, daemon=True).start()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)

        frame = QFrame(self)
        frame.setObjectName("MainFrame")
        frame.setStyleSheet(T.frame_style())
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(10)

        # Header
        header = QHBoxLayout()
        title_lbl = QLabel("Connect your phone", self)
        title_lbl.setStyleSheet(T.title_style())
        header.addWidget(title_lbl)
        header.addStretch()

        close_btn = QPushButton("✕", self)
        close_btn.setFixedSize(30, 26)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setStyleSheet(T.close_btn_style())
        close_btn.clicked.connect(self.reject)
        header.addWidget(close_btn)
        lay.addLayout(header)

        # Subtitle: Connected to @bot — owner: user
        b_name = f"@{self.bot_username}" if self.bot_username else "@jarvis_bot"
        self.status_lbl = QLabel(f"Connected to {b_name} — owner: {self.owner_name}.", self)
        self.status_lbl.setStyleSheet(f"color: {T.ACCENT}; font-size: 11px; border: none; background: transparent;")
        lay.addWidget(self.status_lbl)

        # Instruction
        inst_lbl = QLabel("To open it on your phone, scan this code.", self)
        inst_lbl.setStyleSheet(T.label_style(dim=True))
        lay.addWidget(inst_lbl)

        # QR Code Container
        qr_container = QHBoxLayout()
        qr_container.addStretch()

        self.qr_label = QLabel(self)
        self.qr_label.setFixedSize(184, 184)
        self.qr_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.qr_label.setStyleSheet("background-color: #ffffff; border-radius: 8px; padding: 4px; border: none;")
        self.qr_label.setPixmap(generate_qr_pixmap(self.bot_link, 176))
        qr_container.addWidget(self.qr_label)

        qr_container.addStretch()
        lay.addLayout(qr_container)

        # Lower section: "Your requests already work..." + Phone Control Button
        ctrl_row = QHBoxLayout()
        ctrl_row.setSpacing(12)

        desc_lbl = QLabel(
            "Your requests already work. Screen pictures and files start off — choose what else the phone may do on this computer:",
            self
        )
        desc_lbl.setWordWrap(True)
        desc_lbl.setStyleSheet(T.label_style(dim=True))
        ctrl_row.addWidget(desc_lbl, 1)

        phone_ctrl_btn = QPushButton("Phone control", self)
        phone_ctrl_btn.setStyleSheet(T.button_style(width=110))
        phone_ctrl_btn.clicked.connect(self._open_phone_control)
        ctrl_row.addWidget(phone_ctrl_btn)
        lay.addLayout(ctrl_row)

        # Button: Connect again
        again_row = QHBoxLayout()
        connect_again_btn = QPushButton("Connect again", self)
        connect_again_btn.setStyleSheet(T.button_style(width=120))
        connect_again_btn.clicked.connect(self._connect_again)
        again_row.addWidget(connect_again_btn)
        again_row.addStretch()
        lay.addLayout(again_row)

        lay.addSpacing(6)

        # Security note
        sec_lbl1 = QLabel(
            "Your phone can control this computer, so keep your Telegram account safe: in Telegram, Settings → Privacy and Security → Two-Step Verification — turn it on.",
            self
        )
        sec_lbl1.setWordWrap(True)
        sec_lbl1.setStyleSheet(f"color: {T.TEXT_DIM}; font-size: 10px; border: none; background: transparent;")
        lay.addWidget(sec_lbl1)

        sec_lbl2 = QLabel(
            "If your phone or your Telegram account is ever lost or stolen, press \"Disconnect this phone\" here at once.",
            self
        )
        sec_lbl2.setWordWrap(True)
        sec_lbl2.setStyleSheet(f"color: {T.TEXT_DIM}; font-size: 10px; border: none; background: transparent;")
        lay.addWidget(sec_lbl2)

        lay.addStretch()

        # Bottom row with Disconnect this phone button
        disc_row = QHBoxLayout()
        disc_row.addStretch()

        disc_btn = QPushButton("Disconnect this phone", self)
        disc_btn.setStyleSheet(T.button_style(destructive=True, width=160))
        disc_btn.clicked.connect(self._disconnect_phone)
        disc_row.addWidget(disc_btn)
        lay.addLayout(disc_row)

        main_layout.addWidget(frame)

    def _style_button(self, btn: QPushButton, width: int | None = None, is_danger: bool = False):
        btn.setStyleSheet(T.button_style(destructive=is_danger, width=width))

    def _open_phone_control(self):
        from gui.settings_dialogs.remote_mode_dialog import PhoneControlDialog
        dlg = PhoneControlDialog(parent=self)
        dlg.exec()

    def _connect_again(self):
        self._load_bot_details()
        self.qr_label.setPixmap(generate_qr_pixmap(self.bot_link, 176))
        b_name = f"@{self.bot_username}" if self.bot_username else "@jarvis_bot"
        self.status_lbl.setText(f"Connected to {b_name} — owner: {self.owner_name}.")
        QMessageBox.information(
            self, "Connect Again",
            f"Telegram bot link refreshed:\n\n{self.bot_link}\n\nScan the QR code on your phone to open your JARVIS bot."
        )

    def _disconnect_phone(self):
        reply = QMessageBox.question(
            self, "Disconnect Phone",
            "Are you sure you want to disconnect this phone?\n\n"
            "This will clear all authorized chat IDs and prevent Telegram commands from controlling this PC until re-linked.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            try:
                from memory.config_manager import update_plugin_config
                update_plugin_config("telegram_remote", allowed_chat_ids="", enabled=False)
                self.status_lbl.setText("Phone disconnected. No mobile devices authorized.")
                self.status_lbl.setStyleSheet(f"color: {T.ORANGE}; font-size: 11px; border: none;")
                QMessageBox.information(self, "Disconnected", "Phone disconnected successfully.")
            except Exception as e:
                QMessageBox.warning(self, "Error", f"Failed to disconnect: {e}")
