"""
gui/settings_dialogs/connected_apps_dialog.py — Connected Apps & MCP Client Dialog.

Faithfully implements the Torvis Connected Apps UI:
- Single window with QStackedWidget: Page 0 = List View, Page 1 = Details / Connect View.
- Zero overlapping dialogs; one unified header ("Connected apps") and close button.
- Matches Torvis Image 2: App name, publisher line (green if official), description,
  divider, connection explanation, exact URL/command preview, input fields with wrapping help,
  "Ways to connect" pill selector with green highlight, and Back/Connect buttons at bottom right.
- Full hover, pressed, focus, and pointer cursor states on every clickable item.
- Reconnect shows live progress; remove asks for confirmation.
- Safe, responsive scaling supporting 100%, 125%, 150% display scaling.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from PyQt6.QtCore import Qt, pyqtSignal, QObject
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QFrame, QScrollArea, QWidget, QMessageBox,
    QStackedWidget, QSizePolicy
)

from gui.settings_dialogs.theme_bridge import T
from core.mcp_registry import get_registry_searcher
from core.mcp_client import get_app_manager
from core.credential_store import get_credential_store


class RegistryBridge(QObject):
    """Bridge for cross-thread search results to Qt GUI thread."""
    results_ready = pyqtSignal(list, bool)
    search_error = pyqtSignal(str)


# ── Hover & Button Styles ───────────────────────────────────────────────────────

BTN_SEARCH_STYLE = f"""
    QPushButton {{
        background-color: transparent;
        color: {T.ACCENT};
        border: 1px solid {T.ACCENT};
        border-radius: 4px;
        font-size: 11px;
        font-weight: bold;
        padding: 5px 12px;
    }}
    QPushButton:hover {{
        background-color: {T.ACCENT};
        color: #000d14;
    }}
    QPushButton:pressed {{
        background-color: #00a0cc;
        border-color: #00a0cc;
        color: #000d14;
    }}
    QPushButton:focus {{
        border: 1px solid #ffffff;
    }}
    QPushButton:disabled {{
        color: {T.TEXT_DIM};
        border-color: {T.BORDER};
        background-color: transparent;
    }}
"""

BTN_CHOOSE_STYLE = f"""
    QPushButton {{
        background-color: transparent;
        color: {T.ACCENT};
        border: 1px solid {T.ACCENT};
        border-radius: 4px;
        font-size: 11px;
        font-weight: bold;
        padding: 3px 12px;
    }}
    QPushButton:hover {{
        background-color: {T.ACCENT};
        color: #000d14;
    }}
    QPushButton:pressed {{
        background-color: #00a0cc;
        border-color: #00a0cc;
        color: #000d14;
    }}
    QPushButton:focus {{
        border: 1px solid #ffffff;
    }}
"""

BTN_ACTION_STYLE = f"""
    QPushButton {{
        background-color: transparent;
        color: {T.ACCENT};
        border: 1px solid {T.BORDER};
        border-radius: 3px;
        font-size: 11px;
        padding: 3px 8px;
    }}
    QPushButton:hover {{
        background-color: rgba(0, 210, 255, 0.15);
        border-color: {T.ACCENT};
        color: #ffffff;
    }}
    QPushButton:pressed {{
        background-color: rgba(0, 210, 255, 0.3);
        border-color: {T.ACCENT};
    }}
    QPushButton:focus {{
        border-color: {T.ACCENT};
    }}
"""

BTN_REMOVE_STYLE = """
    QPushButton {
        color: #ff6b6b;
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: 3px;
        font-size: 12px;
        font-weight: bold;
        padding: 2px 5px;
    }
    QPushButton:hover {
        color: #ffffff;
        background-color: #ff3355;
        border-color: #ff3355;
    }
    QPushButton:pressed {
        background-color: #cc2244;
        border-color: #cc2244;
    }
    QPushButton:focus {
        border-color: #ff3355;
    }
"""

BTN_BACK_STYLE = f"""
    QPushButton {{
        background-color: transparent;
        color: {T.TEXT_MED};
        border: 1px solid {T.BORDER};
        border-radius: 4px;
        font-size: 11px;
        font-weight: bold;
        padding: 6px 16px;
    }}
    QPushButton:hover {{
        background-color: rgba(0, 210, 255, 0.12);
        border-color: {T.ACCENT};
        color: #ffffff;
    }}
    QPushButton:pressed {{
        background-color: rgba(0, 210, 255, 0.25);
    }}
    QPushButton:focus {{
        border-color: {T.ACCENT};
    }}
