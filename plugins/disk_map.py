"""
JARVIS Plugin — Interactive Disk Map (Official Torvis Parity Edition)
Author: Fatih Dinç (Torvis / HeyTorvis) & RIO
Scans and maps disk storage, identifying the biggest files and folders:
- Supports drives ('C', 'D'), known user folders ('downloads', 'temp', 'desktop'), or custom paths
- Visualizes breakdown directly on the HUD panel
- Safely suggests cleanable items (temp files, caches) without deleting anything
"""

import os
import sys
import shutil
import tempfile
from pathlib import Path
from typing import Optional, Dict, Any, List, Tuple

PLUGIN = {
    "name": "disk_map",
    "description": (
        "Shows a LIVE disk-space map on the HUD and returns what takes the most space. "
        "action='scan': scan a drive or folder — pass 'path' as a drive letter ('C', 'D'), "
        "a known folder ('downloads', 'desktop', 'documents', 'pictures', 'videos', 'music', 'home', "
        "'appdata', 'temp', 'program files') or a full path; empty = system drive. "
        "action='focus': focus into a folder or file by name ('folder'). action='up': one folder back. "
        "action='close': close the map. Use this for any question about disk space, storage, what fills "
        "the disk, the biggest files or folders, or how big a folder is. It never deletes anything: "
        "suggests what could be cleaned, the user decides."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "enum": ["scan", "focus", "up", "close"],
                "description": "'scan', 'focus', 'up' or 'close'",
            },
            "path": {
                "type": "STRING",
                "description": "Drive letter, known folder name or full path; empty = system drive",
            },
            "folder": {
                "type": "STRING",
                "description": "For 'focus': the folder or file name to focus into",
            },
            "fresh": {
                "type": "BOOLEAN",
                "description": "True to force rescan even if cached",
            },
        },
        "required": ["action"],
    },
}

_CURRENT_VIEW: Optional[Path] = None
_HISTORY: List[Path] = []


def _format_size(num_bytes: int) -> str:
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if num_bytes < 1024.0:
            return f"{num_bytes:.1f} {unit}"
        num_bytes /= 1024.0
    return f"{num_bytes:.1f} PB"


def _resolve_target(raw_path: str) -> Path:
    raw = (raw_path or "").strip().lower()
    if not raw:
        system_drive = os.environ.get("SystemDrive", "C:")
        return Path(f"{system_drive}\\")

    known = {
        "downloads": Path.home() / "Downloads",
        "desktop": Path.home() / "Desktop",
        "documents": Path.home() / "Documents",
        "pictures": Path.home() / "Pictures",
        "videos": Path.home() / "Videos",
        "music": Path.home() / "Music",
        "home": Path.home(),
        "appdata": Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))),
        "temp": Path(tempfile.gettempdir()),
        "program files": Path(os.environ.get("ProgramFiles", "C:\\Program Files")),
    }
    if raw in known:
        return known[raw]

    # Single letter drive
    if len(raw) == 1 and raw.isalpha():
        return Path(f"{raw.upper()}:\\")
    if len(raw) == 2 and raw[1] == ":":
        return Path(f"{raw.upper()}\\")

    p = Path(raw_path).expanduser().resolve()
    return p if p.exists() else Path.home()


def _quick_dir_size(path: Path, max_depth: int = 3) -> Tuple[int, List[Tuple[str, int, bool]]]:
    """Calculate directory size and return top entries."""
    total = 0
    entries = []

    try:
        with os.scandir(path) as it:
            for entry in it:
                try:
                    if entry.is_file(follow_symlinks=False):
                        sz = entry.stat().st_size
                        total += sz
                        entries.append((entry.name, sz, False))
                    elif entry.is_dir(follow_symlinks=False):
                        # Approximate folder size by summing top-level children
                        sub_total = 0
                        try:
                            with os.scandir(entry.path) as sub_it:
                                for sub_e in sub_it:
                                    try:
                                        if sub_e.is_file(follow_symlinks=False):
                                            sub_total += sub_e.stat().st_size
                                        elif sub_e.is_dir(follow_symlinks=False):
                                            with os.scandir(sub_e.path) as deep_it:
                                                for d_e in deep_it:
                                                    if d_e.is_file(follow_symlinks=False):
                                                        sub_total += d_e.stat().st_size
                                    except Exception:
                                        pass
                        except Exception:
                            pass
                        total += sub_total
                        entries.append((entry.name, sub_total, True))
                except Exception:
                    pass
    except Exception:
        pass

    entries.sort(key=lambda x: x[1], reverse=True)
    return total, entries


