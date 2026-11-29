"""
plugins/persona_engine.py — Multi-Persona Role Engine Plugin.

Allows user to switch and query active JARVIS persona archetypes:
JARVIS (Classic British butler), FRIDAY (Tactical Irish assistant),
ULTRON (Philosophical cynic), EDITH (Tactical defense operative).

Follows AGENTS.md strictly:
- Catches all exceptions, returns short spoken string
- Never touches Qt widgets directly
- Uses player.show_content and player.write_log safely
"""

from __future__ import annotations

import traceback
from typing import Any, Dict

from core.persona_engine import (
    ARCHETYPES,
    get_active_persona,
    list_personas,
    set_active_persona,
)

PLUGIN = {
    "name": "persona_engine",
    "description": (
        "Switches or queries JARVIS active AI persona archetype (JARVIS, FRIDAY, ULTRON, EDITH) "
        "and automatically updates the speech synthesis voice. "
        "Use when user asks to switch persona, speak like Friday, Ultron, Edith, or Jarvis, "
        "or asks which persona is currently active."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "enum": ["switch", "list", "status"],
                "description": "Action to perform: 'switch' to change persona, 'list' for available options, or 'status' for current active persona."
            },
            "persona": {
                "type": "STRING",
                "description": "Target archetype name: 'jarvis', 'friday', 'ultron', or 'edith'."
            }
        },
        "required": ["action"],
    }
}


def run(parameters: Dict[str, Any], player=None, session_memory=None) -> str:
    """Run persona engine plugin."""
    try:
        action = str(parameters.get("action", "status")).strip().lower()
        target = parameters.get("persona", "")

        if action == "switch" or (action not in ("list", "status") and target):
            target_name = target or action
            ok, ack = set_active_persona(target_name, player=player)
            return ack

        elif action == "list":
            personas = list_personas()
            lines = []
            for p in personas:
                marker = "⭐ [ACTIVE]" if p["active"] else "  [AVAILABLE]"
                lines.append(f"{marker} {p['name']} ({p['title']}) — Tone: {p['tone']}, Voice: {p['voice']}")
            
            summary_text = "\n".join(lines)
            if player is not None:
                try:
                    player.show_content("🎭 AVAILABLE PERSONAS", summary_text)
                    player.write_log("PERSONA: Displayed archetypes list.")
                except Exception:
                    pass
            active = get_active_persona()
            return f"Currently operating as {active['name']}. Available archetypes are Jarvis, Friday, Ultron, and Edith."

        else:  # status
            active = get_active_persona()
            if player is not None:
                try:
                    player.show_content(
                        f"🎭 ACTIVE PERSONA: {active['name']}",
                        f"Title: {active['title']}\n"
                        f"Tone: {active['tone']}\n"
                        f"Voice Profile: {active['voice']}\n"
                        f"User Address: {active['address']}\n\n"
                        f"Directive:\n{active['system_directive']}"
                    )
                    player.write_log(f"PERSONA: Reported active archetype {active['name']}")
                except Exception:
                    pass
            return f"Currently operating under the {active['name']} archetype, with {active['tone']} tone."

    except Exception as e:
        traceback.print_exc()
        return f"Could not adjust persona: {e}"
