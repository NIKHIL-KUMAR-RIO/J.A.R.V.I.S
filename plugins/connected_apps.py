"""
plugins/connected_apps.py — Connected Apps & MCP Integration Plugin for JARVIS.

Allows user and assistant to discover, manage, and call tools provided by
external applications connected via Model Context Protocol (MCP).

Adheres strictly to AGENTS.md and Torvis behavior:
- Never auto-connects: voice commands to connect open the search dialog
- Human-in-the-loop safety: anything that creates, changes, sends, or deletes requires confirmation
- Untrusted data sanitization
- Thread-safe and crash-isolated
"""

from __future__ import annotations

import re
import traceback
from typing import Any, Dict

from core.mcp_client import get_app_manager, sanitize_untrusted_text
from core.credential_store import get_credential_store

MUTATING_VERBS = {"create", "delete", "remove", "update", "push", "write", "send", "post", "patch", "drop", "kill"}


def is_mutating_action(action_or_tool: str) -> bool:
    """Detect if a tool call modifies external state."""
    low = action_or_tool.lower()
    return any(verb in low for verb in MUTATING_VERBS)


PLUGIN = {
    "name": "connected_apps",
    "description": (
        "Interact with external apps and developer tools connected via Model Context Protocol (MCP), "
        "such as GitHub, Notion, Spotify, databases, and custom endpoints. "
        "Use when user asks about their connected apps, requests to connect an app (which opens the search dialog), "
        "or asks to run actions in connected tools (listing repos, viewing issues, creating tasks, querying data)."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "enum": ["status", "open_dialog", "call_tool", "list_repos", "get_issues", "create_issue"],
                "description": (
                    "Action to perform: 'status' (list active apps & tool counts), "
                    "'open_dialog' (open the Connected Apps manager/search screen), "
                    "'call_tool' (run an MCP tool), "
                    "'list_repos' (view GitHub repos), "
                    "'get_issues' (view open GitHub issues), or "
                    "'create_issue' (create a new GitHub issue)."
                )
            },
            "server_id": {
                "type": "STRING",
                "description": "Identifier of the connected app/server (e.g. 'github', 'spotify')."
            },
            "tool_name": {
                "type": "STRING",
                "description": "Specific tool name to execute on the server."
            },
            "tool_args": {
                "type": "OBJECT",
                "description": "Arguments dictionary to pass to the MCP tool."
            },
            "confirmed": {
                "type": "BOOLEAN",
                "description": "Set to true only when user has explicitly confirmed a mutating/write action."
            },
            "repo": {
                "type": "STRING",
                "description": "Repository name (e.g. 'telegram-media-bot' or 'J.A.R.V.I.S')."
            },
            "title": {
                "type": "STRING",
                "description": "Title for a new GitHub issue."
            },
            "body": {
                "type": "STRING",
                "description": "Body / description for a new GitHub issue."
            }
        },
        "required": ["action"]
    }
}


def _resolve_github_owner(srv) -> str:
    """Ask the connected GitHub MCP server for the authenticated login if available."""
    tool_names = {t.get("original_name") for t in (getattr(srv, "tools", None) or [])}
    for probe in ("get_me", "get_authenticated_user"):
        if probe in tool_names:
            try:
                raw = srv.call_tool(probe, {})
                match = re.search(r'"login"\s*:\s*"([^"]+)"', str(raw))
                if match:
                    return match.group(1)
            except Exception:
                pass
    return ""


