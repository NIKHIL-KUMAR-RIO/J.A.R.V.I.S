"""
plugins/face_lock.py — Local Biometric Face Recognition & Workstation Auto-Lock Plugin.

Allows JARVIS to:
  - Enrolls user face biometrically via local C++ YuNet + SFace ONNX models
  - Recognizes who is at the desk with high-confidence cosine similarity matching
  - Runs background presence watcher that automatically locks Windows when you walk away
  - Instantly locks workstation on command

100% offline, zero cloud calls, zero external leakage.
Follows AGENTS.md strictly:
  - Never touches Qt widgets directly
  - Uses player.show_content and player.write_log safely
  - Catches all exceptions and returns short spoken strings
"""

from __future__ import annotations

import traceback
from typing import Any, Dict

from core.face_engine import (
    enroll_face,
    get_face_profiles,
    is_presence_guard_active,
    lock_workstation,
    start_presence_guard,
    stop_presence_guard,
    verify_present_user,
)

PLUGIN = {
    "name": "face_lock",
    "description": (
        "Manages local offline biometric face recognition, face enrollment, and Windows workstation auto-lock. "
        "Use when user asks to enroll their face, recognize who is at the desk, start presence lock, "
        "stop presence guard, lock the PC, or check biometric security status."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "enum": ["enroll", "verify", "recognize", "start_guard", "stop_guard", "lock_now", "status"],
                "description": (
                    "Action to perform: 'enroll' to scan and register user face, "
                    "'verify' or 'recognize' to identify who is currently at the desk, "
                    "'start_guard' to enable automatic workstation lock when away, "
                    "'stop_guard' to disable presence lock, "
                    "'lock_now' to immediately lock Windows, or 'status' for security state."
                ),
            },
            "name": {
                "type": "STRING",
                "description": "User's display name for enrollment (defaults to the configured user name or 'User').",
            },
            "timeout": {
                "type": "INTEGER",
                "description": "Absence lock timeout in seconds before locking workstation (default: 45).",
            },
        },
        "required": ["action"],
    },
}


def _configured_user_name() -> str:
    try:
        from memory.config_manager import get_user_name
        return str(get_user_name() or "").strip()
    except Exception:
        return ""


def _resolve_enroll_name(raw_name: str) -> str:
    cleaned = str(raw_name or "").strip()
    if cleaned and cleaned.lower() != "sir":
        return cleaned
    configured = _configured_user_name()
    if configured:
        return configured
    return "User"


def _resolve_salutation(fallback: str = "Sir") -> str:
    configured = _configured_user_name()
    return configured or fallback


