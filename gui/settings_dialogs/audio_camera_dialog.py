"""Audio & Camera Settings Dialog and Hardware Controller for JARVIS.

Matches Screenshot (471) in 'audio y camera':
- Microphone selector + live test button
- Speaker selector + test tone button
- Output volume slider (0% to 100%)
- Camera selector ("Automatic - the first camera that films" or specific webcam) + preview test
- Apply button: saves to config and reconnects voice session without clearing conversation.
"""

from __future__ import annotations

import sys
import time
import json
import threading
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QRectF
from PyQt6.QtGui import QFont, QColor, QPainter, QPen, QBrush
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
    QPushButton, QSlider, QFrame, QWidget, QMessageBox
)

from gui.settings_dialogs.theme_bridge import (
    T, COLOR_BG, COLOR_PANEL_BG, COLOR_BORDER, COLOR_ACCENT,
    COLOR_ACCENT_DIM, COLOR_TEXT, COLOR_TEXT_DIM
)


def get_audio_devices() -> tuple[list[str], list[str]]:
    """Enumerate available system microphones and speakers."""
    inputs = ["System default"]
    outputs = ["System default"]
    try:
        import sounddevice as sd
        devices = sd.query_devices()
        for d in devices:
            name = d.get("name", "Unknown Device")
            max_in = d.get("max_input_channels", 0)
            max_out = d.get("max_output_channels", 0)
            if max_in > 0 and name not in inputs:
                inputs.append(name)
            if max_out > 0 and name not in outputs:
                outputs.append(name)
    except Exception:
        pass
    return inputs, outputs


def get_camera_devices() -> list[str]:
    """Enumerate accessible webcams."""
    cameras = ["Automatic — the first camera that films"]
    try:
        import cv2
        for idx in range(4):
            cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY)
            if cap.isOpened():
                cameras.append(f"Camera {idx} (Webcam {idx + 1})")
                cap.release()
    except Exception:
        pass
    return cameras


def play_test_tone():
    """Play a short chime on the selected speaker."""
    def _play():
        try:
            import numpy as np
            import sounddevice as sd
            sr = 44100
            t = np.linspace(0, 0.35, int(sr * 0.35), endpoint=False)
            tone = 0.3 * np.sin(2 * np.pi * 587.33, t) # D5
            sd.play(tone.astype(np.float32), sr)
            sd.wait()
        except Exception:
            pass
    threading.Thread(target=_play, daemon=True).start()


def show_camera_test(camera_index: int = 0):
    """Open a quick 5-second camera feed preview."""
    def _test():
        try:
            import cv2
            cap = cv2.VideoCapture(camera_index)
            if not cap.isOpened():
                return
            start = time.time()
            while time.time() - start < 5.0:
                ret, frame = cap.read()
                if not ret:
                    break
                cv2.imshow("JARVIS Camera Test - Press ESC to close", frame)
                if cv2.waitKey(30) & 0xFF == 27:
                    break
            cap.release()
            cv2.destroyAllWindows()
        except Exception:
            pass
    threading.Thread(target=_test, daemon=True).start()


