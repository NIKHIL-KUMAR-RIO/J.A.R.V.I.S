"""
JARVIS Plugin — Obsidian Vault (Official Torvis Parity Edition)
Author: Fatih Dinç (Torvis / HeyTorvis) & RIO
Seamless integration with your local Obsidian Markdown notes vault:
- Search, read, create, and append notes
- Add to daily journal notes (Daily Notes/YYYY-MM-DD.md)
- Scan and aggregate pending checklist to-dos (- [ ]) across your vault
- Displays formatted note previews directly on the HUD screen
"""

import os
import re
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any, List

PLUGIN_SETTINGS = {
    "title": "Obsidian Vault",
    "fields": [
        {"key": "vault_path", "label": "Obsidian Vault Folder Path", "type": "text"},
    ],
}

PLUGIN = {
    "name": "obsidian_vault",
    "description": (
        "Reads, searches and writes notes in your Obsidian vault. "
        "action='search': search note titles and content by query. "
        "action='read': read a note by title. "
        "action='create': create a new note with markdown content. "
        "action='append': add markdown text to the end of a note. "
        "action='daily': add or append to today's daily note. "
        "action='list': list notes in the vault or subfolder. "
        "action='tasks': extract all unchecked tasks (- [ ]). Never deletes files."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "enum": ["search", "read", "create", "append", "daily", "list", "tasks", "open"],
                "description": "search, read, list, create, append, daily, tasks, or open.",
            },
            "note": {
                "type": "STRING",
                "description": "Note title or vault-relative path, e.g. 'Meeting Notes' or 'Projects/Site'",
            },
            "content": {
                "type": "STRING",
                "description": "Markdown text to write, for create, append and daily",
            },
            "query": {
                "type": "STRING",
                "description": "Search keyword or phrase",
            },
            "folder": {
                "type": "STRING",
                "description": "Vault-relative subfolder to limit search/list to",
            },
        },
        "required": ["action"],
    },
}


def _get_vault_path() -> Path:
    """Find configured or default Obsidian vault path."""
    try:
        from memory.config_manager import get_plugin_setting
        custom = get_plugin_setting("obsidian_vault", "vault_path")
        if custom:
            cp = Path(custom)
            if cp.exists():
                return cp
    except Exception:
        pass

    candidates = [
        Path.home() / "Documents" / "Obsidian Vault",
        Path.home() / "Obsidian Vault",
        Path.home() / "Documents" / "Notes",
        Path.home() / "Desktop" / "Obsidian Vault",
    ]
    for c in candidates:
        try:
            if c.exists():
                return c
        except (PermissionError, OSError):
            continue

    # Try creating default vault folder in Documents
    try:
        default_vault = Path.home() / "Documents" / "Obsidian Vault"
        default_vault.mkdir(parents=True, exist_ok=True)
        return default_vault
    except (PermissionError, OSError):
        pass

    # Safe local fallback within workspace memory
    fallback = Path(__file__).resolve().parent.parent / "memory" / "obsidian_vault"
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


def _normalize_note_path(vault: Path, note_name: str) -> Path:
    clean = note_name.strip()
    if not clean.endswith(".md"):
        clean += ".md"
    return (vault / clean).resolve()


