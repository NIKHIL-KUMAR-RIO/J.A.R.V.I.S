"""
core/security_gate.py — Unified Biometric + Spoken Passphrase Security Gate.

Verification ladder (works even when Presence Guard is OFF):
  1. Active Trust Window: recently verified in this session -> allow immediately.
  2. Face Recognition:    webcam sees enrolled face -> trust granted ("face").
                          unknown face -> deny voice-only, require passphrase.
                          no face / no camera (e.g. lying behind laptop) -> fall through.
  3. Passive Voice ID:    SpeakerIdentifier checks recent mic PCM -> trust granted ("voice").
  4. Spoken / Typed Passphrase:
                          salted scrypt hash stored via CredentialStore (never plaintext).
                          Handy when voice changes (e.g. a cold) or in a noisy room.

Never stores or logs the plaintext passphrase and never exposes it to the LLM.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import threading
import time
from typing import Any, Callable, Dict, Optional, Tuple

import numpy as np

_PASSPHRASE_SERVICE = "jarvis_security_passphrase"
_PASSPHRASE_ACCOUNT = "primary"
_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32

DEFAULT_MODE = "sensitive"       # "off" | "sensitive" | "wake"
VALID_MODES = ("off", "sensitive", "wake")
DEFAULT_TRUST_TTL_S = 600.0      # 10 minutes sliding trust window
DEFAULT_GUARD_PAUSE_S = 30.0     # pause Presence Guard while user is actively talking
_MAX_FAILED_ATTEMPTS = 5
_COOLDOWN_SECONDS = 30.0

# Tools that mutate external/system state or touch private accounts/files
SENSITIVE_TOOLS = frozenset({
    "gmail_control",
    "calendar_control",
    "whatsapp_call",
    "whatsapp_guard",
    "discord_messenger",
    "telegram_remote",
    "connected_apps",
    "chat_takeover",
    "send_message",
    "file_controller",
    "computer_settings",
    "computer_control",
    "dev_agent",
    "code_helper",
    "tool_swarm",
    "shutdown_jarvis",
})

# Common conversational wrappers when speaking a passphrase aloud to Gemini Live
_SPOKEN_PREFIXES = (
    "my recovery passphrase is ",
    "the recovery passphrase is ",
    "recovery passphrase is ",
    "my passphrase is ",
    "the passphrase is ",
    "passphrase is ",
    "my passcode is ",
    "passcode is ",
    "my password is ",
    "password is ",
    "the code is ",
    "unlock with ",
    "unlock ",
    "jarvis ",
)


def normalize_passphrase(text: str) -> str:
    """Normalize spoken/typed passphrase for punctuation-tolerant matching."""
    cleaned = re.sub(r"[^\w\s]", " ", str(text or "").lower())
    return " ".join(cleaned.split())


def _hash_passphrase(normalized: str, salt: bytes) -> bytes:
    return hashlib.scrypt(
        normalized.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
    )


def _strip_spoken_wrappers(normalized: str) -> list[str]:
    """Return candidate normalized strings after removing common spoken lead-ins."""
    candidates = [normalized]
    cur = normalized
    for _ in range(2):
        changed = False
        for pref in _SPOKEN_PREFIXES:
            if cur.startswith(pref):
                rest = cur[len(pref):].strip()
                if rest and rest not in candidates:
                    candidates.append(rest)
                cur = rest
                changed = True
                break
        if not changed:
            break
    return candidates


def is_sensitive_tool(tool_name: str, args: Optional[Dict[str, Any]] = None) -> bool:
    """Return True if calling `tool_name` with `args` warrants identity verification."""
    name = str(tool_name or "").strip().lower()
    if not name:
        return False
    if name in ("face_lock", "voice_security", "recall_memory", "save_memory", "undo"):
        return False
    if name not in SENSITIVE_TOOLS:
        return False

    p = args or {}
    action = str(p.get("action") or "").strip().lower()

    # Read-only inspections inside mixed tools don't need an auth challenge
    if name == "gmail_control" and action in ("read", "list", "search", "status", "unread", "check"):
        return False
    if name == "calendar_control" and action in ("list", "read", "upcoming", "status", "check"):
        return False
    if name == "connected_apps" and action in ("status", "open_dialog", "search", "list_repos", "get_issues"):
        return False
    if name == "file_controller" and action in ("list", "read", "search", "find", "info"):
        return False
    if name == "computer_settings" and action in ("get", "status", "volume_get", "brightness_get"):
        return False

    return True


class SecurityGate:
    """Coordinates Face ID, Voice ID, and Spoken/Typed Passphrase verification."""

    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self._clock = clock
        self._lock = threading.RLock()
        self._unlocked_until = 0.0
        self._last_method = ""
        self._challenged = False
        self._challenge_reason = ""
        self._failed_attempts = 0
        self._cooldown_until = 0.0
        self._last_activity_at = clock()

    # ── Settings helpers ──────────────────────────────────────────────────────

    def get_mode(self) -> str:
        try:
            from memory.config_manager import load_api_keys
            m = str(load_api_keys().get("security_gate_mode") or DEFAULT_MODE).strip().lower()
            return m if m in VALID_MODES else DEFAULT_MODE
        except Exception:
            return DEFAULT_MODE

    def set_mode(self, mode: str) -> str:
        m = str(mode or "").strip().lower()
        if m not in VALID_MODES:
            raise ValueError(f"Mode must be one of {VALID_MODES}")
        try:
            from memory.config_manager import update_config
            update_config(security_gate_mode=m)
        except Exception:
            pass
        if m == "off":
            self.clear_challenge()
        return m

    def get_trust_ttl(self) -> float:
        try:
            from memory.config_manager import load_api_keys
            val = float(load_api_keys().get("security_trust_ttl_s") or DEFAULT_TRUST_TTL_S)
            return max(30.0, min(86400.0, val))
        except Exception:
            return DEFAULT_TRUST_TTL_S

    # ── Activity & Trust State ────────────────────────────────────────────────

    def record_activity(self) -> float:
        now = self._clock()
        with self._lock:
            self._last_activity_at = now
            if now < self._unlocked_until:
                self._unlocked_until = now + self.get_trust_ttl()
        return now

    def last_activity_at(self) -> float:
        with self._lock:
            return self._last_activity_at

    def is_trusted(self) -> bool:
        now = self._clock()
        with self._lock:
            return now < self._unlocked_until

    def is_challenged(self) -> bool:
        with self._lock:
            return self._challenged

    def challenge_reason(self) -> str:
        with self._lock:
            return self._challenge_reason

    def clear_challenge(self) -> None:
        with self._lock:
            self._challenged = False
            self._challenge_reason = ""

    def unlock(self, method: str = "passphrase") -> None:
        now = self._clock()
        ttl = self.get_trust_ttl()
        with self._lock:
            self._unlocked_until = now + ttl
            self._last_method = method
            self._challenged = False
            self._challenge_reason = ""
            self._failed_attempts = 0
            self._cooldown_until = 0.0
            self._last_activity_at = now

    def lock(self) -> None:
        with self._lock:
            self._unlocked_until = 0.0
            self._last_method = ""
            self._challenged = False
            self._challenge_reason = ""

    def set_challenged(self, reason: str = "") -> None:
        with self._lock:
            self._challenged = True
            self._challenge_reason = reason

    # ── Passphrase Storage & Verification ─────────────────────────────────────

    def _cred_store(self):
        from core.credential_store import get_credential_store
        return get_credential_store()

    def has_passphrase(self) -> bool:
        try:
            raw = self._cred_store().get_secret(_PASSPHRASE_SERVICE, _PASSPHRASE_ACCOUNT)
            return bool(raw)
        except Exception:
            return False

    def set_passphrase(self, phrase: str) -> Tuple[bool, str]:
        norm = normalize_passphrase(phrase)
        if len(norm) < 4:
            return False, "Passphrase must be at least 4 characters long."
        salt = os.urandom(16)
        digest = _hash_passphrase(norm, salt)
        payload = json.dumps({
            "v": 1,
            "salt": base64.b64encode(salt).decode("ascii"),
            "hash": base64.b64encode(digest).decode("ascii"),
        })
        try:
            self._cred_store().set_secret(_PASSPHRASE_SERVICE, _PASSPHRASE_ACCOUNT, payload)
        except Exception as e:
            return False, f"Failed to store passphrase securely: {e}"
        self.unlock("passphrase")
        return True, "Recovery passphrase saved securely (salted scrypt hash in encrypted store)."

    def clear_passphrase(self) -> None:
        try:
            self._cred_store().delete_secret(_PASSPHRASE_SERVICE, _PASSPHRASE_ACCOUNT)
        except Exception:
            pass
        self.clear_challenge()

    def verify_passphrase(self, candidate: str) -> Tuple[bool, str]:
        now = self._clock()
        with self._lock:
            if now < self._cooldown_until:
                wait_s = int(max(1, round(self._cooldown_until - now)))
                return False, f"Too many wrong passphrase attempts. Try again in {wait_s} seconds."

        try:
            raw = self._cred_store().get_secret(_PASSPHRASE_SERVICE, _PASSPHRASE_ACCOUNT)
        except Exception:
            raw = None
        if not raw:
            return False, "No recovery passphrase is set."

        try:
            rec = json.loads(raw)
            salt = base64.b64decode(rec["salt"])
            expected = base64.b64decode(rec["hash"])
        except Exception:
            return False, "Stored passphrase record is unreadable."

        norm = normalize_passphrase(candidate)
        if not norm:
            return False, "Empty passphrase."

        matched = False
        for cand in _strip_spoken_wrappers(norm):
            cand_hash = _hash_passphrase(cand, salt)
            if hmac.compare_digest(cand_hash, expected):
                matched = True
                break

        with self._lock:
            if matched:
                self.unlock("passphrase")
                return True, "Recovery passphrase verified."
            self._failed_attempts += 1
            if self._failed_attempts >= _MAX_FAILED_ATTEMPTS:
                self._cooldown_until = now + _COOLDOWN_SECONDS
                self._failed_attempts = 0
                return False, f"Incorrect passphrase. Locked for {int(_COOLDOWN_SECONDS)} seconds."
            return False, "Incorrect passphrase."

    # ── Biometric Inventory & Verification Ladder ─────────────────────────────

    def enrolled_factors(self) -> Dict[str, bool]:
        has_face = False
        has_voice = False
        try:
            from core.face_engine import get_face_profiles
            has_face = len(get_face_profiles()) > 0
        except Exception:
            has_face = False
        try:
            from core.speaker_id import get_speaker_identifier
            sid = get_speaker_identifier()
            has_voice = bool(sid and sid.is_enrolled)
        except Exception:
            has_voice = False
        return {
            "face": has_face,
            "voice": has_voice,
            "passphrase": self.has_passphrase(),
        }

    def has_any_security(self) -> bool:
        f = self.enrolled_factors()
        return any(f.values())

    def should_gate_tool(self, tool_name: str, args: Optional[Dict[str, Any]] = None) -> bool:
        mode = self.get_mode()
        if mode == "off" or not self.has_any_security():
            return False
        if mode == "wake":
            # In wake mode, gate all non-auth tools until trusted
            return str(tool_name or "").strip().lower() not in ("face_lock", "voice_security")
        return is_sensitive_tool(tool_name, args)

    def verify_access(
        self,
        pcm_audio: Optional[np.ndarray] = None,
        sample_rate: int = 16000,
        allow_face: bool = True,
        allow_voice: bool = True,
    ) -> Tuple[bool, str, str]:
        """
        Run the verification ladder:
          1. Active trust window
          2. Face recognition (falls through if no face / no camera; blocks voice bypass on unknown face)
          3. Passive voice biometrics on recent mic audio
          4. Set challenged=True if passphrase is available
        Returns (allowed, method_or_status, message).
        """
        self.record_activity()
        if self.is_trusted():
            with self._lock:
                method = self._last_method or "session"
            return True, method, "Active verified session."

        factors = self.enrolled_factors()
        if not any(factors.values()):
            return True, "none", "No biometric or passphrase credentials configured."

        unknown_face = False

        # Step 2: Face check
        if allow_face and factors["face"]:
            try:
                from core.face_engine import verify_present_user
                matched, matched_name, score = verify_present_user()
                if matched:
                    self.unlock("face")
                    return True, "face", f"Face verified: {matched_name} ({int(score * 100)}%)."
                if matched_name == "Unknown Individual":
                    unknown_face = True
            except Exception:
                pass

        # Step 3: Voice check (only if camera didn't explicitly spot an unknown stranger)
        if allow_voice and not unknown_face and factors["voice"] and pcm_audio is not None:
            try:
                from core.speaker_id import get_speaker_identifier
                sid = get_speaker_identifier()
                matched, score, status = sid.verify_strict(pcm_audio, sample_rate=sample_rate)
                if matched:
                    self.unlock("voice")
                    return True, "voice", f"Voice verified ({int(score * 100)}%)."
            except Exception:
                pass

        # Step 4: Require passphrase fallback
        if unknown_face:
            reason = "Unrecognized face detected at workstation."
        elif factors["voice"] and pcm_audio is None:
            reason = "No face in camera view and no speech sample available."
        elif factors["voice"]:
            reason = "No face in camera view and voice did not match enrolled profile."
        else:
            reason = "No face in camera view."

        if factors["passphrase"]:
            self.set_challenged(reason)
            return False, "challenge_passphrase", f"{reason} Speak or enter your recovery passphrase to unlock."

        return False, "denied", f"{reason} No recovery passphrase is configured."

    def status_summary(self) -> Dict[str, Any]:
        factors = self.enrolled_factors()
        now = self._clock()
        with self._lock:
            ttl_rem = max(0, int(self._unlocked_until - now)) if now < self._unlocked_until else 0
            return {
                "mode": self.get_mode(),
                "trusted": now < self._unlocked_until,
                "trust_remaining_s": ttl_rem,
                "last_method": self._last_method,
                "challenged": self._challenged,
                "factors": factors,
            }


_GLOBAL_GATE: Optional[SecurityGate] = None
_GATE_LOCK = threading.Lock()


def get_security_gate() -> SecurityGate:
    global _GLOBAL_GATE
    with _GATE_LOCK:
        if _GLOBAL_GATE is None:
            _GLOBAL_GATE = SecurityGate()
        return _GLOBAL_GATE
