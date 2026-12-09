"""
core/mcp_registry.py — Official Model Context Protocol (MCP) Registry Client.

Queries https://registry.modelcontextprotocol.io/v0.1/servers for available MCP servers.
Matches Torvis publisher parsing rules, official verification, pagination, and debouncing.
"""

from __future__ import annotations

import json
import threading
import urllib.parse
import urllib.request
import urllib.error
from typing import Any, Callable, Dict, List, Optional, Tuple

REGISTRY_BASE_URL = "https://registry.modelcontextprotocol.io/v0.1/servers"

# Well-known TLD prefixes used in reverse-domain naming
COMMON_TLDS = {"com", "org", "net", "dev", "io", "ai", "app", "tech", "co", "cc", "me"}

# Verified official publishers / namespaces for green badge
OFFICIAL_NAMESPACES = {
    "github", "github.locker", "modelcontextprotocol", "anthropic",
    "google", "spotify", "slack", "notion", "cloudflare", "linear"
}


def parse_publisher(server_name: str, meta: Optional[Dict[str, Any]] = None) -> Tuple[str, bool]:
    """
    Parse server namespace into Torvis-style publisher text and official status.
    
    Examples:
    - io.github.pipeworx-io/spotify -> ('Published by the GitHub user pipeworx-io', False)
    - com.jojapi/spotify-api -> ('Published by jojapi.com', False)
    - dev.cotlet/spotify -> ('Published by cotlet.dev', False)
    - github -> ('Official: published by github', True)
    - github.locker -> ('Official: published by github.locker', True)
    """
    server_name = server_name.strip()
    namespace = server_name.split("/")[0] if "/" in server_name else server_name

    # Check official flag in metadata
    official_meta = meta.get("io.modelcontextprotocol.registry/official", {}) if meta else {}
    is_official_meta = isinstance(official_meta, dict) and official_meta.get("status") == "active"

    # Case 1: GitHub user namespace (io.github.<user>)
    if namespace.startswith("io.github."):
        parts = namespace.split(".")
        if len(parts) >= 3:
            user = parts[2]
            return f"Published by the GitHub user {user}", False
        return "Published by GitHub user", False

    # Case 2: Reverse-domain notation (com.domain or dev.domain)
    parts = namespace.split(".")
    if len(parts) >= 2 and parts[0] in COMMON_TLDS:
        # e.g. com.jojapi -> jojapi.com, dev.cotlet -> cotlet.dev
        domain_name = ".".join(parts[1:]) + "." + parts[0]
        # Check if domain or namespace is recognized as official
        if namespace in OFFICIAL_NAMESPACES or domain_name in OFFICIAL_NAMESPACES or (is_official_meta and parts[1] in OFFICIAL_NAMESPACES):
            return f"Official: published by {domain_name}", True
        return f"Published by {domain_name}", False

    # Case 3: Direct canonical namespace (e.g. github, github.locker)
    low_ns = namespace.lower()
    if low_ns in OFFICIAL_NAMESPACES or (is_official_meta and any(o in low_ns for o in OFFICIAL_NAMESPACES)):
        return f"Official: published by {namespace}", True

    return f"Published by {namespace}", False


def parse_server_entry(raw_entry: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize raw registry entry into a clean card data dictionary."""
    srv = raw_entry.get("server", {})
    meta = raw_entry.get("_meta", {})

    name = srv.get("name", "")
    title = srv.get("title") or name.split("/")[-1].replace("-", " ").replace("_", " ").title()
    desc = srv.get("description", "No description provided.")
    version = srv.get("version", "latest")
    website = srv.get("websiteUrl", "")
    remotes = srv.get("remotes") or []
    packages = srv.get("packages") or []

    publisher, is_official = parse_publisher(name, meta)

    return {
        "id": name,
        "name": name,
        "title": title,
        "publisher": publisher,
        "is_official": is_official,
        "description": desc,
        "version": version,
        "websiteUrl": website,
        "remotes": remotes,
        "packages": packages,
        "raw": raw_entry,
    }


class MCPRegistrySearcher:
    """Handles registry search requests with debouncing, cancellation, and pagination."""

    def __init__(self):
        self._current_search_id = 0
        self._lock = threading.Lock()
        self.last_cursor: Optional[str] = None
        self.last_query: str = ""
        self.has_more: bool = False

    def search_sync(
        self,
        query: str,
        cursor: Optional[str] = None,
        limit: int = 100,
        timeout: float = 12.0
    ) -> Tuple[bool, List[Dict[str, Any]], Optional[str], Optional[str]]:
        """
        Synchronous search against the official MCP registry.
        Returns: (success, items, next_cursor, error_message)
        """
        params = {
            "search": query.strip(),
            "version": "latest",
            "limit": str(min(100, max(1, limit))),
        }
        if cursor:
            params["cursor"] = cursor

        url = f"{REGISTRY_BASE_URL}?{urllib.parse.urlencode(params)}"
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "JARVIS-MCP-Registry-Client/1.0",
                "Accept": "application/json"
            }
        )

        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                raw_servers = data.get("servers", [])
                metadata = data.get("metadata", {})
                next_cursor = metadata.get("nextCursor")

                seen_ids = set()
                items = []
                for s in raw_servers:
                    parsed = parse_server_entry(s)
                    if parsed["id"] not in seen_ids:
                        seen_ids.add(parsed["id"])
                        items.append(parsed)

                return True, items, next_cursor, None
        except urllib.error.HTTPError as e:
            if e.code == 429:
                return False, [], None, "Rate limit exceeded on registry. Please wait a moment."
            return False, [], None, f"Registry error ({e.code}): {e.reason}"
        except urllib.error.URLError as e:
            return False, [], None, f"Network error connecting to MCP registry: {e.reason}"
        except Exception as e:
            return False, [], None, f"Registry search failed: {e}"

    def search_async(
        self,
        query: str,
        on_success: Callable[[List[Dict[str, Any]], bool], None],
        on_error: Callable[[str], None],
        cursor: Optional[str] = None,
        limit: int = 100
    ) -> int:
        """
        Launches an async search thread. Cancels old searches by tagging generation ID.
        Returns the generation ID.
        """
        with self._lock:
            self._current_search_id += 1
            gen_id = self._current_search_id
            self.last_query = query

        def _worker():
            ok, items, next_cursor, err = self.search_sync(query, cursor=cursor, limit=limit)
            with self._lock:
                if gen_id != self._current_search_id:
                    # Stale search: user typed something newer or canceled
                    return
                self.last_cursor = next_cursor
                self.has_more = bool(next_cursor)

            if ok:
                on_success(items, bool(next_cursor))
            else:
                on_error(err or "Unknown search error")

        t = threading.Thread(target=_worker, name=f"MCPSearch-{gen_id}", daemon=True)
        t.start()
        return gen_id

    def cancel_active(self):
        """Invalidate any in-flight searches."""
        with self._lock:
            self._current_search_id += 1


_GLOBAL_SEARCHER = MCPRegistrySearcher()


def get_registry_searcher() -> MCPRegistrySearcher:
    return _GLOBAL_SEARCHER
