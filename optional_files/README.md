# Optional / Archived Files

- `reactor.py`: Archived 3-D Ring Reactor HUD centerpiece (`Reactor3D`), removed from active HUD styles so only **Living Deck (Mk58)** (`deck`), **Animated Face** (`face`), and **Orb (JARVIS)** (`core`) remain active.
- To restore it later, move `reactor.py` back to `gui/reactor.py` and re-add `"reactor"` to `HUD_STYLES` in `memory/config_manager.py`, `gui/hud.py`, `gui/look.py`, and `gui/window.py`.
