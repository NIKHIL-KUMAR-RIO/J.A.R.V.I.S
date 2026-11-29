"""
JARVIS plugin — Notification Reader (via Windows Notification Center).

Reads notifications sitting in Windows Action Center and reports them out loud.
Monitors VIP alerts (WhatsApp, Telegram, Gmail) or specific watched keywords.
Uses Windows WinRT UserNotificationListener APIs.
"""

import asyncio
import platform
import threading
import time
from datetime import datetime, timedelta

PLUGIN = {
    "name": "notification_reader",
    "version": "1.0.0",
    "description": (
        "Checks Windows' own notification center for recent notifications "
        "from ANY app — WhatsApp, Telegram, Gmail, Discord, Slack, Outlook, "
        "etc — and reports them out loud, or WATCHES for a specific one and "
        "alerts the user the moment it appears. Use for: 'check my notifications', "
        "'did I get a message on WhatsApp', 'any new Telegram messages', "
        "'any new emails', 'alert me if I get a message from John', 'stop watching', "
        "'what are you watching for'. Set 'action' to 'check' (only new since last check), "
        "'list' (recent notifications), 'status' (whether permission is granted), "
        "'watch' (start alerting on a match), 'unwatch' (remove watch), or 'watches' "
        "(list active watches). If the user mentions an app (e.g. 'whatsapp', "
        "'telegram', 'gmail'), put it in 'app'. Defaults to VIP apps (WhatsApp, "
        "Telegram, Gmail) if no specific app is given."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "One of: 'check', 'list', 'status', 'watch', 'unwatch', 'watches'.",
            },
            "app": {
                "type": "STRING",
                "description": "Optional app name filter, e.g. 'whatsapp', 'telegram', 'gmail', 'discord', 'slack'.",
            },
            "pattern": {
                "type": "STRING",
                "description": "For 'watch'/'unwatch': a keyword or sender name to match against the title or body.",
            },
        },
        "required": ["action"],
    },
}

_VIP_APPS = ["whatsapp", "telegram", "gmail"]
_WINRT_EPOCH = datetime(1601, 1, 1)

_seen_ids = set()
_seen_lock = threading.Lock()

_WATCH_POLL_SECONDS = 10
_watch_lock = threading.Lock()
_watch_state = {"running": False, "thread": None, "stop": None}
_watches = []
_watches_lock = threading.Lock()
_watch_seen_ids = set()
_watch_seen_lock = threading.Lock()
_id_lock = threading.Lock()
_id_counter = 0


def _get_winrt_modules():
    try:
        import winrt.windows.ui.notifications.management as mgmt
        import winrt.windows.ui.notifications as notifs
        return mgmt, notifs
    except ImportError:
        pass
    try:
        from winsdk.windows.ui.notifications import management as mgmt
        from winsdk.windows.ui import notifications as notifs
        return mgmt, notifs
    except ImportError:
        return None, None


def _next_id() -> int:
    global _id_counter
    with _id_lock:
        _id_counter += 1
        return _id_counter


def _log(player, msg: str) -> None:
    if player:
        try:
            player.write_log(msg)
        except Exception:
            pass


def _say(player, instruction: str) -> None:
    if player and hasattr(player, "request_say"):
        try:
            player.request_say(instruction)
        except Exception:
            pass


def _panel(player, title: str, text: str) -> None:
    if player:
        try:
            player.show_content(title, text)
        except Exception:
            pass


def _winrt_dt_to_ts(dt) -> float:
    try:
        if hasattr(dt, "universal_time"):
            return (_WINRT_EPOCH + timedelta(microseconds=dt.universal_time / 10)).timestamp()
    except Exception:
        pass
    return time.time()


def _run_async(coro):
    result = {}

    def _runner():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            result["value"] = loop.run_until_complete(coro)
        except Exception as e:
            result["error"] = e
        finally:
            loop.close()

    t = threading.Thread(target=_runner, daemon=True, name="notification-check")
    t.start()
    t.join(timeout=20)
    if "error" in result:
        raise result["error"]
    return result.get("value")


async def _get_notifications():
    mgmt, notifs = _get_winrt_modules()
    if not mgmt or not notifs:
        return [], "UNAVAILABLE"

    listener = mgmt.UserNotificationListener.current
    status = await listener.request_access_async()
    status_name = str(getattr(status, "name", status)).upper()

    # Allowed status in winrt is ALLOWED (value 1)
    if "ALLOWED" not in status_name and status_name != "1":
        return [], status_name

    raw = await listener.get_notifications_async(notifs.NotificationKinds.TOAST)

    items = []
    for n in raw:
        try:
            app_name = "Unknown app"
            if n.app_info and n.app_info.display_info:
                app_name = n.app_info.display_info.display_name or app_name

            lines = []
            toast = n.notification
            if toast and toast.visual and toast.visual.bindings:
                for t in toast.visual.bindings[0].get_text_elements():
                    if t.text:
                        lines.append(t.text)

            title = lines[0] if lines else "(notification)"
            body = " — ".join(lines[1:]) if len(lines) > 1 else ""
            items.append({
                "id": n.id,
                "app": app_name,
                "title": title,
                "body": body,
                "ts": _winrt_dt_to_ts(n.creation_time),
            })
        except Exception:
            continue

    items.sort(key=lambda it: it["ts"])
    return items, "ALLOWED"


