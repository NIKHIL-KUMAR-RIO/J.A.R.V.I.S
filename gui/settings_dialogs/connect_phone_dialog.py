"""Connect Your Phone Dialog for JARVIS (Telegram remote bot setup & pairing).

Inline multi-page flow inside one framed dialog (no cloud bot server):
  Page 0 — Intro / Disconnected ("Connect your phone" → "Set up my own bot")
  Page 1 — Paste @BotFather token ("Paste the token here" → "Connect")
  Page 2 — Connected / Pair via QR or code / Phone control / Disconnect
  Page 3 — Inline disconnect confirm ("Disconnect the phone now" → Back / Disconnect now)
"""

from __future__ import annotations

import io
import secrets
import threading
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QStackedWidget, QVBoxLayout, QWidget,
)

from gui.settings_dialogs.theme_bridge import T

_PAIR_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def generate_qr_pixmap(data: str, size: int = 172) -> QPixmap:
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
        return pix.scaled(
            size,
            size,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
    except Exception:
        pix = QPixmap(size, size)
        pix.fill(Qt.GlobalColor.white)
        return pix


def _parse_chat_ids(raw: str) -> list[str]:
    out: list[str] = []
    for part in str(raw or "").replace(";", ",").split(","):
        s = part.strip()
        if s:
            out.append(s)
    return out


def _new_pair_code() -> str:
    return "".join(secrets.choice(_PAIR_ALPHABET) for _ in range(6))


def _scrub_token(text: str, token: str) -> str:
    s = str(text)
    if token:
        s = s.replace(token, "<token>")
        if ":" in token:
            head, _, tail = token.partition(":")
            if len(tail) > 6:
                s = s.replace(tail, "<token>")
            if len(head) > 4:
                s = s.replace(head, "<botid>")
    return s


class ConnectYourPhoneDialog(QDialog):
    """Connect / disconnect the user's private Telegram bot for remote control."""

    _connect_result = pyqtSignal(bool, str, str)   # ok, username_or_err, token
    _username_loaded = pyqtSignal(str)             # bot_username

    _PAGE_INTRO = 0
    _PAGE_SETUP = 1
    _PAGE_CONNECTED = 2
    _PAGE_DISCONNECT = 3

    def __init__(self, parent=None, config_path: Path | None = None):
        super().__init__(parent)
        self.setWindowTitle("CONNECT YOUR PHONE")
        self.setFixedSize(490, 585)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        from gui.theme import CONFIG_DIR
        self.config_path = config_path or (CONFIG_DIR / "api_keys.json")

        self.owner_name = "Sir"
        self.assistant_name = "JARVIS"
        self.bot_token = ""
        self.bot_username = ""
        self.pairing_code = ""
        self.allowed_chat_ids: list[str] = []
        self.bot_link = ""

        self._connect_result.connect(self._on_connect_finished)
        self._username_loaded.connect(self._on_username_loaded)

        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(2000)
        self._poll_timer.timeout.connect(self._refresh_connected_status)

        self._init_ui()
        self._load_state(show_disconnect_notice=False)

    # ── UI Construction ──────────────────────────────────────────────────────

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)

        frame = QFrame(self)
        frame.setObjectName("MainFrame")
        frame.setStyleSheet(T.frame_style())
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(10)

        # Shared Header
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

        self.stack = QStackedWidget(self)
        self.stack.addWidget(self._build_page_intro())
        self.stack.addWidget(self._build_page_setup())
        self.stack.addWidget(self._build_page_connected())
        self.stack.addWidget(self._build_page_disconnect())
        lay.addWidget(self.stack, 1)

        main_layout.addWidget(frame)

    def _build_page_intro(self) -> QWidget:
        page = QWidget(self)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(12)

        p1 = QLabel(
            "You use your own private Telegram bot. Only chats you approve can "
            "talk to it — and it listens on this computer whenever the Telegram "
            "bridge is active.",
            page,
        )
        p1.setWordWrap(True)
        p1.setStyleSheet(T.label_style())
        lay.addWidget(p1)

        p2 = QLabel("You need Telegram on your phone.", page)
        p2.setStyleSheet(T.label_style(dim=True))
        lay.addWidget(p2)

        p3 = QLabel(
            "Connecting lets you talk to your assistant through your own bot, "
            "and ask it to do things on this computer. Screen pictures, webcam "
            "and files each have their own switch in Phone control, off at first. "
            "Risky steps still require confirmation at the computer.",
            page,
        )
        p3.setWordWrap(True)
        p3.setStyleSheet(T.label_style(dim=True))
        lay.addWidget(p3)

        lay.addSpacing(8)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        setup_btn = QPushButton("Set up my own bot", page)
        setup_btn.setStyleSheet(T.button_style(highlight=True, width=190))
        setup_btn.clicked.connect(self._go_setup)
        btn_row.addWidget(setup_btn)
        lay.addLayout(btn_row)

        lay.addStretch()

        self.intro_notice_lbl = QLabel("", page)
        self.intro_notice_lbl.setWordWrap(True)
        self.intro_notice_lbl.setStyleSheet(
            f"color: {T.ORANGE}; font-size: 11px; border: none; background: transparent;"
        )
        self.intro_notice_lbl.hide()
        lay.addWidget(self.intro_notice_lbl)
        return page

    def _build_page_setup(self) -> QWidget:
        page = QWidget(self)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(12)

        intro = QLabel(
            "Create your own bot in Telegram using @BotFather. It takes about a minute.",
            page,
        )
        intro.setWordWrap(True)
        intro.setStyleSheet(T.label_style(dim=True))
        lay.addWidget(intro)

        steps = QLabel(
            "<b>1. In Telegram, open @BotFather and send /newbot.</b><br>"
            "<b>2. Choose a name for your bot, then a username that ends in \"bot\".</b><br>"
            "3. BotFather replies with a token (it looks like 123456789:AAH...). "
            "Copy it and paste it below.",
            page,
        )
        steps.setWordWrap(True)
        steps.setStyleSheet(
            f"color: {T.TEXT}; font-size: 12px; line-height: 1.45; border: none; background: transparent;"
        )
        lay.addWidget(steps)

        self.token_input = QLineEdit(page)
        self.token_input.setPlaceholderText("Paste the token here")
        self.token_input.setFixedHeight(36)
        self.token_input.setStyleSheet(T.input_style())
        self.token_input.returnPressed.connect(self._start_connect)
        lay.addWidget(self.token_input)

        self.setup_status_lbl = QLabel("", page)
        self.setup_status_lbl.setWordWrap(True)
        self.setup_status_lbl.setStyleSheet(
            f"color: {T.ORANGE}; font-size: 11px; border: none; background: transparent;"
        )
        self.setup_status_lbl.hide()
        lay.addWidget(self.setup_status_lbl)

        lay.addStretch()

        row = QHBoxLayout()
        self.setup_back_btn = QPushButton("Back", page)
        self.setup_back_btn.setStyleSheet(T.button_style(width=90))
        self.setup_back_btn.clicked.connect(lambda: self.stack.setCurrentIndex(self._PAGE_INTRO))
        row.addWidget(self.setup_back_btn)

        row.addStretch()

        self.setup_connect_btn = QPushButton("Connect", page)
        self.setup_connect_btn.setStyleSheet(T.button_style(highlight=True, width=120))
        self.setup_connect_btn.clicked.connect(self._start_connect)
        row.addWidget(self.setup_connect_btn)
        lay.addLayout(row)
        return page

    def _build_page_connected(self) -> QWidget:
        page = QWidget(self)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(8)

        self.conn_sub_lbl = QLabel("", page)
        self.conn_sub_lbl.setStyleSheet(
            f"color: {T.ACCENT}; font-size: 11px; border: none; background: transparent;"
        )
        lay.addWidget(self.conn_sub_lbl)

        self.conn_state_lbl = QLabel("", page)
        self.conn_state_lbl.setWordWrap(True)
        self.conn_state_lbl.setStyleSheet(T.label_style(dim=True))
        lay.addWidget(self.conn_state_lbl)

        qr_row = QHBoxLayout()
        qr_row.addStretch()
        self.qr_label = QLabel(page)
        self.qr_label.setFixedSize(174, 174)
        self.qr_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.qr_label.setStyleSheet(
            "background-color: #ffffff; border-radius: 8px; padding: 4px; border: none;"
        )
        qr_row.addWidget(self.qr_label)
        qr_row.addStretch()
        lay.addLayout(qr_row)

        self.pair_hint_lbl = QLabel("", page)
        self.pair_hint_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.pair_hint_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.pair_hint_lbl.setStyleSheet(
            f"color: {T.ACCENT}; font-size: 11px; font-weight: bold; border: none; background: transparent;"
        )
        self.pair_hint_lbl.hide()
        lay.addWidget(self.pair_hint_lbl)

        ctrl_row = QHBoxLayout()
        ctrl_row.setSpacing(10)
        desc_lbl = QLabel(
            "Screen pictures, webcam and files start off — choose what else the "
            "phone may do on this computer:",
            page,
        )
        desc_lbl.setWordWrap(True)
        desc_lbl.setStyleSheet(T.label_style(dim=True))
        ctrl_row.addWidget(desc_lbl, 1)

        phone_ctrl_btn = QPushButton("Phone control", page)
        phone_ctrl_btn.setStyleSheet(T.button_style(width=115))
        phone_ctrl_btn.clicked.connect(self._open_phone_control)
        ctrl_row.addWidget(phone_ctrl_btn)
        lay.addLayout(ctrl_row)

        again_row = QHBoxLayout()
        self.connect_again_btn = QPushButton("Connect again", page)
        self.connect_again_btn.setStyleSheet(T.button_style(width=125))
        self.connect_again_btn.clicked.connect(self._connect_again)
        again_row.addWidget(self.connect_again_btn)
        again_row.addStretch()
        lay.addLayout(again_row)

        sec1 = QLabel(
            "Keep your Telegram account safe: in Telegram, Settings → Privacy and "
            "Security → Two-Step Verification — turn it on.",
            page,
        )
        sec1.setWordWrap(True)
        sec1.setStyleSheet(f"color: {T.TEXT_DIM}; font-size: 10px; border: none; background: transparent;")
        lay.addWidget(sec1)

        lay.addStretch()

        disc_row = QHBoxLayout()
        disc_row.addStretch()
        disc_btn = QPushButton("Disconnect this phone", page)
        disc_btn.setStyleSheet(T.button_style(destructive=True, width=170))
        disc_btn.clicked.connect(lambda: self.stack.setCurrentIndex(self._PAGE_DISCONNECT))
        disc_row.addWidget(disc_btn)
        lay.addLayout(disc_row)
        return page

    def _build_page_disconnect(self) -> QWidget:
        page = QWidget(self)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(10)

        warn_lbl = QLabel("Disconnect the phone now", page)
        warn_lbl.setStyleSheet(
            f"color: {T.ORANGE}; font-size: 14px; font-weight: bold; border: none; background: transparent;"
        )
        lay.addWidget(warn_lbl)

        body_lbl = QLabel(
            "For a phone or a Telegram account that is lost or stolen. At once:\n"
            "· this computer stops taking requests and screenshots from the phone,\n"
            "· your bot stops answering here,\n"
            "· this computer forgets the phone.\n"
            "You can connect a phone again later.",
            page,
        )
        body_lbl.setWordWrap(True)
        body_lbl.setStyleSheet(
            f"color: {T.TEXT}; font-size: 12px; line-height: 1.5; border: none; background: transparent;"
        )
        lay.addWidget(body_lbl)

        lay.addStretch()

        row = QHBoxLayout()
        back_btn = QPushButton("Back", page)
        back_btn.setStyleSheet(T.button_style(width=90))
        back_btn.clicked.connect(lambda: self.stack.setCurrentIndex(self._PAGE_CONNECTED))
        row.addWidget(back_btn)

        row.addStretch()

        now_btn = QPushButton("Disconnect now", page)
        now_btn.setStyleSheet(T.button_style(destructive=True, width=150))
        now_btn.clicked.connect(self._perform_disconnect)
        row.addWidget(now_btn)
        lay.addLayout(row)
        return page

    # ── State & Actions ──────────────────────────────────────────────────────

    def _load_state(self, show_disconnect_notice: bool = False):
        try:
            from memory.config_manager import get_plugin_config, load_api_keys
            cfg = load_api_keys()
            self.owner_name = str(cfg.get("user_name") or "Sir")
            self.assistant_name = str(cfg.get("assistant_name") or "JARVIS")
            tg_cfg = get_plugin_config("telegram_remote")
        except Exception:
            tg_cfg = {}

        self.bot_token = "".join(str(tg_cfg.get("bot_token") or "").split())
        self.bot_username = str(tg_cfg.get("bot_username") or "").strip().lstrip("@")
        self.pairing_code = str(tg_cfg.get("pairing_code") or "").strip()
        self.allowed_chat_ids = _parse_chat_ids(tg_cfg.get("allowed_chat_ids", ""))

        if show_disconnect_notice:
            self.intro_notice_lbl.setText(
                "Disconnected. The phone can no longer reach this computer, "
                "and your bot no longer answers."
            )
            self.intro_notice_lbl.show()
        else:
            self.intro_notice_lbl.hide()

        if self.bot_token:
            self._update_connected_view()
            self.stack.setCurrentIndex(self._PAGE_CONNECTED)
            self._poll_timer.start()
            if not self.bot_username:
                self._fetch_username_bg(self.bot_token)
        else:
            self._poll_timer.stop()
            self.stack.setCurrentIndex(self._PAGE_INTRO)

    def _go_setup(self):
        self.setup_status_lbl.hide()
        self.token_input.setEnabled(True)
        self.setup_connect_btn.setEnabled(True)
        self.setup_back_btn.setEnabled(True)
        self.stack.setCurrentIndex(self._PAGE_SETUP)
        self.token_input.setFocus()

    def _fetch_username_bg(self, token: str):
        def _work():
            try:
                import requests
                r = requests.get(f"https://api.telegram.org/bot{token}/getMe", timeout=6)
                data = r.json()
                if data.get("ok"):
                    uname = str((data.get("result") or {}).get("username") or "").strip()
                    if uname:
                        self._username_loaded.emit(uname)
            except Exception:
                pass
        threading.Thread(target=_work, daemon=True).start()

    def _on_username_loaded(self, uname: str):
        self.bot_username = uname.lstrip("@")
        try:
            from memory.config_manager import save_plugin_config
            save_plugin_config("telegram_remote", {"bot_username": self.bot_username})
        except Exception:
            pass
        self._update_connected_view()

    def _start_connect(self):
        token = "".join((self.token_input.text() or "").split())
        if not token or ":" not in token:
            self.setup_status_lbl.setText(
                "Please paste a valid @BotFather token (it looks like 123456789:AAH...)."
            )
            self.setup_status_lbl.show()
            return

        self.setup_status_lbl.setStyleSheet(
            f"color: {T.ACCENT}; font-size: 11px; border: none; background: transparent;"
        )
        self.setup_status_lbl.setText("Connecting to Telegram and starting bot...")
        self.setup_status_lbl.show()
        self.token_input.setEnabled(False)
        self.setup_connect_btn.setEnabled(False)
        self.setup_back_btn.setEnabled(False)

        def _verify():
            try:
                import requests
                r = requests.get(f"https://api.telegram.org/bot{token}/getMe", timeout=12)
                data = r.json()
                if not data.get("ok"):
                    desc = data.get("description") or "Telegram rejected the token."
                    self._connect_result.emit(False, str(desc), token)
                    return
                uname = str((data.get("result") or {}).get("username") or "bot").strip()
                self._connect_result.emit(True, uname, token)
            except Exception as e:
                self._connect_result.emit(False, f"Could not reach Telegram: {_scrub_token(str(e), token)}", token)

        threading.Thread(target=_verify, daemon=True).start()

    def _on_connect_finished(self, ok: bool, detail: str, token: str):
        self.token_input.setEnabled(True)
        self.setup_connect_btn.setEnabled(True)
        self.setup_back_btn.setEnabled(True)

        if not ok:
            self.setup_status_lbl.setStyleSheet(
                f"color: {T.ORANGE}; font-size: 11px; border: none; background: transparent;"
            )
            self.setup_status_lbl.setText(detail)
            self.setup_status_lbl.show()
            return

        uname = detail.lstrip("@")
        self.bot_token = token
        self.bot_username = uname
        try:
            from memory.config_manager import get_plugin_config, save_plugin_config
            cur = get_plugin_config("telegram_remote")
            ids = _parse_chat_ids(cur.get("allowed_chat_ids", ""))
            code = str(cur.get("pairing_code") or "").strip()
            if not ids and not code:
                code = _new_pair_code()
            self.allowed_chat_ids = ids
            self.pairing_code = code
            save_plugin_config("telegram_remote", {
                "bot_token": token,
                "bot_username": uname,
                "pairing_code": code,
                "start_on_launch": True,
            })
        except Exception as e:
            self.setup_status_lbl.setStyleSheet(
                f"color: {T.ORANGE}; font-size: 11px; border: none; background: transparent;"
            )
            self.setup_status_lbl.setText(f"Could not save settings: {e}")
            self.setup_status_lbl.show()
            return

        self.setup_status_lbl.hide()
        self.intro_notice_lbl.hide()
        self._start_bridge_bg()
        self._update_connected_view()
        self.stack.setCurrentIndex(self._PAGE_CONNECTED)
        self._poll_timer.start()

    def _start_bridge_bg(self):
        def _boot():
            try:
                from plugins import telegram_remote
                if telegram_remote.is_running():
                    telegram_remote.run({"action": "pair"})
                else:
                    telegram_remote.run({"action": "start"})
            except Exception:
                pass
        threading.Thread(target=_boot, daemon=True).start()

    def _update_connected_view(self):
        b_name = f"@{self.bot_username}" if self.bot_username else "your bot"
        self.conn_sub_lbl.setText(f"Connected to {b_name} — owner: {self.owner_name}.")

        if self.allowed_chat_ids:
            self.bot_link = (
                f"https://t.me/{self.bot_username}"
                if self.bot_username else "https://t.me"
            )
            self.conn_state_lbl.setText(
                f"Phone linked ({len(self.allowed_chat_ids)} approved chat). "
                "Open the bot on your phone using this QR code."
            )
            self.pair_hint_lbl.hide()
        else:
            if not self.pairing_code and self.bot_token:
                self.pairing_code = _new_pair_code()
                try:
                    from memory.config_manager import save_plugin_config
                    save_plugin_config("telegram_remote", {"pairing_code": self.pairing_code})
                except Exception:
                    pass
            if self.bot_username and self.pairing_code:
                self.bot_link = f"https://t.me/{self.bot_username}?start={self.pairing_code}"
            elif self.bot_username:
                self.bot_link = f"https://t.me/{self.bot_username}"
            else:
                self.bot_link = "https://t.me"
            self.conn_state_lbl.setText(
                "To connect and approve your phone, scan this code and tap START in Telegram "
                "(or send the pairing code below to your bot)."
            )
            if self.pairing_code:
                self.pair_hint_lbl.setText(f"One-time pairing code:  {self.pairing_code}")
                self.pair_hint_lbl.show()
            else:
                self.pair_hint_lbl.hide()

        self.qr_label.setPixmap(generate_qr_pixmap(self.bot_link, 166))

    def _refresh_connected_status(self):
        if self.stack.currentIndex() != self._PAGE_CONNECTED:
            return
        try:
            from memory.config_manager import get_plugin_config
            tg_cfg = get_plugin_config("telegram_remote")
            ids = _parse_chat_ids(tg_cfg.get("allowed_chat_ids", ""))
            code = str(tg_cfg.get("pairing_code") or "").strip()
            if ids != self.allowed_chat_ids or code != self.pairing_code:
                self.allowed_chat_ids = ids
                self.pairing_code = code
                self._update_connected_view()
        except Exception:
            pass

    def _open_phone_control(self):
        from gui.settings_dialogs.remote_mode_dialog import PhoneControlDialog
        dlg = PhoneControlDialog(parent=self)
        dlg.exec()

    def _connect_again(self):
        try:
            from memory.config_manager import save_plugin_config
            new_code = _new_pair_code()
            self.pairing_code = new_code
            save_plugin_config("telegram_remote", {
                "pairing_code": new_code,
                "start_on_launch": True,
            })
        except Exception:
            pass
        if self.bot_token:
            self._fetch_username_bg(self.bot_token)
            self._start_bridge_bg()
        self._update_connected_view()

    def _perform_disconnect(self):
        self._poll_timer.stop()
        try:
            from plugins import telegram_remote
            telegram_remote.run({"action": "panic"})
        except Exception:
            pass
        try:
            from memory.config_manager import save_plugin_config
            save_plugin_config("telegram_remote", {
                "bot_token": "",
                "bot_username": "",
                "pairing_code": "",
                "allowed_chat_ids": "",
                "start_on_launch": False,
            })
        except Exception:
            pass
        self.bot_token = ""
        self.bot_username = ""
        self.pairing_code = ""
        self.allowed_chat_ids = []
        self.token_input.clear()
        self._load_state(show_disconnect_notice=True)

    def done(self, result):
        self._poll_timer.stop()
        super().done(result)

    def closeEvent(self, event):
        self._poll_timer.stop()
        super().closeEvent(event)
