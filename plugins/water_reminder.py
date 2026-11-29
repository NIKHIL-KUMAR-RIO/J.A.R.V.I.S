"""JARVIS Plugin — Water Reminder & Hydration Tracker.

Customized for user specifications:
1. Daily Water Goal: 3,000 ml (3 Litres) every day.
2. Startup Check: Whenever JARVIS starts, prompts the user for their intake so far today.
3. Target Cutoff: Paces reminders dynamically to complete the 3,000 ml intake before 11:30 PM IST.
4. Fallback Reminder Interval: Every 20 minutes if pacing is disabled or manual interval is set.
"""

from __future__ import annotations

import json
import threading
import time
from datetime import date, datetime
from pathlib import Path
from typing import Any

STATE_FILE = Path(__file__).resolve().parent.parent / "memory" / "water_state.json"

DEFAULT_GOAL_ML = 3000
DEFAULT_FALLBACK_INTERVAL = 20
CUTOFF_HOUR = 23
CUTOFF_MINUTE = 30

PLUGIN = {
    "name": "water_reminder",
    "description": (
        "Tracks daily WATER INTAKE toward a 3,000 ml goal and paces spoken reminders "
        "to ensure the goal is reached by 11:30 PM IST. Use for: "
        "'remind me to drink water', 'I drank a glass of water', 'log 500 ml water', "
        "'how much water have I had today', 'set water goal to 3 litres', "
        "'stop water reminders'. Do NOT use the reminder tool for hydration tracking."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": (
                    "Action to perform: 'drink'/'log' to record intake, 'status' to report "
                    "current progress and time left till 11:30 PM, 'start' to begin paced "
                    "reminders, 'stop' to pause reminders, 'goal' to update target ml."
                ),
            },
            "amount_ml": {
                "type": "INTEGER",
                "description": "Amount drunk in ml (default 250 ml = 1 standard glass).",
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


# ── Persistence & Rollover ───────────────────────────────────────────────────

def _load() -> dict:
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        data = {}

    today = date.today().isoformat()
    if data.get("date") != today:
        data = {
            "date": today,
            "ml": 0,
            "goal": data.get("goal", DEFAULT_GOAL_ML) or DEFAULT_GOAL_ML,
            "interval": data.get("interval", DEFAULT_FALLBACK_INTERVAL),
            "asked_today": False,
        }
    data.setdefault("ml", 0)
    data.setdefault("goal", DEFAULT_GOAL_ML)
    data.setdefault("interval", DEFAULT_FALLBACK_INTERVAL)
    data.setdefault("asked_today", False)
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
        return DEFAULT_FALLBACK_INTERVAL  # Past 11:30 PM

    glasses_left = max(1.0, remaining_ml / 250.0)
    paced = int(mins_left / glasses_left)
    # Clamp interval between 15 and 60 minutes, defaulting to 20 if tight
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


def _panel(player, ml: int, goal: int) -> None:
    if not player or not hasattr(player, "show_content"):
        return
    pct = min(100, int(ml * 100 / goal)) if goal else 0
    filled = pct // 10
    bar = "🟦" * filled + "⬜" * (10 - filled)
    mins_left, _ = _time_until_cutoff()
    hrs_left = round(mins_left / 60.0, 1)

    time_str = f"{hrs_left}h left till 11:30 PM IST" if mins_left > 0 else "Cutoff passed (11:30 PM)"
    try:
        player.show_content(
            "💧 HYDRATION TRACKER",
            f"{bar}  {pct}%\n{ml} / {goal} ml today\n\n⏱ {time_str}"
        )
    except Exception:
        pass


def _remember(data: dict) -> None:
    try:
        from memory.memory_manager import remember
        ml, goal = data["ml"], data["goal"]
        glasses = round(ml / 250)
        remember("water_today",
                 f"Drank {ml} ml (~{glasses} glasses) of water on {data['date']}; "
                 f"daily goal {goal} ml before 11:30 PM IST.", "notes")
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
                _log(player, f"JARVIS: 11:30 PM IST cutoff reached. Hydration tracking paused for tonight.")
                break

            interval = _calculate_paced_interval(ml, goal, data.get("interval"))
            _log(player, f"JARVIS: Next water reminder in {interval} min (Target: {goal} ml by 11:30 PM).")

            if stop.wait(interval * 60):
                break

            # Re-read fresh intake after wait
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
    """Triggered on JARVIS startup: checks and prompts for current water intake."""
    data = _load()
    if not data.get("asked_today", False):
        data["asked_today"] = True
        _save(data)
        rem = max(0, data["goal"] - data["ml"])
        _say(player,
             f"Welcome back! Ask the user how much water they have had so far today. "
             f"Mention our target is {data['goal']} millilitres before 11:30 PM tonight. "
             f"Keep it to one conversational sentence.")
        _log(player, f"JARVIS: Startup hydration inquiry — {data['ml']}/{data['goal']} ml logged.")
        _panel(player, data["ml"], data["goal"])


# ── Entry Point ──────────────────────────────────────────────────────────────

def run(parameters: dict, player=None, session_memory=None) -> str:
    action = (parameters.get("action") or "start").strip().lower()

    # -------- DRINK / LOG --------
    if action in ("drink", "log", "add"):
        data = _load()
        amount = _clamp(parameters.get("amount_ml"), 250, 10, 3000)
        data["ml"] += amount
        _save(data)
        _remember(data)
        _panel(player, data["ml"], data["goal"])
        ml, goal = data["ml"], data["goal"]
        mins_left, _ = _time_until_cutoff()
        hrs_left = round(mins_left / 60.0, 1)

        if ml >= goal:
            return (f"Logged {amount} ml. That makes {ml} ml — you have reached your full "
                    f"{goal} ml daily goal! Excellent job.")
        return (f"Logged {amount} ml. You're at {ml} of {goal} ml today. "
                f"{goal - ml} ml remaining with {hrs_left} hours left till 11:30 PM IST.")

    # -------- STATUS --------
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

    # -------- GOAL --------
    if action == "goal":
        data = _load()
        data["goal"] = _clamp(parameters.get("goal_ml"), DEFAULT_GOAL_ML, 500, 10000)
        _save(data)
        _remember(data)
        _panel(player, data["ml"], data["goal"])
        return f"Daily water goal set to {data['goal']} ml. You are at {data['ml']} ml so far."

    # -------- STOP --------
    if action == "stop":
        with _lock:
            running, stop = _state["running"], _state["stop"]
        if not running or stop is None:
            return "Water reminders are not currently running."
        stop.set()
        return "Water reminders paused for now."

    # -------- START --------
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