def run(parameters: dict, player=None, session_memory=None) -> str:
    global _CURRENT_VIEW, _HISTORY
    p = parameters or {}
    action = str(p.get("action") or "scan").strip().lower()
    raw_path = str(p.get("path") or "").strip()
    raw_folder = str(p.get("folder") or "").strip()

    if action == "close":
        _CURRENT_VIEW = None
        _HISTORY.clear()
        if player and hasattr(player, "show_content"):
            player.show_content("💾 DISK MAP", "Disk map closed.")
        return "Closed the disk map."

    if action == "up":
        if _HISTORY:
            _CURRENT_VIEW = _HISTORY.pop()
        elif _CURRENT_VIEW and _CURRENT_VIEW.parent != _CURRENT_VIEW:
            _CURRENT_VIEW = _CURRENT_VIEW.parent
        else:
            return "Already at the root of the scanned path."

    elif action == "focus":
        if not _CURRENT_VIEW or not _CURRENT_VIEW.exists():
            _CURRENT_VIEW = _resolve_target(raw_path)
        if raw_folder:
            candidate = _CURRENT_VIEW / raw_folder
            if candidate.exists():
                _HISTORY.append(_CURRENT_VIEW)
                _CURRENT_VIEW = candidate
            else:
                return f"Could not find folder '{raw_folder}' inside {_CURRENT_VIEW}."
    else:  # scan
        target = _resolve_target(raw_path)
        if _CURRENT_VIEW != target:
            _HISTORY.clear()
            _CURRENT_VIEW = target

    target = _CURRENT_VIEW
    if not target or not target.exists():
        return f"Specified path does not exist: {target}"

    # Get overall drive stats
    try:
        drive_usage = shutil.disk_usage(str(target))
        free_str = _format_size(drive_usage.free)
        total_str = _format_size(drive_usage.total)
        drive_str = f"Drive {target.drive or target}: {free_str} free of {total_str}"
    except Exception:
        drive_str = ""

    # Scan directory
    dir_size, entries = _quick_dir_size(target)
    top_entries = entries[:10]

    # Generate HUD display
    lines = [
        f"════════════════════════════════════════════════════════════",
        f"  💾 DISK SPACE MAP: {target}",
        f"  {drive_str}",
        f"  Scanned contents: {_format_size(dir_size)} total",
        f"════════════════════════════════════════════════════════════",
        f"",
        f"  LARGEST ITEMS IN THIS LOCATION:",
    ]

    clean_suggestions = []
    for name, sz, is_dir in top_entries:
        kind = "📁 [DIR] " if is_dir else "📄 [FILE]"
        lines.append(f"    • {kind:<9} {name:<32} {_format_size(sz):>10}")

        # Check for safe cleanup candidates
        low_name = name.lower()
        if any(w in low_name for w in ["temp", "cache", "crashdumps", "node_modules"]):
            clean_suggestions.append(f"{name} ({_format_size(sz)})")

    if clean_suggestions:
        lines.append("")
        lines.append("  💡 POTENTIAL CLEANUP CANDIDATES (SAFE TO REVIEW):")
        for c in clean_suggestions[:3]:
            lines.append(f"    - Consider cleaning {c}")

    content_text = "\n".join(lines)

    if player and hasattr(player, "show_content"):
        player.show_content(f"💾 DISK MAP: {target.name or target}", content_text)

    # Spoken response
    top_name = top_entries[0][0] if top_entries else "nothing"
    top_sz = _format_size(top_entries[0][1]) if top_entries else "0 B"
    clean_note = f", with {clean_suggestions[0]} as a potential cleanup candidate" if clean_suggestions else ""

    return (
        f"{target.name or target} takes {_format_size(dir_size)}. "
        f"The largest item is {top_name} at {top_sz}{clean_note}. "
        f"The full breakdown is on your display."
    )
