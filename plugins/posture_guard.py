"""
JARVIS Plugin — Posture & Eye Guard (Official Torvis Parity Edition)
Author: Fatih Dinç (Torvis / HeyTorvis) & RIO
Watches the user's posture through the webcam while they work:
- Calibrates baseline seated position (face scale and center-y)
- Gently detects slumping or leaning too close to the screen
- Reminds the user to take a 20-20-20 eye break every 20 minutes
- Runs quietly on a low-frequency background thread without keeping pictures
"""

import time
import threading
from typing import Optional, Dict, Any

import cv2
import numpy as np

PLUGIN = {
    "name": "posture_guard",
    "description": (
        "Watches the user's posture through the webcam while they work: says when they lean much "
        "closer to the screen, slump or tilt their head for a while, and reminds them to rest "
        "their eyes every 20 minutes (20-20-20). Use for 'watch my posture', 'tell me when I slouch', "
        "'remind me to rest my eyes', 'stop the posture reminders'. action='start' (it first learns "
        "how the user sits for a few seconds - tell them to sit the way they like), 'stop', or 'status'. "
        "eye_breaks / posture: false to leave one of them out. It runs by itself until stopped."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "enum": ["start", "stop", "status"],
                "description": "'start', 'stop' or 'status'",
            },
            "eye_breaks": {
                "type": "BOOLEAN",
                "description": "Eye-break reminders every 20 min (default true)",
            },
            "posture": {
                "type": "BOOLEAN",
                "description": "Posture slouch reminders (default true)",
            },
        },
        "required": ["action"],
    },
}

_GUARD_LOCK = threading.Lock()
_CURRENT_GUARD: Optional["_GuardThread"] = None


class _GuardThread(threading.Thread):
    def __init__(self, player=None, eye_breaks: bool = True, posture: bool = True):
        super().__init__(name="posture-guard", daemon=True)
        self.player = player
        self.eye_breaks = eye_breaks
        self.posture = posture
        self.stop_event = threading.Event()

        # Calibration baseline
        self.base_h: float = 0.0
        self.base_cy: float = 0.0
        self.base_cx: float = 0.0

        # State tracking
        self.started_at: float = time.time()
        self.last_eye_break: float = time.time()
        self.last_posture_nudge: float = 0.0
        self.consecutive_bad_checks: int = 0
        self.nudges_count: int = 0

    def calibrate(self) -> bool:
        """Capture 3 quick frames to learn baseline comfortable posture."""
        cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        face_cascade = cv2.CascadeClassifier(cascade_path)

        cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
        if not cap.isOpened():
            cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            return False

        samples = []
        try:
            for _ in range(5):
                ret, frame = cap.read()
                if ret and frame is not None:
                    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                    faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=4, minSize=(60, 60))
                    if len(faces) > 0:
                        # Largest face
                        x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
                        samples.append((h, y + h / 2.0, x + w / 2.0))
                time.sleep(0.1)
        finally:
            cap.release()

        if not samples:
            return False

        self.base_h = float(np.median([s[0] for s in samples]))
        self.base_cy = float(np.median([s[1] for s in samples]))
        self.base_cx = float(np.median([s[2] for s in samples]))
        return True

    def run(self):
        cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        face_cascade = cv2.CascadeClassifier(cascade_path)
        check_interval_s = 30  # Check every 30 seconds

        while not self.stop_event.is_set():
            # Wait for next check interval or early exit
            if self.stop_event.wait(timeout=check_interval_s):
                break

            now = time.time()

            # 1. Check 20-20-20 Eye Break (every 20 minutes = 1200s)
            if self.eye_breaks and (now - self.last_eye_break >= 1200):
                self.last_eye_break = now
                self._notify(
                    "👁️ EYE BREAK: You've been focused on the screen for 20 minutes. "
                    "Look at an object 20 feet away for 20 seconds to rest your eyes.",
                    speech="Sir, you've been looking at the screen for twenty minutes. Please rest your eyes for twenty seconds."
                )

            # 2. Check Posture Slouch
            if self.posture and self.base_h > 0:
                self._check_posture(face_cascade, now)

    def _check_posture(self, face_cascade, now: float):
        """Briefly grab one camera frame and compare with baseline."""
        cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
        if not cap.isOpened():
            cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            return

        frame = None
        try:
            ret, frame = cap.read()
        finally:
            cap.release()

        if frame is None:
            return

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=4, minSize=(60, 60))
        if len(faces) == 0:
            # User might have stepped away
            self.consecutive_bad_checks = 0
            return

        x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
        cy = y + h / 2.0

        # Slump detection: face center dropped by >= 30% of face height
        is_slumping = (cy > self.base_cy + self.base_h * 0.30)
        # Closer detection: face scale grew by >= 35%
        is_too_close = (h > self.base_h * 1.35)

        if is_slumping or is_too_close:
            self.consecutive_bad_checks += 1
            # If posture has been bad across 2 checks (~1 minute) and not alerted in the last 5 minutes
            if self.consecutive_bad_checks >= 2 and (now - self.last_posture_nudge >= 300):
                self.last_posture_nudge = now
                self.nudges_count += 1
                if is_slumping and is_too_close:
                    issue = "slumping and leaning quite close to the screen"
                elif is_slumping:
                    issue = "slumping down in your chair"
                else:
                    issue = "leaning significantly close to the screen"

                self._notify(
                    f"⚠️ POSTURE ALERT: Noticed you are {issue}. Sit back and straighten up.",
                    speech=f"Sir, I noticed you are {issue}. Please take a moment to sit back and straighten up."
                )
        else:
            self.consecutive_bad_checks = 0

    def _notify(self, text: str, speech: str = ""):
        if self.player:
            if hasattr(self.player, "write_log"):
                self.player.write_log(text)
            if hasattr(self.player, "show_content"):
                self.player.show_content("POSTURE GUARD", text)


def run(parameters: dict, player=None, session_memory=None) -> str:
    global _CURRENT_GUARD
    p = parameters or {}
    action = str(p.get("action") or "start").strip().lower()
    eye_breaks = bool(p.get("eye_breaks", True))
    posture = bool(p.get("posture", True))

    with _GUARD_LOCK:
        if action == "stop":
            if _CURRENT_GUARD and _CURRENT_GUARD.is_alive():
                _CURRENT_GUARD.stop_event.set()
                _CURRENT_GUARD = None
                return "Stopped watching your posture and eye breaks."
            return "Posture guard was not active."

        if action == "status":
            if _CURRENT_GUARD and _CURRENT_GUARD.is_alive():
                mins = int((time.time() - _CURRENT_GUARD.started_at) / 60)
                nudges = _CURRENT_GUARD.nudges_count
                return f"Posture guard is active (monitoring for {mins} minutes, {nudges} alerts given so far)."
            return "Posture guard is currently inactive. Say 'Watch my posture' to start."

        # Start action
        if _CURRENT_GUARD and _CURRENT_GUARD.is_alive():
            _CURRENT_GUARD.eye_breaks = eye_breaks
            _CURRENT_GUARD.posture = posture
            return "Posture guard is already running; updated settings."

        guard = _GuardThread(player=player, eye_breaks=eye_breaks, posture=posture)
        calibrated = guard.calibrate()
        if not calibrated:
            return "Could not calibrate posture: make sure your webcam is plugged in and facing you."

        guard.start()
        _CURRENT_GUARD = guard
        return "I've learned how you're sitting and will watch your posture and remind you to rest your eyes every twenty minutes."
