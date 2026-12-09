"""gui/onboarding.py — JARVIS Onboarding & First-Run Setup Wizard.

6-step first-run onboarding sequence:
  Step 1 of 6: Select Language (conversation_language)
  Step 2 of 6: Microphone & Audio Check (input_device, live mic meter, test chime)
  Step 3 of 6: Assistant Voice Selection (voice_name)
  Step 4 of 6: Phone & Remote Linking (Telegram plugin config)
  Step 5 of 6: What should it do? (synced with actual plugins/*.py, unselected by default)
  Step 6 of 6: Initialization Complete (first_meeting: false, launch HUD)

Persists configuration safely through memory.config_manager.
"""

from __future__ import annotations

import threading
import time
from pathlib import Path

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QDialog, QFrame, QHBoxLayout, QLabel,
    QLineEdit, QProgressBar, QPushButton, QRadioButton, QScrollArea,
    QStackedWidget, QVBoxLayout, QWidget,
)

from gui.theme import C

# Catalog synced with actual plugins in plugins/*.py (exact PluginRecord.name keys)
FEATURES_CATALOG = [
    {
        "category": "★ RECOMMENDED FOR YOU",
        "intro": "Popular capabilities built into JARVIS — switch on what you want to use.",
        "items": [
            ("fridge_chef", "Fridge to dinner", "Analyze ingredients through the webcam and get step-by-step recipes with timers."),
            ("paper_reminders", "Paper to reminders", "Show a bill, letter, appointment card, or medicine box to capture due dates and reminders."),
            ("document_researcher", "Deep researcher", "Researches topics across the web and compiles verified answers and reports."),
            ("tool_swarm", "Parallel task swarm", "Executes multi-part requests concurrently across multiple background workers."),
            ("magi_system", "MAGI deliberation", "Routes tough decisions through three distinct analytical personas before answering."),
            ("persona_engine", "Persona switcher", "Switch active AI personality (JARVIS, FRIDAY, ULTRON, EDITH) and voice."),
        ],
    },
    {
        "category": "💻 Controls your computer & media",
        "intro": "Hardware, media playback, screen recording, security and files.",
        "items": [
            ("disk_map", "Disk map", "Shows what fills your disk or folder as an interactive map. Deletes nothing."),
            ("excel_writer", "Excel writer", "Creates real .xlsx spreadsheets from what you describe."),
            ("face_lock", "Face Lock", "Biometric webcam face verification and workstation lock protection."),
            ("voice_security", "Voice security & passphrase", "Manages voice biometric enrollment and recovery passphrase checks."),
            ("silero_vad", "Silero voice detection", "Local neural voice activity detection that filters background typing noise."),
            ("media_player", "Media player (Spotify / VLC)", "Controls Spotify and VLC desktop playback, volume, and track navigation."),
            ("youtube_control", "YouTube control", "Searches and plays YouTube videos and summarizes video transcripts."),
            ("screen_recorder", "Screen recorder", "Starts, pauses, resumes, or stops a real screen video recording."),
            ("screenshot_annotate", "Screenshot annotate", "Captures your screen and points out UI controls to answer 'where is / how do I'."),
        ],
    },
    {
        "category": "☀️ Runs your day & communication",
        "intro": "Tasks, messages, mail, calendar, reminders and notes.",
        "items": [
            ("daily_tasks", "Daily tasks", "Tracks today's tasks and can send WhatsApp progress updates."),
            ("gmail_control", "Gmail", "Reads, searches, and drafts emails; sending requires explicit confirmation."),
            ("calendar_control", "Google Calendar", "Reads, searches, and manages your Google Calendar schedule."),
            ("obsidian_vault", "Obsidian notes", "Reads, searches, and writes Markdown notes in your Obsidian vault."),
            ("connected_apps", "Connected MCP apps", "Connects external developer apps and tools via Model Context Protocol (MCP)."),
            ("notification_reader", "Notification reader", "Checks Windows notifications from WhatsApp, Slack, Discord, and other apps."),
            ("pomodoro", "Pomodoro timer", "Runs focus sessions and speaks when it is time for breaks."),
            ("shopping_list", "Shopping list", "Manages a persistent voice-driven grocery and shopping list."),
            ("water_reminder", "Water reminder", "Tracks daily water intake and schedules gentle hydration reminders."),
            ("whatsapp_call", "WhatsApp calls", "Places or ends WhatsApp voice and video calls via WhatsApp Desktop."),
            ("whatsapp_guard", "WhatsApp call guard", "Answers, declines, or auto-replies to incoming WhatsApp calls."),
            ("discord_messenger", "Discord messenger", "Controls Discord Desktop to read or send messages cleanly."),
            ("chat_takeover", "Chat takeover", "Reads an open chat window and drafts or sends replies when you ask."),
        ],
    },
    {
        "category": "👁 Health, camera & learning",
        "intro": "Vision wellness checks, document explanations and quizzes.",
        "items": [
            ("calorie_counter", "Calorie counter", "Estimates calories and nutrition from food shown to the webcam."),
            ("posture_guard", "Posture and eye guard", "Watches posture periodically via webcam and reminds you to rest your eyes."),
            ("pushup_counter", "Push-up & squat counter", "Counts and checks form for push-ups and squats through the webcam."),
            ("document_review", "Explain this document", "Reviews and explains PDFs, Word docs, and files before you act on them."),
            ("quiz", "Interactive quiz", "Runs an interactive quiz right on the HUD about any topic."),
        ],
    },
    {
        "category": "✦ Remote & Telemetry",
        "intro": "Control from Telegram, cost telemetry and aviation weather.",
        "items": [
            ("telegram_remote", "Phone (Telegram)", "Control JARVIS from your own private Telegram bot, including /screen and /sys."),
            ("telemetry_dashboard", "Telemetry dashboard", "Opens and queries the live local API usage and latency monitor."),
            ("aviation_weather", "Aviation weather", "Fetches live METAR and TAF aviation weather reports."),
        ],
    },
]

