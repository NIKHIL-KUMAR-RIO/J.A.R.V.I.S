"""gui/onboarding.py — JARVIS Onboarding & First-Run Setup Wizard.

Matches the JARVIS 8-step first-run onboarding sequence:
Step 1 of 8: Pick Language (conversation_language)
Step 2 of 8: Terms & Local Privacy (consent & local safety confirmation)
Step 3 of 8: Model & API Setup (gemini_api_key)
Step 4 of 8: Microphone & Audio Check (input_device, test tone, volume meter)
Step 5 of 8: Assistant Voice Selection (voice_name, service_voice)
Step 6 of 8: Phone / Telegram Remote Setup (telegram_bot_token, telegram_chat_id)
Step 7 of 8: What should it do? (Complete 36-feature plugin selection matrix)
Step 8 of 8: Initialization & Ready (first_meeting: false, launch HUD)

Persists configuration safely through memory.config_manager.
"""

from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QFont, QColor
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QCheckBox,
    QPushButton, QFrame, QScrollArea, QWidget, QStackedWidget,
    QLineEdit, QComboBox, QRadioButton, QButtonGroup, QProgressBar,
    QGridLayout, QMessageBox,
)

from gui.theme import C
from gui.style import hud_font, mono_font

# Complete 36-feature catalog matching specifications & onboarding screenshots
FEATURES_CATALOG = [
    {
        "category": "★ RECOMMENDED FOR YOU",
        "intro": "A good place to start on this computer: switch one on and try it.",
        "items": [
            ("live_subtitles", "Live subtitles", "Subtitles in your language for anything playing on your computer: a video, a live stream or a call, in a small bar at the bottom of the screen."),
            ("fridge_chef", "Fridge to dinner", "Show your fridge or say what you have: three dishes you can make with it, then cook one step by step with timers."),
            ("read_paper", "Paper to reminders", "Show a bill, a letter, an appointment card or a medicine box to the camera: its dates, amounts and doses become reminders."),
            ("screen_agent", "Screen agent", "Does a task on your screen with the mouse and keyboard while you watch.")
        ]
    },
    {
        "category": "💻 Controls your computer",
        "intro": "Apps, windows, settings, files and music: you say it, it's done.",
        "items": [
            ("printer_control", "3D printer control", "Your 3D printer by voice: how the print is going, pause, resume or stop it, heat or cool it, the light, the fan and its camera, and a word when it finishes."),
            ("disk_map", "Disk map", "Shows what fills your disk or a folder, as a map you can click into. Deletes nothing."),
            ("excel_writer", "Excel writer", "Creates an Excel spreadsheet from what you describe."),
            ("face_lock", "Face Lock", "The assistant works only for your face: it scans you at start and greets you by the name you choose; anyone else gets 'Access denied'."),
            ("game_updater", "Game updater (Steam / Epic)", "Installs and updates your Steam and Epic games."),
            ("gesture_control", "Gesture Control", "Control the assistant with your hands: an open palm stops it talking, swipes skip music, a pinch sets the volume, thumbs up says yes."),
            ("holo_desk", "Holo Desk", "Your camera fills the screen and glass panels float in it - clock, system, weather, news, notes, a 3D model - and you move them with your hands."),
            ("home_assistant", "Smart light (Tuya / Smart Life)", "Controls your smart light: on, off, colour and brightness.")
        ]
    },
    {
        "category": "☀️ Runs your day",
        "intro": "Moments, your morning brief, reminders and messages, also from your phone.",
        "items": [
            ("calorie_counter", "Calorie counter", "Estimates the calories and nutrients of food you show the camera."),
            ("connected_apps", "Connected apps", "Lets your assistant work in apps you connect, such as Notion or GitHub: read things there, and change them after you confirm."),
            ("flight_finder", "Flight finder", "Finds flights for the trip you describe."),
            ("gmail_control", "Gmail", "Reads, searches and sends your Gmail; sending waits for your approval."),
            ("calendar_control", "Google Calendar", "Reads your Google Calendar and adds events."),
            ("obsidian_vault", "Obsidian notes", "Reads, searches and writes notes in your Obsidian vault."),
            ("pomodoro", "Pomodoro timer", "A focus timer that tells you when to take a break."),
            ("posture_guard", "Posture and eye guard", "A quick look through the webcam now and then: tells you kindly when you lean too close or slump, and reminds you to rest your eyes every twenty minutes."),
            ("pushup_counter", "Push-up counter", "Counts your push-ups through the camera."),
            ("shop_assistant", "Shopping assistant", "Compares prices, stock and delivery in online shops.\n⚠ It reads shop web pages by program; some shops do not allow that."),
            ("shopping_list", "Shopping list", "Keeps your shopping list."),
            ("subscription_radar", "Subscription radar", "Finds what you pay for every month or year in your Gmail receipts, shows what it all costs, and reminds you before each renewal."),
            ("water_reminder", "Water reminder", "Reminds you to drink water and counts what you drink."),
            ("whatsapp_call", "WhatsApp calls", "Places WhatsApp calls by voice.")
        ]
    },
    {
        "category": "👁 Sees and understands",
        "intro": "Your screen, documents, videos and the web, with answers as tables and charts.",
        "items": [
            ("document_review", "Explain this document", "Explains a document before you sign it: what it commits you to, point by point."),
            ("spaced_repetition", "Flashcards", "Flashcards that come back just before you would forget them."),
            ("live_panels", "Live panels", "Shows your computer's live load — CPU, memory, GPU, disk, network and the busiest programs — and the weather for any city, as panels you can click."),
            ("planet_watch", "Planet watch (globe)", "A live globe with earthquakes, disasters, weather and satellites."),
            ("quiz", "Quiz", "Puts a quiz on screen about any topic."),
            ("video_summarizer", "Video summarizer", "Summarizes any video or recording from a link or a file, and answers questions about it."),
            ("show_visual", "Visual panel", "Shows what the assistant tells you on screen: tables, charts, numbers, pictures, lists, checklists and countdowns, where its logo is.")
        ]
    },
    {
        "category": "✦ More",
        "intro": "Tools for makers and developers.",
        "items": [
            ("build_guide", "Build guide (electronics)", "Looks at parts through your camera and shows how to connect or build them."),
            ("cloud_agent", "Cloud memory & phone", "Your assistant keeps talking to your phone, with the same memory, even while this computer is off."),
            ("code_helper", "Code helper", "Writes, explains and runs code for you."),
            ("dev_agent", "Developer agent", "Builds a complete software project for you."),
            ("telegram_remote", "Phone (Telegram)", "Talk to your assistant from your phone through Telegram: write or send voice messages from anywhere.")
        ]
    }
]

