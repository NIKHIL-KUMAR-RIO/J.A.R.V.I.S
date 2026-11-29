"""
gui/settings_dialogs/customize_assistant_dialog.py — Customize Assistant Dialog & Color Wheel Theme Manager.

Matches the Torvis / JARVIS 'CUSTOMISE ASSISTANT' specification & screenshot:
- APP LANGUAGE: menu language dropdown
- ASSISTANT NAME: input field with dynamic "The wake word stays 'Hey <name>'." note
- YOUR NAME: input field (how the assistant addresses you)
- PERSONALITY: multi-line prompt wishes (e.g. response_length: keep replies short)
- ASSISTANT VOICE: horizontal button row (Arthur, Julian, Sterling, Ivy, Clara) + [▶ Listen]
- LANGUAGE YOU SPEAK: spoken language dropdown with explanatory subtext
- UI COLOUR: interactive circular hue color wheel with draggable white handle and [DEFAULT] button
- Bottom boxes: [APPLY CHANGES] and [CANCEL]
"""

from __future__ import annotations

import math
import sys
import threading
from pathlib import Path

from PyQt6.QtCore import Qt, QPointF, pyqtSignal
from PyQt6.QtGui import (
    QPainter, QColor, QPen, QBrush, QConicalGradient, QMouseEvent, QFont
)
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QTextEdit, QComboBox, QFrame, QWidget, QButtonGroup,
    QScrollArea
)

from gui.theme import C, apply_ui_accent, DEFAULT_UI_COLOR, current_palette, retheme_all_widgets
from gui.settings_dialogs.theme_bridge import T

# Map human-friendly names to Gemini Live prebuilt voices
VOICE_MAP = {
    "arthur": "Charon",
    "julian": "Puck",
    "sterling": "Fenrir",
    "ivy": "Aoede",
    "clara": "Kore",
}
REV_VOICE_MAP = {v.lower(): k for k, v in VOICE_MAP.items()}


class ColorWheelWidget(QWidget):
    """Circular hue color wheel with interactive draggable handle and center preview."""

    colorChanged = pyqtSignal(str)

    def __init__(self, parent=None, initial_color: str = DEFAULT_UI_COLOR):
        super().__init__(parent)
        self.setFixedSize(160, 160)
        self.current_color = QColor(initial_color)
        self.current_angle = self.current_color.hueF() * 2 * math.pi
        self.radius = 65
        self.inner_radius = 42

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        center = QPointF(self.width() / 2, self.height() / 2)

        # Draw conical gradient rainbow ring
        gradient = QConicalGradient(center, 0)
        for deg in range(0, 360, 30):
            col = QColor.fromHsv(deg, 220, 240)
            gradient.setColorAt(deg / 360.0, col)
        gradient.setColorAt(1.0, QColor.fromHsv(0, 220, 240))

        # Outer ring
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(gradient))
        painter.drawEllipse(center, self.radius, self.radius)

        # Inner cutout circle showing selected color
        painter.setBrush(QBrush(self.current_color))
        painter.setPen(QPen(QColor(C.BORDER_B), 2))
        painter.drawEllipse(center, self.inner_radius, self.inner_radius)

        # Draggable handle circle
        handle_r = (self.radius + self.inner_radius) / 2
        hx = center.x() + handle_r * math.cos(self.current_angle)
        hy = center.y() - handle_r * math.sin(self.current_angle)

        painter.setPen(QPen(QColor("#000000"), 2))
        painter.setBrush(QBrush(QColor("#ffffff")))
        painter.drawEllipse(QPointF(hx, hy), 7, 7)

    def mousePressEvent(self, event: QMouseEvent):
        self._update_from_pos(event.position())

    def mouseMoveEvent(self, event: QMouseEvent):
        if event.buttons() & Qt.MouseButton.LeftButton:
            self._update_from_pos(event.position())

    def _update_from_pos(self, pos: QPointF):
        center = QPointF(self.width() / 2, self.height() / 2)
        dx = pos.x() - center.x()
        dy = -(pos.y() - center.y())
        self.current_angle = math.atan2(dy, dx)
        if self.current_angle < 0:
            self.current_angle += 2 * math.pi

        hue = int((self.current_angle / (2 * math.pi)) * 360) % 360
        self.current_color = QColor.fromHsv(hue, 220, 250)
        self.colorChanged.emit(self.current_color.name())
        self.update()

    def set_color(self, hex_color: str):
        self.current_color = QColor(hex_color)
        self.current_angle = self.current_color.hueF() * 2 * math.pi
        self.update()


