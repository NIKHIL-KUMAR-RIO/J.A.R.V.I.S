"""JARVIS Plugin — Water Reminder & Hydration Tracker.

Customized for user specifications:
1. Daily Water Goal: 3,000 ml (3 Litres) every day.
2. Startup Check: Whenever JARVIS starts, prompts the user for their intake so far today.
3. Target Cutoff: Paces reminders dynamically to complete the 3,000 ml intake before 11:30 PM IST.
4. Fallback Reminder Interval: Every 20 minutes if pacing is disabled or manual interval is set.
5. Multilingual & Multi-action: add, subtract, set_total, clear_day, undo, history, remove_entry.
   Supports English, Hindi, and Hinglish (Latin & Devanagari script).
6. Full Audit Trail & Idempotency: Every change logs timestamp, action, amount, before/after totals,
   and causing transcript. Deduplicates rapid duplicate tool calls.
"""

from __future__ import annotations

import json
import re
import sys
import threading
import time
from datetime import date, datetime
from pathlib import Path
from typing import Any

_BASE_DIR = (
    Path(sys.executable).parent
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent.parent
)
STATE_FILE = _BASE_DIR / "memory" / "water_state.json"

DEFAULT_GOAL_ML = 3000
DEFAULT_FALLBACK_INTERVAL = 20
CUTOFF_HOUR = 23
CUTOFF_MINUTE = 30

PLUGIN = {
    "name": "water_reminder",
    "description": (
        "Tracks daily WATER INTAKE toward a 3,000 ml goal and paces spoken reminders "
        "before 11:30 PM IST. Understands BRITISH ENGLISH and SPANISH ONLY.\n\n"
        "STRICT LANGUAGE DIRECTIVE: Understands ONLY British English and Spanish. "
        "Strictly ignore Hindi, Hinglish, or any other language spoken in the room. "
        "NEVER interpret ambient Hindi conversation as water commands.\n\n"
        "ACTIONS (English & Spanish):\n"
        "- 'add': Log water intake (e.g. 'I drank 250 ml', 'log 1 glass of water', 'añadir 250 ml', 'tomé 1 vaso de agua', 'he bebido medio litro'). Requires amount_ml.\n"
        "- 'subtract': Remove mistaken intake (e.g. 'remove 250 ml', 'quitar 250 ml', 'restar 1 vaso de agua'). Requires amount_ml.\n"
        "- 'set_total': Set exact daily total (e.g. 'set water to 500 ml', 'establecer en 500 ml', 'fijar en 500 ml'). Requires amount_ml.\n"
        "- 'clear_day': Reset today's total to exactly 0 ml (e.g. 'remove all water', 'clear today's water', 'reset to zero', 'borrar registro de hoy', 'limpiar registro', 'reiniciar a cero').\n"
        "- 'undo': Revert last entry or action (e.g. 'undo', 'undo that', 'deshacer', 'deshaz la última entrada').\n"
        "- 'history': View today's entries (e.g. 'show water history', 'mostrar historial de agua').\n"
        "- 'remove_entry': Remove a specific history entry by 1-based number or entry ID.\n"
        "- 'status': Report current intake, percentage, and time left till 11:30 PM (e.g. 'water status', '¿cuánta agua he tomado hoy?').\n"
        "- 'start' / 'stop': Control reminder pacing.\n"
        "- 'goal': Update daily target ml.\n\n"
        "RULE: Do NOT guess amounts or actions. Casual mentions of water are not requests. "
        "For clear_day requests, always call action='clear_day', NEVER action='add'."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": (
                    "Action to perform: 'add', 'subtract', 'set_total', 'clear_day', "
                    "'undo', 'history', 'remove_entry', 'status', 'start', 'stop', 'goal'."
                ),
                "enum": [
                    "add", "subtract", "set_total", "clear_day", "undo",
                    "history", "remove_entry", "status", "start", "stop", "goal"
                ],
            },
            "amount_ml": {
                "type": "INTEGER",
                "description": (
                    "Amount of water in millilitres (e.g. 250 for 1 glass, 500 for half litre, "
                    "1000 for 1 litre). Required for add, subtract, and set_total."
                ),
            },
            "entry_id": {
                "type": "STRING",
                "description": "Entry ID or 1-based index (e.g. '1', '2') to delete when action is 'remove_entry'.",
            },
            "transcript": {
                "type": "STRING",
                "description": "User's raw spoken request (English/Hindi/Hinglish) for intent verification and audit logging.",
            },
            "interval_minutes": {
                "type": "INTEGER",
                "description": "Optional fixed reminder interval in minutes (default dynamically paced toward 11:30 PM, fallback 20 min).",
            },
            "goal_ml": {
                "type": "INTEGER",
                "description": "Daily water target in ml (default 3000 ml).",
            },
        },
        "required": [],
    },
}