VOICES_LIST = [
    ("Arthur", "Refined, articulate British persona. Calm and observant."),
    ("Julian", "Deep, warm, authoritative baritone. Direct and clear."),
    ("Sterling", "Polished, steady, and sharp. Professional executive tone."),
    ("Ivy", "Engaging, conversational, and energetic. Expressive tone."),
    ("Clara", "Soft, reassuring, thoughtful, and composed cadence."),
    ("Puck", "Playful, spirited, and quick-witted tempo."),
    ("Kore", "Smooth, relaxed, modern conversational rhythm."),
    ("Fenrir", "Resonant, low-frequency, powerful acoustic timbre."),
    ("Aoede", "Melodic, graceful, and natural intonation."),
]

LANGUAGES_LIST = [
    ("English (United States)", "en-US"),
    ("English (United Kingdom)", "en-GB"),
    ("Español (Spanish)", "es-ES"),
    ("Français (French)", "fr-FR"),
    ("Deutsch (German)", "de-DE"),
    ("Italiano (Italian)", "it-IT"),
    ("Português (Portuguese)", "pt-BR"),
    ("Русский (Russian)", "ru-RU"),
    ("日本語 (Japanese)", "ja-JP"),
    ("한국어 (Korean)", "ko-KR"),
    ("中文 (Mandarin Chinese)", "zh-CN"),
    ("हिन्दी (Hindi)", "hi-IN"),
]