class CustomizeAssistantDialog(QDialog):
    """Full-featured Customise Assistant dialog matching the official specification."""

    saved = pyqtSignal(str, str, str, str)  # (assistant_name, user_name, ui_color, voice_name)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("CUSTOMISE ASSISTANT")
        self.setFixedWidth(490)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        self.on_preview = None
        self._initial_color = DEFAULT_UI_COLOR

        self._init_ui()
        self._load_settings()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(8, 8, 8, 8)

        self.frame = QFrame(self)
        self.frame.setObjectName("MainFrame")
        self.frame.setStyleSheet(f"""
            QFrame#MainFrame {{
                background-color: rgba(0, 10, 18, 250);
                border: 1px solid {C.BORDER_B};
                border-radius: 8px;
            }}
        """)
        panel_layout = QVBoxLayout(self.frame)
        panel_layout.setContentsMargins(20, 16, 20, 16)
        panel_layout.setSpacing(8)

        # ── Header ────────────────────────────────────────────────────────────
        header = QHBoxLayout()
        title_icon = QLabel("⚙", self)
        title_icon.setStyleSheet(f"color: {C.PRI}; font-size: 15px; background: transparent; border: none;")
        header.addWidget(title_icon)

        title_lbl = QLabel("CUSTOMISE ASSISTANT", self)
        title_lbl.setStyleSheet(f"color: {C.PRI}; font-size: 13px; font-weight: bold; letter-spacing: 1px; background: transparent; border: none;")
        header.addWidget(title_lbl)
        header.addStretch()

        close_btn = QPushButton("✕", self)
        close_btn.setFixedSize(28, 24)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setStyleSheet(T.close_btn_style())
        close_btn.clicked.connect(self._on_cancel)
        header.addWidget(close_btn)
        panel_layout.addLayout(header)

        # ── Scroll Area for all options ───────────────────────────────────────
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("background: transparent; border: none;")
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        content = QWidget()
        content.setStyleSheet("background: transparent;")
        c_lay = QVBoxLayout(content)
        c_lay.setContentsMargins(0, 4, 0, 4)
        c_lay.setSpacing(9)

        # 1. APP LANGUAGE
        c_lay.addWidget(self._make_label("APP LANGUAGE — menus (restarts the app)"))
        self.app_lang_combo = QComboBox(content)
        self._style_combo(self.app_lang_combo)
        self.app_lang_combo.addItems(["English", "Español", "Français", "Deutsch", "Italiano", "Türkçe"])
        c_lay.addWidget(self.app_lang_combo)

        # 2. ASSISTANT NAME
        c_lay.addWidget(self._make_label("ASSISTANT NAME"))
        self.name_input = QLineEdit(content)
        self._style_input(self.name_input)
        self.name_input.textChanged.connect(self._update_wake_subtext)
        c_lay.addWidget(self.name_input)

        self.wake_subtext = QLabel(content)
        self.wake_subtext.setStyleSheet(f"color: {C.TEXT_DIM}; font-size: 10px; background: transparent; border: none;")
        c_lay.addWidget(self.wake_subtext)

        # 3. YOUR NAME (optional)
        c_lay.addWidget(self._make_label("YOUR NAME  (optional)"))
        self.user_name_input = QLineEdit(content)
        self.user_name_input.setPlaceholderText("How the assistant should call you — leave empty for none")
        self._style_input(self.user_name_input)
        c_lay.addWidget(self.user_name_input)

        # 4. PERSONALITY (optional)
        c_lay.addWidget(self._make_label("PERSONALITY  (optional)"))
        self.personality_edit = QTextEdit(content)
        self.personality_edit.setPlaceholderText("response_length: keep replies short\n- Be concise and witty\n- Give technical facts first")
        self.personality_edit.setFixedHeight(58)
        self.personality_edit.setStyleSheet(f"""
            QTextEdit {{
                background-color: #000d14;
                color: {C.TEXT};
                border: 1px solid {C.BORDER};
                border-radius: 4px;
                font-size: 11px;
                padding: 5px;
            }}
            QTextEdit:focus {{
                border-color: {C.PRI};
            }}
        """)
        c_lay.addWidget(self.personality_edit)

        # 5. ASSISTANT VOICE
        c_lay.addWidget(self._make_label("ASSISTANT VOICE"))
        voice_row = QHBoxLayout()
        voice_row.setSpacing(6)
        self.voice_group = QButtonGroup(content)
        self.voice_buttons = {}

        for voice_name in ["Arthur", "Julian", "Sterling", "Ivy", "Clara"]:
            btn = QPushButton(voice_name, content)
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self._style_voice_btn(btn)
            self.voice_group.addButton(btn)
            self.voice_buttons[voice_name.lower()] = btn
            voice_row.addWidget(btn)

        self.voice_buttons["arthur"].setChecked(True)
        c_lay.addLayout(voice_row)

        listen_btn = QPushButton("▶  Listen", content)
        listen_btn.setFixedWidth(85)
        listen_btn.setFixedHeight(26)
        listen_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        listen_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: transparent;
                color: {C.TEXT_MED};
                border: 1px solid {C.BORDER};
                border-radius: 3px;
                font-size: 10px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: {C.PRI_GHO};
                border-color: {C.PRI};
                color: {C.WHITE};
            }}
        """)
        listen_btn.clicked.connect(self._preview_voice)
        c_lay.addWidget(listen_btn)

        # 6. LANGUAGE YOU SPEAK
        c_lay.addWidget(self._make_label("LANGUAGE YOU SPEAK"))
        self.spoken_lang_combo = QComboBox(content)
        self._style_combo(self.spoken_lang_combo)
        self.spoken_lang_combo.addItems([
            "English", "Spanish", "French", "German", "Italian",
            "Hindi", "Turkish", "Auto-detect"
        ])
        c_lay.addWidget(self.spoken_lang_combo)

        lang_sub = QLabel("It understands you and answers out loud in this language. If it answers in the wrong one, choose yours here.", content)
        lang_sub.setWordWrap(True)
        lang_sub.setStyleSheet(f"color: {C.TEXT_DIM}; font-size: 10px; background: transparent; border: none;")
        c_lay.addWidget(lang_sub)

        # 7. UI COLOUR
        color_hdr = QHBoxLayout()
        color_hdr.addWidget(self._make_label("UI COLOUR — drag the handle"))
        color_hdr.addStretch()

        self.default_color_btn = QPushButton("DEFAULT", content)
        self.default_color_btn.setFixedWidth(75)
        self.default_color_btn.setFixedHeight(22)
        self.default_color_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.default_color_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: transparent;
                color: {C.PRI};
                border: 1px solid {C.BORDER};
                border-radius: 3px;
                font-size: 10px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                border-color: {C.PRI};
                background-color: {C.PRI_GHO};
            }}
        """)
        self.default_color_btn.clicked.connect(self._reset_color)
        color_hdr.addWidget(self.default_color_btn)
        c_lay.addLayout(color_hdr)

        wheel_row = QHBoxLayout()
        self.wheel = ColorWheelWidget(content)
        self.wheel.colorChanged.connect(self._on_color_dragged)
        wheel_row.addStretch()
        wheel_row.addWidget(self.wheel)
        wheel_row.addStretch()
        c_lay.addLayout(wheel_row)

        scroll.setWidget(content)
        panel_layout.addWidget(scroll, 1)

        # ── Bottom Action Boxes: [APPLY CHANGES] and [CANCEL] ─────────────────
        btn_box = QHBoxLayout()
        btn_box.setSpacing(12)

        self.apply_btn = QPushButton("APPLY CHANGES", self.frame)
        self.apply_btn.setFixedHeight(34)
        self.apply_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.apply_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {C.PRI_GHO};
                color: {C.PRI};
                border: 1px solid {C.PRI};
                border-radius: 4px;
                font-size: 11px;
                font-weight: bold;
                letter-spacing: 1px;
            }}
            QPushButton:hover {{
                background-color: {C.PRI};
                color: #000000;
            }}
            QPushButton:pressed {{
                background-color: {C.PRI_DIM};
            }}
        """)
        self.apply_btn.clicked.connect(self._on_apply)
        btn_box.addWidget(self.apply_btn, 1)

        self.cancel_btn = QPushButton("CANCEL", self.frame)
        self.cancel_btn.setFixedHeight(34)
        self.cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: transparent;
                color: {C.TEXT_MED};
                border: 1px solid {C.BORDER};
                border-radius: 4px;
                font-size: 11px;
                font-weight: bold;
                letter-spacing: 1px;
            }}
            QPushButton:hover {{
                border-color: {C.RED};
                color: {C.RED};
            }}
        """)
        self.cancel_btn.clicked.connect(self._on_cancel)
        btn_box.addWidget(self.cancel_btn, 1)

        panel_layout.addLayout(btn_box)
        main_layout.addWidget(self.frame)

        # Size dialog to fit nicely within current screen
        self.adjustSize()
        self.resize(490, min(690, 720))

    def _make_label(self, text: str) -> QLabel:
        lbl = QLabel(text, self)
        lbl.setStyleSheet(f"color: {C.PRI_DIM}; font-size: 9px; font-weight: bold; letter-spacing: 0.8px; background: transparent; border: none;")
        return lbl

    def _style_input(self, inp: QLineEdit):
        inp.setStyleSheet(f"""
            QLineEdit {{
                background-color: #000d14;
                color: {C.TEXT};
                border: 1px solid {C.BORDER};
                border-radius: 4px;
                padding: 6px 10px;
                font-size: 12px;
            }}
            QLineEdit:focus {{
                border-color: {C.PRI};
            }}
        """)

    def _style_combo(self, combo: QComboBox):
        combo.setStyleSheet(f"""
            QComboBox {{
                background-color: #000d14;
                color: {C.TEXT};
                border: 1px solid {C.BORDER};
                border-radius: 4px;
                padding: 5px 10px;
                font-size: 11px;
            }}
            QComboBox:focus {{
                border-color: {C.PRI};
            }}
            QComboBox::drop-down {{
                border: none;
                width: 20px;
            }}
            QComboBox QAbstractItemView {{
                background-color: #01121c;
                color: {C.TEXT};
                border: 1px solid {C.BORDER_B};
                selection-background-color: {C.PRI_GHO};
                selection-color: {C.PRI};
            }}
        """)

    def _style_voice_btn(self, btn: QPushButton):
        btn.setStyleSheet(f"""
            QPushButton {{
                background-color: transparent;
                color: {C.TEXT_MED};
                border: 1px solid {C.BORDER};
                border-radius: 4px;
                padding: 6px 12px;
                font-size: 11px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                border-color: {C.PRI_DIM};
                color: {C.WHITE};
            }}
            QPushButton:checked {{
                background-color: {C.PRI_GHO};
                border: 1px solid {C.PRI};
                color: {C.PRI};
            }}
        """)

    def _update_wake_subtext(self, text: str):
        name = text.strip() or "JARVIS"
        self.wake_subtext.setText(f'It answers to this name everywhere. The wake word stays "Hey {name}".')

    def _on_color_dragged(self, hex_color: str):
        if self.on_preview:
            try:
                self.on_preview(hex_color)
            except Exception:
                pass

    def _reset_color(self):
        self.wheel.set_color(DEFAULT_UI_COLOR)
        self._on_color_dragged(DEFAULT_UI_COLOR)

    def _preview_voice(self):
        def _play():
            try:
                import winsound
                # Play pleasant 3-tone chime preview
                winsound.Beep(523, 100)
                winsound.Beep(659, 100)
                winsound.Beep(784, 150)
            except Exception:
                pass
        threading.Thread(target=_play, daemon=True).start()

    def _load_settings(self):
        try:
            from memory.config_manager import load_api_keys
            cfg = load_api_keys()

            asst_name = cfg.get("assistant_name") or "JARVIS"
            self.name_input.setText(asst_name)
            self._update_wake_subtext(asst_name)

            self.user_name_input.setText(cfg.get("user_name", ""))
            self.personality_edit.setPlainText(cfg.get("personality", ""))

            # Map voice
            raw_voice = (cfg.get("voice_name") or cfg.get("service_voice") or "Charon").lower()
            mapped = REV_VOICE_MAP.get(raw_voice, raw_voice)
            if mapped in self.voice_buttons:
                self.voice_buttons[mapped].setChecked(True)

            # Language
            spoken_lang = cfg.get("conversation_language", "English")
            idx = self.spoken_lang_combo.findText(spoken_lang)
            if idx != -1:
                self.spoken_lang_combo.setCurrentIndex(idx)

            app_lang = cfg.get("app_language", "English")
            a_idx = self.app_lang_combo.findText(app_lang)
            if a_idx != -1:
                self.app_lang_combo.setCurrentIndex(a_idx)

            # UI Color
            col = cfg.get("ui_color") or DEFAULT_UI_COLOR
            self._initial_color = col
            self.wheel.set_color(col)
        except Exception:
            pass

    def _on_apply(self):
        try:
            from memory.config_manager import update_config, save_voice

            # Resolve voice selection
            selected_voice_key = "arthur"
            for v_name, btn in self.voice_buttons.items():
                if btn.isChecked():
                    selected_voice_key = v_name
                    break
            gemini_voice = VOICE_MAP.get(selected_voice_key, "Charon")
            save_voice(gemini_voice)

            name = self.name_input.text().strip() or "JARVIS"
            user_name = self.user_name_input.text().strip()
            personality = self.personality_edit.toPlainText().strip()
            color = self.wheel.current_color.name()
            spoken_lang = self.spoken_lang_combo.currentText()
            app_lang = self.app_lang_combo.currentText()

            update_config(
                assistant_name=name,
                user_name=user_name,
                personality=personality,
                ui_color=color,
                conversation_language=spoken_lang,
                app_language=app_lang,
            )

            # Apply UI theme
            apply_ui_accent(color)

            # Emit saved signal so MainWindow updates immediately
            self.saved.emit(name, user_name, color, gemini_voice)
            self.accept()
        except Exception as e:
            self.accept()

    def _on_cancel(self):
        # Revert previewed color back to initial color
        if self._initial_color:
            try:
                apply_ui_accent(self._initial_color)
                if self.on_preview:
                    self.on_preview(self._initial_color)
            except Exception:
                pass
        self.reject()