_lock = threading.Lock()
_state: dict[str, Any] = {"running": False, "thread": None, "stop": None}

# Idempotency deduplication cache
_dedup_lock = threading.Lock()
_last_request: dict[str, Any] = {
    "key": "",
    "time": 0.0,
    "response": "",
}


# ── Persistence, Migration & Rollover ────────────────────────────────────────

def _load() -> dict:
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        data = {}

    today = date.today().isoformat()
    if data.get("date") != today:
        prev_date = data.get("date")
        if prev_date and (data.get("ml", 0) > 0 or data.get("history")):
            archive = data.setdefault("archive", {})
            archive[prev_date] = {
                "ml": data.get("ml", 0),
                "goal": data.get("goal", DEFAULT_GOAL_ML),
                "history": data.get("history", []),
            }
        data["date"] = today
        data["ml"] = 0
        data["goal"] = data.get("goal", DEFAULT_GOAL_ML) or DEFAULT_GOAL_ML
        data["interval"] = data.get("interval", DEFAULT_FALLBACK_INTERVAL)
        data["asked_today"] = False
        data["enabled"] = bool(data.get("enabled", False))
        data["history"] = []

    data.setdefault("ml", 0)
    data.setdefault("goal", DEFAULT_GOAL_ML)
    data.setdefault("interval", DEFAULT_FALLBACK_INTERVAL)
    data.setdefault("asked_today", False)
    data.setdefault("enabled", False)

    # Schema upgrade: ensure history list exists
    if "history" not in data or not isinstance(data.get("history"), list):
        if data.get("ml", 0) > 0:
            data["history"] = [{
                "id": "baseline_0",
                "time": datetime.now().strftime("%I:%M %p"),
                "timestamp": datetime.now().isoformat(),
                "action": "baseline",
                "amount": data["ml"],
                "total_before": 0,
                "total_after": data["ml"],
                "transcript": "Balance prior to upgrade",
            }]
        else:
            data["history"] = []

    return data


def _save(data: dict) -> None:
    try:
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        STATE_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def _clamp(val, default, lo, hi):
    try:
        return max(lo, min(hi, int(val)))
    except (TypeError, ValueError):
        return default


# ── Multilingual & Natural Language Amount Parsing (English & Spanish) ─────

def _parse_amount_ml(val: Any, text: str = "") -> int | None:
    """Extract water amount in ml from number or spoken text in British English or Spanish."""
    if isinstance(val, (int, float)):
        v = int(val)
        if v > 0:
            return v

    combined = f"{str(val or '')} {text}".lower().strip()
    if not combined:
        return None

    # Litres / Litros (e.g. "1.5 litres", "1 litre", "1 litro", "2 litros")
    litre_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:l|liter|litre|litres|liters|litro|litros)", combined)
    if litre_match:
        try:
            return int(float(litre_match.group(1)) * 1000)
        except ValueError:
            pass

    # Half litre / medio litro
    if re.search(r"\b(?:half(?:\s+a)?\s*(?:l|liter|litre)|medio\s*litro)\b", combined):
        return 500

    # Glasses / Vasos (e.g. "2 glasses", "1 glass", "un vaso", "dos vasos")
    glass_match = re.search(r"(\d+)\s*(?:glass|glasses|vaso|vasos)", combined)
    if glass_match:
        try:
            return int(glass_match.group(1)) * 250
        except ValueError:
            pass

    word_to_glass = {
        "one": 1, "a": 1, "un": 1, "uno": 1,
        "two": 2, "dos": 2,
        "three": 3, "tres": 3,
        "four": 4, "cuatro": 4,
        "five": 5, "cinco": 5,
    }
    for word, count in word_to_glass.items():
        if re.search(rf"\b{word}\s*(?:glass|glasses|vaso|vasos)\b", combined):
            return count * 250

    word_to_litre = {
        "one": 1, "un": 1, "uno": 1,
        "two": 2, "dos": 2,
        "three": 3, "tres": 3,
    }
    for word, count in word_to_litre.items():
        if re.search(rf"\b{word}\s*(?:litre|litres|liter|liters|litro|litros)\b", combined):
            return count * 1000

    # Plain ml / mililitros
    ml_match = re.search(r"(\d+)\s*(?:ml|milli|millilitre|millilitres|milliliter|milliliters|mililitro|mililitros)", combined)
    if ml_match:
        try:
            return int(ml_match.group(1))
        except ValueError:
            pass

    # Generic bare number in string
    num_match = re.search(r"\b(\d+)\b", combined)
    if num_match:
        try:
            v = int(num_match.group(1))
            if v in (1, 2, 3, 4, 5) and ("litre" in combined or "liter" in combined or "litro" in combined):
                return v * 1000
            return v
        except ValueError:
            pass

    return None


