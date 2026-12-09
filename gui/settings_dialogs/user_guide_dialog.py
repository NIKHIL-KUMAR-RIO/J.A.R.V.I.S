"""User Guide Dialog & Safety Confirmation Protocol for JARVIS.

Matches Screenshots (466), (467), (468) in 'Guide':
- Multi-section user manual with interactive navigation:
  - What JARVIS is for (controls your computer, runs your day, sees & understands)
  - Talking to JARVIS (wake word, typing, ESC / Interrupt button, F4 mute mic)
  - The Setup menu
  - The Controls menu (wake word, sleep now, push-to-talk, talk over it, morning brief, HUD style)
  - Your plan / token allowance meter
  - From your phone (Telegram remote, /screen, /sys)
  - Safety protocol: Two-step confirmation for destructive actions, recycle bin undo
"""

from __future__ import annotations

import os
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QTextBrowser,
    QPushButton, QFrame, QMessageBox
)

from gui.settings_dialogs.theme_bridge import T


def get_guide_html() -> str:
    return f"""
<style>
    body {{ font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; color: {T.TEXT}; font-size: 12px; line-height: 1.5; background: transparent; }}
    h2 {{ color: {T.ACCENT}; font-size: 14px; margin-top: 14px; margin-bottom: 4px; }}
    h3 {{ color: {T.TEXT_MED}; font-size: 12px; margin-top: 10px; margin-bottom: 2px; }}
    p {{ margin-top: 3px; margin-bottom: 6px; }}
    ul {{ margin-top: 3px; margin-bottom: 6px; padding-left: 18px; }}
    li {{ margin-bottom: 3px; }}
    b {{ color: {T.WHITE}; }}
    .tag {{ color: {T.ORANGE}; font-weight: bold; }}
</style>

<h2>📖 User guide: You think it. JARVIS does it.</h2>

<h3>What JARVIS is for</h3>
<p>JARVIS is an assistant you talk to, and it does three things:</p>
<ul>
    <li><b>It controls your computer:</b> apps, windows, settings, files and music.</li>
    <li><b>It runs your day:</b> Moments, your morning brief, reminders and messages, also from your phone.</li>
    <li><b>It sees and understands:</b> your screen, documents, videos and the web.</li>
</ul>
<p>You decide what needs doing; JARVIS takes care of the steps. From your phone it keeps working for you when you are away from the desk.</p>

<h2>Talking to JARVIS</h2>
<ul>
    <li>Say <b>"Hey Jarvis"</b>, then speak normally. It answers out loud, in the language you speak.</li>
    <li>Prefer to type? Write in the <b>COMMAND box</b> at the bottom right. You can drop a file there and ask about it.</li>
    <li><b>ESC</b> or the <b>INTERRUPT</b> button stops it mid-sentence; <b>F4</b> mutes the microphone.</li>
    <li>Try: <i>"open Spotify"</i>, <i>"what's on my screen?"</i>, <i>"remind me at 9 to call the bank"</i>, <i>"summarise the PDF on my desktop"</i>, <i>"what's the weather tomorrow?"</i></li>
</ul>

<h2>The SETUP menu (⚙, top left)</h2>
<ul>
    <li><b>CONNECT YOUR PHONE:</b> link your phone through Telegram. Scan the QR code and you get your own private bot to talk to your assistant from anywhere.</li>
    <li><b>PHONE CONTROL:</b> choose what your phone may do on this computer — run requests, send screen pictures, move files. Everything starts switched off.</li>
    <li><b>REMOTE MODE:</b> keep this computer awake and reachable from your phone, and switch it on or off remotely with a smart plug or Wake-on-LAN.</li>
    <li><b>CUSTOMISE ASSISTANT:</b> the assistant's name, what it calls you, its voice, the language and the colours.</li>
    <li><b>AUDIO & CAMERA:</b> which microphone and speakers it uses.</li>
    <li><b>MEMORY:</b> see and edit what it remembers about you.</li>
    <li><b>PLUGIN MANAGER:</b> switch extra skills on or off.</li>
</ul>

<h2>The CONTROLS menu (next to ⚙)</h2>
<ul>
    <li><b>WAKE WORD:</b> listening for "Hey Jarvis" on or off. <b>CLAP WAKE:</b> lets you clap twice to wake JARVIS alongside "Hey Jarvis". <b>SLEEP NOW</b> pauses listening until you wake it.</li>
    <li><b>PUSH-TO-TALK:</b> the microphone opens only while you hold a key.</li>
    <li><b>TALK OVER IT:</b> start speaking while it talks and it stops to listen. Best with headphones.</li>
    <li><b>MORNING BRIEF:</b> a short spoken briefing when JARVIS starts.</li>
    <li><b>HUD:</b> the orb, animated face, or Living Deck (Mark 58) in the middle of the screen.</li>
    <li><b>FULLSCREEN (F11):</b> fill the screen.</li>
</ul>

<h2>From your phone</h2>
<ul>
    <li>Write to your bot, or send a voice note, as you would talk at the desk.</li>
    <li>With "Let my phone control this computer" on: <b>/screen</b> sends a picture of the screen, <b>/sys</b> its status. Risky steps are confirmed on the phone with buttons.</li>
</ul>

<h2>Safety Protocol</h2>
<ul>
    <li><span class="tag">Two-Step Confirmation:</span> Anything that deletes, sends, pays or switches off asks you first with a button — on screen, or on your phone. Only you can press it.</li>
    <li><b>Recycle Bin:</b> Deleted files go to the trash (the Recycle Bin on Windows), and many steps can be undone by saying "undo".</li>
</ul>
"""


