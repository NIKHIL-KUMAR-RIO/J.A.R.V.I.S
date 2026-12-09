"""
core/face_engine.py — High-Performance Local Face Detection & Biometric Recognition.

Uses OpenCV's native C++ YuNet and SFace ONNX models:
  - YuNet: Real-time face detection with 5-point facial landmarks (30-50 FPS on CPU).
  - SFace: 128-dimensional facial embedding representation and cosine verification.
  - Auto-locking presence guard: Locks Windows WorkStation via user32 when user is absent.

100% offline, zero cloud latency, zero external data leakage.
"""

from __future__ import annotations

import ctypes
import datetime
import json
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import cv2
import numpy as np


def _get_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


def _get_resource_dir() -> Path:
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass and (Path(meipass) / "models" / "face").is_dir():
            return Path(meipass)
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


_BASE_DIR = _get_base_dir()
_RESOURCE_DIR = _get_resource_dir()
_MODELS_DIR = (
    (_BASE_DIR / "models" / "face")
    if (_BASE_DIR / "models" / "face").is_dir()
    else (_RESOURCE_DIR / "models" / "face")
)
_PROFILES_FILE = _BASE_DIR / "memory" / "face_profiles.json"
_LOCK = threading.RLock()

# Model file paths
_YUNET_PATH = _MODELS_DIR / "face_detection_yunet_2023mar.onnx"
_SFACE_PATH = _MODELS_DIR / "face_recognition_sface_2021dec.onnx"

# Cosine similarity threshold for SFace (OpenCV benchmark standard: 0.363)
_DEFAULT_MATCH_THRESHOLD = 0.38
_DEFAULT_LOCK_TIMEOUT = 45  # seconds of absence before locking

_DETECTOR: Optional[cv2.FaceDetectorYN] = None
_RECOGNIZER: Optional[cv2.FaceRecognizerSF] = None


# ── Model Initialization ──────────────────────────────────────────────────────

def _get_models() -> Tuple[cv2.FaceDetectorYN, cv2.FaceRecognizerSF]:
    global _DETECTOR, _RECOGNIZER
    with _LOCK:
        if _DETECTOR is None or _RECOGNIZER is None:
            if not _YUNET_PATH.exists() or not _SFACE_PATH.exists():
                raise RuntimeError(
                    f"Face models not found in {_MODELS_DIR}. "
                    "Ensure face_detection_yunet_2023mar.onnx and face_recognition_sface_2021dec.onnx exist."
                )

            _DETECTOR = cv2.FaceDetectorYN.create(
                model=str(_YUNET_PATH),
                config="",
                input_size=(320, 320),
                score_threshold=0.6,
                nms_threshold=0.3,
                top_k=5000,
            )

            _RECOGNIZER = cv2.FaceRecognizerSF.create(
                model=str(_SFACE_PATH),
                config="",
            )

        return _DETECTOR, _RECOGNIZER


# ── Profile Storage ───────────────────────────────────────────────────────────

def _load_profiles_data() -> Dict[str, Any]:
    with _LOCK:
        if not _PROFILES_FILE.exists():
            return {
                "profiles": {},
                "settings": {
                    "guard_active": False,
                    "lock_timeout_seconds": _DEFAULT_LOCK_TIMEOUT,
                    "confidence_threshold": _DEFAULT_MATCH_THRESHOLD,
                },
            }
        try:
            data = json.loads(_PROFILES_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
        return {
            "profiles": {},
            "settings": {
                "guard_active": False,
                "lock_timeout_seconds": _DEFAULT_LOCK_TIMEOUT,
                "confidence_threshold": _DEFAULT_MATCH_THRESHOLD,
            },
        }


def _save_profiles_data(data: Dict[str, Any]) -> None:
    with _LOCK:
        try:
            _PROFILES_FILE.parent.mkdir(parents=True, exist_ok=True)
            tmp = _PROFILES_FILE.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
            tmp.replace(_PROFILES_FILE)
        except Exception as e:
            print(f"[FaceEngine] Failed to save face profiles: {e}")


# ── Camera Capture Helper ─────────────────────────────────────────────────────

def _get_camera_index(camera_index: Optional[int] = None) -> int:
    if camera_index is not None:
        return int(camera_index)
    try:
        from memory.config_manager import load_api_keys
        idx = load_api_keys().get("camera_index")
        if idx is not None:
            return int(idx)
    except Exception:
        pass
    return 0


def capture_frame(camera_index: Optional[int] = None) -> Optional[np.ndarray]:
    """Capture a clean BGR frame from webcam."""
    idx = _get_camera_index(camera_index)
    cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW)
    if not cap.isOpened():
        cap = cv2.VideoCapture(idx)
    if not cap.isOpened():
        return None

    try:
        # Sensor auto-exposure warm up
        for _ in range(4):
            cap.read()
            time.sleep(0.04)
        ret, frame = cap.read()
    finally:
        cap.release()

    return frame if ret and frame is not None else None