def _watch_worker(player, stop: threading.Event) -> None:
    try:
        while not stop.is_set():
            with _watches_lock:
                active = list(_watches)

            if active:
                try:
                    items, status_name = _run_async(_get_notifications())
                except Exception:
                    items, status_name = [], "ERROR"

                if status_name == "ALLOWED":
                    for it in items:
                        with _watch_seen_lock:
                            if it["id"] in _watch_seen_ids:
                                continue

                        matched = None
                        with _watches_lock:
                            for w in _watches:
                                if w["app"] and w["app"] not in it["app"].lower():
                                    continue
                                if w["pattern"] and w["pattern"] not in (
                                        it["title"] + " " + it["body"]).lower():
                                    continue
                                matched = w
                                break

                        if matched:
                            with _watch_seen_lock:
                                _watch_seen_ids.add(it["id"])
                            text = f"{it['app']}: {it['title']}" + (
                                f" — {it['body']}" if it["body"] else "")
                            _log(player, f"JARVIS: Watched notification matched -> {text}")
                            _panel(player, "🔔 NOTIFICATION MATCH", text)
                            _say(player, f"Sir, a notification arrived matching your watch: {text}")

            if stop.wait(_WATCH_POLL_SECONDS):
                break
    finally:
        with _watch_lock:
            _watch_state["running"] = False


def _ensure_watch_thread(player) -> None:
    with _watch_lock:
        if _watch_state["running"]:
            return
        stop = threading.Event()
        thread = threading.Thread(target=_watch_worker, args=(player, stop),
                                  daemon=True, name="notification-watcher")
        _watch_state.update({"running": True, "thread": thread, "stop": stop})
        thread.start()


def _permission_instructions() -> str:
    return (
        "Windows notification access is currently turned off. To enable it:\n"
        "1. Open Windows Settings (press Win + I).\n"
        "2. Go to 'System' > 'Notifications' (or 'Privacy & security' > 'Notifications').\n"
        "3. Turn ON 'Notifications' and ensure app access is allowed, then ask me again."
    )


def run(parameters: dict, player=None, session_memory=None) -> str:
    if platform.system() != "Windows":
        return "Reading notifications only works on Windows 10/11, sir."

    action = (parameters.get("action") or "check").strip().lower()
    app_filter = (parameters.get("app") or "").strip().lower()
    pattern = (parameters.get("pattern") or "").strip().lower()

    mgmt, notifs = _get_winrt_modules()
    if not mgmt or not notifs:
        return "The Windows WinRT notification library is unavailable on this machine."

    if action in ("watches", "list_watches"):
        with _watches_lock:
            if not _watches:
                return "I'm not watching for any notifications right now, sir."
            lines = []
            for w in _watches:
                bits = []
                if w["app"]:
                    bits.append(f"app: {w['app']}")
                if w["pattern"]:
                    bits.append(f"text: {w['pattern']}")
                lines.append(", ".join(bits) or "anything")
        return "Currently watching for: " + "; ".join(lines)

    if action == "unwatch":
        with _watches_lock:
            if not pattern and not app_filter:
                removed = len(_watches)
                _watches.clear()
            else:
                before = len(_watches)
                _watches[:] = [w for w in _watches if not (
                    (not pattern or w["pattern"] == pattern) and
                    (not app_filter or w["app"] == app_filter))]
                removed = before - len(_watches)
            remaining = len(_watches)
        if remaining == 0:
            with _watch_lock:
                if _watch_state["stop"]:
                    _watch_state["stop"].set()
        if removed == 0:
            return "I couldn't find a matching watch to remove."
        return ("Stopped watching for that, sir." if remaining
                else "Stopped watching for notifications. All watches cleared.")

    if action == "watch":
        target_app = app_filter
        if not pattern and not target_app:
            # Default watch to VIP apps if none specified
            for vip in _VIP_APPS:
                with _watches_lock:
                    _watches.append({"id": _next_id(), "pattern": "", "app": vip})
            _ensure_watch_thread(player)
            return "Now watching for all incoming notifications from WhatsApp, Telegram, and Gmail."

        wid = _next_id()
        with _watches_lock:
            _watches.append({"id": wid, "pattern": pattern, "app": target_app})
        _ensure_watch_thread(player)
        desc = " and ".join(filter(None, [
            f"app matches '{target_app}'" if target_app else "",
            f"text contains '{pattern}'" if pattern else "",
        ]))
        return f"Watching for notifications where {desc}. I'll notify you the moment one arrives."

    try:
        items, status_name = _run_async(_get_notifications())
    except Exception as e:
        return f"I couldn't read notifications: {e}"

    if action == "status":
        if status_name == "ALLOWED":
            return "Notification access is granted — I can read your Windows notifications."
        return _permission_instructions()

    if status_name != "ALLOWED":
        return _permission_instructions()

    if app_filter:
        items = [it for it in items if app_filter in it["app"].lower()]

    with _seen_lock:
        if action == "list":
            relevant = items[-10:]
        else:
            relevant = [it for it in items if it["id"] not in _seen_ids]
            for it in relevant:
                _seen_ids.add(it["id"])

    who = f" from {parameters.get('app')}" if app_filter else ""
    if not relevant:
        return f"No new notifications{who}, sir." if action == "check" else f"Nothing{who} right now."

    lines = [f"[{it['app']}] {it['title']}: {it['body']}" if it["body"]
             else f"[{it['app']}] {it['title']}" for it in relevant]

    if player:
        _panel(player, "🔔 NOTIFICATIONS", "\n\n".join(lines))

    if len(relevant) == 1:
        one = relevant[0]
        return f"{one['app']}: {one['title']}" + (f" — {one['body']}" if one["body"] else "")

    apps_involved = sorted({it["app"] for it in relevant})
    return (f"You have {len(relevant)} notification{'s' if len(relevant) != 1 else ''} "
            f"across {', '.join(apps_involved)}. Most recent: {lines[-1]}")