def _normalize_action(raw_action: str, transcript: str = "") -> str:
    """Normalize action string and cross-check transcript for misclassified intents in English & Spanish."""
    act = (raw_action or "").strip().lower()
    t = transcript.lower()

    # Clear triggers (English & Spanish)
    if re.search(r"\b(zero|reset|clear|remove all|borrar|limpiar|reiniciar|eliminar todo|vaciar)\b", t):
        if not re.search(r"\b(add|drink|añadir|agregar|beber|tomar)\b", t):
            return "clear_day"

    # Undo triggers (English & Spanish)
    if re.search(r"\b(undo|revert|deshacer|deshaz|deshacerlo)\b", t):
        return "undo"

    # Set triggers (English & Spanish)
    if re.search(r"\b(set|only|exact|establecer|fijar|solo|poner en)\b", t):
        return "set_total"

    # Subtract triggers (English & Spanish)
    if re.search(r"\b(subtract|minus|remove|quitar|restar|eliminar|menos)\b", t):
        if "remove all" not in t and "eliminar todo" not in t and "zero" not in t:
            return "subtract"

    # Action alias mapping
    if act in ("drink", "log", "add", "plus", "añadir", "agregar", "beber", "tomar"):
        return "add"
    if act in ("subtract", "remove", "minus", "deduct", "quitar", "restar", "eliminar"):
        return "subtract"
    if act in ("set", "set_total", "fix", "establecer", "fijar"):
        return "set_total"
    if act in ("clear", "reset", "clear_day", "zero", "borrar", "limpiar", "reiniciar"):
        return "clear_day"
    if act in ("undo", "revert", "deshacer"):
        return "undo"
    if act in ("history", "show_history", "log_history", "list", "historial"):
        return "history"
    if act in ("remove_entry", "delete_entry", "eliminar_entrada"):
        return "remove_entry"
    if act in ("status", "stats", "check", "info", "estado"):
        return "status"
    if act in ("start", "remind", "iniciar"):
        return "start"
    if act in ("stop", "pause", "detener", "parar"):
        return "stop"
    if act in ("goal", "target", "meta", "objetivo"):
        return "goal"

    return act or "status"
    if act in ("status", "stats", "check", "info"):
        return "status"
    if act in ("start", "remind"):
        return "start"
    if act in ("stop", "pause"):
        return "stop"
    if act in ("goal", "target"):
        return "goal"

    return act or "status"


# ── Idempotency Checkers ─────────────────────────────────────────────────────

def _check_idempotent(key: str) -> str | None:
    now = time.monotonic()
    with _dedup_lock:
        if _last_request["key"] == key and (now - _last_request["time"]) < 3.0:
            return _last_request["response"]
    return None


def _record_idempotent(key: str, response: str) -> None:
    with _dedup_lock:
        _last_request["key"] = key
        _last_request["time"] = time.monotonic()
        _last_request["response"] = response


# ── Time & Pacing Calculations ───────────────────────────────────────────────

def _time_until_cutoff() -> tuple[float, float]:
    """Returns (minutes_remaining_until_23:30, hours_remaining)."""
    now = datetime.now()
    cutoff = now.replace(hour=CUTOFF_HOUR, minute=CUTOFF_MINUTE, second=0, microsecond=0)
    diff = (cutoff - now).total_seconds()
    mins = max(0.0, diff / 60.0)
    hours = max(0.0, diff / 3600.0)
    return mins, hours


