"""
core/gdrive_vault.py — Encrypted Google Drive Cloud Memory Vault for JARVIS.

Zero-Knowledge Cloud Memory Sync:
1. All memory files (long_term.json, routines.json) are packed, compressed,
   and encrypted locally with AES-256-GCM using memory/cloud_vault.key before
   leaving the computer.
2. Stored in a dedicated 'JARVIS_Cloud_Vault' folder in the user's Google Drive
   using the minimal, secure 'https://www.googleapis.com/auth/drive.file' scope.
3. Even in Google Drive, the file is an encrypted binary blob (jarvis_memory_vault.enc)
   that cannot be read without the private cloud_vault.key from this machine.
"""
from __future__ import annotations

import base64
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import threading
import time
from typing import Any, Callable, Dict, Optional, Tuple

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

# Base paths
def _get_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent

BASE_DIR = _get_base_dir()
MEMORY_DIR = BASE_DIR / "memory"
CONFIG_DIR = BASE_DIR / "config"
VAULT_KEY_PATH = MEMORY_DIR / "cloud_vault.key"
TOKEN_PATH = CONFIG_DIR / "token_drive.json"

DRIVE_SCOPES = ["https://www.googleapis.com/auth/drive.file"]
FOLDER_NAME = "JARVIS_Cloud_Vault"
VAULT_FILENAME = "jarvis_memory_vault.enc"
MAGIC_HEADER = b"JVAU"
VAULT_VERSION = 1

_SYNC_LOCK = threading.Lock()


# ── Key Vault Management ──────────────────────────────────────────────────────

def get_or_create_key() -> bytes:
    """Load the 32-byte (256-bit) encryption key or generate one if missing."""
    VAULT_KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
    if VAULT_KEY_PATH.is_file() and VAULT_KEY_PATH.stat().st_size >= 32:
        return VAULT_KEY_PATH.read_bytes()[:32]
    
    new_key = os.urandom(32)
    VAULT_KEY_PATH.write_bytes(new_key)
    return new_key


def get_key_fingerprint() -> str:
    """Return a short SHA256 hex fingerprint of the local encryption key."""
    if not VAULT_KEY_PATH.is_file():
        return "No key generated"
    try:
        raw = VAULT_KEY_PATH.read_bytes()
        return hashlib.sha256(raw).hexdigest()[:12].upper()
    except Exception:
        return "Unknown"


# ── Encryption & Compression ──────────────────────────────────────────────────

def pack_and_encrypt_memory() -> bytes:
    """
    Pack local long_term.json, routines.json, and knowledge metadata,
    compress with gzip, and encrypt with AES-256-GCM.
    """
    key = get_or_create_key()
    aesgcm = AESGCM(key)

    # 1. Gather memory state
    long_term_path = MEMORY_DIR / "long_term.json"
    routines_path = MEMORY_DIR / "routines.json"
    
    long_term_data = {}
    if long_term_path.is_file():
        try:
            long_term_data = json.loads(long_term_path.read_text(encoding="utf-8"))
        except Exception:
            pass

    routines_data = {}
    if routines_path.is_file():
        try:
            routines_data = json.loads(routines_path.read_text(encoding="utf-8"))
        except Exception:
            pass

    persona_path = CONFIG_DIR / "persona_state.json"
    persona_data = {}
    if persona_path.is_file():
        try:
            persona_data = json.loads(persona_path.read_text(encoding="utf-8"))
        except Exception:
            pass

    api_keys_path = CONFIG_DIR / "api_keys.json"
    persona_prefs = {}
    if api_keys_path.is_file():
        try:
            cfg = json.loads(api_keys_path.read_text(encoding="utf-8"))
            for k in ["user_name", "assistant_name", "voice_name", "conversation_language"]:
                if cfg.get(k):
                    persona_prefs[k] = cfg[k]
        except Exception:
            pass

    payload = {
        "format": "jarvis_vault",
        "version": VAULT_VERSION,
        "created_at": time.time(),
        "created_iso": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "long_term": long_term_data,
        "routines": routines_data,
        "persona_state": persona_data,
        "persona_prefs": persona_prefs,
    }

    raw_json = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    compressed = gzip.compress(raw_json, compresslevel=9)

    # 2. Encrypt with random 12-byte nonce
    nonce = os.urandom(12)
    ciphertext = aesgcm.encrypt(nonce, compressed, None)

    # Format: MAGIC (4B) + VERSION (1B) + NONCE (12B) + CIPHERTEXT
    header = MAGIC_HEADER + bytes([VAULT_VERSION]) + nonce
    return header + ciphertext