# ── Face Detection & Biometric Embeddings ──────────────────────────────────────

def detect_face(frame: np.ndarray) -> Optional[np.ndarray]:
    """
    Detect the most prominent face in a BGR frame using YuNet.
    Returns face array: [x, y, w, h, x_re, y_re, x_le, y_le, x_nt, y_nt, x_rc, y_rc, x_lc, y_lc, score]
    """
    detector, _ = _get_models()
    h, w = frame.shape[:2]
    with _LOCK:
        detector.setInputSize((w, h))
        faces = detector.detect(frame)
        if faces[1] is None or len(faces[1]) == 0:
            return None
        # Return face with highest confidence score
        sorted_faces = sorted(faces[1], key=lambda f: f[-1], reverse=True)
        return sorted_faces[0]


def extract_face_embedding(frame: np.ndarray, face_box: np.ndarray) -> np.ndarray:
    """Align face and extract 128-dimensional biometric embedding via SFace."""
    _, recognizer = _get_models()
    with _LOCK:
        aligned_face = recognizer.alignCrop(frame, face_box)
        feature = recognizer.feature(aligned_face)
        return np.asarray(feature, dtype=np.float32).flatten()


def compare_embeddings(feat1: np.ndarray, feat2: np.ndarray) -> float:
    """Compute cosine similarity between two 128-d face embeddings (0.0 to 1.0)."""
    _, recognizer = _get_models()
    f1 = np.asarray(feat1, dtype=np.float32).reshape(1, -1)
    f2 = np.asarray(feat2, dtype=np.float32).reshape(1, -1)
    with _LOCK:
        score = recognizer.match(f1, f2, cv2.FaceRecognizerSF_FR_COSINE)
        return float(score)


# ── Enrollment & Recognition ──────────────────────────────────────────────────

def enroll_face(
    name: str = "User",
    samples_needed: int = 3,
    camera_index: Optional[int] = None,
    on_sample: Optional[Callable[[int, int, np.ndarray], None]] = None,
) -> Tuple[bool, str]:
    """
    Enroll user's face by capturing multiple camera photos and averaging embeddings.
    """
    samples: List[np.ndarray] = []
    attempts = 0
    max_attempts = samples_needed * 4
    idx = _get_camera_index(camera_index)

    print(f"[FaceEngine] Starting biometric enrollment for '{name}'...")
    while len(samples) < samples_needed and attempts < max_attempts:
        attempts += 1
        frame = capture_frame(idx)
        if frame is None:
            time.sleep(0.1)
            continue

        face = detect_face(frame)
        if face is not None and face[-1] >= 0.70:
            embedding = extract_face_embedding(frame, face)
            samples.append(embedding)
            if on_sample is not None:
                try:
                    on_sample(len(samples), samples_needed, frame)
                except Exception:
                    pass
            time.sleep(0.35)
        else:
            time.sleep(0.1)

    if len(samples) < samples_needed:
        return (
            False,
            f"Could only capture {len(samples)} clear face samples. "
            "Please ensure good lighting and face the camera directly.",
        )

    # Average the normalized embeddings
    mean_embedding = np.mean(samples, axis=0)
    norm = np.linalg.norm(mean_embedding)
    if norm > 0:
        mean_embedding = mean_embedding / norm

    data = _load_profiles_data()
    profiles = data.setdefault("profiles", {})
    profiles[name.lower()] = {
        "display_name": name,
        "enrolled_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "samples_count": len(samples),
        "embedding": mean_embedding.tolist(),
    }
    _save_profiles_data(data)

    print(f"[FaceEngine] Biometric profile successfully enrolled for '{name}'!")
    return True, f"Face enrollment complete for {name}. Biometric profile stored successfully."


def verify_present_user(camera_index: Optional[int] = None) -> Tuple[bool, str, float]:
    """
    Capture webcam frame and verify if recognized against enrolled profiles.
    Returns (is_matched, matched_name, confidence_score).
    """
    data = _load_profiles_data()
    profiles = data.get("profiles", {})
    if not profiles:
        return False, "No enrolled biometric profiles found", 0.0

    threshold = data.get("settings", {}).get("confidence_threshold", _DEFAULT_MATCH_THRESHOLD)

    frame = capture_frame(camera_index)
    if frame is None:
        return False, "Camera unavailable", 0.0

    face = detect_face(frame)
    if face is None:
        return False, "No face detected in camera view", 0.0

    current_embedding = extract_face_embedding(frame, face)

    best_name = ""
    best_score = -1.0

    for pid, pdata in profiles.items():
        stored_emb = np.array(pdata.get("embedding", []), dtype=np.float32)
        if stored_emb.size == 0:
            continue
        score = compare_embeddings(current_embedding, stored_emb)
        if score > best_score:
            best_score = score
            best_name = pdata.get("display_name", pid)

    if best_score >= threshold:
        return True, best_name, round(best_score, 3)

    return False, "Unknown Individual", round(max(0.0, best_score), 3)


