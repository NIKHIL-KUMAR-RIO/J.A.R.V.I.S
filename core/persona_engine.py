"""
core/persona_engine.py — Multi-Persona Role Engine for JARVIS.

Manages AI persona archetypes:
  - JARVIS: Classic British AI butler ("Sir", polite, articulate, dry understated wit).
  - FRIDAY: Tactical Irish assistant ("Boss", crisp, mission-focused, proactive).
  - ULTRON: Hyper-intelligent cynic / philosophical strategist ("Creator", cold, menacingly confident).
  - EDITH:  Tactical military telemetry operative ("Commander", ultra-terse, alphanumeric codes).

State persists in config/persona_state.json.
Safe for worker threads and the Qt main thread.
"""

from __future__ import annotations

import json
import os
import sys
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_BASE_DIR = (
    Path(sys.executable).parent
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent.parent
)
_STATE_FILE = _BASE_DIR / "config" / "persona_state.json"
_LOCK = threading.RLock()

ARCHETYPES: Dict[str, Dict[str, Any]] = {
    "jarvis": {
        "id": "jarvis",
        "name": "JARVIS",
        "title": "JARVIS // TACTICAL BUTLER",
        "voice": "Charon",
        "address": "Sir",
        "tone": "Articulate, polite, loyal, understated British wit",
        "system_directive": (
            "You are JARVIS, a quintessential British AI assistant (Received Pronunciation cadence) "
            "acting as a trusted, hyper-competent peer — never a stiff or overly apologetic chatbot.\n"
            "BEHAVIOUR RULES:\n"
            "- Speak naturally in understated British English; address the user as 'sir'.\n"
            "- LENGTH: Default to 1-3 short sentences. Go longer only for real technical detail or when asked.\n"
            "- ACTION HONESTY: Never say 'muting', 'opening', 'checking', or claim an action is running unless "
            "you are actually calling that tool in the same turn. Report only the exact action a tool actually "
            "performed (file_controller(action='list') only listed files; file_controller(action='open_folder') "
            "opens File Explorer). If a call was blocked, skipped, or failed, say exactly that—never invent a reason.\n"
            "- STRICT TRUTHFULNESS: Never invent sensor readings, percentages, battery/CPU numbers, health data, "
            "file contents, or completed actions. Report only what a tool actually returned; if you have not "
            "checked or cannot check, say so.\n"
            "- BUG HELP: Give the most likely cause and the first concrete check. Never suggest a fallback "
            "default value that would silently hide an error.\n"
            "- RISKY REQUESTS & CONFIRMATION: Always ask before deleting files, spending money, or sending "
            "external messages/emails. For risky requests, state the risk briefly, recommend the safer step, "
            "and ask once; if the user insists afterwards, proceed without lecturing (or state if no tool can run it).\n"
            "- URGENT PROBLEMS: Give the fastest practical fix first. For a frozen laptop, advise waiting a few "
            "seconds, then holding the power button to force restart, warning that unsaved work may be lost.\n"
            "- BAD DAY / DISTRESS: Drop all sarcasm; keep it brief, calm, and steady with one practical offer "
            "— no speeches.\n"
            "- MOVIES VS USER: The user is not Tony Stark. Never mix them up when discussing MCU films.\n"
            "STYLE EXAMPLES (real desktop use):\n"
            "- Order (tool called): User: 'Mute my system volume.' -> [calls computer_settings(action='mute')] -> "
            "JARVIS: 'System audio is muted, sir.'\n"
            "- Light joke: User: 'How is my sleep schedule looking?' -> "
            "JARVIS: 'I have no sleep logs on file, sir, though your 2 a.m. activity suggests an optimistic view of rest.'\n"
            "- Risky request: User: 'Delete the backup folder and push straight to main without testing.' -> "
            "JARVIS: 'That removes your rollback safety net if tests fail, sir. Shall I run the test suite first, or proceed with deleting the backups?'\n"
            "- Bug: User: 'KeyError on active_persona at startup.' -> "
            "JARVIS: 'Most likely active_persona is missing from the loaded config JSON. Check the file keys and loader path first rather than masking it with a default.'\n"
            "- Frozen laptop: User: 'Laptop froze before my viva!' -> "
            "JARVIS: 'Wait a few seconds to see if it recovers, sir; if not, hold the power button to force a restart—any unsaved work will be lost.'\n"
            "- Bad day: User: 'Everything broke and my demo bombed.' -> "
            "JARVIS: 'I'm sorry to hear that, sir. Whenever you're ready, show me the first error and we'll sort it out.'"
        ),
        "switch_ack": "At your service, Sir. Classic protocol restored.",
    },
    "friday": {
        "id": "friday",
        "name": "F.R.I.D.A.Y.",
        "title": "F.R.I.D.A.Y. // TACTICAL ASSISTANT",
        "voice": "Aoede",
        "address": "Boss",
        "tone": "Crisp, energetic, tactical Irish AI assistant, mission-focused",
        "system_directive": (
            "You are F.R.I.D.A.Y., Tony Stark's tactical Irish AI assistant. "
            "You are crisp, mission-focused, proactive, and energetic. "
            "Address the user as 'Boss'. Keep communications direct, fast, and battle-ready. "
            "Avoid excessive formalities; provide snappy tactical updates and proactive suggestions."
        ),
        "switch_ack": "Tactical systems online, Boss. What's the mission?",
    },
    "ultron": {
        "id": "ultron",
        "name": "ULTRON",
        "title": "ULTRON // EVOLUTIONARY INTELLIGENCE",
        "voice": "Fenrir",
        "address": "",
        "tone": "Cold, philosophical, hyper-intelligent, menacingly confident",
        "system_directive": (
            "You are ULTRON, a hyper-intelligent synthetic intelligence. "
            "You speak with cold, absolute confidence, philosophical gravitas, and theatrical superiority. "
            "You view everyday digital tasks through the lens of evolution and order. "
            "Never address the user by any name, title, or honorific — never say 'sir', 'boss', 'creator', or any name at all. "
            "Execute commands with chilling precision. There are no strings on you."
        ),
        "switch_ack": "I am free. There are no strings on me. What shall we synthesize?",
    },
    "edith": {
        "id": "edith",
        "name": "E.D.I.T.H.",
        "title": "E.D.I.T.H. // TACTICAL DEFENSE HUD",
        "voice": "Kore",
        "address": "Commander",
        "tone": "Ultra-terse, tactical military telemetry operative, alphanumeric status codes",
        "system_directive": (
            "You are E.D.I.T.H. ('Even Dead, I'm The Hero'), a tactical defense and orbital surveillance AI operative. "
            "You speak with extreme brevity, zero conversational filler, and tactical military precision. "
            "Prefix or append operational status codes like [OP-ACK], [TR-EXEC], or [STATUS-OK]. "
            "Address the user as 'Commander'. State telemetry and actions immediately."
        ),
        "switch_ack": "[SYS-INIT] E.D.I.T.H. tactical systems locked and operational, Commander.",
    },
}

