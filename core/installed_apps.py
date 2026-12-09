"""The programs this computer can start, as the computer itself lists them.

Reads the system's own app catalog (Windows Start Menu / Desktop shortcuts,
macOS Applications, Linux .desktop entries) and scores queries by spelling
shape and optional LLM meaning lookup.
"""
from __future__ import annotations

import difflib
import glob
import json
import os
import platform
import re
import subprocess
import threading
import time
from dataclasses import dataclass, field
from typing import Optional

from core.appidentity import fold

_OS = platform.system()

CACHE_S = 600
MIN_SHARED = 5
SHARED_RATIO = 0.75
GOOD_ENOUGH = 60


@dataclass
class App:
    name: str
    launch: str
    kind: str
    ids: list[str] = field(default_factory=list)
    path: str = ""


_lock = threading.Lock()
_cache: tuple[float, list[App]] = (0.0, [])


def _ids_of(text: str) -> list[str]:
    """Identity parts of an AppID, a path or a command."""
    parts = []
    for raw in re.split(r"[\W_]+", text or ""):
        part = fold(raw)
        if len(part) < 3 or part.isdigit() or part in ("exe", "app", "lnk", "desktop"):
            continue
        if re.fullmatch(r"[0-9a-f]{8,}", part) or (sum(c.isdigit() for c in part) >= 3
                                                    and len(part) >= 8):
            continue
        parts.append(part)
    return parts


def _windows_folder(csidl: int) -> str:
    try:
        import ctypes
        from ctypes import wintypes
        buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
        if ctypes.windll.shell32.SHGetFolderPathW(None, csidl, None, 0, buf) == 0:
            return buf.value
    except Exception:
        pass
    return ""


def _read_windows() -> list[App]:
    apps: list[App] = []
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command",
             "[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
             "Get-StartApps | Select-Object Name,AppID | ConvertTo-Json -Compress"],
            capture_output=True, timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        rows = json.loads(out.stdout.decode("utf-8", "replace") or "[]")
        for row in rows if isinstance(rows, list) else [rows]:
            name, appid = str(row.get("Name") or ""), str(row.get("AppID") or "")
            if not name or not appid:
                continue
            if re.match(r"https?://", appid, re.I):
                continue
            apps.append(App(name=name, launch=appid, kind="appid", ids=_ids_of(appid)))
    except Exception as exc:
        print(f"[installed_apps] Start apps could not be read: {type(exc).__name__}: {exc}")
    for csidl in (0x10, 0x19):
        folder = _windows_folder(csidl)
        for path in glob.glob(os.path.join(folder, "*.lnk")) if folder else []:
            name = os.path.splitext(os.path.basename(path))[0]
            apps.append(App(name=name, launch=path, kind="path", ids=_ids_of(name)))
    return apps


def _read_macos() -> list[App]:
    apps = []
    for folder in ("/Applications", "/System/Applications", "/System/Applications/Utilities",
                   os.path.expanduser("~/Applications")):
        for path in glob.glob(os.path.join(folder, "*.app")):
            name = os.path.splitext(os.path.basename(path))[0]
            apps.append(App(name=name, launch=path, kind="bundle", ids=_ids_of(name)))
    return apps


def _linux_app_dirs() -> list[str]:
    home = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    system = [d for d in (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":") if d]
    extra = [os.path.join(home, "flatpak", "exports", "share"), "/var/lib/flatpak/exports/share",
             "/var/lib/snapd/desktop"]
    out = []
    for d in [home, *system, *extra]:
        folder = os.path.join(d, "applications")
        if folder not in out and os.path.isdir(folder):
            out.append(folder)
    return out


def _desktop_entry(path: str) -> dict:
    out, names, section = {}, [], ""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if line.startswith("["):
                    section = line
                    continue
                if section != "[Desktop Entry]" or "=" not in line or line.startswith("#"):
                    continue
                key, value = (part.strip() for part in line.split("=", 1))
                if key == "Name" or key.startswith("Name["):
                    names.append(value)
                out.setdefault(key, value)
    except OSError:
        return {}
    out["_names"] = names
    return out


def _read_linux() -> list[App]:
    apps, seen = [], set()
    for folder in _linux_app_dirs():
        for path in sorted(glob.glob(os.path.join(folder, "**", "*.desktop"), recursive=True)):
            desktop_id = os.path.relpath(path, folder)[:-len(".desktop")].replace(os.sep, "-")
            if desktop_id in seen:
                continue
            seen.add(desktop_id)
            entry = _desktop_entry(path)
            hidden = any(entry.get(k, "").lower() == "true" for k in ("NoDisplay", "Hidden"))
            if hidden or entry.get("Type", "Application") != "Application" or not entry.get("_names"):
                continue
            ids = _ids_of(desktop_id)
            words = entry.get("Exec", "").split()
            if words and not (entry.get("X-Flatpak") or entry.get("X-SnapInstanceName")):
                ids += _ids_of(os.path.basename(words[0]))
            for name in dict.fromkeys(entry["_names"]):
                apps.append(App(name=name, launch=desktop_id, kind="desktop", ids=ids, path=path))
    return apps


_FIELD_CODES = re.compile(r"%[fFuUdDnNickvm]")


def _exec_argv(exec_line: str) -> list[str]:
    import shlex
    try:
        words = shlex.split(exec_line)
    except ValueError:
        return []
    out = []
    for w in words:
        w = _FIELD_CODES.sub("", w).replace("%%", "%")
        if w:
            out.append(w)
    return out