def decrypt_and_unpack_memory(encrypted_blob: bytes) -> dict:
    """
    Validate header, decrypt with AES-256-GCM using local key, and decompress.
    """
    if len(encrypted_blob) < 17:
        raise ValueError("Encrypted vault blob is too short or corrupted.")
    
    magic = encrypted_blob[:4]
    if magic != MAGIC_HEADER:
        raise ValueError("Invalid vault header: file is not a JARVIS encrypted vault.")
    
    version = encrypted_blob[4]
    if version != VAULT_VERSION:
        raise ValueError(f"Unsupported vault version: {version}")
    
    nonce = encrypted_blob[5:17]
    ciphertext = encrypted_blob[17:]

    key = get_or_create_key()
    aesgcm = AESGCM(key)

    try:
        compressed = aesgcm.decrypt(nonce, ciphertext, None)
    except Exception as e:
        raise ValueError(f"Decryption failed: incorrect key or corrupted file. ({e})") from e

    raw_json = gzip.decompress(compressed)
    return json.loads(raw_json.decode("utf-8"))


def merge_memory_into_local(unpacked_vault: dict) -> Tuple[int, int]:
    """
    Merge unpacked remote memory into local files without overwriting local newer entries.
    Returns: (long_term_updated_count, routines_updated_count)
    """
    from memory.memory_manager import load_memory, save_memory
    
    remote_mem = unpacked_vault.get("long_term") or {}
    remote_routines = unpacked_vault.get("routines") or {}
    
    local_mem = load_memory()
    lt_updated = 0

    # Merge categories
    for cat, items in remote_mem.items():
        if not isinstance(items, dict):
            continue
        local_cat = local_mem.setdefault(cat, {})
        for key, r_val in items.items():
            if not isinstance(r_val, dict):
                continue
            l_val = local_cat.get(key)
            if not l_val or not isinstance(l_val, dict):
                local_cat[key] = r_val
                lt_updated += 1
            else:
                # Compare updated timestamps
                r_up = str(r_val.get("updated") or "")
                l_up = str(l_val.get("updated") or "")
                if r_up > l_up:
                    local_cat[key] = r_val
                    lt_updated += 1

    if lt_updated > 0:
        save_memory(local_mem)

    # Merge routines
    routines_path = MEMORY_DIR / "routines.json"
    rt_updated = 0
    if isinstance(remote_routines, dict) and remote_routines:
        local_routines = {}
        if routines_path.is_file():
            try:
                local_routines = json.loads(routines_path.read_text(encoding="utf-8"))
            except Exception:
                pass
        for r_name, r_body in remote_routines.items():
            if r_name not in local_routines:
                local_routines[r_name] = r_body
                rt_updated += 1
        if rt_updated > 0:
            routines_path.write_text(json.dumps(local_routines, indent=2, ensure_ascii=False), encoding="utf-8")

    # Merge persona state and personalized identity
    remote_persona = unpacked_vault.get("persona_state")
    if isinstance(remote_persona, dict) and remote_persona:
        persona_path = CONFIG_DIR / "persona_state.json"
        try:
            persona_path.write_text(json.dumps(remote_persona, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    remote_prefs = unpacked_vault.get("persona_prefs")
    if isinstance(remote_prefs, dict) and remote_prefs:
        api_keys_path = CONFIG_DIR / "api_keys.json"
        if api_keys_path.is_file():
            try:
                cfg = json.loads(api_keys_path.read_text(encoding="utf-8"))
                for k, v in remote_prefs.items():
                    if v and not cfg.get(k):
                        cfg[k] = v
                api_keys_path.write_text(json.dumps(cfg, indent=4, ensure_ascii=False), encoding="utf-8")
            except Exception:
                pass

    return lt_updated, rt_updated


# ── Google Drive API Client ───────────────────────────────────────────────────

def _resolve_candidate_path(raw: str) -> Optional[Path]:
    text = (raw or "").strip().strip('"').strip("'")
    if not text:
        return None
    p = Path(text).expanduser()
    if not p.is_absolute():
        p = BASE_DIR / p
    return p if p.is_file() else None


def find_credentials_file() -> Optional[Path]:
    """Locate a Google OAuth client secrets JSON shared across Drive, Calendar, and Gmail."""
    try:
        from memory.config_manager import get_plugin_setting, load_api_keys
        cfg = load_api_keys()
        for raw in (
            cfg.get("google_oauth_credentials_path"),
            get_plugin_setting("calendar_control", "oauth_credentials_path", ""),
            get_plugin_setting("gmail_control", "oauth_credentials_path", ""),
        ):
            found = _resolve_candidate_path(str(raw or ""))
            if found is not None:
                return found
    except Exception:
        pass

    candidates = [
        CONFIG_DIR / "drive_credentials.json",
        CONFIG_DIR / "calendar_credentials.json",
        CONFIG_DIR / "gmail_credentials.json",
        CONFIG_DIR / "credentials.json",
        BASE_DIR / "credentials.json",
    ]
    for p in candidates:
        if p.is_file():
            return p
    if CONFIG_DIR.is_dir():
        for p in sorted(CONFIG_DIR.glob("client_secret*.json")):
            if p.is_file():
                return p
    return None


def _find_credentials_file() -> Optional[Path]:
    return find_credentials_file()


def has_credentials_file() -> bool:
    return find_credentials_file() is not None


def import_credentials_file(source_path: str | Path) -> Path:
    """Validate a user-selected Google OAuth client JSON and store it in the shared config path."""
    src = Path(source_path).expanduser()
    if not src.is_file():
        raise FileNotFoundError("Selected credentials JSON file does not exist.")
    try:
        data = json.loads(src.read_text(encoding="utf-8"))
    except Exception as e:
        raise ValueError(f"Selected file is not valid JSON: {e}") from e

    client_block = data.get("installed") or data.get("web") if isinstance(data, dict) else None
    if not isinstance(client_block, dict) or not client_block.get("client_id"):
        raise ValueError(
            "Selected JSON is not a Google OAuth 2.0 client secrets file "
            "(expected an 'installed' or 'web' Desktop OAuth client JSON from Google Cloud Console)."
        )

    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    dest = CONFIG_DIR / "drive_credentials.json"
    if src.resolve() != dest.resolve():
        dest.write_bytes(src.read_bytes())

    try:
        from memory.config_manager import update_config
        update_config(google_oauth_credentials_path="config/drive_credentials.json")
    except Exception:
        pass
    return dest


def get_drive_credentials(interactive: bool = False) -> Any:
    """Obtain valid user credentials for Google Drive."""
    try:
        from google.oauth2.credentials import Credentials
        from google.auth.transport.requests import Request
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError:
        return None

    creds = None
    if TOKEN_PATH.is_file():
        try:
            creds = Credentials.from_authorized_user_file(str(TOKEN_PATH), DRIVE_SCOPES)
        except Exception:
            creds = None

    if creds and creds.valid:
        return creds

    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            TOKEN_PATH.write_text(creds.to_json(), encoding="utf-8")
            return creds
        except Exception:
            creds = None

    if not interactive:
        return None

    cred_file = _find_credentials_file()
    if not cred_file:
        raise FileNotFoundError(
            "Google credentials file not found. Place your OAuth client JSON at "
            "config/calendar_credentials.json or config/drive_credentials.json."
        )

    flow = InstalledAppFlow.from_client_secrets_file(str(cred_file), DRIVE_SCOPES)
    creds = flow.run_local_server(port=0, prompt="consent", timeout_seconds=120)
    if creds:
        TOKEN_PATH.write_text(creds.to_json(), encoding="utf-8")
    return creds


def is_connected() -> bool:
    """Return True if Google Drive is authorized with a valid or refreshable token."""
    creds = get_drive_credentials(interactive=False)
    return bool(creds and (creds.valid or creds.refresh_token))


def get_account_email() -> Optional[str]:
    """Retrieve the connected Google account email address."""
    creds = get_drive_credentials(interactive=False)
    if not creds:
        return None
    try:
        from googleapiclient.discovery import build
        service = build("drive", "v3", credentials=creds, cache_discovery=False)
        about = service.about().get(fields="user").execute()
        user = about.get("user") or {}
        return user.get("emailAddress") or user.get("displayName")
    except Exception:
        return None


def disconnect() -> bool:
    """Remove saved token to disconnect Google Drive."""
    if TOKEN_PATH.is_file():
        try:
            TOKEN_PATH.unlink()
            return True
        except Exception:
            pass
    return False


def _get_or_create_folder(service) -> str:
    """Find or create the JARVIS_Cloud_Vault directory in Google Drive."""
    q = (
        f"mimeType = 'application/vnd.google-apps.folder' and "
        f"name = '{FOLDER_NAME}' and trashed = false"
    )
    res = service.files().list(q=q, spaces="drive", fields="files(id, name)").execute()
    files = res.get("files", [])
    if files:
        return files[0]["id"]

    file_metadata = {
        "name": FOLDER_NAME,
        "mimeType": "application/vnd.google-apps.folder",
        "description": "Encrypted JARVIS memory and configuration vault.",
    }
    folder = service.files().create(body=file_metadata, fields="id").execute()
    return folder["id"]


# ── High-Level Sync Operations ────────────────────────────────────────────────

def _format_error(e: Exception) -> str:
    import re
    err_str = str(e)
    if "Google Drive API has not been used" in err_str or "is disabled" in err_str:
        m = re.search(r"https://[^\s\">]+", err_str)
        link = m.group(0) if m else "https://console.cloud.google.com/apis/library/drive.googleapis.com"
        return (
            f"Google Drive API is not enabled in your Google Cloud Project. "
            f"Enable it with one click at: <a href='{link}'>{link}</a>"
        )
    if "403" in err_str:
        return f"Access denied (403): Please check Google Drive permissions."
    return f"Cloud error: {err_str}"


def push_to_drive() -> Tuple[bool, str]:
    """Encrypt local memory and upload/update to Google Drive."""
    with _SYNC_LOCK:
        creds = get_drive_credentials(interactive=False)
        if not creds:
            return False, "Google Drive is not connected. Sign in first."

        try:
            from googleapiclient.discovery import build
            from googleapiclient.http import MediaIoBaseUpload

            service = build("drive", "v3", credentials=creds, cache_discovery=False)
            folder_id = _get_or_create_folder(service)

            # Encrypt local memory
            encrypted_data = pack_and_encrypt_memory()
            size_kb = len(encrypted_data) / 1024.0

            media = MediaIoBaseUpload(
                io.BytesIO(encrypted_data),
                mimetype="application/octet-stream",
                resumable=True
            )

            # Check if vault file already exists in folder
            q = (
                f"'{folder_id}' in parents and "
                f"name = '{VAULT_FILENAME}' and trashed = false"
            )
            res = service.files().list(q=q, spaces="drive", fields="files(id, name)").execute()
            existing = res.get("files", [])

            if existing:
                file_id = existing[0]["id"]
                service.files().update(
                    fileId=file_id,
                    media_body=media,
                    fields="id, modifiedTime"
                ).execute()
                action_str = "Updated"
            else:
                meta = {
                    "name": VAULT_FILENAME,
                    "parents": [folder_id],
                    "description": "AES-256-GCM Encrypted JARVIS Memory Vault"
                }
                service.files().create(
                    body=meta,
                    media_body=media,
                    fields="id, modifiedTime"
                ).execute()
                action_str = "Uploaded"

            # Record last sync time
            now_iso = time.strftime("%Y-%m-%d %H:%M:%S")
            return True, f"{action_str} encrypted vault ({size_kb:.1f} KB) at {now_iso}."
        except Exception as e:
            return False, _format_error(e)


def pull_from_drive() -> Tuple[bool, str]:
    """Download encrypted vault from Google Drive, decrypt, and merge into local memory."""
    with _SYNC_LOCK:
        creds = get_drive_credentials(interactive=False)
        if not creds:
            return False, "Google Drive is not connected. Sign in first."

        try:
            from googleapiclient.discovery import build
            from googleapiclient.http import MediaIoBaseDownload

            service = build("drive", "v3", credentials=creds, cache_discovery=False)
            folder_id = _get_or_create_folder(service)

            q = (
                f"'{folder_id}' in parents and "
                f"name = '{VAULT_FILENAME}' and trashed = false"
            )
            res = service.files().list(q=q, spaces="drive", fields="files(id, name, modifiedTime)").execute()
            files = res.get("files", [])
            if not files:
                return False, "No cloud memory vault found in Google Drive. Push first."

            file_id = files[0]["id"]
            request = service.files().get_media(fileId=file_id)
            fh = io.BytesIO()
            downloader = MediaIoBaseDownload(fh, request)
            done = False
            while not done:
                _, done = downloader.next_chunk()

            encrypted_data = fh.getvalue()
            unpacked = decrypt_and_unpack_memory(encrypted_data)
            lt_count, rt_count = merge_memory_into_local(unpacked)

            vault_time = unpacked.get("created_iso", "unknown")
            return True, f"Restored {lt_count} memories and {rt_count} routines from vault ({vault_time})."
        except Exception as e:
            return False, _format_error(e)


def get_sync_status() -> Dict[str, Any]:
    """Return dictionary of current cloud memory status."""
    connected = is_connected()
    email = get_account_email() if connected else None
    fingerprint = get_key_fingerprint()

    # Check local memory count
    from memory.memory_manager import load_memory
    mem = load_memory()
    total_facts = sum(len(v) for v in mem.values() if isinstance(v, dict))

    return {
        "connected": connected,
        "email": email,
        "key_fingerprint": fingerprint,
        "total_local_facts": total_facts,
    }


def auto_sync_async(on_done: Optional[Callable[[bool, str], None]] = None) -> None:
    """Run push_to_drive in a background daemon thread."""
    def _worker():
        if not is_connected():
            return
        ok, msg = push_to_drive()
        if on_done:
            try:
                on_done(ok, msg)
            except Exception:
                pass

    t = threading.Thread(target=_worker, daemon=True, name="GDriveAutoSync")
    t.start()