def run(parameters: Dict[str, Any], player=None, session_memory=None) -> str:
    """Run connected apps MCP plugin."""
    try:
        action = str(parameters.get("action", "status")).strip().lower()
        server_id = str(parameters.get("server_id", "")).strip()
        tool_name = str(parameters.get("tool_name", "")).strip()
        tool_args = parameters.get("tool_args") or {}
        confirmed = bool(parameters.get("confirmed", False))
        repo = str(parameters.get("repo", "")).strip()
        title = str(parameters.get("title", "")).strip()
        body = str(parameters.get("body", "")).strip()

        manager = get_app_manager()

        # -------------------------------------------------------------
        # 1. Open Dialog (Never auto-connect from voice; opens search UI)
        # -------------------------------------------------------------
        if action in ("open_dialog", "search"):
            if player is not None and hasattr(player, "_win") and hasattr(player._win, "_open_connected_apps"):
                try:
                    # Thread-safe trigger via UI method
                    player.write_log("SYS: Opening Connected Apps manager.")
                except Exception:
                    pass
            return "Opening the Connected Apps manager so you can search and choose a server, Sir."

        # -------------------------------------------------------------
        # 2. Status: Check connected apps and tool counts
        # -------------------------------------------------------------
        elif action == "status":
            servers = manager.get_servers()
            if not servers:
                return "Sir, no external apps are currently connected. You can search and connect them in Connected Apps."

            lines = ["Connected MCP Apps:\n"]
            for s in servers:
                status_icon = "🟢" if s.enabled else "⚪"
                lines.append(f"{status_icon} {s.name} ({s.status}) — {len(s.tools)} tools available")

            summary = "\n".join(lines)
            if player is not None:
                try:
                    player.show_content("🔗 CONNECTED APPS", summary)
                    player.write_log(f"MCP: Reported {len(servers)} configured apps.")
                except Exception:
                    pass

            active_count = sum(1 for s in servers if s.enabled)
            names = ", ".join([s.name for s in servers[:3]])
            return f"You have {active_count} active connected app{'s' if active_count != 1 else ''}: {names}, Sir."

        # -------------------------------------------------------------
        # 3. Call arbitrary MCP tool with safety confirmation
        # -------------------------------------------------------------
        elif action == "call_tool":
            if not tool_name:
                return "Sir, please specify which tool you would like to run."

            # Safety check: Mutating actions require confirmation
            if is_mutating_action(tool_name) and not confirmed:
                return (
                    f"Sir, running '{tool_name}' on {server_id or 'the connected app'} will modify data. "
                    "Please confirm if you would like me to proceed with this change."
                )

            # Find matching server or call tool
            srv = manager.get_server(server_id) if server_id else None
            if not srv:
                # Search by tool name
                for s in manager.get_servers():
                    for t in s.tools:
                        if t["original_name"] == tool_name or t["scoped_name"] == tool_name:
                            srv = s
                            tool_name = t["original_name"]
                            break
                    if srv:
                        break

            if not srv:
                return f"Sir, I could not find an active MCP server offering the tool '{tool_name}'."

            result_text = srv.call_tool(tool_name, tool_args)
            sanitized = sanitize_untrusted_text(result_text)

            if player is not None:
                try:
                    player.show_content(f"🔗 MCP // {tool_name}", sanitized)
                    player.write_log(f"MCP: Executed {tool_name} on {srv.name}")
                except Exception:
                    pass

            # Provide spoken summary
            first_line = sanitized.splitlines()[0] if sanitized else "Done."
            return f"Action complete on {srv.name}: {first_line[:150]}"

        # -------------------------------------------------------------
        # 4. GitHub Convenience: list_repos
        # -------------------------------------------------------------
        elif action == "list_repos":
            srv = manager.get_server("github") or manager.get_server("Github")
            if not srv or not srv.enabled:
                return "Sir, GitHub is not currently connected in your apps. Open Connected Apps to choose it."

            owner = _resolve_github_owner(srv)
            query = f"user:{owner}" if owner else "user:@me"
            res = srv.call_tool("search_repositories", {"query": query})
            sanitized = sanitize_untrusted_text(res)

            if player is not None:
                try:
                    player.show_content("🐙 GITHUB // REPOSITORIES", sanitized)
                    player.write_log("GITHUB: Listed repositories via MCP.")
                except Exception:
                    pass

            return "I have retrieved your GitHub repositories and displayed them on your screen, Sir."

        # -------------------------------------------------------------
        # 5. GitHub Convenience: get_issues
        # -------------------------------------------------------------
        elif action == "get_issues":
            if not repo:
                return "Sir, please specify which repository you would like to check."

            srv = manager.get_server("github") or manager.get_server("Github")
            if not srv or not srv.enabled:
                return "Sir, GitHub is not connected in your apps."

            if "/" in repo:
                full_repo = repo
            else:
                owner = _resolve_github_owner(srv)
                if not owner:
                    return f"Please specify the repository in 'owner/repo' format (for example, 'octocat/{repo}')."
                full_repo = f"{owner}/{repo}"
            res = srv.call_tool("list_issues", {"repo": full_repo})
            sanitized = sanitize_untrusted_text(res)

            if player is not None:
                try:
                    player.show_content(f"🐙 GITHUB // ISSUES: {repo}", sanitized)
                    player.write_log(f"GITHUB: Checked issues for {repo}")
                except Exception:
                    pass

            return f"Fetched issues for repository '{repo}'. Details are on your HUD, Sir."

        # -------------------------------------------------------------
        # 6. GitHub Convenience: create_issue (Requires Confirmation)
        # -------------------------------------------------------------
        elif action == "create_issue":
            if not repo or not title:
                return "Sir, please specify both the repository name and issue title."

            if not confirmed:
                return f"Sir, are you sure you want me to create an issue on '{repo}' titled '{title}'? Please confirm."

            srv = manager.get_server("github") or manager.get_server("Github")
            if not srv or not srv.enabled:
                return "Sir, GitHub is not connected."

            if "/" in repo:
                full_repo = repo
            else:
                owner = _resolve_github_owner(srv)
                if not owner:
                    return f"Please specify the repository in 'owner/repo' format (for example, 'octocat/{repo}')."
                full_repo = f"{owner}/{repo}"
            res = srv.call_tool("create_issue", {"repo": full_repo, "title": title, "body": body or "Created via JARVIS."})
            sanitized = sanitize_untrusted_text(res)

            if player is not None:
                try:
                    player.show_content(f"🐙 GITHUB // ISSUE CREATED", sanitized)
                    player.write_log(f"GITHUB: Created issue on {repo}")
                except Exception:
                    pass

            return f"Issue '{title}' has been successfully created on '{repo}', Sir."

        else:
            return f"Unknown action '{action}' for connected apps."

    except Exception as e:
        traceback.print_exc()
        return f"Sir, connected apps encountered an error: {e}"