def run(parameters: Dict[str, Any], player=None, session_memory=None) -> str:
    """Run Face Lock plugin."""
    try:
        p = parameters or {}
        action = str(p.get("action") or "status").strip().lower()
        raw_name = str(p.get("name") or "").strip()
        timeout = int(p.get("timeout") or 45)
        salutation = _resolve_salutation()

        # ── Action: Enroll ────────────────────────────────────────────────────
        if action == "enroll":
            target_name = _resolve_enroll_name(raw_name)
            if player is not None:
                try:
                    player.write_log(
                        f"BIOMETRICS: Starting face enrollment for '{target_name}' — capturing 3 camera photos..."
                    )
                except Exception:
                    pass

            def _on_sample(idx: int, total: int, frame) -> None:
                if player is None:
                    return
                try:
                    import cv2
                    ok_enc, buf = cv2.imencode(".jpg", frame)
                    if ok_enc:
                        player.show_camera_frame(buf.tobytes())
                except Exception:
                    pass
                try:
                    player.write_log(f"BIOMETRICS: Captured photo {idx}/{total} for '{target_name}'.")
                except Exception:
                    pass

            ok, msg = enroll_face(name=target_name, samples_needed=3, on_sample=_on_sample)

            if ok:
                if player is not None:
                    try:
                        hud_text = (
                            f"Subject Name: {target_name}\n"
                            f"Salutation: {salutation}\n"
                            f"Samples Captured: 3 camera photos\n"
                            f"Engine: YuNet 320 + SFace 128-d Vector\n"
                            f"Biometric State: ENROLLED & ACTIVE\n\n"
                            f"Workstation is now secured with offline biometric recognition."
                        )
                        player.show_content("👤 BIOMETRIC ENROLLMENT COMPLETE", hud_text)
                        player.write_log(f"BIOMETRICS: Successfully enrolled profile for '{target_name}'.")
                    except Exception:
                        pass
                return f"Face enrollment complete for {target_name}. Three camera photos captured and your biometric profile is active, {salutation}."
            else:
                return f"Enrollment incomplete: {msg}"

        # ── Action: Verify / Recognize ────────────────────────────────────────
        elif action in ("verify", "recognize", "identify"):
            matched, matched_name, score = verify_present_user()

            if matched:
                conf_pct = int(score * 100)
                if player is not None:
                    try:
                        hud_text = (
                            f"Identified Subject: {matched_name}\n"
                            f"Salutation: {salutation}\n"
                            f"Confidence Match: {conf_pct}%\n"
                            f"Model: SFace Cosine Metric ({score:.3f})\n"
                            f"Access Status: GRANTED"
                        )
                        player.show_content(f"👤 BIOMETRIC VERIFICATION: {matched_name.upper()}", hud_text)
                        player.write_log(f"BIOMETRICS: Recognized {matched_name} ({conf_pct}% confidence).")
                    except Exception:
                        pass
                return f"Identity verified: {matched_name}, with {conf_pct} percent match confidence. Good to see you, {salutation}."

            elif matched_name == "Unknown Individual":
                if player is not None:
                    try:
                        player.show_content(
                            "⚠️ BIOMETRIC ALERT: UNKNOWN FACE",
                            "Unrecognized individual detected in front of the workstation.\nAccess not authenticated."
                        )
                        player.write_log("BIOMETRICS: Warning — unknown face at workstation.")
                    except Exception:
                        pass
                return "Unknown individual detected at your workstation."

            else:
                return matched_name  # e.g. "No face detected in camera view" or "No enrolled biometric profiles found"

        # ── Action: Start Guard ───────────────────────────────────────────────
        elif action in ("start_guard", "guard_on", "enable_guard"):
            reply = start_presence_guard(timeout=timeout, player=player)
            if player is not None:
                try:
                    hud_text = (
                        f"Presence Guard: ACTIVE\n"
                        f"Lock Timeout: {timeout} seconds\n"
                        f"Monitoring Rate: Every 6 seconds\n"
                        f"Action on Absence: Windows Workstation Lock (Win+L)\n\n"
                        f"JARVIS will automatically lock your PC whenever you step away."
                    )
                    player.show_content("🛡️ WORKSTATION PRESENCE GUARD ACTIVE", hud_text)
                    player.write_log(f"FACE_GUARD: Enabled with {timeout}s lock timeout.")
                except Exception:
                    pass
            return reply

        # ── Action: Stop Guard ────────────────────────────────────────────────
        elif action in ("stop_guard", "guard_off", "disable_guard"):
            reply = stop_presence_guard(player=player)
            return reply

        # ── Action: Lock Now ──────────────────────────────────────────────────
        elif action in ("lock_now", "lock"):
            if player is not None:
                try:
                    player.write_log("FACE_LOCK: Locking workstation immediately on command.")
                except Exception:
                    pass
            lock_workstation()
            return f"Locking workstation now, {salutation}."

        # ── Action: Status ────────────────────────────────────────────────────
        else:
            profiles = get_face_profiles()
            guard_active = is_presence_guard_active()
            guard_str = "ACTIVE" if guard_active else "INACTIVE"
            prof_str = ", ".join(profiles) if profiles else "None enrolled"

            if player is not None:
                try:
                    hud_text = (
                        f"Presence Guard Status: {guard_str}\n"
                        f"Enrolled Profiles ({len(profiles)}): {prof_str}\n"
                        f"Detection Engine: YuNet (30 FPS C++ ONNX)\n"
                        f"Recognition Engine: SFace (128-d Vector Space)"
                    )
                    player.show_content("🛡️ BIOMETRIC SECURITY STATUS", hud_text)
                    player.write_log("FACE_LOCK: Displayed security status.")
                except Exception:
                    pass

            return (
                f"Biometric presence guard is currently {guard_str.lower()}. "
                f"Enrolled profiles: {prof_str}."
            )

    except Exception as e:
        traceback.print_exc()
        return f"Face Lock encountered an issue: {e}"
