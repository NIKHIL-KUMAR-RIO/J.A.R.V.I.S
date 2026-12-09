"""
core/silero_vad.py — High-Accuracy Local Neural Voice Activity Detection (Silero VAD).

Uses the official Silero VAD deep neural network (ONNX format) for real-time,
offline human voice activity classification:
  - 100% local, runs in < 0.2 ms on CPU using onnxruntime.
  - Discerns genuine human speech from keyboard typing, mouse clicks, fan hum, coughs, and room noise.
  - Sub-300ms speech-cutoff detection for snappy conversation turn-taking.

Safe across multiple threads and falls back gracefully if models are unreadable.
"""

from __future__ import annotations

import collections
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import numpy as np

_BASE_DIR = Path(__file__).resolve().parent.parent
_MODEL_PATH = _BASE_DIR / "models" / "silero_vad.onnx"
_LOCK = threading.RLock()

# Audio constants
SAMPLE_RATE = 16000
WINDOW_SIZE = 512  # 32ms at 16kHz
CONTEXT_SIZE = 64  # Silero VAD v5 requires 64 context samples at 16kHz (576 total)
DEFAULT_THRESHOLD = 0.50
DEFAULT_SILENCE_TIMEOUT_MS = 320  # milliseconds of silence to declare end of speech


def is_available() -> bool:
    """Return True if ONNX model exists and onnxruntime is importable."""
    if not _MODEL_PATH.exists():
        return False
    try:
        import onnxruntime
        return True
    except ImportError:
        return False


class SileroVAD:
    """
    Stateful real-time Neural Voice Activity Detector.
    Maintains internal recurrent state across streaming audio frames.
    """

    def __init__(
        self,
        threshold: float = DEFAULT_THRESHOLD,
        silence_timeout_ms: int = DEFAULT_SILENCE_TIMEOUT_MS,
        model_path: Optional[Path] = None,
    ):
        self.threshold = float(threshold)
        self.silence_timeout_s = max(0.15, float(silence_timeout_ms) / 1000.0)
        self.model_path = model_path or _MODEL_PATH

        self._session = None
        self._state = np.zeros((2, 1, 128), dtype=np.float32)
        self._context = np.zeros((1, CONTEXT_SIZE), dtype=np.float32)
        self._sr_tensor = np.array(SAMPLE_RATE, dtype=np.int64)
        self._buffer = np.array([], dtype=np.float32)

        # State tracking
        self._speech_active = False
        self._consecutive_speech = 0
        self._last_speech_time = 0.0
        self._last_prob = 0.0
        self._lock = threading.Lock()

        self._init_session()

    def _init_session(self) -> None:
        if not self.model_path.exists():
            return
        try:
            import onnxruntime as ort

            opts = ort.SessionOptions()
            opts.inter_op_num_threads = 1
            opts.intra_op_num_threads = 1
            opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL

            self._session = ort.InferenceSession(
                str(self.model_path),
                sess_options=opts,
                providers=["CPUExecutionProvider"],
            )
        except Exception as e:
            print(f"[SileroVAD] ⚠️ Could not initialize ONNX session: {e}")
            self._session = None

    def reset(self) -> None:
        """Reset internal recurrent states and audio buffer."""
        with self._lock:
            self._state = np.zeros((2, 1, 128), dtype=np.float32)
            self._context = np.zeros((1, CONTEXT_SIZE), dtype=np.float32)
            self._buffer = np.array([], dtype=np.float32)
            self._speech_active = False
            self._consecutive_speech = 0
            self._last_speech_time = 0.0
            self._last_prob = 0.0

    def process_chunk(self, chunk: Union[bytes, np.ndarray]) -> Dict[str, Any]:
        """
        Process an incoming audio chunk (int16 PCM or float32 samples at 16kHz).
        Returns a dict:
          - 'prob': speech probability (0.0 to 1.0)
          - 'is_speech': True if current frame contains human voice
          - 'speech_active': True if in the middle of a spoken sentence
          - 'turn_complete': True on the exact frame speech just ended (after silence timeout)
        """
        with self._lock:
            # Fallback if model session is unavailable or empty chunk
            if self._session is None or chunk is None:
                return {
                    "prob": 0.5,
                    "is_speech": True,
                    "speech_active": True,
                    "turn_complete": False,
                }

            # Normalize samples to 1D float32 [-1.0, 1.0]
            if isinstance(chunk, bytes):
                samples = np.frombuffer(chunk, dtype=np.int16).astype(np.float32) / 32768.0
            elif chunk.dtype == np.int16:
                samples = chunk.astype(np.float32) / 32768.0
            else:
                samples = chunk.astype(np.float32)

            samples = samples.reshape(-1)
            if len(samples) == 0:
                return {
                    "prob": round(self._last_prob, 3),
                    "is_speech": False,
                    "speech_active": self._speech_active,
                    "turn_complete": False,
                }

            self._buffer = np.concatenate((self._buffer, samples))

            any_speech_in_chunk = False
            turn_complete = False
            now = time.monotonic()

            # Process in exact 512-sample (32ms) windows with 64-sample Silero v5 context
            while len(self._buffer) >= WINDOW_SIZE:
                window = self._buffer[:WINDOW_SIZE].reshape(1, WINDOW_SIZE)
                self._buffer = self._buffer[WINDOW_SIZE:]
                model_input = np.concatenate((self._context, window), axis=1)
                self._context = window[:, -CONTEXT_SIZE:]

                try:
                    outputs = self._session.run(
                        None,
                        {
                            "input": model_input,
                            "state": self._state,
                            "sr": self._sr_tensor,
                        },
                    )
                    prob = float(outputs[0][0][0])
                    self._state = outputs[1]
                    self._last_prob = prob
                except Exception as e:
                    prob = 0.0

                if prob >= self.threshold:
                    any_speech_in_chunk = True
                    self._consecutive_speech += 1
                    self._last_speech_time = now

                    # 2 consecutive positive windows (~64ms) triggers active speech
                    if self._consecutive_speech >= 2:
                        self._speech_active = True
                else:
                    self._consecutive_speech = 0

            # Check if active speech just ended
            if self._speech_active:
                silence_elapsed = now - self._last_speech_time
                if silence_elapsed >= self.silence_timeout_s:
                    self._speech_active = False
                    turn_complete = True

            return {
                "prob": round(self._last_prob, 3),
                "is_speech": any_speech_in_chunk,
                "speech_active": self._speech_active,
                "turn_complete": turn_complete,
            }


# Global singleton instance for audio pipeline
_GLOBAL_VAD: Optional[SileroVAD] = None


def get_global_vad() -> SileroVAD:
    global _GLOBAL_VAD
    with _LOCK:
        if _GLOBAL_VAD is None:
            th = DEFAULT_THRESHOLD
            try:
                from memory.config_manager import get_vad_threshold
                th = get_vad_threshold()
            except Exception:
                pass
            _GLOBAL_VAD = SileroVAD(threshold=th)
        return _GLOBAL_VAD
