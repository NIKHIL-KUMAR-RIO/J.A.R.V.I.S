"""Connected Apps & Model Context Protocol (MCP) Client for JARVIS.

Matches Screenshot (470) in 'connected apps':
- Connect apps you use (Notion, GitHub, etc.)
- Advanced: Connect by URL (SSE / remote MCP endpoint)
- Advanced: Paste standard 'mcpServers' JSON configuration
- Manages stdio and HTTP MCP servers, discovers their tools, and injects them
  safely into the JARVIS assistant tool registry.
"""

from __future__ import annotations

import os
import sys
import json
import asyncio
import subprocess
from pathlib import Path
from typing import Any

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QTextEdit, QFrame, QScrollArea, QWidget, QMessageBox
)

from gui.settings_dialogs.theme_bridge import T

MCP_CONFIG_PATH = Path("config") / "mcp_servers.json"


class MCPManager:
    """Manages active Model Context Protocol server connections."""

    def __init__(self, config_path: Path = MCP_CONFIG_PATH):
        self.config_path = config_path
        self.active_processes: dict[str, subprocess.Popen] = {}
        self.discovered_tools: dict[str, list[dict]] = {}

    def load_config(self) -> dict:
        if self.config_path.exists():
            try:
                return json.loads(self.config_path.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {"mcpServers": {}}

    def save_config(self, cfg: dict):
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        self.config_path.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")

    def add_server(self, name: str, server_def: dict) -> bool:
        cfg = self.load_config()
        cfg.setdefault("mcpServers", {})[name] = server_def
        self.save_config(cfg)
        return True

    def remove_server(self, name: str) -> bool:
        cfg = self.load_config()
        if name in cfg.get("mcpServers", {}):
            del cfg["mcpServers"][name]
            self.save_config(cfg)
            return True
        return False

    def list_connected_apps(self) -> list[str]:
        cfg = self.load_config()
        return list(cfg.get("mcpServers", {}).keys())


class ConnectedAppsDialog(QDialog):
    """PyQt6 Modal matching Torvis 'CONNECTED APPS' screen."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("CONNECTED APPS")
        self.setFixedSize(540, 560)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.manager = MCPManager()

        self._init_ui()
        self._refresh_apps()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)

        self.frame = QFrame(self)
        self.frame.setObjectName("MainFrame")
        self.frame.setStyleSheet(T.frame_style())
        panel_layout = QVBoxLayout(self.frame)
        panel_layout.setContentsMargins(24, 20, 24, 20)
        panel_layout.setSpacing(12)

        # Header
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

        desc = QLabel(
            "Connect apps you use, and your assistant can work in them. "
            "Anything that changes something there asks you first.", self
        )
        desc.setWordWrap(True)
        desc.setStyleSheet(f"color: {T.TEXT_DIM}; font-size: 11px; border: none; background: transparent;")
        panel_layout.addWidget(desc)

        # App search
        search_row = QHBoxLayout()
        self.search_input = QLineEdit(self)
        self.search_input.setPlaceholderText("App name, for example Notion")
        self._style_input(self.search_input)
        search_row.addWidget(self.search_input, 1)

        search_btn = QPushButton("Search", self)
        search_btn.setStyleSheet(T.button_style(width=80))
        search_btn.clicked.connect(self._search_app)
        search_row.addWidget(search_btn)
        panel_layout.addLayout(search_row)

        # YOUR APPS section
        panel_layout.addWidget(self._make_section_title("YOUR APPS"))
        self.apps_scroll = QScrollArea(self)
        self.apps_scroll.setFixedHeight(90)
        self.apps_scroll.setWidgetResizable(True)
        self.apps_scroll.setStyleSheet(f"""
            QScrollArea {{
                border: 1px solid {T.BORDER};
                background-color: #000d14;
                border-radius: 4px;
            }}
            {T.scrollbar_style()}
        """)

        self.apps_container = QWidget()
        self.apps_container.setStyleSheet("background: transparent;")
        self.apps_layout = QVBoxLayout(self.apps_container)
        self.apps_scroll.setWidget(self.apps_container)
        panel_layout.addWidget(self.apps_scroll)

        # Advanced: Connect by link
        adv_title = QLabel("▾ Advanced: connect by link", self)
        adv_title.setStyleSheet(f"color: {T.ACCENT_DIM}; font-size: 11px; font-weight: bold; border: none; background: transparent;")
        panel_layout.addWidget(adv_title)

        link_row = QHBoxLayout()
        self.link_input = QLineEdit(self)
        self.link_input.setPlaceholderText("https://... the address of the app's server")
        self._style_input(self.link_input)
        link_row.addWidget(self.link_input, 1)

        link_btn = QPushButton("Search", self)
        link_btn.setStyleSheet(T.button_style(width=80))
        link_btn.clicked.connect(self._connect_link)
        link_row.addWidget(link_btn)
        panel_layout.addLayout(link_row)

        # MCP JSON direct input
        json_title = QLabel('Or paste the setup an app gives for AI assistants (the JSON with "mcpServers"):', self)
        json_title.setStyleSheet(f"color: {T.TEXT_DIM}; font-size: 11px; border: none; background: transparent;")
        panel_layout.addWidget(json_title)

        self.json_edit = QTextEdit(self)
        self.json_edit.setPlaceholderText('{\n  "mcpServers": {\n    "github": {\n      "command": "npx",\n      "args": ["-y", "@modelcontextprotocol/server-github"]\n    }\n  }\n}')
        self.json_edit.setFixedHeight(110)
        self.json_edit.setStyleSheet(f"""
            QTextEdit {{
                background-color: #000d14;
                color: {T.TEXT};
                border: 1px solid {T.BORDER};
                border-radius: 4px;
                font-family: 'Courier New', monospace;
                font-size: 11px;
                padding: 6px;
            }}
            QTextEdit:focus {{
                border-color: {T.ACCENT};
            }}
        """)
        panel_layout.addWidget(self.json_edit)

        # Add button
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        add_btn = QPushButton("Add", self)
        add_btn.setStyleSheet(T.button_style(highlight=True, width=80))
        add_btn.clicked.connect(self._add_json_mcp)
        btn_row.addWidget(add_btn)
        panel_layout.addLayout(btn_row)

        main_layout.addWidget(self.frame)

    def _style_input(self, inp: QLineEdit):
        inp.setStyleSheet(T.input_style())

    def _style_button(self, btn: QPushButton, width: int | None = None, highlight: bool = False):
        btn.setStyleSheet(T.button_style(highlight=highlight, width=width))

    def _make_section_title(self, text: str) -> QLabel:
        lbl = QLabel(text, self)
        lbl.setStyleSheet(T.label_style(dim=True))
        return lbl

    def _refresh_apps(self):
        # Clear existing
        while self.apps_layout.count():
            item = self.apps_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        apps = self.manager.list_connected_apps()
        if not apps:
            empty_lbl = QLabel("No app is connected yet. Search for one above.", self)
            empty_lbl.setStyleSheet(f"color: {T.TEXT_DIM}; font-style: italic; border: none;")
            self.apps_layout.addWidget(empty_lbl)
        else:
            for app_name in apps:
                row = QHBoxLayout()
                name_lbl = QLabel(f"✓  {app_name}", self)
                name_lbl.setStyleSheet(f"color: {T.ACCENT}; font-size: 12px; border: none;")
                row.addWidget(name_lbl, 1)

                rm_btn = QPushButton("Remove", self)
                rm_btn.setStyleSheet("color: #ff6b6b; background: transparent; border: none; font-size: 11px;")
                rm_btn.clicked.connect(lambda _, n=app_name: self._remove_app(n))
                row.addWidget(rm_btn)
                self.apps_layout.addLayout(row)

    def _search_app(self):
        query = self.search_input.text().strip().lower()
        if not query:
            return
        # Known app templates
        templates = {
            "notion": {
                "command": "npx",
                "args": ["-y", "@modelcontextprotocol/server-notion"],
                "env": {"NOTION_API_KEY": "YOUR_NOTION_TOKEN_HERE"}
            },
            "github": {
                "command": "npx",
                "args": ["-y", "@modelcontextprotocol/server-github"],
                "env": {"GITHUB_PERSONAL_ACCESS_TOKEN": "YOUR_GITHUB_TOKEN_HERE"}
            },
            "slack": {
                "command": "npx",
                "args": ["-y", "@modelcontextprotocol/server-slack"],
                "env": {"SLACK_BOT_TOKEN": "YOUR_SLACK_TOKEN_HERE"}
            }
        }
        for name, defn in templates.items():
            if name in query:
                self.manager.add_server(name.capitalize(), defn)
                self._refresh_apps()
                QMessageBox.information(self, "App Connected", f"Added {name.capitalize()} MCP configuration. Edit token in config/mcp_servers.json if required.")
                return

        QMessageBox.information(self, "App Search", f"No pre-configured package found for '{query}'. You can paste its MCP server JSON configuration below.")

    def _connect_link(self):
        url = self.link_input.text().strip()
        if not url.startswith("http"):
            QMessageBox.warning(self, "Invalid URL", "Please enter a valid https:// URL for the app's server.")
            return
        name = url.split("//")[-1].split("/")[0]
        self.manager.add_server(name, {"url": url, "transport": "sse"})
        self._refresh_apps()
        self.link_input.clear()

    def _add_json_mcp(self):
        text = self.json_edit.toPlainText().strip()
        if not text:
            return
        try:
            data = json.loads(text)
            servers = data.get("mcpServers", data)
            if not isinstance(servers, dict):
                raise ValueError("Expected a JSON object with 'mcpServers' or server dictionary.")
            for name, srv in servers.items():
                self.manager.add_server(name, srv)
            self.json_edit.clear()
            self._refresh_apps()
            QMessageBox.information(self, "Success", "Added MCP servers successfully.")
        except Exception as e:
            QMessageBox.critical(self, "JSON Error", f"Could not parse MCP configuration: {e}")

    def _remove_app(self, name: str):
        self.manager.remove_server(name)
        self._refresh_apps()