VOICES_LIST = [
    ("Charon", "Refined, calm, articulate British persona (Default)."),
    ("Puck", "Playful, spirited, and quick-witted tempo."),
    ("Kore", "Smooth, relaxed, modern conversational rhythm."),
    ("Fenrir", "Resonant, low-frequency, powerful acoustic timbre."),
    ("Aoede", "Melodic, graceful, and natural intonation."),
]

LANGUAGES_LIST = [
    ("English (United States)", "en-US"),
    ("English (United Kingdom)", "en-GB"),
    ("Espa\u00f1ol (Spanish)", "es-ES"),
    ("Fran\u00e7ais (French)", "fr-FR"),
    ("Deutsch (German)", "de-DE"),
    ("Italiano (Italian)", "it-IT"),
    ("Portugu\u00eas (Portuguese)", "pt-BR"),
    ("\u0420\u0443\u0441\u0441\u043a\u0438\u0439 (Russian)", "ru-RU"),
    ("\u65e5\u672c\u8a9e (Japanese)", "ja-JP"),
    ("\ud55c\uad6d\uc5b4 (Korean)", "ko-KR"),
    ("\u4e2d\u6587 (Mandarin Chinese)", "zh-CN"),
    ("\u0939\u093f\u0928\u094d\u0926\u0940 (Hindi)", "hi-IN"),
]


def _extra_discovered_plugins() -> list[tuple[str, str, str]]:
    """Return any real plugin in plugins/*.py not already listed in FEATURES_CATALOG."""
    known = {k for cat in FEATURES_CATALOG for k, _, _ in cat["items"]}
    extras: list[tuple[str, str, str]] = []
    try:
        from core.plugin_loader import discover_plugins

        plugins_dir = Path(__file__).resolve().parent.parent / "plugins"
        reg = discover_plugins(plugins_dir, set(), logger=lambda _m: None)
        for rec in sorted(reg._plugins.values(), key=lambda r: r.name):
            if rec.valid and rec.name not in known:
                title = rec.name.replace("_", " ").title()
                desc = (rec.description or "").strip().split(".")[0].strip() or f"Enables {title}."
                extras.append((rec.name, title, desc))
    except Exception:
        pass
    return extras