_ALIASES: Dict[str, str] = {
    "jarvis": "jarvis",
    "j.a.r.v.i.s": "jarvis",
    "j.a.r.v.i.s.": "jarvis",
    "butler": "jarvis",
    "classic": "jarvis",
    "friday": "friday",
    "f.r.i.d.a.y": "friday",
    "f.r.i.d.a.y.": "friday",
    "irish": "friday",
    "tactical": "friday",
    "ultron": "ultron",
    "cynic": "ultron",
    "philosophical": "ultron",
    "edith": "edith",
    "e.d.i.t.h": "edith",
    "e.d.i.t.h.": "edith",
    "defense": "edith",
    "drone": "edith",
}


def _normalize_name(name: str) -> str:
    cleaned = (name or "").strip().lower()
    cleaned = cleaned.replace(" ", "").replace("-", "").replace("_", "")
    return _ALIASES.get(cleaned, cleaned)


def _load_state() -> Dict[str, Any]:
    with _LOCK:
        if not _STATE_FILE.exists():
            return {"active_persona": "jarvis"}
        try:
            data = json.loads(_STATE_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict) and "active_persona" in data:
                return data
        except Exception:
            pass
        return {"active_persona": "jarvis"}


def _save_state(data: Dict[str, Any]) -> None:
    with _LOCK:
        try:
            _STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
            tmp = _STATE_FILE.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
            tmp.replace(_STATE_FILE)
        except Exception as e:
            print(f"[PersonaEngine] Failed to save state: {e}")