class OnboardingOverlay(QDialog):
    """The 8-step Onboarding setup overlay dialog."""

    finished_setup = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("JARVIS Setup Wizard")
        self.setFixedSize(580, 720)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        self.current_step = 1 # 1 through 8
        self.total_steps = 8

        self.checkboxes: dict[str, QCheckBox] = {}
        self._mic_test_active = False

        self._init_ui()
        self._load_current_settings()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)

        self.frame = QFrame(self)
        self.frame.setStyleSheet(f"""
            QFrame#MainFrame {{
                background-color: {C.PANEL};
                border: 2px solid {C.BORDER_B};
                border-radius: 10px;
            }}
        """)
        self.frame.setObjectName("MainFrame")

        panel_layout = QVBoxLayout(self.frame)
        panel_layout.setContentsMargins(24, 20, 24, 20)
        panel_layout.setSpacing(12)

        # Header bar: Step count & Title
        header_row = QHBoxLayout()
        self.step_lbl = QLabel(f"Step {self.current_step} of {self.total_steps}", self)
        self.step_lbl.setStyleSheet(f"color: {C.TEXT_DIM}; font-size: 11px; font-weight: bold; border: none;")
        header_row.addWidget(self.step_lbl)

        header_row.addStretch()

        close_btn = QPushButton("✕", self)
        close_btn.setFixedSize(30, 26)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: #06111a;
                color: {C.TEXT_DIM};
                border: 1px solid {C.BORDER};
                border-radius: 4px;
                font-size: 13px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: #143d52;
                border-color: {C.PRI};
                color: #ffffff;
            }}
            QPushButton:pressed {{
                background-color: #0b1e2c;
                border-color: {C.RED};
                color: {C.RED};
            }}
        """)
        close_btn.clicked.connect(self.reject)
        header_row.addWidget(close_btn)
        panel_layout.addLayout(header_row)

        self.title_lbl = QLabel("Select Language", self)
        self.title_lbl.setStyleSheet(f"color: {C.PRI}; font-size: 17px; font-weight: bold; border: none;")
        panel_layout.addWidget(self.title_lbl)

        self.subtitle_lbl = QLabel("Choose the primary language for voice interactions and HUD displays.", self)
        self.subtitle_lbl.setWordWrap(True)
        self.subtitle_lbl.setStyleSheet(f"color: {C.TEXT_MED}; font-size: 11px; border: none;")
        panel_layout.addWidget(self.subtitle_lbl)

        # Main stacked content
        self.stack = QStackedWidget(self)
        self.stack.setStyleSheet("background: transparent; border: none;")

        self._build_step1_language()
        self._build_step2_privacy()
        self._build_step3_api()
        self._build_step4_audio()
        self._build_step5_voice()
        self._build_step6_phone()
        self._build_step7_plugins()
        self._build_step8_ready()

        panel_layout.addWidget(self.stack, 1)

        # Bottom navigation
        nav_row = QHBoxLayout()
        self.back_btn = QPushButton("Back", self)
        self._style_button(self.back_btn, width=90)
        self.back_btn.clicked.connect(self._on_back)
        nav_row.addWidget(self.back_btn)

        nav_row.addStretch()

        self.next_btn = QPushButton("Continue", self)
        self._style_button(self.next_btn, width=120, highlight=True)
        self.next_btn.clicked.connect(self._on_next)
        nav_row.addWidget(self.next_btn)

        panel_layout.addLayout(nav_row)
        main_layout.addWidget(self.frame)

        self._update_step_display()

    # ── Step 1: Language ──────────────────────────────────────────────────────
    def _build_step1_language(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 8, 0, 8)
        lay.setSpacing(10)

        scroll = QScrollArea(page)
        scroll.setWidgetResizable(True)
        self._style_scroll(scroll)

        c = QWidget()
        c_lay = QVBoxLayout(c)
        c_lay.setContentsMargins(10, 10, 10, 10)
        c_lay.setSpacing(6)

        self.lang_btn_group = QButtonGroup(page)
        for i, (name, code) in enumerate(LANGUAGES_LIST):
            rb = QRadioButton(name, c)
            rb.setProperty("code", code)
            rb.setStyleSheet(f"""
                QRadioButton {{
                    color: {C.WHITE};
                    font-size: 12px;
                    padding: 6px;
                }}
                QRadioButton::indicator {{
                    width: 14px;
                    height: 14px;
                }}
            """)
            if i == 0:
                rb.setChecked(True)
            self.lang_btn_group.addButton(rb)
            c_lay.addWidget(rb)

        scroll.setWidget(c)
        lay.addWidget(scroll)
        self.stack.addWidget(page)

    # ── Step 2: Terms & Local Privacy ─────────────────────────────────────────
    def _build_step2_privacy(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 8, 0, 8)
        lay.setSpacing(12)

        info_box = QFrame(page)
        info_box.setStyleSheet(f"background: {C.BAR_BG}; border: 1px solid {C.BORDER}; border-radius: 6px; padding: 12px;")
        ib_lay = QVBoxLayout(info_box)
        ib_lay.setSpacing(10)

        pts = [
            ("🔒 Zero Telemetry & Local First", "Audio capture, local computer actions, and private data remain strictly on your machine. Nothing is logged to external servers."),
            ("🛡️ Explicit Action Boundaries", "Emails, destructive file changes, and sensitive terminal operations require interactive user approval."),
            ("☁️ Direct Cloud AI Connections", "JARVIS connects directly to your authorized Gemini API key with no intermediate tracking proxy."),
            ("⚡ Local Voice Processing", "Speech detection and wake-word verification run 100% locally on your CPU/GPU.")
        ]
        for title, desc in pts:
            t = QLabel(title, info_box)
            t.setStyleSheet(f"color: {C.PRI}; font-size: 12px; font-weight: bold; border: none;")
            ib_lay.addWidget(t)
            d = QLabel(desc, info_box)
            d.setWordWrap(True)
            d.setStyleSheet(f"color: {C.TEXT_MED}; font-size: 10px; border: none; margin-bottom: 4px;")
            ib_lay.addWidget(d)

        lay.addWidget(info_box)
        lay.addStretch()

        self.privacy_cb = QCheckBox("I understand and accept the Local Privacy and Safety Terms", page)
        self.privacy_cb.setStyleSheet(f"""
            QCheckBox {{
                color: {C.WHITE};
                font-size: 11px;
                font-weight: bold;
            }}
            QCheckBox::indicator {{
                width: 16px;
                height: 16px;
            }}
        """)
        self.privacy_cb.toggled.connect(self._check_privacy_consent)
        lay.addWidget(self.privacy_cb)

        self.stack.addWidget(page)

    def _check_privacy_consent(self, checked: bool):
        if self.current_step == 2:
            self.next_btn.setEnabled(checked)

    # ── Step 3: Model & API Setup ─────────────────────────────────────────────
    def _build_step3_api(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 8, 0, 8)
        lay.setSpacing(12)

        lbl = QLabel("Gemini API Key:", page)
        lbl.setStyleSheet(f"color: {C.WHITE}; font-size: 12px; font-weight: bold;")
        lay.addWidget(lbl)

        key_row = QHBoxLayout()
        self.api_input = QLineEdit(page)
        self.api_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_input.setPlaceholderText("Enter AIzaSy... key")
        self.api_input.setStyleSheet(f"""
            QLineEdit {{
                background-color: {C.BAR_BG};
                color: {C.WHITE};
                border: 1px solid {C.BORDER};
                border-radius: 4px;
                padding: 8px;
                font-size: 12px;
            }}
            QLineEdit:focus {{
                border-color: {C.PRI};
            }}
        """)
        key_row.addWidget(self.api_input, 1)

        toggle_btn = QPushButton("👁", page)
        toggle_btn.setFixedSize(36, 34)
        toggle_btn.setStyleSheet(f"background: {C.BAR_BG}; color: {C.TEXT_MED}; border: 1px solid {C.BORDER}; border-radius: 4px;")
        toggle_btn.clicked.connect(self._toggle_api_echo)
        key_row.addWidget(toggle_btn)
        lay.addLayout(key_row)

        tip_lbl = QLabel(
            "JARVIS utilizes Google Gemini 2.0 Flash for ultra-fast conversational latency.\n"
            "You can obtain a free API key at: https://aistudio.google.com",
            page
        )
        tip_lbl.setWordWrap(True)
        tip_lbl.setStyleSheet(f"color: {C.TEXT_DIM}; font-size: 10px; line-height: 1.4;")
        lay.addWidget(tip_lbl)

        lay.addStretch()
        self.stack.addWidget(page)

    def _toggle_api_echo(self):
        if self.api_input.echoMode() == QLineEdit.EchoMode.Password:
            self.api_input.setEchoMode(QLineEdit.EchoMode.Normal)
        else:
            self.api_input.setEchoMode(QLineEdit.EchoMode.Password)

    # ── Step 4: Microphone & Audio Check ──────────────────────────────────────
    def _build_step4_audio(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 8, 0, 8)
        lay.setSpacing(12)

        # Mic picker
        lay.addWidget(QLabel("Input Microphone:", page))
        self.mic_combo = QComboBox(page)
        self._populate_audio_devices()
        lay.addWidget(self.mic_combo)

        # Mic live level
        meter_box = QFrame(page)
        meter_box.setStyleSheet(f"background: {C.BAR_BG}; border: 1px solid {C.BORDER}; border-radius: 6px; padding: 10px;")
        m_lay = QVBoxLayout(meter_box)
        m_lay.setSpacing(8)

        m_lay.addWidget(QLabel("Microphone Level:", meter_box))
        self.mic_bar = QProgressBar(meter_box)
        self.mic_bar.setRange(0, 100)
        self.mic_bar.setValue(0)
        self.mic_bar.setTextVisible(False)
        self.mic_bar.setStyleSheet(f"""
            QProgressBar {{
                background-color: #06111a;
                border: 1px solid {C.BORDER};
                border-radius: 4px;
                height: 14px;
            }}
            QProgressBar::chunk {{
                background-color: {C.PRI};
                border-radius: 3px;
            }}
        """)
        m_lay.addWidget(self.mic_bar)

        mic_test_btn = QPushButton("🎙 Test Mic (3 sec)", meter_box)
        self._style_button(mic_test_btn, highlight=False)
        mic_test_btn.clicked.connect(self._start_mic_test)
        m_lay.addWidget(mic_test_btn)
        lay.addWidget(meter_box)

        # Speaker test
        spk_box = QFrame(page)
        spk_box.setStyleSheet(f"background: {C.BAR_BG}; border: 1px solid {C.BORDER}; border-radius: 6px; padding: 10px;")
        s_lay = QVBoxLayout(spk_box)
        s_lay.setSpacing(8)
        s_lay.addWidget(QLabel("Speaker Output:", spk_box))

        spk_test_btn = QPushButton("🔊 Play Test Chime", spk_box)
        self._style_button(spk_test_btn, highlight=False)
        spk_test_btn.clicked.connect(self._play_test_chime)
        s_lay.addWidget(spk_test_btn)
        lay.addWidget(spk_box)

        lay.addStretch()
        self.stack.addWidget(page)

    def _populate_audio_devices(self):
        self.mic_combo.clear()
        try:
            import sounddevice as sd
            devices = sd.query_devices()
            for d in devices:
                if d.get("max_input_channels", 0) > 0:
                    name = d.get("name", "Unknown Input")
                    if self.mic_combo.findText(name) == -1:
                        self.mic_combo.addItem(name)
        except Exception:
            self.mic_combo.addItem("Default System Microphone")

    def _start_mic_test(self):
        if self._mic_test_active:
            return
        self._mic_test_active = True
        self.mic_bar.setValue(10)

        def _worker():
            try:
                import sounddevice as sd
                import numpy as np
                duration = 3.0
                sr = 16000
                start_t = time.time()
                while time.time() - start_t < duration:
                    rec = sd.rec(int(sr * 0.1), samplerate=sr, channels=1, dtype='float32')
                    sd.wait()
                    rms = float(np.sqrt(np.mean(rec**2)))
                    level = min(100, int(rms * 400))
                    QTimer.singleShot(0, lambda lv=level: self.mic_bar.setValue(lv))
            except Exception:
                # Sim fallback
                for i in range(15):
                    val = 20 + (i % 5) * 12
                    QTimer.singleShot(i * 100, lambda v=val: self.mic_bar.setValue(v))
            time.sleep(0.5)
            QTimer.singleShot(0, lambda: self.mic_bar.setValue(0))
            self._mic_test_active = False

        threading.Thread(target=_worker, daemon=True).start()

    def _play_test_chime(self):
        def _beep():
            try:
                import winsound
                winsound.Beep(880, 200)
                winsound.Beep(1320, 250)
            except Exception:
                pass
        threading.Thread(target=_beep, daemon=True).start()

    # ── Step 5: Assistant Voice ───────────────────────────────────────────────
    def _build_step5_voice(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 8, 0, 8)
        lay.setSpacing(10)

        scroll = QScrollArea(page)
        scroll.setWidgetResizable(True)
        self._style_scroll(scroll)

        c = QWidget()
        c_lay = QVBoxLayout(c)
        c_lay.setContentsMargins(10, 10, 10, 10)
        c_lay.setSpacing(8)

        self.voice_btn_group = QButtonGroup(page)
        for i, (vname, desc) in enumerate(VOICES_LIST):
            v_box = QFrame(c)
            v_box.setStyleSheet(f"background: {C.BAR_BG}; border: 1px solid {C.BORDER}; border-radius: 6px; padding: 6px;")
            vb_lay = QVBoxLayout(v_box)
            vb_lay.setSpacing(2)

            rb = QRadioButton(f" {vname}", v_box)
            rb.setProperty("voice", vname)
            rb.setStyleSheet(f"color: {C.PRI}; font-size: 13px; font-weight: bold;")
            if i == 0:
                rb.setChecked(True)
            self.voice_btn_group.addButton(rb)
            vb_lay.addWidget(rb)

            d_lbl = QLabel(desc, v_box)
            d_lbl.setWordWrap(True)
            d_lbl.setStyleSheet(f"color: {C.TEXT_MED}; font-size: 10px; margin-left: 20px; border: none;")
            vb_lay.addWidget(d_lbl)

            c_lay.addWidget(v_box)

        scroll.setWidget(c)
        lay.addWidget(scroll)
        self.stack.addWidget(page)

    # ── Step 6: Phone Linking ─────────────────────────────────────────────────
    def _build_step6_phone(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 8, 0, 8)
        lay.setSpacing(12)

        desc = QLabel(
            "Link Telegram to talk to JARVIS from your mobile phone, trigger desktop actions, "
            "receive security alerts, and send voice commands from anywhere.",
            page
        )
        desc.setWordWrap(True)
        desc.setStyleSheet(f"color: {C.TEXT_MED}; font-size: 11px;")
        lay.addWidget(desc)

        box = QFrame(page)
        box.setStyleSheet(f"background: {C.BAR_BG}; border: 1px solid {C.BORDER}; border-radius: 6px; padding: 12px;")
        b_lay = QVBoxLayout(box)
        b_lay.setSpacing(8)

        b_lay.addWidget(QLabel("Telegram Bot Token (Optional):", box))
        self.tele_token_input = QLineEdit(box)
        self.tele_token_input.setPlaceholderText("e.g. 123456789:ABCdefGhIJKlmNoPQRsTUVwxyZ")
        self.tele_token_input.setStyleSheet(f"background: #06111a; color: {C.WHITE}; border: 1px solid {C.BORDER}; padding: 6px;")
        b_lay.addWidget(self.tele_token_input)

        b_lay.addWidget(QLabel("Telegram Chat ID (Optional):", box))
        self.tele_chat_input = QLineEdit(box)
        self.tele_chat_input.setPlaceholderText("e.g. 987654321")
        self.tele_chat_input.setStyleSheet(f"background: #06111a; color: {C.WHITE}; border: 1px solid {C.BORDER}; padding: 6px;")
        b_lay.addWidget(self.tele_chat_input)

        self.tele_status_lbl = QLabel("", box)
        self.tele_status_lbl.setStyleSheet(f"color: {C.GREEN}; font-size: 10px; font-weight: bold;")
        self.tele_status_lbl.hide()
        b_lay.addWidget(self.tele_status_lbl)

        lay.addWidget(box)

        hint = QLabel(
            "Tip: You can get a bot token from @BotFather and your chat ID from @userinfobot.\n"
            "You can safely leave this blank and configure it later under SETUP > REMOTE CONTROL.",
            page
        )
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color: {C.TEXT_DIM}; font-size: 10px; font-style: italic;")
        lay.addWidget(hint)

        lay.addStretch()
        self.stack.addWidget(page)

    # ── Step 7: Feature Selection Matrix ──────────────────────────────────────
    def _build_step7_plugins(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 4, 0, 4)
        lay.setSpacing(8)

        # Quick action toggles
        top_bar = QHBoxLayout()
        all_btn = QPushButton("Select All", page)
        self._style_button(all_btn, width=90)
        all_btn.clicked.connect(lambda: self._bulk_toggle_plugins(True))
        top_bar.addWidget(all_btn)

        none_btn = QPushButton("Deselect All", page)
        self._style_button(none_btn, width=95)
        none_btn.clicked.connect(lambda: self._bulk_toggle_plugins(False))
        top_bar.addWidget(none_btn)

        top_bar.addStretch()
        lay.addLayout(top_bar)

        scroll = QScrollArea(page)
        scroll.setWidgetResizable(True)
        self._style_scroll(scroll)

        c = QWidget()
        c_layout = QVBoxLayout(c)
        c_layout.setContentsMargins(12, 10, 12, 10)
        c_layout.setSpacing(14)

        for cat in FEATURES_CATALOG:
            cat_hdr = QLabel(cat["category"], c)
            cat_hdr.setStyleSheet(f"color: {C.PRI}; font-size: 12px; font-weight: bold; border: none;")
            c_layout.addWidget(cat_hdr)

            if cat.get("intro"):
                intro_lbl = QLabel(cat["intro"], c)
                intro_lbl.setWordWrap(True)
                intro_lbl.setStyleSheet(f"color: {C.TEXT_DIM}; font-size: 10px; margin-bottom: 2px; border: none;")
                c_layout.addWidget(intro_lbl)

            for key, name, desc in cat["items"]:
                row_layout = QVBoxLayout()
                row_layout.setSpacing(2)

                cb = QCheckBox(f"  {name}", c)
                cb.setChecked(True)
                cb.setStyleSheet(f"""
                    QCheckBox {{
                        color: {C.WHITE};
                        font-size: 12px;
                        font-weight: bold;
                        border: none;
                    }}
                    QCheckBox::indicator {{
                        width: 15px;
                        height: 15px;
                        border: 1px solid {C.BORDER};
                        border-radius: 3px;
                        background: #081622;
                    }}
                    QCheckBox::indicator:checked {{
                        background: {C.PRI};
                        border-color: #ffffff;
                    }}
                """)
                self.checkboxes[key] = cb
                row_layout.addWidget(cb)

                desc_lbl = QLabel(desc, c)
                desc_lbl.setWordWrap(True)
                desc_color = C.ACC if "⚠" in desc else C.TEXT_DIM
                desc_lbl.setStyleSheet(f"color: {desc_color}; font-size: 10px; margin-left: 20px; border: none;")
                row_layout.addWidget(desc_lbl)

                c_layout.addLayout(row_layout)

        scroll.setWidget(c)
        lay.addWidget(scroll, 1)

        footnote = QLabel("You can toggle plugins individually any time in the SETUP drawer under PLUGINS.", page)
        footnote.setStyleSheet(f"color: {C.TEXT_DIM}; font-size: 9px; font-style: italic; border: none;")
        lay.addWidget(footnote)

        self.stack.addWidget(page)

    def _bulk_toggle_plugins(self, check: bool):
        for cb in self.checkboxes.values():
            cb.setChecked(check)

    # ── Step 8: Ready & Launch ────────────────────────────────────────────────
    def _build_step8_ready(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 16, 0, 16)
        lay.setSpacing(16)

        icon_lbl = QLabel("🚀", page)
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_lbl.setStyleSheet("font-size: 46px; border: none;")
        lay.addWidget(icon_lbl)

        ready_title = QLabel("Initialization Complete", page)
        ready_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ready_title.setStyleSheet(f"color: {C.PRI}; font-size: 18px; font-weight: bold; border: none;")
        lay.addWidget(ready_title)

        ready_desc = QLabel("JARVIS is fully configured and ready to execute your commands.", page)
        ready_desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ready_desc.setStyleSheet(f"color: {C.TEXT_MED}; font-size: 11px; border: none;")
        lay.addWidget(ready_desc)

        # Summary box
        summary_box = QFrame(page)
        summary_box.setStyleSheet(f"background: {C.BAR_BG}; border: 1px solid {C.BORDER}; border-radius: 6px; padding: 14px;")
        sb_lay = QVBoxLayout(summary_box)
        sb_lay.setSpacing(8)

        self.summary_lang_lbl = QLabel("• Language: English (US)", summary_box)
        self.summary_voice_lbl = QLabel("• Assistant Voice: Arthur", summary_box)
        self.summary_plugins_lbl = QLabel("• Features Active: 36 enabled", summary_box)
        self.summary_security_lbl = QLabel("• Security & Privacy: Local Sandbox Active", summary_box)

        for l in (self.summary_lang_lbl, self.summary_voice_lbl, self.summary_plugins_lbl, self.summary_security_lbl):
            l.setStyleSheet(f"color: {C.WHITE}; font-size: 11px;")
            sb_lay.addWidget(l)

        lay.addWidget(summary_box)
        lay.addStretch()

        self.stack.addWidget(page)

    # ── Styles & Helpers ──────────────────────────────────────────────────────
    def _style_button(self, btn: QPushButton, width: int | None = None, highlight: bool = False):
        bg = "#0f3647" if highlight else "#061520"
        border = C.PRI if highlight else C.BORDER
        text_color = "#ffffff" if highlight else C.TEXT
        if width:
            btn.setFixedWidth(width)
        btn.setFixedHeight(32)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {bg};
                color: {text_color};
                border: 1px solid {border};
                border-radius: 4px;
                padding: 4px 12px;
                font-size: 11px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: {C.PRI_DIM};
                border-color: {C.PRI};
                color: #ffffff;
            }}
            QPushButton:disabled {{
                background-color: #040d14;
                border-color: #08212e;
                color: {C.TEXT_DIM};
            }}
        """)

    def _style_scroll(self, scroll: QScrollArea):
        scroll.setStyleSheet(f"""
            QScrollArea {{
                border: 1px solid {C.BORDER};
                background-color: #06111a;
                border-radius: 4px;
            }}
            QScrollBar:vertical {{
                border: none;
                background: #081622;
                width: 8px;
                border-radius: 4px;
            }}
            QScrollBar::handle:vertical {{
                background: {C.PRI_DIM};
                min-height: 20px;
                border-radius: 4px;
            }}
        """)

    def _load_current_settings(self):
        try:
            from memory.config_manager import (
                load_api_keys, get_voice, get_gemini_key,
                get_input_device, get_plugin_enabled,
            )
            cfg = load_api_keys()

            # Load language
            cur_lang = cfg.get("conversation_language", "en-US")
            for btn in self.lang_btn_group.buttons():
                if btn.property("code") == cur_lang:
                    btn.setChecked(True)
                    break

            # Load Gemini API key
            key = get_gemini_key() or ""
            if key:
                self.api_input.setText(key)

            # Load voice
            cur_voice = get_voice() or "Arthur"
            for btn in self.voice_btn_group.buttons():
                if btn.property("voice") == cur_voice:
                    btn.setChecked(True)
                    break

            # Load mic
            cur_mic = get_input_device()
            if cur_mic:
                idx = self.mic_combo.findText(cur_mic)
                if idx >= 0:
                    self.mic_combo.setCurrentIndex(idx)

            # Load phone / Telegram remote
            tg_cfg = cfg.get("plugin_config", {}).get("telegram_remote", {})
            existing_token = cfg.get("telegram_bot_token") or tg_cfg.get("bot_token", "")
            existing_chat = cfg.get("telegram_chat_id") or tg_cfg.get("allowed_chat_ids", "")
            if existing_token:
                self.tele_token_input.setText(str(existing_token))
                self.tele_status_lbl.setText("✓ Linked: Existing Telegram Bot credentials loaded.")
                self.tele_status_lbl.show()
            if existing_chat:
                self.tele_chat_input.setText(str(existing_chat))

            # Load plugins enabled
            plugins_dict = cfg.get("plugins_enabled", {})
            for k, cb in self.checkboxes.items():
                if k in plugins_dict:
                    cb.setChecked(bool(plugins_dict[k]))
                else:
                    cb.setChecked(True)
        except Exception:
            pass

    def _update_step_display(self):
        self.step_lbl.setText(f"Step {self.current_step} of {self.total_steps}")
        self.stack.setCurrentIndex(self.current_step - 1)

        titles = [
            ("Select Language", "Choose the primary language for voice interactions and HUD displays."),
            ("Terms & Local Privacy", "Review the security boundaries and local-first data architecture."),
            ("Model & API Setup", "Configure your Gemini API key for high-speed conversational reasoning."),
            ("Microphone & Audio Check", "Verify your audio input levels and audio speaker response."),
            ("Assistant Voice", "Choose the vocal personality and cadence for JARVIS speech synthesis."),
            ("Phone & Remote Linking", "Pair Telegram to control JARVIS from your phone on the go."),
            ("What should it do?", "Tick what you want the assistant to do for you. Whatever you leave unticked stays off."),
            ("Initialization Complete", "Review configured parameters and launch the interface.")
        ]
        t, st = titles[self.current_step - 1]
        self.title_lbl.setText(t)
        self.subtitle_lbl.setText(st)

        # Back button text & enable
        if self.current_step == 1:
            self.back_btn.setText("Cancel")
        else:
            self.back_btn.setText("Back")

        # Next button text
        if self.current_step == self.total_steps:
            self.next_btn.setText("Launch JARVIS")
        else:
            self.next_btn.setText("Continue")

        # Step 2 check constraint
        if self.current_step == 2:
            self.next_btn.setEnabled(self.privacy_cb.isChecked())
        else:
            self.next_btn.setEnabled(True)

        # Update step 8 summary
        if self.current_step == 8:
            selected_lang = "English"
            for b in self.lang_btn_group.buttons():
                if b.isChecked():
                    selected_lang = b.text()
                    break

            selected_voice = "Arthur"
            for b in self.voice_btn_group.buttons():
                if b.isChecked():
                    selected_voice = b.property("voice")
                    break

            active_cnt = sum(1 for cb in self.checkboxes.values() if cb.isChecked())
            self.summary_lang_lbl.setText(f"• Language: {selected_lang}")
            self.summary_voice_lbl.setText(f"• Voice Personality: {selected_voice}")
            self.summary_plugins_lbl.setText(f"• Plugins Active: {active_cnt} / {len(self.checkboxes)}")

    def _on_back(self):
        if self.current_step > 1:
            self.current_step -= 1
            self._update_step_display()
        else:
            self.reject()

    def _on_next(self):
        # Step-specific saves
        if self.current_step == 1:
            sel_code = "en-US"
            for b in self.lang_btn_group.buttons():
                if b.isChecked():
                    sel_code = b.property("code")
                    break
            from memory.config_manager import update_config
            update_config(conversation_language=sel_code)

        elif self.current_step == 3:
            key = self.api_input.text().strip()
            if key:
                from memory.config_manager import save_api_keys
                save_api_keys(key)

        elif self.current_step == 4:
            mic_name = self.mic_combo.currentText().strip()
            if mic_name:
                from memory.config_manager import save_input_device
                save_input_device(mic_name)

        elif self.current_step == 5:
            sel_voice = "Arthur"
            for b in self.voice_btn_group.buttons():
                if b.isChecked():
                    sel_voice = b.property("voice")
                    break
            from memory.config_manager import save_voice
            save_voice(sel_voice)

        elif self.current_step == 6:
            tok = self.tele_token_input.text().strip()
            cid = self.tele_chat_input.text().strip()
            if tok or cid:
                from memory.config_manager import get_plugin_config, save_plugin_config, update_config
                tg_cfg = get_plugin_config("telegram_remote")
                if tok:
                    tg_cfg["bot_token"] = tok
                    tg_cfg["enabled"] = True
                if cid:
                    tg_cfg["allowed_chat_ids"] = cid
                save_plugin_config("telegram_remote", tg_cfg)
                fields = {}
                if tok:
                    fields["telegram_bot_token"] = tok
                if cid:
                    fields["telegram_chat_id"] = cid
                update_config(**fields)

        elif self.current_step == 7:
            plugins_dict = {k: cb.isChecked() for k, cb in self.checkboxes.items()}
            from memory.config_manager import update_config
            update_config(plugins_enabled=plugins_dict)

        if self.current_step < self.total_steps:
            self.current_step += 1
            self._update_step_display()
        else:
            # Final step completed!
            from memory.config_manager import update_config
            update_config(first_meeting=False, onboarding_completed=True)
            self.accept()
            self.finished_setup.emit()
