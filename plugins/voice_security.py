"""
plugins/voice_security.py — Voice Biometrics & Recovery Passphrase Security Plugin.

Allows the user to:
  - Enroll their voice profile (3 short spoken samples, 100% local via sherpa-onnx)
  - Set, verify, or clear a spoken/typed recovery passphrase (fallback when sick/hoarse)
  - Switch security gate mode ('sensitive', 'wake', or 'off')
  - Lock or inspect biometric + passphrase security status

Follows AGENTS.md strictly:
  - Never touches Qt widgets directly
  - Slow audio capture runs on a background threading.Thread
  - Never returns or logs the plaintext passphrase
"""
from __future__ import annotations

import threading
import time
import traceback
from typing import Any, Dict

from core.security_gate import VALID_MODES, get_security_gate

_ENROLL_LOCK = threading.Lock()
_ENROLL_ACTIVE = False

_PROMPTS = (
    "Jarvis, run system diagnostics and confirm voice verification.",
    "Jarvis, open my workspace and review today's schedule.",
    "Jarvis, enable biometric security and listen for my commands.",
)

PLUGIN = {
    "name": "voice_security",
    "description": (
        "Manages voice biometric enrollment, recovery passphrase setup/verification "
        "(used when voice changes due to a cold or when off-camera), and JARVIS security gate mode. "
        "Use when the user wants to enroll their voice, set or speak a recovery passphrase, "
        "unlock access, check biometric security status, or lock JARVIS."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "enum": [
                    "status",
                    "enroll_voice",
                    "set_passphrase",
                    "verify_passphrase",
                    "clear_passphrase",
                    "clear_voice",
                    "set_mode",
                    "lock",
                ],
                "description": (
                    "Action: 'status' to view enrolled biometrics/passphrase and lock state; "
                    "'enroll_voice' to record 3 voice samples; "
                    "'set_passphrase' to save a recovery passphrase; "
                    "'verify_passphrase' to unlock using the spoken/typed passphrase; "
                    "'clear_passphrase' or 'clear_voice' to remove stored credentials (requires active trust); "
                    "'set_mode' to set gate mode ('sensitive', 'wake', or 'off'); "
                    "'lock' to immediately lock the current trust session."
                ),
            },
            "passphrase": {
                "type": "STRING",
                "description": "Passphrase text for 'set_passphrase' or 'verify_passphrase'.",
            },
            "mode": {
                "type": "STRING",
                "enum": ["sensitive", "wake", "off"],
                "description": "Gate policy for 'set_mode': 'sensitive' (default), 'wake', or 'off'.",
            },
        },
        "required": ["action"],
    },
}