def run(parameters: dict, player=None, session_memory=None) -> str:
    p = parameters or {}
    action = str(p.get("action") or "search").strip().lower()
    note_name = str(p.get("note") or "").strip()
    content = str(p.get("content") or "").strip()
    query = str(p.get("query") or "").strip()
    folder_filter = str(p.get("folder") or "").strip()

    vault = _get_vault_path()
    if not vault.exists():
        return f"Obsidian vault directory not found at {vault}."

    # 1. Action: SEARCH
    if action == "search":
        search_term = query or note_name
        if not search_term:
            return "Please provide a search query to search your Obsidian notes."

        matches = []
        term_lower = search_term.lower()

        search_root = (vault / folder_filter) if folder_filter else vault
        for md_file in search_root.rglob("*.md"):
            try:
                rel = md_file.relative_to(vault)
                text = md_file.read_text(encoding="utf-8", errors="ignore")
                score = 0
                snippet = ""

                if term_lower in md_file.stem.lower():
                    score += 10
                if term_lower in text.lower():
                    score += 5
                    # Extract snippet
                    idx = text.lower().find(term_lower)
                    start = max(0, idx - 40)
                    end = min(len(text), idx + 80)
                    snippet = text[start:end].replace("\n", " ").strip()

                if score > 0:
                    matches.append((score, str(rel), snippet))
            except Exception:
                pass

        matches.sort(key=lambda x: x[0], reverse=True)
        top = matches[:8]

        if not top:
            return f"Found no notes in your Obsidian vault matching '{search_term}'."

        lines = [f"Found {len(matches)} notes matching '{search_term}':"]
        for _, rel_path, snip in top:
            lines.append(f"  • {rel_path}" + (f" — \"...{snip}...\"" if snip else ""))

        display_text = "\n".join(lines)
        if player and hasattr(player, "show_content"):
            player.show_content(f"📝 OBSIDIAN SEARCH: {search_term}", display_text)

        first_match = top[0][1]
        return f"Found {len(matches)} notes matching '{search_term}'. Top match is {first_match}. Full list is on screen."

    # 2. Action: READ / OPEN
    elif action in ("read", "open"):
        if not note_name:
            return "Please specify which note you'd like to read."

        target = _normalize_note_path(vault, note_name)
        if not target.exists():
            # Try fuzzy search in vault
            candidates = list(vault.rglob(f"*{note_name}*.md"))
            if candidates:
                target = candidates[0]
            else:
                return f"Could not find note '{note_name}' in your Obsidian vault."

        try:
            text = target.read_text(encoding="utf-8")
            rel_name = target.relative_to(vault)
            if player and hasattr(player, "show_content"):
                player.show_content(f"📝 {rel_name}", text[:3000])

            # Short summary preview for voice
            first_lines = [l.strip() for l in text.splitlines() if l.strip()][:3]
            preview = " ".join(first_lines) if first_lines else "Note is empty."
            return f"Opened {rel_name}: {preview[:140]}."
        except Exception as e:
            return f"Error reading note '{note_name}': {e}"

    # 3. Action: CREATE
    elif action == "create":
        if not note_name:
            return "Please specify a title for the new note."
        target = _normalize_note_path(vault, note_name)
        target.parent.mkdir(parents=True, exist_ok=True)

        if target.exists() and not content:
            return f"Note '{note_name}' already exists in your vault."

        header = f"# {target.stem}\n\n*Created on {datetime.now().strftime('%Y-%m-%d %H:%M')}*\n\n"
        body = content or ""
        target.write_text(header + body + "\n", encoding="utf-8")

        if player and hasattr(player, "show_content"):
            player.show_content(f"📝 CREATED: {target.name}", target.read_text(encoding="utf-8"))

        return f"Created note '{target.stem}' in your Obsidian vault."

    # 4. Action: APPEND
    elif action == "append":
        if not note_name:
            return "Please specify which note you want to append to."
        if not content:
            return "Please provide the text content you want to append."

        target = _normalize_note_path(vault, note_name)
        target.parent.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
        append_block = f"\n\n### Entry ({timestamp})\n{content}\n"

        if target.exists():
            with open(target, "a", encoding="utf-8") as f:
                f.write(append_block)
        else:
            header = f"# {target.stem}\n"
            target.write_text(header + append_block, encoding="utf-8")

        if player and hasattr(player, "show_content"):
            player.show_content(f"📝 UPDATED: {target.name}", target.read_text(encoding="utf-8")[-2000:])

        return f"Appended new entry to note '{target.stem}'."

    # 5. Action: DAILY
    elif action == "daily":
        today_str = datetime.now().strftime("%Y-%m-%d")
        daily_dir = vault / "Daily Notes"
        daily_dir.mkdir(parents=True, exist_ok=True)
        daily_file = daily_dir / f"{today_str}.md"

        timestamp = datetime.now().strftime("%H:%M")
        if content:
            entry = f"\n- **{timestamp}**: {content}\n"
            if daily_file.exists():
                with open(daily_file, "a", encoding="utf-8") as f:
                    f.write(entry)
            else:
                daily_file.write_text(f"# Daily Note: {today_str}\n\n## Log\n{entry}", encoding="utf-8")
            action_desc = f"Added entry to today's daily note ({today_str})"
        else:
            if not daily_file.exists():
                daily_file.write_text(f"# Daily Note: {today_str}\n\n## Log\n", encoding="utf-8")
            action_desc = f"Opened today's daily note ({today_str})"

        if player and hasattr(player, "show_content"):
            player.show_content(f"📅 DAILY NOTE: {today_str}", daily_file.read_text(encoding="utf-8"))

        return f"{action_desc}. It is displayed on your screen."

    # 6. Action: TASKS
    elif action == "tasks":
        pending_tasks = []
        for md_file in vault.rglob("*.md"):
            try:
                rel = md_file.relative_to(vault)
                for line in md_file.read_text(encoding="utf-8", errors="ignore").splitlines():
                    match = re.search(r"-\s*\[\s*\]\s*(.+)", line)
                    if match:
                        task_text = match.group(1).strip()
                        pending_tasks.append((str(rel), task_text))
            except Exception:
                pass

        if not pending_tasks:
            return "No pending checklist tasks (- [ ]) found across your Obsidian vault."

        lines = [f"Found {len(pending_tasks)} pending tasks in Obsidian:\n"]
        for note_file, task in pending_tasks[:15]:
            lines.append(f"  ☐ {task}  *(in {note_file})*")

        if len(pending_tasks) > 15:
            lines.append(f"\n...and {len(pending_tasks) - 15} more.")

        display_text = "\n".join(lines)
        if player and hasattr(player, "show_content"):
            player.show_content("☑️ OBSIDIAN TASKS", display_text)

        return f"You have {len(pending_tasks)} pending tasks in your Obsidian vault. The full checklist is on screen."

    # 7. Action: LIST
    elif action == "list":
        search_dir = (vault / folder_filter) if folder_filter else vault
        notes = list(search_dir.rglob("*.md"))
        if not notes:
            return f"No markdown notes found in {folder_filter or 'your Obsidian vault'}."

        lines = [f"Vault contains {len(notes)} notes:\n"]
        for n in notes[:20]:
            lines.append(f"  • {n.relative_to(vault)}")

        display_text = "\n".join(lines)
        if player and hasattr(player, "show_content"):
            player.show_content("📁 OBSIDIAN VAULT NOTES", display_text)

        return f"Your vault holds {len(notes)} notes. A listing of recent notes is on your display."

    return "Unknown action. You can search, read, create, append, view daily notes, or check tasks in Obsidian."
