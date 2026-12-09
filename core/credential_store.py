"""
core/credential_store.py — Secure OS-Level Credential Storage for JARVIS.

Protects secrets, API keys, and OAuth tokens using Windows DPAPI (CryptProtectData)
tied to the active user's Windows login. Falls back to local AES-256 Fernet encryption.

Secrets are NEVER saved in plain text, logs, or repository commits.
"""

from __future__ import annotations

import base64
import json
import os
import sys
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

_BASE_DIR = (
    Path(sys.executable).parent
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent.parent
)
_VAULT_PATH = _BASE_DIR / "memory" / "secure_credentials.enc"
_LOCK = threading.RLock()


def _has_dpapi() -> bool:
    try:
        import win32crypt
        return True
    except Exception:
        return False


def _encrypt_bytes(data: bytes) -> bytes:
    if _has_dpapi():
        try:
            import win32crypt
            # Uses Windows Data Protection API (tied to user logon account)
            return win32crypt.CryptProtectData(data, "JARVIS_CREDENTIAL", None, None, None, 0)
        except Exception as e:
            print(f"[CredentialStore] DPAPI encrypt warning: {e}, using Fernet fallback.")

    # Fallback: Fernet AES-256 (fail closed — never return plaintext)
    try:
        from cryptography.fernet import Fernet
        key_path = _BASE_DIR / "memory" / "cloud_vault.key"
        if not key_path.exists():
            key_path.parent.mkdir(parents=True, exist_ok=True)
            key_path.write_bytes(Fernet.generate_key())
        f = Fernet(key_path.read_bytes())
        return f.encrypt(data)
    except Exception as ex:
        raise RuntimeError(f"Credential encryption unavailable — refusing plaintext storage: {ex}") from ex


def _decrypt_bytes(enc_data: bytes) -> bytes:
    if _has_dpapi():
        try:
            import win32crypt
            desc, decrypted = win32crypt.CryptUnprotectData(enc_data, None, None, None, 0)
            return decrypted
        except Exception:
            pass

    # Fallback: Fernet AES-256
    from cryptography.fernet import Fernet
    key_path = _BASE_DIR / "memory" / "cloud_vault.key"
    if not key_path.exists():
        raise ValueError("Vault key file missing and DPAPI decryption unavailable.")
    f = Fernet(key_path.read_bytes())
    return f.decrypt(enc_data)


class CredentialStore:
    """Thread-safe encrypted credential manager."""

    def __init__(self, vault_path: Path = _VAULT_PATH):
        self.vault_path = vault_path

    def _load_vault(self) -> Dict[str, Dict[str, str]]:
        with _LOCK:
            if not self.vault_path.exists():
                return {}
            try:
                raw_bytes = self.vault_path.read_bytes()
                decrypted = _decrypt_bytes(raw_bytes)
                return json.loads(decrypted.decode("utf-8"))
            except Exception as e:
                print(f"[CredentialStore] Error loading vault: {e}")
                return {}

    def _save_vault(self, data: Dict[str, Dict[str, str]]) -> bool:
        with _LOCK:
            try:
                self.vault_path.parent.mkdir(parents=True, exist_ok=True)
                payload = json.dumps(data, indent=2).encode("utf-8")
                encrypted = _encrypt_bytes(payload)
                tmp = self.vault_path.with_suffix(".tmp")
                tmp.write_bytes(encrypted)
                tmp.replace(self.vault_path)
                return True
            except Exception as e:
                print(f"[CredentialStore] Error saving vault: {e}")
                return False

    def set_secret(self, service: str, key: str, value: str) -> bool:
        """Securely store a secret for a given service."""
        with _LOCK:
            data = self._load_vault()
            svc = service.lower().strip()
            data.setdefault(svc, {})[key] = value
            return self._save_vault(data)

    def get_secret(self, service: str, key: str) -> Optional[str]:
        """Retrieve a decrypted secret."""
        with _LOCK:
            data = self._load_vault()
            svc = service.lower().strip()
            return data.get(svc, {}).get(key)

    def delete_secret(self, service: str, key: str) -> bool:
        """Remove a secret from storage."""
        with _LOCK:
            data = self._load_vault()
            svc = service.lower().strip()
            if svc in data and key in data[svc]:
                del data[svc][key]
                if not data[svc]:
                    del data[svc]
                return self._save_vault(data)
            return False

    def list_keys(self, service: str) -> List[str]:
        """List stored keys for a service without exposing secret values."""
        with _LOCK:
            data = self._load_vault()
            svc = service.lower().strip()
            return list(data.get(svc, {}).keys())

    def clear_service(self, service: str) -> bool:
        """Remove all secrets for a service."""
        with _LOCK:
            data = self._load_vault()
            svc = service.lower().strip()
            if svc in data:
                del data[svc]
                return self._save_vault(data)
            return False


_GLOBAL_STORE = CredentialStore()


def get_credential_store() -> CredentialStore:
    return _GLOBAL_STORE