def _run_voice_enrollment(player) -> None:
    global _ENROLL_ACTIVE
    try:
        import numpy as np
        from core.speaker_id import DEFAULT_THRESHOLD, get_speaker_identifier, trim_silence

        sid = get_speaker_identifier()
        if not sid.is_ready:
            msg = f"Voice model not found at {sid.model_path}."
            if player is not None:
                player.write_log(f"AUTH: {msg}")
            return

        sample_rate = 16000
        samples = []
        capture_fn = getattr(player, "capture_voice_sample", None) if player is not None else None
        say_fn = getattr(player, "request_say", None) if player is not None else None

        for idx, prompt in enumerate(_PROMPTS, 1):
            if player is not None:
                try:
                    player.show_content(
                        f"🎙️ VOICE ENROLLMENT ({idx}/3)",
                        f"Wait for JARVIS to finish speaking, then read aloud:\n\n\"{prompt}\"",
                    )
                    player.write_log(f"AUTH: Voice sample {idx}/3 — please read: \"{prompt}\"")
                except Exception:
                    pass
                # Sample 1 is already spoken by the tool's own return message;
                # samples 2 and 3 use request_say so nothing talks over the user.
                if idx > 1 and callable(say_fn):
                    try:
                        say_fn(
                            f"Ask the user to read aloud for voice enrollment sample {idx} of 3: {prompt}"
                        )
                    except Exception:
                        pass

            if callable(capture_fn):
                clip = capture_fn(
                    min_speech_s=1.2,
                    max_wait_s=16.0,
                    max_clip_s=5.0,
                    expect_tts=True,
                )
            else:
                import sounddevice as sd
                from core import audio_devices
                from memory.config_manager import get_input_device
                dev_idx = audio_devices.resolve(get_input_device(), "input")
                time.sleep(3.0)
                frames = int(sample_rate * 4.0)
                try:
                    audio = sd.rec(frames, samplerate=sample_rate, channels=1, dtype="float32", device=dev_idx)
                    sd.wait()
                except Exception:
                    audio = sd.rec(frames, samplerate=sample_rate, channels=1, dtype="float32")
                    sd.wait()
                wf = np.asarray(audio, dtype=np.float32).flatten()
                trimmed = trim_silence(wf)
                if len(trimmed) < int(sample_rate * 0.8) or float(np.max(np.abs(trimmed))) < 0.025:
                    clip = None
                else:
                    clip = wf

            if clip is None:
                msg = f"No clear speech detected for sample {idx}/3 — enrollment cancelled."
                if player is not None:
                    try:
                        player.show_content("🎙️ VOICE ENROLLMENT CANCELLED", msg)
                        player.write_log(f"AUTH: {msg}")
                    except Exception:
                        pass
                    if callable(say_fn):
                        try:
                            say_fn("Tell the user voice enrollment was cancelled because no speech was heard.")
                        except Exception:
                            pass
                return

            samples.append(clip)
            if player is not None:
                try:
                    player.write_log(f"AUTH: Captured voice sample {idx}/3.")
                except Exception:
                    pass

        ok, msg, consistencies = sid.enroll(samples, sample_rate=sample_rate)
        if ok:
            get_security_gate().unlock("voice")
            avg_pct = int(sum(consistencies) / len(consistencies) * 100) if consistencies else 100
            if player is not None:
                try:
                    player.show_content(
                        "🎙️ VOICE BIOMETRICS ENROLLED",
                        f"Status: ACTIVE\n"
                        f"Samples Recorded: 3\n"
                        f"Vocal Consistency: {avg_pct}%\n"
                        f"Match Threshold: {int(DEFAULT_THRESHOLD * 100)}%\n\n"
                        "Your voice is now enrolled for hands-free verification."
                    )
                    player.write_log(f"AUTH: Voice profile enrolled successfully ({avg_pct}% consistency).")
                except Exception:
                    pass
                if callable(say_fn):
                    try:
                        say_fn("Tell the user briefly that their voice biometric profile is enrolled and active.")
                    except Exception:
                        pass
        else:
            if player is not None:
                try:
                    player.write_log(f"AUTH: Voice enrollment incomplete — {msg}")
                except Exception:
                    pass
                if callable(say_fn):
                    try:
                        say_fn(f"Tell the user voice enrollment did not capture enough clear speech: {msg}")
                    except Exception:
                        pass
    except Exception as e:
        if player is not None:
            try:
                player.write_log(f"AUTH: Voice enrollment failed — {e}")
            except Exception:
                pass
    finally:
        with _ENROLL_LOCK:
            _ENROLL_ACTIVE = False