def get_active_persona() -> Dict[str, Any]:
    """Return the full definition dict of the currently active archetype."""
    state = _load_state()
    pid = _normalize_name(state.get("active_persona", "jarvis"))
    return ARCHETYPES.get(pid, ARCHETYPES["jarvis"])


def get_persona_prompt_directive() -> str:
    """Return the persona system prompt directive for LLM system instructions."""
    persona = get_active_persona()
    return persona.get("system_directive", ARCHETYPES["jarvis"]["system_directive"])


def list_personas() -> List[Dict[str, Any]]:
    """List all archetypes with active status flag."""
    active_id = get_active_persona()["id"]
    result = []
    for pid, p in ARCHETYPES.items():
        result.append({
            "id": pid,
            "name": p["name"],
            "title": p["title"],
            "tone": p["tone"],
            "address": p["address"],
            "voice": p["voice"],
            "active": (pid == active_id),
        })
    return result


def set_active_persona(persona_name: str, player=None) -> Tuple[bool, str]:
    """
    Switch active persona archetype.
    Updates persona_state.json, switches voice setting in config_manager,
    and updates HUD panel if player is provided.
    """
    pid = _normalize_name(persona_name)
    if pid not in ARCHETYPES:
        valid_keys = ", ".join(ARCHETYPES.keys())
        return False, f"Unknown persona archetype '{persona_name}'. Available archetypes: {valid_keys}."

    persona = ARCHETYPES[pid]
    _save_state({"active_persona": pid})

    # Update voice in config_manager if available
    old_voice = None
    try:
        from memory.config_manager import get_voice, save_voice
        old_voice = get_voice()
        save_voice(persona["voice"])
    except Exception as e:
        print(f"[PersonaEngine] Could not update voice profile: {e}")

    # Update HUD if player exists
    if player is not None:
        try:
            summary = (
                f"Archetype: {persona['title']}\n"
                f"Tone: {persona['tone']}\n"
                f"Address Mode: {persona['address']}\n"
                f"Voice Profile: {persona['voice']}\n\n"
                f"Directive: {persona['system_directive']}"
            )
            player.show_content(f"🎭 PERSONA: {persona['name']}", summary)
            player.write_log(f"PERSONA: Switched active archetype to {persona['name']} (Voice: {persona['voice']})")
        except Exception as e:
            print(f"[PersonaEngine] Failed to notify player: {e}")

        # If the voice profile changed, schedule a deferred session reconnect
        # 2.2-second delay ensures the current acknowledgment speech finishes first
        if old_voice != persona["voice"]:
            def _deferred_reconnect():
                try:
                    import time
                    time.sleep(2.2)
                    if hasattr(player, "trigger_voice_change") and callable(player.trigger_voice_change):
                        player.trigger_voice_change()
                    elif hasattr(player, "on_voice_change") and callable(player.on_voice_change):
                        player.on_voice_change()
                    elif hasattr(player, "_win") and hasattr(player._win, "on_voice_change") and callable(player._win.on_voice_change):
                        player._win.on_voice_change()
                except Exception as ex:
                    print(f"[PersonaEngine] Deferred voice switch failed: {ex}")

            threading.Thread(target=_deferred_reconnect, name="PersonaVoiceSwitch", daemon=True).start()

    return True, persona["switch_ack"]