"""

BTN_CONNECT_STYLE = f"""
    QPushButton {{
        background-color: rgba(0, 210, 255, 0.1);
        color: {T.ACCENT};
        border: 1px solid {T.ACCENT};
        border-radius: 4px;
        font-size: 11px;
        font-weight: bold;
        padding: 6px 18px;
    }}
    QPushButton:hover {{
        background-color: {T.ACCENT};
        color: #000d14;
    }}
    QPushButton:pressed {{
        background-color: #00a0cc;
        border-color: #00a0cc;
        color: #000d14;
    }}
    QPushButton:focus {{
        border: 1px solid #ffffff;
    }}
    QPushButton:disabled {{
        color: {T.TEXT_DIM};
        border-color: {T.BORDER};
        background-color: transparent;
    }}
"""

BTN_ADVANCED_STYLE = f"""
    QPushButton {{
        color: {T.ACCENT_DIM};
        font-size: 11px;
        font-weight: bold;
        border: none;
        background: transparent;
        text-align: left;
        padding: 3px 0px;
    }}
    QPushButton:hover {{
        color: {T.ACCENT};
    }}
    QPushButton:pressed {{
        color: #ffffff;
    }}
    QPushButton:focus {{
        color: {T.ACCENT};
    }}
"""

METHOD_PILL_SELECTED = """
    QPushButton {
        background-color: rgba(0, 255, 136, 0.12);
        color: #00ff88;
        border: 1px solid #00ff88;
        border-radius: 4px;
        font-size: 11px;
        font-weight: bold;
        padding: 4px 10px;
    }
    QPushButton:hover {
        background-color: rgba(0, 255, 136, 0.25);
    }
"""

METHOD_PILL_UNSELECTED = f"""
    QPushButton {{
        background-color: #000d14;
        color: #66a3cc;
        border: 1px solid {T.BORDER};
        border-radius: 4px;
        font-size: 11px;
        padding: 4px 10px;
    }}
    QPushButton:hover {{
        border-color: {T.ACCENT};
        color: #ffffff;
        background-color: rgba(0, 210, 255, 0.1);
    }}
    QPushButton:pressed {{
        border-color: #00ff88;
    }}
    QPushButton:focus {{
        border-color: {T.ACCENT};
    }}
"""


class ServerCardWidget(QFrame):
    """Widget matching the Torvis server card in the FOUND scroll area."""

    def __init__(self, item: Dict[str, Any], on_choose_callback, parent=None):
        super().__init__(parent)
        self.item = item
        self.on_choose_callback = on_choose_callback
        self._init_ui()

    def _init_ui(self):
        self.setObjectName("ServerCard")
        self.setStyleSheet(f"""
            QFrame#ServerCard {{
                background-color: #00101a;
                border: 1px solid {T.BORDER};
                border-radius: 4px;
                padding: 4px;
            }}
            QFrame#ServerCard:hover {{
                border-color: {T.ACCENT};
            }}
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(4)

        # Top row: Title and Choose Button
        top_row = QHBoxLayout()
        title_lbl = QLabel(self.item.get("title", "Server"), self)
        title_lbl.setStyleSheet("color: #ffffff; font-size: 13px; font-weight: bold; border: none;")
        top_row.addWidget(title_lbl, 1)

        choose_btn = QPushButton("Choose", self)
        choose_btn.setFixedSize(76, 26)
        choose_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        choose_btn.setStyleSheet(BTN_CHOOSE_STYLE)
        choose_btn.clicked.connect(lambda: self.on_choose_callback(self.item))
        top_row.addWidget(choose_btn)
        layout.addLayout(top_row)

        # Publisher row
        pub_text = self.item.get("publisher", "")
        is_official = self.item.get("is_official", False)
        pub_color = "#00ff88" if is_official else "#5ea8d6"

        pub_lbl = QLabel(pub_text, self)
        pub_lbl.setStyleSheet(f"color: {pub_color}; font-size: 11px; font-weight: bold; border: none;")
        layout.addWidget(pub_lbl)

        # Description
        desc_lbl = QLabel(self.item.get("description", ""), self)
        desc_lbl.setWordWrap(True)
        desc_lbl.setStyleSheet(f"color: {T.TEXT_DIM}; font-size: 11px; border: none; line-height: 1.3;")
        layout.addWidget(desc_lbl)