def run(parameters: Dict[str, Any], player=None, session_memory=None) -> str:
    """Run Voice & Passphrase Security plugin."""
    global _ENROLL_ACTIVE
    try:
        p = parameters or {}
        action = str(p.get("action") or "status").strip().lower()
        passphrase = str(p.get("passphrase") or "")
        mode = str(p.get("mode") or "").strip().lower()
        gate = get_security_gate()

        if action == "enroll_voice":
            from core.speaker_id import get_speaker_identifier
            sid = get_speaker_identifier()
            if not sid.is_ready:
                return "Voice biometric model is not installed in models/speaker_model.onnx."
            with _ENROLL_LOCK:
                if _ENROLL_ACTIVE:
                    return "Voice enrollment is already in progress."
                _ENROLL_ACTIVE = True
            threading.Thread(target=_run_voice_enrollment, args=(player,), daemon=True, name="voice-enroll").start()
            return (
                f"Starting voice biometric enrollment. Once I finish speaking, please read sample 1 of 3 aloud: "
                f"{_PROMPTS[0]}"
            )

        if action == "set_passphrase":
            if not passphrase.strip():
                return "Please provide the recovery passphrase you would like to set (at least 4 characters)."
            # If a passphrase already exists, require active trust before overwriting it
            if gate.has_passphrase() and not gate.is_trusted():
                return "Verify your identity first before changing the existing recovery passphrase."
            ok, msg = gate.set_passphrase(passphrase)
            if ok and player is not None:
                try:
                    player.show_content(
                        "🔐 RECOVERY PASSPHRASE SET",
                        "Storage: Encrypted OS credential store (salted scrypt hash)\n"
                        "Plaintext Exposure: Never saved or logged\n\n"
                        "Speak or type this passphrase anytime voice or face verification cannot identify you."
                    )
                    player.write_log("AUTH: Recovery passphrase configured securely.")
                except Exception:
                    pass
            return msg

        if action == "verify_passphrase":
            if not passphrase.strip():
                return "Please provide your recovery passphrase."
            ok, msg = gate.verify_passphrase(passphrase)
            if player is not None:
                try:
                    player.write_log(f"AUTH: {msg}")
                except Exception:
                    pass
            return msg

        if action == "clear_passphrase":
            if gate.has_passphrase() and not gate.is_trusted():
                return "Verify your identity first before removing the recovery passphrase."
            gate.clear_passphrase()
            if player is not None:
                try:
                    player.write_log("AUTH: Recovery passphrase removed.")
                except Exception:
                    pass
            return "Recovery passphrase removed."

        if action == "clear_voice":
            from core.speaker_id import get_speaker_identifier
            sid = get_speaker_identifier()
            if sid.is_enrolled and not gate.is_trusted():
                return "Verify your identity first before removing the voice profile."
            sid.clear_profile()
            if player is not None:
                try:
                    player.write_log("AUTH: Voice biometric profile removed.")
                except Exception:
                    pass
            return "Voice biometric profile removed."

        if action == "set_mode":
            if mode not in VALID_MODES:
                return f"Choose a valid security mode: {', '.join(VALID_MODES)}."
            if mode == "off" and gate.has_any_security() and not gate.is_trusted():
                return "Verify your identity first before turning off security gating."
            saved = gate.set_mode(mode)
            if player is not None:
                try:
                    player.write_log(f"AUTH: Security gate mode set to '{saved}'.")
                except Exception:
                    pass
            return f"Security gate mode set to {saved}."

        if action == "lock":
            gate.lock()
            if player is not None:
                try:
                    player.write_log("AUTH: Biometric session locked.")
                except Exception:
                    pass
            return "Security session locked."

        # Default: status
        st = gate.status_summary()
        f = st["factors"]
        trust_str = f"UNLOCKED ({st['last_method']}, {st['trust_remaining_s']}s left)" if st["trusted"] else "LOCKED"
        if player is not None:
            try:
                player.show_content(
                    "🔐 BIOMETRIC & PASSPHRASE SECURITY",
                    f"Gate Mode: {st['mode'].upper()}\n"
                    f"Session State: {trust_str}\n"
                    f"Face Biometrics: {'ENROLLED' if f['face'] else 'NOT ENROLLED'}\n"
                    f"Voice Biometrics: {'ENROLLED' if f['voice'] else 'NOT ENROLLED'}\n"
                    f"Recovery Passphrase: {'SET' if f['passphrase'] else 'NOT SET'}\n\n"
                    "Verification Ladder: Face -> Voice (even off-camera) -> Spoken/Typed Passphrase."
                )
                player.write_log("AUTH: Displayed biometric security status.")
            except Exception:
                pass

        return (
            f"Security mode is {st['mode']}. Session is {'unlocked' if st['trusted'] else 'locked'}. "
            f"Face is {'enrolled' if f['face'] else 'not enrolled'}, "
            f"voice is {'enrolled' if f['voice'] else 'not enrolled'}, "
            f"and recovery passphrase is {'set' if f['passphrase'] else 'not set'}."
        )

    except Exception as e:
        traceback.print_exc()
        return f"Voice security encountered an error: {e}"