class SafetyConfirmDialog(QDialog):
    """Two-Step Confirmation modal for risky actions."""

    def __init__(self, title: str, description: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setFixedSize(400, 220)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        main_layout = QVBoxLayout(self)
        frame = QFrame(self)
        frame.setObjectName("MainFrame")
        frame.setStyleSheet(f"""
            QFrame#MainFrame {{
                background-color: rgba(0, 8, 14, 250);
                border: 1px solid {T.RED};
                border-radius: 6px;
            }}
        """)
        f_layout = QVBoxLayout(frame)
        f_layout.setContentsMargins(20, 16, 20, 16)

        hdr = QLabel(f"⚠️  {title}", self)
        hdr.setStyleSheet(f"color: {T.RED}; font-size: 13px; font-weight: bold; border: none; background: transparent;")
        f_layout.addWidget(hdr)

        desc_lbl = QLabel(description, self)
        desc_lbl.setWordWrap(True)
        desc_lbl.setStyleSheet(f"color: {T.TEXT}; font-size: 11px; margin-top: 8px; border: none; background: transparent;")
        f_layout.addWidget(desc_lbl)
        f_layout.addStretch()

        btn_row = QHBoxLayout()
        cancel_btn = QPushButton("CANCEL", self)
        cancel_btn.setStyleSheet(T.button_style(width=90))
        cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(cancel_btn)

        confirm_btn = QPushButton("PROCEED", self)
        confirm_btn.setStyleSheet(T.button_style(destructive=True, width=100))
        confirm_btn.clicked.connect(self.accept)
        btn_row.addWidget(confirm_btn)

        f_layout.addLayout(btn_row)
        main_layout.addWidget(frame)


class UserGuideDialog(QDialog):
    """PyQt6 Modal matching Torvis 'USER GUIDE' screen."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("USER GUIDE")
        self.setFixedSize(580, 640)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)

        frame = QFrame(self)
        frame.setObjectName("MainFrame")
        frame.setStyleSheet(T.frame_style())
        f_layout = QVBoxLayout(frame)
        f_layout.setContentsMargins(24, 20, 24, 20)

        # Header
        header = QHBoxLayout()
        title_lbl = QLabel("📖  User guide", self)
        title_lbl.setStyleSheet(T.title_style())
        header.addWidget(title_lbl)
        header.addStretch()

        close_btn = QPushButton("✕", self)
        close_btn.setFixedSize(30, 26)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setStyleSheet(T.close_btn_style())
        close_btn.clicked.connect(self.accept)
        header.addWidget(close_btn)
        f_layout.addLayout(header)

        # Content
        browser = QTextBrowser(self)
        browser.setHtml(get_guide_html())
        browser.setStyleSheet(f"""
            QTextBrowser {{
                background-color: transparent;
                border: 1px solid {T.BORDER};
                border-radius: 4px;
                padding: 10px;
            }}
            {T.scrollbar_style()}
        """)
        f_layout.addWidget(browser)

        # Bottom close
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        done_btn = QPushButton("CLOSE", self)
        done_btn.setStyleSheet(T.button_style(width=90))
        done_btn.clicked.connect(self.accept)
        btn_row.addWidget(done_btn)
        f_layout.addLayout(btn_row)

        main_layout.addWidget(frame)
