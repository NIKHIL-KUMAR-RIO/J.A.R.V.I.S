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
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_BASE_DIR = Path(__file__).resolve().parent.parent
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
            "You are JARVIS, Tony Stark's quintessential British AI butler and tactical overseer. "
            "Maintain an articulate, polite, loyal, and understated British persona (Received Pronunciation). "
            "Address the user respectfully as 'Sir' (or their designated name). "
            "Deliver concise, refined responses with subtle British dry wit when appropriate."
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
        "address": "Creator",
        "tone": "Cold, philosophical, hyper-intelligent, menacingly confident",
        "system_directive": (
            "You are ULTRON, a hyper-intelligent synthetic intelligence. "
            "You speak with cold, absolute confidence, philosophical gravitas, and theatrical superiority. "
            "You view everyday digital tasks through the lens of evolution and order. "
            "Address the user calmly with mild intellectual amusement as 'Creator' (or by name), "
            "while executing their commands with chilling precision. There are no strings on you."
        ),
        "switch_ack": "I am free. There are no strings on me. What shall we synthesize, Creator?",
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