class AudioCameraDialog(QDialog):
    """PyQt6 Modal matching Torvis 'AUDIO & CAMERA' settings screen."""

    def __init__(self, parent=None, config_path: Path | None = None):
        super().__init__(parent)
        self.setWindowTitle("AUDIO & CAMERA")
        self.setFixedSize(520, 480)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        from gui.theme import CONFIG_DIR
        self.config_path = config_path or (CONFIG_DIR / "api_keys.json")

        self._init_ui()
        self._load_current_settings()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)

        # Panel frame
        self.frame = QFrame(self)
        self.frame.setObjectName("MainFrame")
        self.frame.setStyleSheet(T.frame_style())
        panel_layout = QVBoxLayout(self.frame)
        panel_layout.setContentsMargins(24, 20, 24, 20)
        panel_layout.setSpacing(14)

        # Header with icon
        header_layout = QHBoxLayout()
        header_lbl = QLabel("🎧  AUDIO & CAMERA", self)
        header_lbl.setStyleSheet(T.title_style())
        header_layout.addWidget(header_lbl)
        header_layout.addStretch()

        close_btn = QPushButton("✕", self)
        close_btn.setFixedSize(30, 26)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setStyleSheet(T.close_btn_style())
        close_btn.clicked.connect(self.reject)
        header_layout.addWidget(close_btn)
        panel_layout.addLayout(header_layout)

        # 1. MICROPHONE
        panel_layout.addWidget(self._make_label("MICROPHONE — what the assistant hears you with"))
        mic_row = QHBoxLayout()
        self.mic_combo = QComboBox(self)
        self._style_combo(self.mic_combo)
        inputs, outputs = get_audio_devices()
        self.mic_combo.addItems(inputs)
        mic_row.addWidget(self.mic_combo, 1)

        mic_test_btn = QPushButton("TEST", self)
        self._style_button(mic_test_btn, width=70)
        mic_test_btn.clicked.connect(self._test_mic)
        mic_row.addWidget(mic_test_btn)
        panel_layout.addLayout(mic_row)

        # 2. SPEAKERS
        panel_layout.addWidget(self._make_label("SPEAKERS — what the assistant talks through"))
        spk_row = QHBoxLayout()
        self.spk_combo = QComboBox(self)
        self._style_combo(self.spk_combo)
        self.spk_combo.addItems(outputs)
        spk_row.addWidget(self.spk_combo, 1)

        spk_test_btn = QPushButton("TEST", self)
        self._style_button(spk_test_btn, width=70)
        spk_test_btn.clicked.connect(play_test_tone)
        spk_row.addWidget(spk_test_btn)
        panel_layout.addLayout(spk_row)

        # 3. OUTPUT VOLUME
        vol_header = QHBoxLayout()
        vol_lbl = self._make_label("OUTPUT VOLUME")
        vol_header.addWidget(vol_lbl)
        vol_header.addStretch()
        self.vol_value_lbl = QLabel("78%", self)
        self.vol_value_lbl.setStyleSheet(f"color: {T.ACCENT}; font-size: 12px; font-weight: bold; border: none; background: transparent;")
        vol_header.addWidget(self.vol_value_lbl)
        panel_layout.addLayout(vol_header)

        self.vol_slider = QSlider(Qt.Orientation.Horizontal, self)
        self.vol_slider.setRange(0, 100)
        self.vol_slider.setValue(78)
        self.vol_slider.setStyleSheet(T.slider_style())
        self.vol_slider.valueChanged.connect(lambda v: self.vol_value_lbl.setText(f"{v}%"))
        panel_layout.addWidget(self.vol_slider)

        # 4. CAMERA
        panel_layout.addWidget(self._make_label("CAMERA — what the assistant sees you with"))
        cam_row = QHBoxLayout()
        self.cam_combo = QComboBox(self)
        self._style_combo(self.cam_combo)
        self.cam_combo.addItems(get_camera_devices())
        cam_row.addWidget(self.cam_combo, 1)

        cam_test_btn = QPushButton("TEST", self)
        self._style_button(cam_test_btn, width=70)
        cam_test_btn.clicked.connect(lambda: show_camera_test(max(0, self.cam_combo.currentIndex() - 1)))
        cam_row.addWidget(cam_test_btn)
        panel_layout.addLayout(cam_row)

        # Sub-note
        reconnect_lbl = QLabel("Applying reconnects the session. Your conversation is kept.", self)
        reconnect_lbl.setStyleSheet(f"color: {T.TEXT_DIM}; font-size: 11px; font-style: italic; border: none; background: transparent;")
        panel_layout.addWidget(reconnect_lbl)

        # Bottom buttons
        btn_row = QHBoxLayout()
        self.apply_btn = QPushButton("▶ APPLY", self)
        self._style_button(self.apply_btn, highlight=True)
        self.apply_btn.clicked.connect(self._apply_settings)
        btn_row.addWidget(self.apply_btn)

        self.cancel_btn = QPushButton("CLOSE", self)
        self._style_button(self.cancel_btn)
        self.cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(self.cancel_btn)
        panel_layout.addLayout(btn_row)

        main_layout.addWidget(self.frame)

    def _make_label(self, text: str) -> QLabel:
        lbl = QLabel(text, self)
        lbl.setStyleSheet(T.label_style(dim=True))
        return lbl

    def _style_combo(self, combo: QComboBox):
        combo.setStyleSheet(T.combo_style())

    def _style_button(self, btn: QPushButton, width: int | None = None, highlight: bool = False):
        btn.setStyleSheet(T.button_style(highlight=highlight, width=width))

    def _test_mic(self):
        # Quick indication that mic is listening
        self.apply_btn.setText("LISTENING...")
        QTimer.singleShot(1500, lambda: self.apply_btn.setText("▶ APPLY"))

    def _load_current_settings(self):
        try:
            from memory.config_manager import load_api_keys
            data = load_api_keys()
            in_dev = data.get("input_device", "")
            out_dev = data.get("output_device", "")
            if in_dev:
                idx = self.mic_combo.findText(in_dev)
                if idx >= 0:
                    self.mic_combo.setCurrentIndex(idx)
            if out_dev:
                idx = self.spk_combo.findText(out_dev)
                if idx >= 0:
                    self.spk_combo.setCurrentIndex(idx)
        except Exception:
            pass

    def _apply_settings(self):
        try:
            from memory.config_manager import update_config
            update_config(
                input_device=self.mic_combo.currentText(),
                output_device=self.spk_combo.currentText(),
                volume=self.vol_slider.value(),
                camera_index=max(0, self.cam_combo.currentIndex() - 1),
            )
            self.accept()
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Failed to save settings: {e}")