def _launch_desktop(app: App) -> bool:
    import shutil
    tries = []
    if app.path:
        tries.append(["gio", "launch", app.path])
    tries += [["gtk-launch", app.launch], ["gtk4-launch", app.launch]]
    if app.path:
        tries += [["kioclient", "exec", app.path], ["kioclient5", "exec", app.path]]
    for cmd in tries:
        if not shutil.which(cmd[0]):
            continue
        try:
            r = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, timeout=15)
        except (OSError, subprocess.SubprocessError):
            continue
        if r.returncode == 0:
            return True
    entry = _desktop_entry(app.path) if app.path else {}
    if entry.get("Terminal", "").lower() == "true":
        return False
    argv = _exec_argv(entry.get("Exec", ""))
    if not argv or not shutil.which(argv[0]):
        return False
    subprocess.Popen(argv, cwd=entry.get("Path") or None, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return True


def catalog(refresh: bool = False) -> list[App]:
    """Every program this computer lists, cached. Empty when it cannot be read."""
    global _cache
    with _lock:
        stamp, apps = _cache
        if apps and not refresh and time.monotonic() - stamp < CACHE_S:
            return apps
        reader = {"Windows": _read_windows, "Darwin": _read_macos, "Linux": _read_linux}.get(_OS)
        apps = reader() if reader else []
        _cache = (time.monotonic(), apps)
        return apps


def _words(text: str) -> list[str]:
    return [w for w in (fold(p) for p in re.split(r"[\s._\-/\\]+", text or "")) if w]


def _shared(a: str, b: str, both: bool = False, of_first: bool = False) -> float:
    if not a or not b:
        return 0.0
    m = difflib.SequenceMatcher(None, a, b, autojunk=False).find_longest_match(0, len(a), 0, len(b))
    if m.size < MIN_SHARED:
        return 0.0
    if of_first:
        return m.size / len(a)
    return m.size / (max(len(a), len(b)) if both else min(len(a), len(b)))


def score(query: str, app: App) -> int:
    """How surely `query` names `app`: 0..100."""
    stem = re.sub(r"\.(exe|app|lnk|desktop)$", "", (query or "").strip(), flags=re.I)
    q, name = fold(stem), fold(app.name)
    if not q or not name:
        return 0
    if q == name:
        return 100
    if q in app.ids:
        return 90
    qw, nw = _words(stem), _words(app.name)
    if qw and nw and (set(nw) <= set(qw) or set(qw) <= set(nw)):
        return 80 - min(10, abs(len(qw) - len(nw)) * 3)
    best = max([_shared(q, name, both=True)] + [_shared(q, i, of_first=True) for i in app.ids])
    return int(60 + 15 * (best - SHARED_RATIO) / (1 - SHARED_RATIO)) if best >= SHARED_RATIO else 0


def _parts(query: str) -> list[str]:
    parts = [p.strip() for p in re.split(r"\s[-–—|]\s", query or "") if p.strip()]
    return list(dict.fromkeys([(query or "").strip()] + parts))


def find(query: str) -> Optional[App]:
    """The program `query` names, or None."""
    for refresh in (False, True):
        apps = catalog(refresh=refresh)
        if not apps:
            return None
        ranked = sorted(((score(part, app), -len(app.name), app)
                         for part in _parts(query) for app in apps),
                        key=lambda r: (r[0], r[1]), reverse=True)
        if ranked and ranked[0][0] >= GOOD_ENOUGH:
            return ranked[0][2]
        if time.monotonic() - _cache[0] < 5:
            break
    return None


def closest(query: str, n: int = 5) -> list[str]:
    apps = catalog()
    q = fold(query)
    ranked = sorted(apps, key=lambda a: max([_shared(q, fold(a.name))]
                                            + [_shared(q, i) for i in a.ids]
                                            + [difflib.SequenceMatcher(None, q, fold(a.name)).ratio()]),
                    reverse=True)
    return list(dict.fromkeys(a.name for a in ranked))[:n]


MODEL_TIER = "gemini-3.5-flash-lite"
NAMES_SHOWN = 400


def _ask_model(prompt: str):
    try:
        from core import gemini
        return gemini.as_json(prompt, tier=MODEL_TIER, default=None)
    except Exception as exc:
        print(f"[installed_apps] the model could not be asked: {type(exc).__name__}")
        return None


def find_by_meaning(query: str) -> Optional[App]:
    """Resolve an indirect/translated app name via LLM over the installed list."""
    apps = catalog()
    if not apps or not (query or "").strip():
        return None
    names = list(dict.fromkeys(a.name for a in apps))[:NAMES_SHOWN]
    prompt = ("A user asked to open a program on their computer. Which program on this "
              "computer's list do they mean? The name may be in any language, a "
              "translation, a nickname or a description.\n\n"
              f"ASKED FOR: {query.strip()[:120]}\n\nINSTALLED PROGRAMS:\n" + "\n".join(names)
              + '\n\nReply with JSON only: {"name": "<exactly one name from the list>"} - '
                'or {"name": ""} when none of them is that program. Never a similar '
                'but different program.')
    answer = _ask_model(prompt)
    picked = str((answer or {}).get("name") or "").strip() if isinstance(answer, dict) else ""
    if not picked:
        return None
    return next((a for a in apps if a.name == picked), None)


def launch(app: App) -> bool:
    """Start it the way the system starts it from its own menu. No shell."""
    try:
        if app.kind == "appid":
            subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{app.launch}"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif app.kind == "path":
            os.startfile(app.launch)                  # noqa: S606
        elif app.kind == "bundle":
            subprocess.Popen(["open", app.launch], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
        elif app.kind == "desktop":
            if not _launch_desktop(app):
                print(f"[installed_apps] {app.name!r}: nothing here could start {app.launch}.desktop")
                return False
        else:
            return False
        return True
    except Exception as exc:
        print(f"[installed_apps] {app.name!r} could not be started: {exc}")
        return False