def _calculate_paced_interval(current_ml: int, goal_ml: int, manual_interval: int | None = None) -> int:
    """Calculate minutes between reminders to reach goal_ml before 11:30 PM IST."""
    if manual_interval and manual_interval > 0:
        return manual_interval

    remaining_ml = max(0, goal_ml - current_ml)
    if remaining_ml <= 0:
        return DEFAULT_FALLBACK_INTERVAL

    mins_left, _ = _time_until_cutoff()
    if mins_left <= 0:
        return DEFAULT_FALLBACK_INTERVAL

    glasses_left = max(1.0, remaining_ml / 250.0)
    paced = int(mins_left / glasses_left)
    return max(15, min(60, paced))


# ── HUD & Voice Helpers ──────────────────────────────────────────────────────

def _log(player, msg: str) -> None:
    if player and hasattr(player, "write_log"):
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


def _panel(player, ml: int, goal: int, extra_text: str = "") -> None:
    if not player or not hasattr(player, "show_content"):
        return
    pct = min(100, int(ml * 100 / goal)) if goal else 0
    filled = pct // 10
    bar = "🟦" * filled + "⬜" * (10 - filled)
    mins_left, _ = _time_until_cutoff()
    hrs_left = round(mins_left / 60.0, 1)

    time_str = f"{hrs_left}h left till 11:30 PM IST" if mins_left > 0 else "Cutoff passed (11:30 PM)"
    content = f"{bar}  {pct}%\n{ml} / {goal} ml today\n\n⏱ {time_str}"
    if extra_text:
        content += f"\n\n{extra_text}"
    try:
        player.show_content("💧 HYDRATION TRACKER", content)
    except Exception:
        pass


def _remember(data: dict) -> None:
    try:
        from memory.memory_manager import remember
        ml, goal = data["ml"], data["goal"]
        glasses = round(ml / 250) if ml else 0
        remember(
            "water_today",
            f"Drank {ml} ml (~{glasses} glasses) of water on {data['date']}; "
            f"daily goal {goal} ml before 11:30 PM IST.",
            "notes"
        )
    except Exception:
        pass


# ── Background Worker Loop ───────────────────────────────────────────────────

def _worker(player, stop: threading.Event) -> None:
    try:
        while not stop.is_set():
            data = _load()
            ml, goal = data["ml"], data["goal"]
            mins_left, _ = _time_until_cutoff()

            if ml >= goal:
                _say(player,
                     f"Fantastic! The user has reached their full daily water goal of {goal} millilitres. "
                     f"Congratulate them warmly. One short sentence.")
                _log(player, f"JARVIS: Daily hydration goal ({goal} ml) fully accomplished!")
                break

            if mins_left <= 0:
                _log(player, "JARVIS: 11:30 PM IST cutoff reached. Hydration tracking paused for tonight.")
                break

            interval = _calculate_paced_interval(ml, goal, data.get("interval"))
            _log(player, f"JARVIS: Next water reminder in {interval} min (Target: {goal} ml by 11:30 PM).")

            if stop.wait(interval * 60):
                break

            data = _load()
            ml, goal = data["ml"], data["goal"]
            remaining = max(0, goal - ml)
            mins_now, _ = _time_until_cutoff()

            if ml >= goal or mins_now <= 0:
                continue

            hrs = round(mins_now / 60.0, 1)
            _say(player,
                 f"Friendly hydration reminder: Remind the user to drink a glass of water now. "
                 f"Mention they have {remaining} millilitres left to hit their {goal} ml goal "
                 f"with {hrs} hours left till 11:30 PM. One natural short sentence.")
            _log(player, f"JARVIS: Spoken hydration reminder — {ml}/{goal} ml logged.")
            _panel(player, ml, goal)
    finally:
        with _lock:
            _state["running"] = False


# ── Startup Check ────────────────────────────────────────────────────────────

def on_startup(player=None) -> None:
    """Triggered on JARVIS startup: stays silent until the user has activated hydration tracking."""
    if not STATE_FILE.is_file():
        return
    data = _load()
    if not data.get("enabled", False):
        return
    if not data.get("asked_today", False):
        data["asked_today"] = True
        _save(data)
        _say(player,
             f"Welcome back! Ask the user how much water they have had so far today. "
             f"Mention our target is {data['goal']} millilitres before 11:30 PM tonight. "
             f"Keep it to one conversational sentence.")
        _log(player, f"JARVIS: Startup hydration inquiry — {data['ml']}/{data['goal']} ml logged.")
        _panel(player, data["ml"], data["goal"])


# ── Entry Point ──────────────────────────────────────────────────────────────