# ── Presence Guard & Windows Auto-Lock ────────────────────────────────────────

def lock_workstation() -> bool:
    """Lock Windows desktop session via user32."""
    try:
        if os.name == "nt":
            ctypes.windll.user32.LockWorkStation()
            return True
    except Exception as e:
        print(f"[FaceEngine] Could not lock workstation: {e}")
    return False


class FaceGuardDaemon:
    """Background daemon monitoring user presence and auto-locking workstation upon departure."""

    def __init__(self):
        self._thread: Optional[threading.Thread] = None
        self._running = False
        self._last_seen = time.time()
        self._lock_timeout = _DEFAULT_LOCK_TIMEOUT
        self._player = None

    def start(self, timeout_seconds: int = _DEFAULT_LOCK_TIMEOUT, player=None) -> str:
        with _LOCK:
            if self._running and self._thread is not None and self._thread.is_alive():
                return f"Presence guard is already running (Timeout: {self._lock_timeout}s)."

            self._running = True
            self._lock_timeout = timeout_seconds
            self._last_seen = time.time()
            self._player = player

            data = _load_profiles_data()
            data.setdefault("settings", {})["guard_active"] = True
            data["settings"]["lock_timeout_seconds"] = timeout_seconds
            _save_profiles_data(data)

            self._thread = threading.Thread(target=self._loop, daemon=True, name="face-presence-guard")
            self._thread.start()
            print(f"[FaceGuard] 🛡️ Presence Guard started (Lock timeout: {self._lock_timeout}s)")
            return f"Presence guard active. Workstation will automatically lock if you leave for {self._lock_timeout} seconds."

    def stop(self, player=None) -> str:
        with _LOCK:
            self._running = False
            data = _load_profiles_data()
            data.setdefault("settings", {})["guard_active"] = False
            _save_profiles_data(data)

            if player is not None:
                try:
                    player.write_log("FACE_GUARD: Presence guard deactivated.")
                except Exception:
                    pass

            return "Presence guard deactivated."

    def is_active(self) -> bool:
        return self._running and self._thread is not None and self._thread.is_alive()

    def _is_speech_paused(self, pause_grace_s: float = 30.0) -> bool:
        """True if user spoke/interacted recently (e.g. lying behind laptop)."""
        try:
            from core.security_gate import DEFAULT_GUARD_PAUSE_S, get_security_gate
            gate = get_security_gate()
            grace = DEFAULT_GUARD_PAUSE_S if pause_grace_s <= 0 else pause_grace_s
            return (time.monotonic() - gate.last_activity_at()) < grace
        except Exception:
            return False

    def _step_presence(self, now: Optional[float] = None) -> None:
        matched, name, score = verify_present_user()
        now = time.time() if now is None else now

        if matched:
            self._last_seen = now
            return

        # Pause absence timer while actively conversing off-camera,
        # unless an unrecognized face is literally at the workstation.
        if name != "Unknown Individual" and self._is_speech_paused():
            self._last_seen = now
            return

        elapsed = now - self._last_seen
        if elapsed >= self._lock_timeout:
            print(f"[FaceGuard] 🔒 User absent for {elapsed:.0f}s >= {self._lock_timeout}s. Locking workstation!")
            if self._player:
                try:
                    self._player.write_log(f"FACE_GUARD: User absent for {elapsed:.0f}s — locking workstation.")
                except Exception:
                    pass

            lock_workstation()
            try:
                from core.security_gate import get_security_gate
                get_security_gate().lock()
            except Exception:
                pass
            time.sleep(15.0)
            self._last_seen = time.time()  # Reset after lock

    def _loop(self):
        while self._running:
            try:
                # Check presence every 6 seconds to keep CPU usage < 0.5%
                time.sleep(6.0)
                if not self._running:
                    break
                self._step_presence()
            except Exception:
                time.sleep(6.0)


_GUARD_DAEMON = FaceGuardDaemon()


def start_presence_guard(timeout: int = _DEFAULT_LOCK_TIMEOUT, player=None) -> str:
    return _GUARD_DAEMON.start(timeout, player=player)


def stop_presence_guard(player=None) -> str:
    return _GUARD_DAEMON.stop(player=player)


def is_presence_guard_active() -> bool:
    return _GUARD_DAEMON.is_active()


def get_face_profiles() -> List[str]:
    data = _load_profiles_data()
    return list(data.get("profiles", {}).keys())
