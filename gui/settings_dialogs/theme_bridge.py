"""
theme_bridge.py — Dynamic HUD Theme Provider for JARVIS Settings Dialogs.

Synchronizes all dialog colors (borders, titles, buttons, inputs, backgrounds)
with the active theme from Customize Assistant (gui.theme.C).
"""

from __future__ import annotations
from gui.theme import C


class DialogTheme:
    """Always resolves dynamically from C so color adjustments apply instantly."""

    @property
    def BG(self) -> str:
        return C.BG

    @property
    def PANEL_BG(self) -> str:
        return C.PANEL

    @property
    def PANEL2_BG(self) -> str:
        return C.PANEL2

    @property
    def BORDER(self) -> str:
        return C.BORDER

    @property
    def BORDER_B(self) -> str:
        return C.BORDER_B

    @property
    def BORDER_A(self) -> str:
        return C.BORDER_A

    @property
    def ACCENT(self) -> str:
        return C.PRI

    @property
    def ACCENT_DIM(self) -> str:
        return C.PRI_DIM

    @property
    def PRI_GHO(self) -> str:
        return C.PRI_GHO

    @property
    def TEXT(self) -> str:
        return C.TEXT

    @property
    def TEXT_DIM(self) -> str:
        return C.TEXT_DIM

    @property
    def TEXT_MED(self) -> str:
        return C.TEXT_MED

    @property
    def WHITE(self) -> str:
        return C.WHITE

    @property
    def DARK(self) -> str:
        return C.DARK

    @property
    def GREEN(self) -> str:
        return C.GREEN

    @property
    def RED(self) -> str:
        return C.RED

    @property
    def ORANGE(self) -> str:
        return C.ACC

    # Common Stylesheets matching Customize Assistant
    def frame_style(self) -> str:
        return f"""
            QFrame#MainFrame, QFrame#DialogFrame {{
                background-color: rgba(0, 8, 14, 250);
                border: 1px solid {self.BORDER_B};
                border-radius: 6px;
            }}
        """

    def title_style(self) -> str:
        return f"color: {self.ACCENT}; font-size: 13px; font-weight: bold; border: none; background: transparent;"

    def label_style(self, dim: bool = True) -> str:
        color = self.TEXT_DIM if dim else self.TEXT
        return f"color: {color}; font-size: 10px; font-weight: bold; border: none; background: transparent;"

    def close_btn_style(self) -> str:
        return f"""
            QPushButton {{
                background-color: transparent;
                color: {self.TEXT_DIM};
                border: 1px solid {self.BORDER};
                border-radius: 3px;
                font-size: 12px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: {self.PRI_GHO};
                border-color: {self.ACCENT};
                color: {self.WHITE};
            }}
            QPushButton:pressed {{
                border-color: {self.RED};
                color: {self.RED};
            }}
        """

    def input_style(self) -> str:
        return f"""
            QLineEdit, QTextEdit, QTextBrowser {{
                background-color: #000d14;
                color: {self.TEXT};
                border: 1px solid {self.BORDER};
                border-radius: 3px;
                padding: 5px 8px;
                font-size: 11px;
            }}
            QLineEdit:focus, QTextEdit:focus {{
                border-color: {self.ACCENT};
            }}
        """

    def combo_style(self) -> str:
        return f"""
            QComboBox {{
                background-color: #000d14;
                color: {self.TEXT};
                border: 1px solid {self.BORDER};
                border-radius: 3px;
                padding: 4px 8px;
                font-size: 11px;
            }}
            QComboBox:focus {{
                border-color: {self.ACCENT};
            }}
            QComboBox QAbstractItemView {{
                background-color: #01121c;
                color: {self.TEXT};
                border: 1px solid {self.BORDER_B};
                selection-background-color: {self.PRI_GHO};
                selection-color: {self.ACCENT};
            }}
        """

    def button_style(self, highlight: bool = False, destructive: bool = False, width: int | None = None) -> str:
        if destructive:
            bg = "transparent"
            border = self.RED
            color = self.RED
            hover_bg = "rgba(255, 51, 85, 0.2)"
        elif highlight:
            bg = self.PRI_GHO
            border = self.ACCENT
            color = self.ACCENT
            hover_bg = self.ACCENT_DIM
        else:
            bg = "transparent"
            border = self.BORDER
            color = self.TEXT_MED
            hover_bg = self.PRI_GHO

        w_str = f"min-width: {width}px;" if width else ""
        return f"""
            QPushButton {{
                background-color: {bg};
                color: {color};
                border: 1px solid {border};
                border-radius: 3px;
                padding: 5px 12px;
                font-size: 11px;
                font-weight: bold;
                {w_str}
            }}
            QPushButton:hover {{
                background-color: {hover_bg};
                border-color: {self.ACCENT if not destructive else self.RED};
                color: {self.WHITE if not destructive else self.RED};
            }}
            QPushButton:disabled {{
                color: {self.TEXT_DIM};
                border-color: {self.BORDER};
                background-color: transparent;
            }}
        """

    def scrollbar_style(self) -> str:
        return f"""
            QScrollBar:vertical {{
                background: rgba(0, 13, 20, 180);
                width: 8px;
                margin: 0px;
                border-radius: 4px;
            }}
            QScrollBar::handle:vertical {{
                background: {self.BORDER_B};
                border-radius: 4px;
                min-height: 24px;
            }}
            QScrollBar::handle:vertical:hover {{
                background: {self.ACCENT};
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
                height: 0px;
            }}
        """

    def section_title_style(self) -> str:
        return f"color: {self.ACCENT}; font-size: 13px; font-weight: bold; border: none; background: transparent;"

    def radio_style(self) -> str:
        return f"""
            QRadioButton {{
                color: {self.TEXT};
                font-size: 12px;
                font-weight: bold;
                border: none;
                background: transparent;
            }}
            QRadioButton::indicator {{
                width: 14px;
                height: 14px;
                border: 1px solid {self.BORDER};
                border-radius: 7px;
                background: {self.PANEL2_BG};
            }}
            QRadioButton::indicator:checked {{
                background: {self.ACCENT};
                border-color: #ffffff;
            }}
        """

    def checkbox_style(self) -> str:
        return f"""
            QCheckBox {{
                color: {self.TEXT};
                font-size: 12px;
                font-weight: bold;
                border: none;
                background: transparent;
                margin-top: 3px;
            }}
            QCheckBox::indicator {{
                width: 14px;
                height: 14px;
                border: 1px solid {self.BORDER};
                border-radius: 2px;
                background: {self.PANEL2_BG};
            }}
            QCheckBox::indicator:checked {{
                background: {self.ACCENT};
                border-color: {self.ACCENT};
            }}
        """

    def slider_style(self) -> str:
        return f"""
            QSlider::groove:horizontal {{
                border: 1px solid {self.BORDER};
                height: 4px;
                background: {self.PANEL2_BG};
                border-radius: 2px;
            }}
            QSlider::sub-page:horizontal {{
                background: {self.ACCENT};
                border-radius: 2px;
            }}
            QSlider::handle:horizontal {{
                background: {self.ACCENT};
                border: 1px solid #ffffff;
                width: 14px;
                margin-top: -5px;
                margin-bottom: -5px;
                border-radius: 7px;
            }}
        """



T = DialogTheme()


class _ColorRef:
    """Dynamic color proxy that resolves to the active theme attribute on string interpolation."""

    def __init__(self, key: str):
        self._key = key

    def __str__(self) -> str:
        return getattr(T, self._key)

    def __repr__(self) -> str:
        return getattr(T, self._key)

    def __format__(self, format_spec: str) -> str:
        return format(getattr(T, self._key), format_spec)


COLOR_BG = _ColorRef("BG")
COLOR_PANEL_BG = _ColorRef("PANEL_BG")
COLOR_BORDER = _ColorRef("BORDER")
COLOR_ACCENT = _ColorRef("ACCENT")
COLOR_ACCENT_DIM = _ColorRef("ACCENT_DIM")
COLOR_TEXT = _ColorRef("TEXT")
COLOR_TEXT_DIM = _ColorRef("TEXT_DIM")
COLOR_ORANGE = _ColorRef("ORANGE")
COLOR_GREEN = _ColorRef("GREEN")