def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        transcript = str(parameters.get("transcript") or "").strip()
        raw_action = parameters.get("action")
        action = _normalize_action(raw_action, transcript)

        # Idempotency check for rapid duplicate calls (within 3 seconds)
        parsed_amt = _parse_amount_ml(parameters.get("amount_ml"), transcript)
        dedup_key = f"{action}:{parsed_amt}:{transcript.lower()}"
        cached = _check_idempotent(dedup_key)
        if cached:
            return cached

        # Activate hydration tracking only once the user explicitly asks for it
        if action != "stop":
            with _lock:
                _cur = _load()
                if not _cur.get("enabled"):
                    _cur["enabled"] = True
                    _save(_cur)

        # ──────── ACTION: CLEAR_DAY (Reset to 0) ────────
        if action == "clear_day":
            with _lock:
                data = _load()
                total_before = data["ml"]
                total_after = 0
                data["ml"] = total_after

                txn = {
                    "id": f"txn_{int(time.time()*1000)}",
                    "time": datetime.now().strftime("%I:%M %p"),
                    "timestamp": datetime.now().isoformat(),
                    "action": "clear_day",
                    "amount": total_before,
                    "total_before": total_before,
                    "total_after": total_after,
                    "transcript": transcript or "Clear day request",
                }
                data.setdefault("history", []).append(txn)
                _save(data)

            # Verification
            verify = _load()
            if verify["ml"] != 0:
                return f"Error: Failed to reset water log. Current total is {verify['ml']} ml."

            _remember(verify)
            _panel(player, 0, verify["goal"], "Log cleared to 0 ml")
            _log(player, f"JARVIS: Hydration reset — {total_before} ml -> 0 ml.")
            resp = f"Cleared today's water log. Total reset from {total_before} ml to 0 ml."
            _record_idempotent(dedup_key, resp)
            return resp

        # ──────── ACTION: SET_TOTAL (Set exact amount) ────────
        if action == "set_total":
            if parsed_amt is None or parsed_amt < 0:
                return "How many millilitres should I set your water total to? Please specify the amount."

            with _lock:
                data = _load()
                total_before = data["ml"]
                total_after = parsed_amt
                data["ml"] = total_after

                txn = {
                    "id": f"txn_{int(time.time()*1000)}",
                    "time": datetime.now().strftime("%I:%M %p"),
                    "timestamp": datetime.now().isoformat(),
                    "action": "set_total",
                    "amount": total_after,
                    "total_before": total_before,
                    "total_after": total_after,
                    "transcript": transcript or f"Set total to {parsed_amt} ml",
                }
                data.setdefault("history", []).append(txn)
                _save(data)

            verify = _load()
            if verify["ml"] != total_after:
                return f"Error: Total mismatch. Expected {total_after} ml, stored {verify['ml']} ml."

            _remember(verify)
            _panel(player, verify["ml"], verify["goal"])
            _log(player, f"JARVIS: Hydration total set to {verify['ml']} ml (was {total_before} ml).")
            resp = f"Daily water total set to {total_after} ml (previously {total_before} ml) toward your {verify['goal']} ml goal."
            _record_idempotent(dedup_key, resp)
            return resp

        # ──────── ACTION: SUBTRACT (Remove specific amount) ────────
        if action == "subtract":
            if parsed_amt is None or parsed_amt <= 0:
                return "How many millilitres would you like me to remove? Please specify the amount."

            with _lock:
                data = _load()
                total_before = data["ml"]
                if total_before <= 0:
                    return "Today's water log is already at 0 ml. Nothing to remove."

                total_after = max(0, total_before - parsed_amt)
                data["ml"] = total_after

                txn = {
                    "id": f"txn_{int(time.time()*1000)}",
                    "time": datetime.now().strftime("%I:%M %p"),
                    "timestamp": datetime.now().isoformat(),
                    "action": "subtract",
                    "amount": parsed_amt,
                    "total_before": total_before,
                    "total_after": total_after,
                    "transcript": transcript or f"Subtract {parsed_amt} ml",
                }
                data.setdefault("history", []).append(txn)
                _save(data)

            verify = _load()
            if verify["ml"] != total_after:
                return f"Error: Failed to subtract. Expected {total_after} ml, stored {verify['ml']} ml."

            _remember(verify)
            _panel(player, verify["ml"], verify["goal"])
            _log(player, f"JARVIS: Hydration subtracted {parsed_amt} ml — {total_before} ml -> {verify['ml']} ml.")
            resp = f"Removed {parsed_amt} ml. Total updated from {total_before} ml down to {total_after} ml of {verify['goal']} ml today."
            _record_idempotent(dedup_key, resp)
            return resp

        # ──────── ACTION: ADD (Log water intake) ────────
        if action == "add":
            if parsed_amt is None or parsed_amt <= 0:
                # Do NOT guess or default silently. Inquire directly!
                return "How much water did you drink? Please tell me the amount in ml or glasses."

            with _lock:
                data = _load()
                total_before = data["ml"]
                total_after = total_before + parsed_amt
                data["ml"] = total_after

                txn = {
                    "id": f"txn_{int(time.time()*1000)}",
                    "time": datetime.now().strftime("%I:%M %p"),
                    "timestamp": datetime.now().isoformat(),
                    "action": "add",
                    "amount": parsed_amt,
                    "total_before": total_before,
                    "total_after": total_after,
                    "transcript": transcript or f"Add {parsed_amt} ml",
                }
                data.setdefault("history", []).append(txn)
                _save(data)

            verify = _load()
            if verify["ml"] != total_after:
                return f"Error: Failed to save intake. Expected {total_after} ml, stored {verify['ml']} ml."

            _remember(verify)
            _panel(player, verify["ml"], verify["goal"])
            _log(player, f"JARVIS: Hydration logged +{parsed_amt} ml — {total_before} ml -> {verify['ml']} ml.")

            mins_left, _ = _time_until_cutoff()
            hrs_left = round(mins_left / 60.0, 1)
            rem = max(0, verify["goal"] - total_after)

            if total_after >= verify["goal"]:
                resp = (f"Logged {parsed_amt} ml. Total updated from {total_before} ml to {total_after} ml. "
                        f"You have reached your {verify['goal']} ml daily goal! Excellent job.")
            else:
                resp = (f"Logged {parsed_amt} ml. Total updated from {total_before} ml to {total_after} ml ({total_after} of "
                        f"{verify['goal']} ml today). {rem} ml remaining with {hrs_left}h left till 11:30 PM IST.")

            _record_idempotent(dedup_key, resp)
            return resp

        # ──────── ACTION: UNDO (Revert last action) ────────
        if action == "undo":
            with _lock:
                data = _load()
                history = data.get("history", [])
                if not history:
                    return "No recent water changes to undo for today."

                last_txn = history.pop()
                total_before = data["ml"]
                restored_total = last_txn.get("total_before", 0)
                data["ml"] = restored_total
                _save(data)

            verify = _load()
            _remember(verify)
            _panel(player, verify["ml"], verify["goal"], f"Undid: {last_txn['action']}")
            _log(player, f"JARVIS: Hydration undo — {last_txn['action']} reverted, total restored to {verify['ml']} ml.")

            desc = f"{last_txn['action']}"
            if last_txn.get("amount"):
                desc += f" {last_txn['amount']} ml"
            resp = f"Undid last action ({desc}). Total reverted from {total_before} ml back to {verify['ml']} ml."
            _record_idempotent(dedup_key, resp)
            return resp

        # ──────── ACTION: HISTORY (View today's audit trail) ────────
        if action == "history":
            data = _load()
            history = data.get("history", [])
            ml, goal = data["ml"], data["goal"]
            if not history:
                return f"No water entries recorded yet for today ({data['date']}). Current intake is {ml} ml."

            lines = [f"💧 HYDRATION HISTORY ({data['date']})", f"Current Total: {ml} / {goal} ml\n"]
            for idx, entry in enumerate(history, 1):
                amt_str = f" {entry['amount']} ml" if entry.get("amount") else ""
                lines.append(
                    f"{idx}. [{entry.get('time', '--')}] {entry.get('action')}{amt_str} "
                    f"({entry.get('total_before', 0)} -> {entry.get('total_after', 0)} ml)"
                )
            if player and hasattr(player, "show_content"):
                try:
                    player.show_content("💧 HYDRATION LOG", "\n".join(lines))
                except Exception:
                    pass

            recent = history[-3:]
            recent_summary = ", ".join(
                f"{h.get('action')} {h.get('amount') or ''} ml at {h.get('time', '')}".strip()
                for h in recent
            )
            return f"You have {len(history)} entries today totaling {ml} of {goal} ml. Recent: {recent_summary}."

        # ──────── ACTION: REMOVE_ENTRY (Remove by index or ID) ────────
        if action == "remove_entry":
            target_id = str(parameters.get("entry_id") or "").strip()
            with _lock:
                data = _load()
                history = data.get("history", [])
                if not history:
                    return "No history entries found to remove."

                target_idx = None
                # Check 1-based numeric index
                if target_id.isdigit():
                    num = int(target_id)
                    if 1 <= num <= len(history):
                        target_idx = num - 1
                else:
                    for idx, h in enumerate(history):
                        if h.get("id") == target_id:
                            target_idx = idx
                            break

                if target_idx is None:
                    return f"Could not find entry '{target_id}'. Please specify a valid entry number from history."

                removed = history.pop(target_idx)

                # Recompute total deterministically from remaining history replay
                baseline_ml = 0
                calc_total = baseline_ml
                for h in history:
                    act_i = h.get("action")
                    amt_i = h.get("amount", 0) or 0
                    if act_i == "baseline":
                        calc_total = amt_i
                    elif act_i == "add":
                        calc_total += amt_i
                    elif act_i == "subtract":
                        calc_total = max(0, calc_total - amt_i)
                    elif act_i == "set_total":
                        calc_total = amt_i
                    elif act_i == "clear_day":
                        calc_total = 0

                old_total = data["ml"]
                data["ml"] = calc_total
                _save(data)

            verify = _load()
            _remember(verify)
            _panel(player, verify["ml"], verify["goal"])
            _log(player, f"JARVIS: Removed entry #{target_idx + 1} ({removed.get('action')}). Total updated to {verify['ml']} ml.")
            return f"Removed entry #{target_idx + 1} ({removed.get('action')} {removed.get('amount') or ''} ml). Total updated from {old_total} ml to {verify['ml']} ml."

        # ──────── ACTION: STATUS ────────
        if action in ("status", "stats"):
            data = _load()
            ml, goal = data["ml"], data["goal"]
            _panel(player, ml, goal)
            pct = int(ml * 100 / goal) if goal else 0
            mins_left, _ = _time_until_cutoff()
            hrs_left = round(mins_left / 60.0, 1)
            running = " Reminders are active." if _state["running"] else ""

            if ml >= goal:
                return f"You've had {ml} ml today ({pct}%). Your {goal} ml goal is complete!{running}"
            return (f"You've had {ml} of {goal} ml today ({pct}%). {goal - ml} ml left to drink "
                    f"by 11:30 PM IST ({hrs_left} hours remaining).{running}")

        # ──────── ACTION: GOAL ────────
        if action == "goal":
            with _lock:
                data = _load()
                new_goal = _clamp(parameters.get("goal_ml"), DEFAULT_GOAL_ML, 500, 10000)
                data["goal"] = new_goal
                _save(data)

            _remember(data)
            _panel(player, data["ml"], data["goal"])
            return f"Daily water goal set to {data['goal']} ml. You are at {data['ml']} ml so far."

        # ──────── ACTION: STOP ────────
        if action == "stop":
            with _lock:
                running, stop = _state["running"], _state["stop"]
            if not running or stop is None:
                return "Water reminders are not currently running."
            stop.set()
            return "Water reminders paused for now."

        # ──────── ACTION: START ────────
        with _lock:
            if _state["running"]:
                return "Water reminders are already active and pacing toward 11:30 PM IST."

        data = _load()
        if parameters.get("interval_minutes") is not None:
            data["interval"] = _clamp(parameters.get("interval_minutes"), DEFAULT_FALLBACK_INTERVAL, 5, 360)
            _save(data)

        stop = threading.Event()
        with _lock:
            _state.update({"running": True, "stop": stop})
        thread = threading.Thread(target=_worker, args=(player, stop),
                                  daemon=True, name="water-reminder")
        with _lock:
            _state["thread"] = thread
        thread.start()

        _panel(player, data["ml"], data["goal"])
        mins_left, _ = _time_until_cutoff()
        hrs_left = round(mins_left / 60.0, 1)
        pace = _calculate_paced_interval(data["ml"], data["goal"], data.get("interval"))

        return (f"Water reminders started. Pacing reminders every ~{pace} minutes to ensure "
                f"you hit your {data['goal']} ml goal by 11:30 PM IST ({hrs_left}h left). "
                f"Current intake: {data['ml']} ml.")

    except Exception as e:
        return f"Water reminder encountered an error: {e}"