class ConnectedAppsDialog(QDialog):
    """
    PyQt6 Modal matching Torvis 'CONNECTED APPS' screen and behavior.
    Uses a single QStackedWidget to cleanly switch between the List view and Details view.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("CONNECTED APPS")
        self.setFixedSize(560, 620)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        self.app_manager = get_app_manager()
        self.searcher = get_registry_searcher()
        self.cred_store = get_credential_store()

        self.bridge = RegistryBridge()
        self.bridge.results_ready.connect(self._on_search_results_ready)
        self.bridge.search_error.connect(self._on_search_error)

        # Current details state
        self._current_item: Optional[Dict[str, Any]] = None
        self._available_methods: List[Dict[str, Any]] = []
        self._selected_method_idx: int = 0
        self._secret_inputs: Dict[str, QLineEdit] = {}

        self._init_ui()
        self._refresh_your_apps()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)

        self.frame = QFrame(self)
        self.frame.setObjectName("MainFrame")
        self.frame.setStyleSheet(T.frame_style())
        panel_layout = QVBoxLayout(self.frame)
        panel_layout.setContentsMargins(22, 18, 22, 18)
        panel_layout.setSpacing(10)

        # UNIFIED HEADER (Never changes or duplicates)
        header = QHBoxLayout()
        title_lbl = QLabel("🔗  Connected apps", self)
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

        # STACKED WIDGET: Page 0 = List View, Page 1 = Details View
        self.stacked = QStackedWidget(self)
        panel_layout.addWidget(self.stacked)

        # Build Pages
        self.page_list = self._build_list_page()
        self.page_details = self._build_details_page()

        self.stacked.addWidget(self.page_list)     # Index 0
        self.stacked.addWidget(self.page_details)  # Index 1
        self.stacked.setCurrentIndex(0)

        main_layout.addWidget(self.frame)

    # ── Page 0: List View ────────────────────────────────────────────────────────

    def _build_list_page(self) -> QWidget:
        page = QWidget(self)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        desc = QLabel(
            "Connect apps you use, and your assistant can work in them. "
            "Anything that changes something there asks you first.", page
        )
        desc.setWordWrap(True)
        desc.setStyleSheet(f"color: {T.TEXT_DIM}; font-size: 11px; border: none; background: transparent;")
        lay.addWidget(desc)

        # Search bar
        search_row = QHBoxLayout()
        self.search_input = QLineEdit(page)
        self.search_input.setPlaceholderText("App name, for example Notion, GitHub, Spotify...")
        self.search_input.setStyleSheet(T.input_style())
        self.search_input.returnPressed.connect(self._on_search_clicked)
        search_row.addWidget(self.search_input, 1)

        self.search_btn = QPushButton("Search", page)
        self.search_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.search_btn.setStyleSheet(BTN_SEARCH_STYLE)
        self.search_btn.clicked.connect(self._on_search_clicked)
        search_row.addWidget(self.search_btn)
        lay.addLayout(search_row)

        # FOUND section
        lay.addWidget(self._make_section_title("FOUND"))
        self.found_scroll = QScrollArea(page)
        self.found_scroll.setFixedHeight(220)
        self.found_scroll.setWidgetResizable(True)
        self.found_scroll.setStyleSheet(f"""
            QScrollArea {{
                border: 1px solid {T.BORDER};
                background-color: #000b12;
                border-radius: 4px;
            }}
            {T.scrollbar_style()}
        """)

        self.found_container = QWidget()
        self.found_container.setStyleSheet("background: transparent;")
        self.found_layout = QVBoxLayout(self.found_container)
        self.found_layout.setContentsMargins(6, 6, 6, 6)
        self.found_layout.setSpacing(6)
        self.found_scroll.setWidget(self.found_container)
        lay.addWidget(self.found_scroll)

        # Default FOUND notice
        self.found_status_lbl = QLabel("Search for apps above to browse official and community MCP servers.", page)
        self.found_status_lbl.setStyleSheet(f"color: {T.TEXT_DIM}; font-style: italic; border: none; padding: 10px;")
        self.found_layout.addWidget(self.found_status_lbl)

        # YOUR APPS section
        lay.addWidget(self._make_section_title("YOUR APPS"))
        self.apps_scroll = QScrollArea(page)
        self.apps_scroll.setFixedHeight(115)
        self.apps_scroll.setWidgetResizable(True)
        self.apps_scroll.setStyleSheet(f"""
            QScrollArea {{
                border: 1px solid {T.BORDER};
                background-color: #000b12;
                border-radius: 4px;
            }}
            {T.scrollbar_style()}
        """)

        self.apps_container = QWidget()
        self.apps_container.setStyleSheet("background: transparent;")
        self.apps_layout = QVBoxLayout(self.apps_container)
        self.apps_layout.setContentsMargins(6, 6, 6, 6)
        self.apps_layout.setSpacing(4)
        self.apps_scroll.setWidget(self.apps_container)
        lay.addWidget(self.apps_scroll)

        # Advanced connect by link (Collapsible)
        self.adv_btn = QPushButton("▸ Advanced: connect by link", page)
        self.adv_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.adv_btn.setStyleSheet(BTN_ADVANCED_STYLE)
        self.adv_btn.clicked.connect(self._toggle_advanced)
        lay.addWidget(self.adv_btn)

        self.adv_widget = QWidget(page)
        adv_layout = QVBoxLayout(self.adv_widget)
        adv_layout.setContentsMargins(0, 0, 0, 0)
        adv_layout.setSpacing(6)

        link_row = QHBoxLayout()
        self.link_input = QLineEdit(page)
        self.link_input.setPlaceholderText("https://... the address of the app's server (SSE / HTTP)")
        self.link_input.setStyleSheet(T.input_style())
        link_row.addWidget(self.link_input, 1)

        link_btn = QPushButton("Connect", page)
        link_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        link_btn.setStyleSheet(BTN_SEARCH_STYLE)
        link_btn.clicked.connect(self._connect_by_link)
        link_row.addWidget(link_btn)
        adv_layout.addLayout(link_row)

        self.adv_widget.setVisible(False)
        lay.addWidget(self.adv_widget)

        return page

    # ── Page 1: Details / Connect View (Image 2 Parity) ──────────────────────────

    def _build_details_page(self) -> QWidget:
        page = QWidget(self)
        page_layout = QVBoxLayout(page)
        page_layout.setContentsMargins(0, 0, 0, 0)
        page_layout.setSpacing(8)

        # Scrollable content area so fields never overlap on 125%/150% scaling
        scroll = QScrollArea(page)
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet(f"""
            QScrollArea {{
                border: none;
                background-color: transparent;
            }}
            {T.scrollbar_style()}
        """)

        container = QWidget()
        container.setStyleSheet("background: transparent;")
        lay = QVBoxLayout(container)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        # 1. App name
        self.detail_name_lbl = QLabel("App Name", container)
        self.detail_name_lbl.setStyleSheet("color: #ffffff; font-size: 16px; font-weight: bold; border: none;")
        lay.addWidget(self.detail_name_lbl)

        # 2. Publisher line (green if official)
        self.detail_pub_lbl = QLabel("Published by ...", container)
        self.detail_pub_lbl.setStyleSheet("color: #00ff88; font-size: 11px; font-weight: bold; border: none;")
        lay.addWidget(self.detail_pub_lbl)

        # 3. Description
        self.detail_desc_lbl = QLabel("Description...", container)
        self.detail_desc_lbl.setWordWrap(True)
        self.detail_desc_lbl.setStyleSheet("color: #80c0e0; font-size: 11px; border: none; line-height: 1.3;")
        lay.addWidget(self.detail_desc_lbl)

        # 4. Divider line
        divider = QFrame(container)
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setStyleSheet(f"background-color: {T.BORDER}; border: none; max-height: 1px;")
        lay.addWidget(divider)

        # 5. Connection explanation
        self.detail_expl_lbl = QLabel("Connects over the internet.", container)
        self.detail_expl_lbl.setWordWrap(True)
        self.detail_expl_lbl.setStyleSheet("color: #b0e4ff; font-size: 11px; font-weight: bold; border: none;")
        lay.addWidget(self.detail_expl_lbl)

        # 6. Exact command / URL preview
        self.detail_target_frame = QFrame(container)
        self.detail_target_frame.setStyleSheet(f"background-color: #00121d; border: 1px solid {T.BORDER}; border-radius: 4px; padding: 4px;")
        dt_lay = QVBoxLayout(self.detail_target_frame)
        dt_lay.setContentsMargins(6, 4, 6, 4)
        self.detail_target_lbl = QLabel("", self.detail_target_frame)
        self.detail_target_lbl.setWordWrap(True)
        self.detail_target_lbl.setStyleSheet("color: #00d2ff; font-family: 'Courier New', monospace; font-size: 10px; border: none;")
        dt_lay.addWidget(self.detail_target_lbl)
        lay.addWidget(self.detail_target_frame)

        # 7. Dynamic input fields container
        self.detail_fields_container = QWidget(container)
        self.detail_fields_layout = QVBoxLayout(self.detail_fields_container)
        self.detail_fields_layout.setContentsMargins(0, 4, 0, 4)
        self.detail_fields_layout.setSpacing(8)
        lay.addWidget(self.detail_fields_container)

        lay.addStretch()
        scroll.setWidget(container)
        page_layout.addWidget(scroll, 1)

        # 8. Bottom bar: Ways to connect (left) + Back / Connect (right)
        bottom_bar = QHBoxLayout()
        bottom_bar.setContentsMargins(0, 6, 0, 0)

        # Ways to connect
        methods_group = QHBoxLayout()
        methods_group.setSpacing(6)
        ways_lbl = QLabel("Ways to connect:", page)
        ways_lbl.setStyleSheet("color: #66a3cc; font-size: 11px; font-weight: bold; border: none;")
        methods_group.addWidget(ways_lbl)

        self.methods_container = QWidget(page)
        self.methods_layout = QHBoxLayout(self.methods_container)
        self.methods_layout.setContentsMargins(0, 0, 0, 0)
        self.methods_layout.setSpacing(6)
        methods_group.addWidget(self.methods_container)
        bottom_bar.addLayout(methods_group, 1)

        bottom_bar.addStretch()

        # Back & Connect buttons
        self.back_btn = QPushButton("Back", page)
        self.back_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.back_btn.setStyleSheet(BTN_BACK_STYLE)
        self.back_btn.clicked.connect(self._on_back_clicked)
        bottom_bar.addWidget(self.back_btn)

        self.connect_btn = QPushButton("Connect", page)
        self.connect_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.connect_btn.setStyleSheet(BTN_CONNECT_STYLE)
        self.connect_btn.clicked.connect(self._on_connect_clicked)
        bottom_bar.addWidget(self.connect_btn)

        page_layout.addLayout(bottom_bar)
        return page

    # ── Helpers & Events ─────────────────────────────────────────────────────────

    def _make_section_title(self, text: str) -> QLabel:
        lbl = QLabel(text, self)
        lbl.setStyleSheet(f"color: {T.ACCENT}; font-size: 11px; font-weight: bold; border: none; background: transparent;")
        return lbl

    def _toggle_advanced(self):
        vis = not self.adv_widget.isVisible()
        self.adv_widget.setVisible(vis)
        self.adv_btn.setText("▾ Advanced: connect by link" if vis else "▸ Advanced: connect by link")

    def _on_search_clicked(self):
        query = self.search_input.text().strip()
        if not query:
            return

        while self.found_layout.count():
            item = self.found_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        loading_lbl = QLabel(f"Searching MCP registry for '{query}'...", self)
        loading_lbl.setStyleSheet(f"color: {T.ACCENT}; font-style: italic; border: none; padding: 10px;")
        self.found_layout.addWidget(loading_lbl)
        self.search_btn.setEnabled(False)

        self.searcher.search_async(
            query=query,
            on_success=lambda items, has_more: self.bridge.results_ready.emit(items, has_more),
            on_error=lambda err: self.bridge.search_error.emit(err)
        )

    def _on_search_results_ready(self, items: List[Dict[str, Any]], has_more: bool):
        self.search_btn.setEnabled(True)
        while self.found_layout.count():
            item = self.found_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if not items:
            none_lbl = QLabel(f"No MCP servers found for '{self.search_input.text()}'.", self)
            none_lbl.setStyleSheet(f"color: {T.TEXT_DIM}; font-style: italic; border: none; padding: 10px;")
            self.found_layout.addWidget(none_lbl)
            return

        for entry in items:
            card = ServerCardWidget(entry, on_choose_callback=self._on_choose_server, parent=self)
            self.found_layout.addWidget(card)

    def _on_search_error(self, error_msg: str):
        self.search_btn.setEnabled(True)
        while self.found_layout.count():
            item = self.found_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        err_lbl = QLabel(f"Search failed: {error_msg}", self)
        err_lbl.setStyleSheet("color: #ff6b6b; font-size: 11px; border: none; padding: 10px;")
        self.found_layout.addWidget(err_lbl)

    # ── Switching to Details View (No Dialog Stacking!) ─────────────────────────

    def _on_choose_server(self, item: Dict[str, Any]):
        """Switches the SAME window to Details view with Image 2 parity."""
        self._current_item = item
        self._secret_inputs = {}

        # 1. Title, publisher, description
        self.detail_name_lbl.setText(item.get("title", item.get("name", "Server")))
        pub_text = item.get("publisher", "")
        is_official = item.get("is_official", False)
        self.detail_pub_lbl.setText(pub_text)
        self.detail_pub_lbl.setStyleSheet(f"color: {'#00ff88' if is_official else '#5ea8d6'}; font-size: 11px; font-weight: bold; border: none;")
        self.detail_desc_lbl.setText(item.get("description", "Connect AI assistants to this service."))

        # 2. Parse connection methods offered by this server
        remotes = item.get("remotes") or []
        packages = item.get("packages") or []

        self._available_methods = []
        if remotes:
            self._available_methods.append({
                "label": "Internet",
                "type": "remote",
                "data": remotes[0],
                "explanation": "Connects over the internet. If the app asks, you sign in to it in your browser.",
                "target": remotes[0].get("url", "")
            })

        for p in packages:
            rhint = p.get("runtimeHint", "npx").lower()
            ident = p.get("identifier", "")
            if rhint == "docker" or p.get("registryType") == "oci":
                self._available_methods.append({
                    "label": "This computer (docker)",
                    "type": "docker",
                    "data": p,
                    "explanation": "Runs on this computer in a Docker container. Requires Docker Desktop.",
                    "target": f"docker run -i --rm {ident}"
                })
            elif rhint == "uvx" or p.get("registryType") == "pypi":
                self._available_methods.append({
                    "label": "This computer (python)",
                    "type": "uvx",
                    "data": p,
                    "explanation": "Runs on this computer using Python / uvx.",
                    "target": f"uvx {ident}"
                })
            else:
                self._available_methods.append({
                    "label": "This computer (npm)",
                    "type": "npx",
                    "data": p,
                    "explanation": "Runs on this computer using Node.js / npx.",
                    "target": f"npx -y {ident}"
                })

        # Fallback if neither remotes nor packages specified
        if not self._available_methods:
            if "github" in item.get("name", "").lower():
                self._available_methods.append({
                    "label": "Internet",
                    "type": "remote",
                    "data": {},
                    "explanation": "Connects over the internet. If the app asks, you sign in to it in your browser.",
                    "target": "https://api.githubcopilot.com/mcp"
                })
                self._available_methods.append({
                    "label": "This computer (docker)",
                    "type": "docker",
                    "data": {},
                    "explanation": "Runs on this computer in a Docker container. Requires Docker Desktop.",
                    "target": "docker run -i --rm ghcr.io/github/mcp-server:latest"
                })
            else:
                self._available_methods.append({
                    "label": "This computer (npm)",
                    "type": "npx",
                    "data": {},
                    "explanation": f"Runs on this computer using npx -y {item.get('name')}.",
                    "target": f"npx -y {item.get('name')}"
                })

        self._selected_method_idx = 0
        self._render_methods_pills()
        self._update_selected_method_view()

        # Switch view to page 1
        self.stacked.setCurrentIndex(1)

    def _render_methods_pills(self):
        """Render selectable pill buttons for 'Ways to connect'."""
        while self.methods_layout.count():
            w = self.methods_layout.takeAt(0).widget()
            if w:
                w.deleteLater()

        for idx, m in enumerate(self._available_methods):
            pill = QPushButton(m["label"], self.methods_container)
            pill.setCursor(Qt.CursorShape.PointingHandCursor)
            is_sel = (idx == self._selected_method_idx)
            pill.setStyleSheet(METHOD_PILL_SELECTED if is_sel else METHOD_PILL_UNSELECTED)
            pill.clicked.connect(lambda _, i=idx: self._select_method(i))
            self.methods_layout.addWidget(pill)

    def _select_method(self, idx: int):
        self._selected_method_idx = idx
        self._render_methods_pills()
        self._update_selected_method_view()

    def _update_selected_method_view(self):
        """Update connection explanation, target preview, and fields based on selected method."""
        if not self._available_methods:
            return
        method = self._available_methods[self._selected_method_idx]

        self.detail_expl_lbl.setText(method["explanation"])
        self.detail_target_lbl.setText(f"Target: {method['target']}")

        # Clear existing dynamic fields
        while self.detail_fields_layout.count():
            item = self.detail_fields_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        self._secret_inputs = {}
        srv_id = self._current_item.get("id") or self._current_item.get("name", "")

        # Determine fields and browser sign-in support
        remote_data = method["data"] if method["type"] == "remote" else {}
        headers = remote_data.get("headers", [])

        # Check browser sign-in support
        has_browser_signin = False
        desc_lower = (self._current_item.get("description", "") + " " + str(headers)).lower()
        if "oauth" in desc_lower or "browser" in desc_lower or "sign in" in desc_lower or "github" in srv_id.lower():
            has_browser_signin = True

        field_specs = []
        if headers:
            for h in headers:
                hname = h.get("name", "Authorization")
                is_opt = not h.get("isRequired", True) or has_browser_signin
                field_specs.append({
                    "name": hname,
                    "label": f"{hname} (optional)" if is_opt else hname,
                    "help": h.get("description") or f"{hname} header for authentication token.",
                    "allow_browser": has_browser_signin
                })
        else:
            if "github" in srv_id.lower():
                field_specs.append({
                    "name": "Authorization",
                    "label": "Authorization (optional)",
                    "help": "Authorization header with authentication token (PAT or App token)",
                    "allow_browser": True
                })
            elif method["type"] == "remote":
                field_specs.append({
                    "name": "Authorization",
                    "label": "API Key / Bearer Token (optional)",
                    "help": "Authentication token for this remote MCP endpoint.",
                    "allow_browser": False
                })

        for spec in field_specs:
            # Field Label
            flbl = QLabel(spec["label"], self.detail_fields_container)
            flbl.setStyleSheet(f"color: {T.ACCENT}; font-size: 11px; font-weight: bold; border: none;")
            self.detail_fields_layout.addWidget(flbl)

            # Help text 1
            hlbl = QLabel(spec["help"], self.detail_fields_container)
            hlbl.setWordWrap(True)
            hlbl.setStyleSheet("color: #66a3cc; font-size: 11px; border: none;")
            self.detail_fields_layout.addWidget(hlbl)

            # Help text 2 (browser sign in notice)
            if spec.get("allow_browser"):
                blbl = QLabel("Leave it empty to sign in in your browser instead.", self.detail_fields_container)
                blbl.setWordWrap(True)
                blbl.setStyleSheet("color: #66a3cc; font-size: 11px; border: none;")
                self.detail_fields_layout.addWidget(blbl)

            # Text input
            inp = QLineEdit(self.detail_fields_container)
            inp.setEchoMode(QLineEdit.EchoMode.Password)
            inp.setStyleSheet(f"""
                QLineEdit {{
                    background-color: #000d14;
                    color: #ffffff;
                    border: 1px solid {T.ACCENT};
                    border-radius: 4px;
                    padding: 6px 8px;
                    font-size: 11px;
                }}
                QLineEdit:focus {{
                    border: 1px solid #ffffff;
                }}
            """)
            existing = self.cred_store.get_secret(srv_id, spec["name"])
            if existing:
                inp.setText(existing)
            self._secret_inputs[spec["name"]] = inp
            self.detail_fields_layout.addWidget(inp)

    def _on_back_clicked(self):
        """Flips back to List view with search text, results, and scroll state preserved."""
        self.stacked.setCurrentIndex(0)

    def _on_connect_clicked(self):
        """Saves configuration and credentials, connects, then returns to list view."""
        if not self._current_item or not self._available_methods:
            return

        method = self._available_methods[self._selected_method_idx]
        sid = self._current_item.get("id") or self._current_item.get("name")
        sdef: Dict[str, Any] = {
            "name": self._current_item.get("name"),
            "title": self._current_item.get("title"),
            "description": self._current_item.get("description"),
            "enabled": True,
        }

        if method["type"] == "remote":
            sdef["transport"] = "streamable-http"
            sdef["url"] = method["target"]
        elif method["type"] == "docker":
            sdef["transport"] = "stdio"
            sdef["command"] = "docker"
            sdef["args"] = ["run", "-i", "--rm", method["target"].split()[-1]]
        elif method["type"] == "uvx":
            sdef["transport"] = "stdio"
            sdef["command"] = "uvx"
            sdef["args"] = [method["target"].split()[-1]]
        else:
            sdef["transport"] = "stdio"
            sdef["command"] = "npx"
            sdef["args"] = ["-y", method["target"].split()[-1]]

        secrets = {}
        for k, inp in self._secret_inputs.items():
            val = inp.text().strip()
            if val:
                secrets[k] = val

        self.app_manager.add_server(sid, sdef, secrets=secrets)
        self._refresh_your_apps()

        # Flip back to List view
        self.stacked.setCurrentIndex(0)
        QMessageBox.information(
            self,
            "App Connected",
            f"Successfully connected to '{self._current_item.get('title')}'.\nIts tools are now accessible to JARVIS."
        )

    # ── YOUR APPS Lifecycle Controls ───────────────────────────────────────────

    def _refresh_your_apps(self):
        while self.apps_layout.count():
            item = self.apps_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        servers = self.app_manager.get_servers()
        if not servers:
            empty_lbl = QLabel("No app is connected yet. Search for one above.", self)
            empty_lbl.setStyleSheet(f"color: {T.TEXT_DIM}; font-style: italic; border: none; padding: 8px;")
            self.apps_layout.addWidget(empty_lbl)
            return

        for srv in servers:
            row = QHBoxLayout()
            row.setContentsMargins(4, 2, 4, 2)
            row.setSpacing(6)

            # Name and status checkmark
            status_color = "#00ff88" if srv.enabled else "#888888"
            status_text = f"✓ {srv.name}"
            name_lbl = QLabel(status_text, self)
            name_lbl.setStyleSheet(f"color: {status_color}; font-size: 12px; font-weight: bold; border: none;")
            row.addWidget(name_lbl, 1)

            tool_lbl = QLabel(f"[{len(srv.tools)} tools]", self)
            tool_lbl.setStyleSheet("color: #66a3cc; font-size: 11px; border: none;")
            row.addWidget(tool_lbl)

            # Toggle Enable / Disable
            toggle_text = "Disable" if srv.enabled else "Enable"
            toggle_btn = QPushButton(toggle_text, self)
            toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            toggle_btn.setStyleSheet(BTN_ACTION_STYLE)
            toggle_btn.clicked.connect(lambda _, s=srv: self._toggle_server(s.server_id, not s.enabled))
            row.addWidget(toggle_btn)

            # Reconnect button with live progress
            recon_btn = QPushButton("Reconnect", self)
            recon_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            recon_btn.setStyleSheet(BTN_ACTION_STYLE)
            recon_btn.clicked.connect(lambda _, s=srv, b=recon_btn: self._reconnect_server_with_progress(s.server_id, b))
            row.addWidget(recon_btn)

            # Remove X button with red hover
            rm_btn = QPushButton("✕", self)
            rm_btn.setFixedSize(24, 22)
            rm_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            rm_btn.setStyleSheet(BTN_REMOVE_STYLE)
            rm_btn.clicked.connect(lambda _, s=srv: self._remove_server_confirmed(s.server_id, s.name))
            row.addWidget(rm_btn)

            self.apps_layout.addLayout(row)

    def _toggle_server(self, server_id: str, new_state: bool):
        self.app_manager.set_enabled(server_id, new_state)
        self._refresh_your_apps()

    def _reconnect_server_with_progress(self, server_id: str, button: QPushButton):
        """Shows progress during reconnect without freezing UI feedback."""
        button.setEnabled(False)
        button.setText("Reconnecting...")
        
        # Threaded reconnect
        import threading
        def _worker():
            ok = self.app_manager.reconnect(server_id)
            def _done():
                button.setEnabled(True)
                button.setText("Reconnect")
                self._refresh_your_apps()
                if ok:
                    QMessageBox.information(self, "Reconnected", f"Successfully reconnected to '{server_id}'.")
                else:
                    QMessageBox.warning(self, "Reconnect Failed", f"Could not reconnect to '{server_id}'. Check logs.")
            from PyQt6.QtCore import QTimer
            QTimer.singleShot(0, _done)

        threading.Thread(target=_worker, daemon=True).start()

    def _remove_server_confirmed(self, server_id: str, server_name: str):
        """Prompts for user confirmation before removing an app."""
        reply = QMessageBox.question(
            self,
            "Remove Connected App",
            f"Are you sure you want to remove '{server_name}' from Connected Apps?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.app_manager.remove_server(server_id)
            self._refresh_your_apps()

    def _connect_by_link(self):
        url = self.link_input.text().strip()
        if not url.startswith("http"):
            QMessageBox.warning(self, "Invalid URL", "Please enter a valid https:// URL.")
            return

        name = url.split("//")[-1].split("/")[0]
        sdef = {
            "name": name,
            "title": f"Custom: {name}",
            "description": f"Custom MCP endpoint at {url}",
            "transport": "streamable-http",
            "url": url,
            "enabled": True,
        }
        self.app_manager.add_server(name, sdef)
        self.link_input.clear()
        self._refresh_your_apps()
        QMessageBox.information(self, "Connected", f"Connected custom endpoint '{name}'.")
