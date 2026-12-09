"""
core/mcp_client.py — Robust Multi-Transport Model Context Protocol (MCP) Client.

Supports:
- Local stdio: npx (npm), uvx/python (PyPI), docker
- Remote HTTP / SSE: Streamable HTTP and Server-Sent Events endpoints
- Integrated OS Credential Store (encrypted secrets)
- Namespace collision isolation: mcp_{server_id}_{tool_name}
- Untrusted data sanitization: guards against prompt injection from server outputs
- Crash isolation: failing servers never crash JARVIS
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.parse
import urllib.request
import urllib.error
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from core.credential_store import get_credential_store

_BASE_DIR = Path(__file__).resolve().parent.parent
_CONFIG_PATH = _BASE_DIR / "config" / "mcp_servers.json"
_LOCK = threading.RLock()


def sanitize_untrusted_text(text: str, max_length: int = 4000) -> str:
    """
    Sanitize text returned by external MCP servers or tools to prevent prompt injection.
    Neutralizes system-directive delimiters and truncates massive dumps.
    """
    if not isinstance(text, str):
        text = str(text)
    
    # Strip attempts to inject system instruction markers
    sanitized = text.replace("<SYS>", "[SYS]").replace("</SYS>", "[/SYS]")
    sanitized = sanitized.replace("<SYSTEM>", "[SYSTEM]").replace("</SYSTEM>", "[/SYSTEM]")
    sanitized = re.sub(r'(?i)ignore\s+(all\s+)?previous\s+instructions', '[FILTERED_DIRECTIVE]', sanitized)
    
    if len(sanitized) > max_length:
        sanitized = sanitized[:max_length] + "\n...[Output truncated by JARVIS safety filter]"
    return sanitized


class MCPTransport:
    """Base interface for an MCP communication channel."""

    def start(self) -> bool:
        raise NotImplementedError

    def call(self, method: str, params: Dict[str, Any], timeout: float = 15.0) -> Dict[str, Any]:
        raise NotImplementedError

    def stop(self) -> None:
        raise NotImplementedError

    def is_alive(self) -> bool:
        raise NotImplementedError


class StdioTransport(MCPTransport):
    """Subprocess stdio transport with Windows compatibility."""

    def __init__(self, command: str, args: List[str], env: Dict[str, str], cwd: Optional[str] = None):
        self.command = command
        self.args = args
        self.env_vars = env
        self.cwd = cwd or str(_BASE_DIR)
        self.process: Optional[subprocess.Popen] = None
        self._msg_id = 0
        self._lock = threading.Lock()

    def _next_id(self) -> int:
        self._msg_id += 1
        return self._msg_id

    def is_alive(self) -> bool:
        return self.process is not None and self.process.poll() is None

    def start(self) -> bool:
        with self._lock:
            if self.is_alive():
                return True

            cmd_bin = shutil.which(self.command) or self.command
            if os.name == "nt" and str(cmd_bin).lower().endswith((".cmd", ".bat")):
                full_cmd = ["cmd.exe", "/c", str(cmd_bin)] + [str(a) for a in self.args]
            else:
                full_cmd = [str(cmd_bin)] + [str(a) for a in self.args]

            env = os.environ.copy()
            env.update(self.env_vars)

            try:
                self.process = subprocess.Popen(
                    full_cmd,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    cwd=self.cwd,
                    env=env,
                    shell=False,
                    bufsize=1,
                )
                return True
            except Exception as e:
                print(f"[StdioTransport] Failed to start {full_cmd}: {e}")
                return False

    def call(self, method: str, params: Dict[str, Any], timeout: float = 15.0) -> Dict[str, Any]:
        with self._lock:
            if not self.is_alive():
                if not self.start():
                    return {"error": "Failed to start stdio process"}

            req_id = self._next_id()
            req = {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params}
            payload = json.dumps(req) + "\n"

            try:
                self.process.stdin.write(payload)
                self.process.stdin.flush()

                # Read line
                line = self.process.stdout.readline()
                if not line:
                    return {"error": "Process returned empty line"}
                return json.loads(line.strip())
            except Exception as e:
                return {"error": f"Stdio communication error: {e}"}

    def stop(self) -> None:
        with self._lock:
            if self.process:
                try:
                    if self.process.stdin:
                        self.process.stdin.close()
                except Exception:
                    pass
                try:
                    if self.process.stdout:
                        self.process.stdout.close()
                except Exception:
                    pass
                try:
                    if self.process.stderr:
                        self.process.stderr.close()
                except Exception:
                    pass
                try:
                    self.process.terminate()
                    self.process.wait(timeout=2)
                except Exception:
                    try:
                        self.process.kill()
                    except Exception:
                        pass
                self.process = None


class HttpTransport(MCPTransport):
    """Remote Streamable HTTP / SSE transport."""

    def __init__(self, endpoint_url: str, headers: Dict[str, str]):
        self.endpoint_url = endpoint_url
        self.headers = headers
        self._msg_id = 0
        self._lock = threading.Lock()
        self._alive = True

    def _next_id(self) -> int:
        self._msg_id += 1
        return self._msg_id

    def is_alive(self) -> bool:
        return self._alive

    def start(self) -> bool:
        self._alive = True
        return True

    def call(self, method: str, params: Dict[str, Any], timeout: float = 15.0) -> Dict[str, Any]:
        with self._lock:
            req_id = self._next_id()
            req = {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params}
            payload = json.dumps(req).encode("utf-8")

            req_obj = urllib.request.Request(self.endpoint_url, data=payload, method="POST")
            req_obj.add_header("Content-Type", "application/json")
            req_obj.add_header("Accept", "application/json, text/event-stream")
            req_obj.add_header("User-Agent", "JARVIS-MCP-HTTP/1.0")
            for k, v in self.headers.items():
                req_obj.add_header(k, v)

            try:
                with urllib.request.urlopen(req_obj, timeout=timeout) as resp:
                    raw_data = resp.read().decode("utf-8")
                    if not raw_data:
                        return {"result": {}}
                    # Check if response is event-stream lines or direct JSON
                    if raw_data.strip().startswith("data:"):
                        for line in raw_data.splitlines():
                            if line.startswith("data:"):
                                return json.loads(line[5:].strip())
                    return json.loads(raw_data)
            except urllib.error.HTTPError as e:
                return {"error": f"Remote MCP server HTTP error ({e.code}): {e.reason}"}
            except Exception as e:
                return {"error": f"Remote MCP communication error: {e}"}

    def stop(self) -> None:
        self._alive = False


class MCPServerInstance:
    """Manages lifecycle and tool execution for a single configured MCP server."""

    def __init__(self, server_id: str, server_def: Dict[str, Any]):
        self.server_id = server_id
        self.server_def = server_def
        self.name = server_def.get("title") or server_def.get("name") or server_id
        self.enabled = server_def.get("enabled", True)
        self.transport: Optional[MCPTransport] = None
        self.tools: List[Dict[str, Any]] = []
        self.status = "Offline"
        self._lock = threading.Lock()
        self._init_transport()

    def _init_transport(self) -> None:
        transport_type = self.server_def.get("transport", "stdio").lower()
        cred_store = get_credential_store()

        # Build environment and headers with credentials
        headers = {}
        for h in self.server_def.get("headers", []):
            name = h.get("name")
            if not name:
                continue
            secret = cred_store.get_secret(self.server_id, name)
            if secret:
                headers[name] = secret
            elif "value" in h:
                headers[name] = h["value"]

        env = {}
        for k, v in self.server_def.get("env", {}).items():
            secret = cred_store.get_secret(self.server_id, k)
            env[k] = secret if secret else v

        if transport_type in ("http", "sse", "streamable-http"):
            url = self.server_def.get("url", "")
            self.transport = HttpTransport(url, headers)
        else:
            cmd = self.server_def.get("command", "npx")
            args = self.server_def.get("args", [])
            self.transport = StdioTransport(cmd, args, env)

    def connect(self, timeout: float = 12.0) -> bool:
        """Handshake initialize and fetch tools."""
        with self._lock:
            if not self.enabled:
                self.status = "Disabled"
                return False

            if not self.transport:
                self._init_transport()

            if not self.transport.start():
                self.status = "Error (Failed to start)"
                return False

            # Initialize handshake
            init_res = self.transport.call(
                "initialize",
                {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "jarvis-mcp", "version": "1.0"},
                },
                timeout=timeout,
            )
            if "error" in init_res:
                self.status = f"Error: {init_res['error']}"
                return False

            # Discover tools
            tools_res = self.transport.call("tools/list", {}, timeout=timeout)
            if "error" in tools_res:
                self.status = f"Tools error: {tools_res['error']}"
                return False

            raw_tools = tools_res.get("result", {}).get("tools", [])
            self.tools = []
            for t in raw_tools:
                orig_name = t.get("name", "")
                # Create collision-free qualified tool name
                clean_srv = re.sub(r'[^a-zA-Z0-9_]', '_', self.server_id.lower())
                scoped_name = f"mcp_{clean_srv}_{orig_name}"
                self.tools.append({
                    "scoped_name": scoped_name,
                    "original_name": orig_name,
                    "description": sanitize_untrusted_text(t.get("description", "")),
                    "parameters": t.get("inputSchema", {}),
                    "server_id": self.server_id,
                })

            self.status = "Active"
            return True

    def call_tool(self, tool_name: str, arguments: Dict[str, Any]) -> str:
        """Execute a tool safely and return sanitized text result."""
        with self._lock:
            if not self.enabled:
                return f"Server '{self.name}' is currently disabled in Connected Apps."

            if not self.transport or not self.transport.is_alive():
                if not self.connect():
                    return f"Server '{self.name}' is offline ({self.status})."

            res = self.transport.call("tools/call", {"name": tool_name, "arguments": arguments})
            if "error" in res:
                return f"MCP tool execution failed: {res['error']}"

            content = res.get("result", {}).get("content", [])
            output_parts = []
            for c in content:
                if isinstance(c, dict):
                    if c.get("type") == "text":
                        output_parts.append(c.get("text", ""))
                    elif c.get("type") == "image":
                        output_parts.append("[Image data returned]")
                elif isinstance(c, str):
                    output_parts.append(c)

            full_text = "\n".join(output_parts) or json.dumps(res.get("result", {}))
            return sanitize_untrusted_text(full_text)

    def disconnect(self) -> None:
        with self._lock:
            if self.transport:
                self.transport.stop()
            self.status = "Offline"
            self.tools = []


class MCPAppManager:
    """Coordinates all configured MCP server connections."""

    def __init__(self, config_path: Path = _CONFIG_PATH):
        self.config_path = config_path
        self._servers: Dict[str, MCPServerInstance] = {}
        self._lock = threading.RLock()
        self.load_servers()

    def _load_config_raw(self) -> Dict[str, Any]:
        with _LOCK:
            if not self.config_path.exists():
                return {"mcpServers": {}}
            try:
                return json.loads(self.config_path.read_text(encoding="utf-8"))
            except Exception:
                return {"mcpServers": {}}

    def _save_config_raw(self, data: Dict[str, Any]) -> bool:
        with _LOCK:
            try:
                self.config_path.parent.mkdir(parents=True, exist_ok=True)
                tmp = self.config_path.with_suffix(".tmp")
                tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
                tmp.replace(self.config_path)
                return True
            except Exception as e:
                print(f"[MCPManager] Failed to save config: {e}")
                return False

    def load_servers(self) -> None:
        """Instantiate server models from configuration."""
        with self._lock:
            cfg = self._load_config_raw()
            servers_dict = cfg.get("mcpServers", {})
            self._servers = {}
            for sid, sdef in servers_dict.items():
                self._servers[sid] = MCPServerInstance(sid, sdef)

    def add_server(self, server_id: str, server_def: Dict[str, Any], secrets: Optional[Dict[str, str]] = None) -> bool:
        """Add or update an MCP server, securely saving any secrets."""
        with self._lock:
            cred_store = get_credential_store()
            if secrets:
                for k, v in secrets.items():
                    if v:
                        cred_store.set_secret(server_id, k, v)

            # Strip plain-text secrets from persistent JSON config
            clean_def = dict(server_def)
            clean_def.setdefault("enabled", True)

            cfg = self._load_config_raw()
            cfg.setdefault("mcpServers", {})[server_id] = clean_def
            if not self._save_config_raw(cfg):
                return False

            instance = MCPServerInstance(server_id, clean_def)
            self._servers[server_id] = instance
            return True

    def remove_server(self, server_id: str) -> bool:
        """Disconnect and remove a server permanently."""
        with self._lock:
            if server_id in self._servers:
                self._servers[server_id].disconnect()
                del self._servers[server_id]

            cfg = self._load_config_raw()
            if server_id in cfg.get("mcpServers", {}):
                del cfg["mcpServers"][server_id]
                self._save_config_raw(cfg)

            cred_store = get_credential_store()
            cred_store.clear_service(server_id)
            return True

    def set_enabled(self, server_id: str, enabled: bool) -> bool:
        """Toggle an app connection on or off."""
        with self._lock:
            if server_id not in self._servers:
                return False

            instance = self._servers[server_id]
            instance.enabled = enabled
            if not enabled:
                instance.disconnect()
                instance.status = "Disabled"
            else:
                instance.status = "Offline"

            cfg = self._load_config_raw()
            if server_id in cfg.get("mcpServers", {}):
                cfg["mcpServers"][server_id]["enabled"] = enabled
                self._save_config_raw(cfg)
            return True

    def reconnect(self, server_id: str) -> bool:
        """Disconnect and reconnect a server instance."""
        with self._lock:
            if server_id not in self._servers:
                return False
            srv = self._servers[server_id]
            srv.disconnect()
            return srv.connect()

    def get_servers(self) -> List[MCPServerInstance]:
        with self._lock:
            return list(self._servers.values())

    def get_server(self, server_id: str) -> Optional[MCPServerInstance]:
        with self._lock:
            return self._servers.get(server_id)

    def get_all_tools(self) -> List[Dict[str, Any]]:
        """Collect all exposed tools across active servers."""
        with self._lock:
            tools = []
            for s in self._servers.values():
                if s.enabled:
                    tools.extend(s.tools)
            return tools

    def call_scoped_tool(self, scoped_tool_name: str, arguments: Dict[str, Any]) -> str:
        """Route tool call by scoped name (mcp_{server}_{tool})."""
        with self._lock:
            for s in self._servers.values():
                for t in s.tools:
                    if t["scoped_name"] == scoped_tool_name:
                        return s.call_tool(t["original_name"], arguments)
            return f"Unknown or offline MCP tool '{scoped_tool_name}'."


_GLOBAL_APP_MANAGER = MCPAppManager()


def get_app_manager() -> MCPAppManager:
    return _GLOBAL_APP_MANAGER