class OnboardingOverlay(QDialog):
    """The 6-step Onboarding setup overlay dialog."""

    finished_setup = pyqtSignal()
    _mic_level_sig = pyqtSignal(int)
    _mic_verdict_sig = pyqtSignal(str, str)
    _mic_test_done_sig = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("JARVIS Setup Wizard")
        self.setFixedSize(580, 720)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        self.current_step = 1  # 1 through 6
        self.total_steps = 6

        self.checkboxes: dict[str, QCheckBox] = {}
        self._mic_test_active = False
        self._monitor_stop = threading.Event()
        self._monitor_thread: threading.Thread | None = None

        self._mic_level_sig.connect(self._on_mic_level)
        self._mic_verdict_sig.connect(self._on_mic_verdict)
        self._mic_test_done_sig.connect(self._on_mic_test_done)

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

        # Header bar: Step count & Close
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

        # Main stacked content (6 pages, indices 0..5)
        self.stack = QStackedWidget(self)
        self.stack.setStyleSheet("background: transparent; border: none;")

        self._build_step1_language()
        self._build_step2_audio()
        self._build_step3_voice()
        self._build_step4_phone()
        self._build_step5_plugins()
        self._build_step6_ready()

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

    # ── Step 2: Microphone & Audio Check ──────────────────────────────────────
    def _build_step2_audio(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 8, 0, 8)
        lay.setSpacing(12)

        lay.addWidget(QLabel("Input Microphone:", page))
        self.mic_combo = QComboBox(page)
        self._populate_audio_devices()
        self.mic_combo.currentIndexChanged.connect(self._on_mic_changed)
        lay.addWidget(self.mic_combo)

        meter_box = QFrame(page)
        meter_box.setStyleSheet(
            f"background: {C.BAR_BG}; border: 1px solid {C.BORDER}; border-radius: 6px; padding: 10px;"
        )
        m_lay = QVBoxLayout(meter_box)
        m_lay.setSpacing(8)

        m_lay.addWidget(QLabel("Microphone Level (speak to test):", meter_box))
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

        self.mic_verdict_lbl = QLabel("Live meter is listening — speak into your microphone.", meter_box)
        self.mic_verdict_lbl.setWordWrap(True)
        self.mic_verdict_lbl.setStyleSheet(f"color: {C.TEXT_DIM}; font-size: 10px; border: none;")
        m_lay.addWidget(self.mic_verdict_lbl)

        self.mic_test_btn = QPushButton("🎙 Test Mic (3 sec)", meter_box)
        self._style_button(self.mic_test_btn, highlight=False)
        self.mic_test_btn.clicked.connect(self._start_mic_test)
        m_lay.addWidget(self.mic_test_btn)
        lay.addWidget(meter_box)

        spk_box = QFrame(page)
        spk_box.setStyleSheet(
            f"background: {C.BAR_BG}; border: 1px solid {C.BORDER}; border-radius: 6px; padding: 10px;"
        )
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
            from core import audio_devices
            names = audio_devices.list_devices("input")
            for name in names:
                if self.mic_combo.findText(name) == -1:
                    self.mic_combo.addItem(name)
        except Exception:
            pass
        if self.mic_combo.count() == 0:
            self.mic_combo.addItem("System default")

    def _selected_mic_name(self) -> str:
        name = (self.mic_combo.currentText() or "").strip()
        return "" if name in ("", "System default", "Default System Microphone") else name

    def _on_mic_changed(self):
        if self.current_step == 2 and not self._mic_test_active:
            self._start_mic_monitor()

    def _on_mic_level(self, level: int):
        self.mic_bar.setValue(max(0, min(100, int(level))))

    def _on_mic_verdict(self, text: str, color: str):
        self.mic_verdict_lbl.setText(text)
        self.mic_verdict_lbl.setStyleSheet(f"color: {color}; font-size: 10px; border: none;")

    def _on_mic_test_done(self):
        self._mic_test_active = False
        self.mic_test_btn.setEnabled(True)
        self.mic_test_btn.setText("🎙 Test Mic (3 sec)")
        if self.current_step == 2 and self.isVisible():
            self._start_mic_monitor()

    def _stop_mic_monitor(self):
        self._monitor_stop.set()
        t = self._monitor_thread
        if t is not None and t.is_alive():
            t.join(timeout=0.5)
        self._monitor_thread = None
        if not self._mic_test_active:
            self.mic_bar.setValue(0)

    def _start_mic_monitor(self):
        self._stop_mic_monitor()
        if self._mic_test_active or self.current_step != 2:
            return
        dev_name = self._selected_mic_name()
        stop_ev = threading.Event()
        self._monitor_stop = stop_ev

        def _monitor():
            try:
                import numpy as np
                import sounddevice as sd
                from core import audio_devices

                idx = audio_devices.resolve(dev_name, "input")
                rate = getattr(audio_devices, "_RATES", {}).get("input", 16000)

                def _cb(indata, _frames, _t, _status):
                    if stop_ev.is_set() or not indata:
                        return
                    arr = np.frombuffer(indata, dtype="int16")
                    if arr.size == 0:
                        return
                    peak = int(np.abs(arr).max())
                    # Nonlinear scaling so normal speech swings smoothly (15-85%)
                    level = min(100, int(((peak / 9000.0) ** 0.6) * 100))
                    self._mic_level_sig.emit(level)

                stream = sd.RawInputStream(
                    samplerate=rate,
                    channels=1,
                    dtype="int16",
                    blocksize=max(256, int(rate / 20)),
                    device=idx,
                    callback=_cb,
                )
                with stream:
                    while not stop_ev.is_set():
                        stop_ev.wait(0.1)
            except Exception:
                pass
            finally:
                if not self._mic_test_active:
                    self._mic_level_sig.emit(0)

        t = threading.Thread(target=_monitor, daemon=True, name="onboarding-mic-monitor")
        self._monitor_thread = t
        t.start()

    def _start_mic_test(self):
        if self._mic_test_active:
            return
        self._mic_test_active = True
        self._stop_mic_monitor()
        self.mic_test_btn.setEnabled(False)
        self.mic_test_btn.setText("Listening (3s)...")
        self._mic_verdict_sig.emit("Speak normally for 3 seconds...", C.PRI)
        dev_name = self._selected_mic_name()

        def _worker():
            try:
                from core import audio_devices

                res = audio_devices.measure_input(
                    dev_name,
                    seconds=3.0,
                    on_level=lambda lv: self._mic_level_sig.emit(
                        min(100, int((max(0.0, float(lv)) ** 0.6) * 100))
                    ),
                )
                verdict = res.get("verdict") or "Mic check finished."
                color = C.GREEN if res.get("ok") else (C.ORANGE if res.get("peak", 0) > 0 else C.RED)
                self._mic_verdict_sig.emit(verdict, color)
            except Exception as e:
                self._mic_verdict_sig.emit(f"Mic test error: {e}", C.RED)
            finally:
                self._mic_level_sig.emit(0)
                self._mic_test_done_sig.emit()

        threading.Thread(target=_worker, daemon=True, name="onboarding-mic-test").start()

    def _play_test_chime(self):
        def _beep():
            try:
                from core import audio_devices
                from memory.config_manager import get_output_device
                res = audio_devices.play_tone(get_output_device() or "")
                if res.get("ok"):
                    return
            except Exception:
                pass
            try:
                import winsound
                winsound.Beep(880, 200)
                winsound.Beep(1320, 250)
            except Exception:
                pass

        threading.Thread(target=_beep, daemon=True).start()

    # ── Step 3: Assistant Voice ───────────────────────────────────────────────
    def _build_step3_voice(self):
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
            v_box.setStyleSheet(
                f"background: {C.BAR_BG}; border: 1px solid {C.BORDER}; border-radius: 6px; padding: 6px;"
            )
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

    # ── Step 4: Phone Linking ─────────────────────────────────────────────────
    def _build_step4_phone(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 8, 0, 8)
        lay.setSpacing(12)

        desc = QLabel(
            "Link your private Telegram bot from @BotFather to talk to JARVIS from your phone, "
            "run commands remotely, and receive responses while away.",
            page,
        )
        desc.setWordWrap(True)
        desc.setStyleSheet(f"color: {C.TEXT_MED}; font-size: 11px;")
        lay.addWidget(desc)

        box = QFrame(page)
        box.setStyleSheet(f"background: {C.BAR_BG}; border: 1px solid {C.BORDER}; border-radius: 6px; padding: 12px;")
        b_lay = QVBoxLayout(box)
        b_lay.setSpacing(8)

        b_lay.addWidget(QLabel("Telegram Bot Token (Optional):", box))
        tg_tok_row = QHBoxLayout()
        self.tele_token_input = QLineEdit(box)
        self.tele_token_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.tele_token_input.setPlaceholderText("e.g. 123456789:ABCdefGhIJKlmNoPQRsTUVwxyZ")
        self.tele_token_input.setStyleSheet(
            f"background: #06111a; color: {C.WHITE}; border: 1px solid {C.BORDER}; padding: 6px;"
        )
        tg_tok_row.addWidget(self.tele_token_input, 1)

        tg_eye_btn = QPushButton("👁", box)
        tg_eye_btn.setFixedSize(34, 30)
        tg_eye_btn.setStyleSheet(
            f"background: #06111a; color: {C.TEXT_MED}; border: 1px solid {C.BORDER}; border-radius: 4px;"
        )
        tg_eye_btn.clicked.connect(self._toggle_tg_echo)
        tg_tok_row.addWidget(tg_eye_btn)
        b_lay.addLayout(tg_tok_row)

        b_lay.addWidget(QLabel("Telegram Chat ID (Optional):", box))
        self.tele_chat_input = QLineEdit(box)
        self.tele_chat_input.setPlaceholderText("e.g. 987654321")
        self.tele_chat_input.setStyleSheet(
            f"background: #06111a; color: {C.WHITE}; border: 1px solid {C.BORDER}; padding: 6px;"
        )
        b_lay.addWidget(self.tele_chat_input)

        self.tele_status_lbl = QLabel("", box)
        self.tele_status_lbl.setStyleSheet(f"color: {C.GREEN}; font-size: 10px; font-weight: bold;")
        self.tele_status_lbl.hide()
        b_lay.addWidget(self.tele_status_lbl)

        lay.addWidget(box)

        hint = QLabel(
            "Tip: Get a token from @BotFather in Telegram.\n"
            "You can leave this blank now and connect later via SETUP > CONNECT YOUR PHONE.",
            page,
        )
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color: {C.TEXT_DIM}; font-size: 10px; font-style: italic;")
        lay.addWidget(hint)

        lay.addStretch()
        self.stack.addWidget(page)

    def _toggle_tg_echo(self):
        if self.tele_token_input.echoMode() == QLineEdit.EchoMode.Password:
            self.tele_token_input.setEchoMode(QLineEdit.EchoMode.Normal)
        else:
            self.tele_token_input.setEchoMode(QLineEdit.EchoMode.Password)

    # ── Step 5: Plugins (synced with plugins/*.py, unselected by default) ─────
    def _build_step5_plugins(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 4, 0, 4)
        lay.setSpacing(8)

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

        self.plugins_count_lbl = QLabel("0 selected", page)
        self.plugins_count_lbl.setStyleSheet(f"color: {C.PRI}; font-size: 11px; font-weight: bold; border: none;")
        top_bar.addWidget(self.plugins_count_lbl)
        lay.addLayout(top_bar)

        scroll = QScrollArea(page)
        scroll.setWidgetResizable(True)
        self._style_scroll(scroll)

        c = QWidget()
        c_layout = QVBoxLayout(c)
        c_layout.setContentsMargins(12, 10, 12, 10)
        c_layout.setSpacing(14)

        extras = _extra_discovered_plugins()
        catalog = [dict(cat, items=list(cat["items"])) for cat in FEATURES_CATALOG]
        if extras and catalog:
            catalog[-1]["items"].extend(extras)

        for cat in catalog:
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
                cb.setChecked(False)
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
                cb.toggled.connect(self._update_plugins_count)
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

        footnote = QLabel(
            "All plugins start unselected by default and stay synced with SETUP → PLUGINS.",
            page,
        )
        footnote.setStyleSheet(f"color: {C.TEXT_DIM}; font-size: 9px; font-style: italic; border: none;")
        lay.addWidget(footnote)

        self.stack.addWidget(page)
        self._update_plugins_count()

    def _update_plugins_count(self):
        active_cnt = sum(1 for cb in self.checkboxes.values() if cb.isChecked())
        self.plugins_count_lbl.setText(f"{active_cnt} / {len(self.checkboxes)} selected")

    def _bulk_toggle_plugins(self, check: bool):
        for cb in self.checkboxes.values():
            cb.setChecked(check)

    # ── Step 6: Ready & Launch ────────────────────────────────────────────────
    def _build_step6_ready(self):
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

        ready_desc = QLabel("JARVIS is configured and ready to execute your commands.", page)
        ready_desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ready_desc.setStyleSheet(f"color: {C.TEXT_MED}; font-size: 11px; border: none;")
        lay.addWidget(ready_desc)

        summary_box = QFrame(page)
        summary_box.setStyleSheet(
            f"background: {C.BAR_BG}; border: 1px solid {C.BORDER}; border-radius: 6px; padding: 14px;"
        )
        sb_lay = QVBoxLayout(summary_box)
        sb_lay.setSpacing(8)

        self.summary_lang_lbl = QLabel("• Language: English (US)", summary_box)
        self.summary_voice_lbl = QLabel("• Voice Personality: Charon", summary_box)
        self.summary_plugins_lbl = QLabel("• Plugins Active: 0 / 36", summary_box)
        self.summary_security_lbl = QLabel("• Confirmation Guard: Code-enforced on destructive actions", summary_box)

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
                get_input_device, get_plugin_config, get_voice, load_api_keys,
            )
            cfg = load_api_keys()

            cur_lang = cfg.get("conversation_language", "en-US")
            for btn in self.lang_btn_group.buttons():
                if btn.property("code") == cur_lang:
                    btn.setChecked(True)
                    break

            cur_voice = get_voice() or "Charon"
            for btn in self.voice_btn_group.buttons():
                if btn.property("voice") == cur_voice:
                    btn.setChecked(True)
                    break

            cur_mic = get_input_device()
            if cur_mic:
                idx = self.mic_combo.findText(cur_mic)
                if idx >= 0:
                    self.mic_combo.setCurrentIndex(idx)

            tg_cfg = get_plugin_config("telegram_remote")
            existing_token = str(tg_cfg.get("bot_token") or cfg.get("telegram_bot_token") or "").strip()
            existing_chat = str(tg_cfg.get("allowed_chat_ids") or cfg.get("telegram_chat_id") or "").strip()
            if existing_token:
                self.tele_token_input.setText(existing_token)
                self.tele_status_lbl.setText("✓ Linked: Existing Telegram Bot credentials loaded.")
                self.tele_status_lbl.show()
            if existing_chat:
                self.tele_chat_input.setText(existing_chat)

            # Sync with SETUP -> PLUGINS (`plugins_enabled`), defaulting missing keys to False
            plugins_dict = cfg.get("plugins_enabled") or {}
            for k, cb in self.checkboxes.items():
                cb.setChecked(bool(plugins_dict.get(k, False)))
            self._update_plugins_count()
        except Exception:
            pass

    def _update_step_display(self):
        self.step_lbl.setText(f"Step {self.current_step} of {self.total_steps}")
        self.stack.setCurrentIndex(self.current_step - 1)

        titles = [
            ("Select Language", "Choose the primary language for voice interactions and HUD displays."),
            ("Microphone & Audio Check", "Verify your microphone input level and speaker output."),
            ("Assistant Voice", "Choose the vocal personality and cadence for JARVIS speech synthesis."),
            ("Phone & Remote Linking", "Pair Telegram to control JARVIS from your phone on the go."),
            ("What should it do?", "Tick only the plugins you want enabled. Unticked plugins stay off in SETUP → PLUGINS."),
            ("Initialization Complete", "Review configured parameters and launch the interface."),
        ]
        t, st = titles[self.current_step - 1]
        self.title_lbl.setText(t)
        self.subtitle_lbl.setText(st)

        self.back_btn.setText("Cancel" if self.current_step == 1 else "Back")
        self.next_btn.setText("Launch JARVIS" if self.current_step == self.total_steps else "Continue")
        self.next_btn.setEnabled(True)

        if self.current_step == 2:
            if self.isVisible():
                self._start_mic_monitor()
        else:
            self._stop_mic_monitor()

        if self.current_step == self.total_steps:
            selected_lang = "English"
            for b in self.lang_btn_group.buttons():
                if b.isChecked():
                    selected_lang = b.text()
                    break

            selected_voice = "Charon"
            for b in self.voice_btn_group.buttons():
                if b.isChecked():
                    selected_voice = b.property("voice")
                    break

            active_cnt = sum(1 for cb in self.checkboxes.values() if cb.isChecked())
            self.summary_lang_lbl.setText(f"• Language: {selected_lang}")
            self.summary_voice_lbl.setText(f"• Voice Personality: {selected_voice}")
            self.summary_plugins_lbl.setText(f"• Plugins Active: {active_cnt} / {len(self.checkboxes)}")

    def showEvent(self, event):
        super().showEvent(event)
        if self.current_step == 2:
            self._start_mic_monitor()

    def done(self, result):
        self._stop_mic_monitor()
        super().done(result)

    def closeEvent(self, event):
        self._stop_mic_monitor()
        super().closeEvent(event)

    def _on_back(self):
        if self.current_step > 1:
            self.current_step -= 1
            self._update_step_display()
        else:
            self.reject()

    def _on_next(self):
        if self.current_step == 1:
            sel_code = "en-US"
            for b in self.lang_btn_group.buttons():
                if b.isChecked():
                    sel_code = b.property("code")
                    break
            from memory.config_manager import update_config
            update_config(conversation_language=sel_code)

        elif self.current_step == 2:
            self._stop_mic_monitor()
            from memory.config_manager import save_input_device
            save_input_device(self._selected_mic_name())

        elif self.current_step == 3:
            sel_voice = "Charon"
            for b in self.voice_btn_group.buttons():
                if b.isChecked():
                    sel_voice = b.property("voice")
                    break
            from memory.config_manager import save_voice
            save_voice(sel_voice)

        elif self.current_step == 4:
            tok = "".join((self.tele_token_input.text() or "").split())
            cid = self.tele_chat_input.text().strip()
            if tok or cid:
                from memory.config_manager import get_plugin_config, save_plugin_config
                tg_cfg = get_plugin_config("telegram_remote")
                if tok:
                    tg_cfg["bot_token"] = tok
                if cid:
                    tg_cfg["allowed_chat_ids"] = cid
                save_plugin_config("telegram_remote", tg_cfg)

        elif self.current_step == 5:
            plugins_dict = {k: cb.isChecked() for k, cb in self.checkboxes.items()}
            from memory.config_manager import update_config
            update_config(plugins_enabled=plugins_dict)

        if self.current_step < self.total_steps:
            self.current_step += 1
            self._update_step_display()
        else:
            from memory.config_manager import update_config
            update_config(first_meeting=False, onboarding_completed=True)
            self.accept()
