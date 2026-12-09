"""
Local double-clap wake detection for JARVIS.

Runs alongside core/wake_word.py ("Hey Jarvis") when JARVIS is sleeping:
  • ZERO extra dependencies — uses numpy only, 100% local & offline.
  • ZERO latency on the audio path — feed() is a non-blocking queue push;
    impulse analysis runs on its own background thread.
  • Adaptive noise floor + crest factor + duration filter so sharp double claps
    wake JARVIS cleanly while speech, fan hum, and single bumps are ignored.
"""
from __future__ import annotations

import queue
import threading
import time
from typing import Callable

SAMPLE_RATE = 16000
_SUB_WINDOW_SAMPLES = 240      # 15 ms at 16 kHz — catches crisp clap peaks
_MIN_CLAP_GAP_S = 0.16         # Ignore echoes / bounces closer than 160 ms
_MAX_CLAP_GAP_S = 0.95         # Second clap must arrive within 950 ms
_WAKE_COOLDOWN_S = 1.50        # Cooldown after triggering a wake
_MAX_LOUD_SUBWINDOWS = 6       # >90 ms sustained loud audio = speech/music, not a clap


class ClapWakeDetector:
    """
    Detects a double clap in 16 kHz int16 mono PCM frames on a background thread.
    Invoke feed() from the microphone callback and on_detect() on wake.
    """

    def __init__(
        self,
        on_detect: Callable[[], None],
        samplerate: int = SAMPLE_RATE,
        logger: Callable[[str], None] = print,
        clock: Callable[[], float] = time.monotonic,
    ):
        self._on_detect = on_detect
        self._samplerate = max(8000, int(samplerate))
        self._sub_samples = max(80, int(self._samplerate * 0.015))
        self._logger = logger
        self._clock = clock

        self._queue: queue.Queue = queue.Queue(maxsize=64)
        self._thread: threading.Thread | None = None
        self._running = False
        self._ready = False

        self._noise_floor = 0.012
        self._clap_count = 0
        self._first_clap_at = 0.0
        self._last_clap_at = -10.0
        self._cooldown_until = 0.0
        self._loud_run = 0
        self._remainder = None

    def start(self) -> bool:
        """Start background clap analysis thread. Safe to call repeatedly."""
        if self._running:
            return True
        self.reset()
        self._running = True
        self._ready = True
        self._thread = threading.Thread(
            target=self._loop, daemon=True, name="ClapWakeThread"
        )
        self._thread.start()
        self._logger("Clap wake: listening for double clap.")
        return True

    def stop(self) -> None:
        self._running = False
        self._ready = False
        try:
            self._queue.put_nowait(None)
        except Exception:
            pass
        self.reset()

    def reset(self) -> None:
        """Reset transient clap state without clearing the noise floor baseline."""
        self._clap_count = 0
        self._first_clap_at = 0.0
        self._last_clap_at = -10.0
        self._loud_run = 0
        self._remainder = None
        self._drain()

    @property
    def ready(self) -> bool:
        return self._ready

    def feed(self, frame_int16) -> None:
        """Called from the mic callback (real-time thread). Non-blocking."""
        if not self._running:
            return
        try:
            data = (
                frame_int16[:, 0].copy()
                if getattr(frame_int16, "ndim", 1) > 1
                else frame_int16.copy()
            )
            self._queue.put_nowait((self._clock(), data))
        except queue.Full:
            pass
        except Exception:
            pass

    def process_chunk(self, frame_int16, timestamp: float | None = None) -> bool:
        """Analyze one PCM chunk synchronously. Returns True if double clap detected."""
        import numpy as np

        if frame_int16 is None or len(frame_int16) == 0:
            return False

        samples = np.asarray(frame_int16, dtype=np.float32)
        if samples.ndim > 1:
            samples = samples[:, 0]
        samples = samples / 32768.0

        if self._remainder is not None and len(self._remainder) > 0:
            samples = np.concatenate((self._remainder, samples))
            self._remainder = None

        n_full = (len(samples) // self._sub_samples) * self._sub_samples
        if n_full < len(samples):
            self._remainder = samples[n_full:]
        if n_full == 0:
            return False

        base_t = self._clock() if timestamp is None else float(timestamp)
        sub_dt = self._sub_samples / float(self._samplerate)
        triggered = False

        for idx, offset in enumerate(range(0, n_full, self._sub_samples)):
            win = samples[offset : offset + self._sub_samples]
            now = base_t + idx * sub_dt

            rms = float(np.sqrt(np.mean(win * win)))
            peak = float(np.max(np.abs(win)))
            crest = peak / max(rms, 1e-6)

            rms_thresh = max(0.045, self._noise_floor * 3.2)
            peak_thresh = max(0.18, self._noise_floor * 5.0)

            if self._clap_count == 1 and (now - self._first_clap_at) > _MAX_CLAP_GAP_S:
                self._clap_count = 0

            if rms > rms_thresh * 0.75:
                self._loud_run += 1
            else:
                self._loud_run = 0
                if (now - self._last_clap_at) > 0.10:
                    self._noise_floor = min(
                        0.08, max(0.005, self._noise_floor * 0.97 + rms * 0.03)
                    )

            is_sharp_impulse = (
                rms > rms_thresh
                and peak > peak_thresh
                and crest >= 2.1
                and self._loud_run <= _MAX_LOUD_SUBWINDOWS
            )
            if not is_sharp_impulse:
                continue

            if now < self._cooldown_until:
                continue

            if (now - self._last_clap_at) < _MIN_CLAP_GAP_S:
                continue

            if self._clap_count == 1 and (now - self._first_clap_at) <= _MAX_CLAP_GAP_S:
                self._clap_count = 0
                self._first_clap_at = 0.0
                self._last_clap_at = now
                self._cooldown_until = now + _WAKE_COOLDOWN_S
                triggered = True
                break

            self._clap_count = 1
            self._first_clap_at = now
            self._last_clap_at = now

        return triggered

    def _loop(self) -> None:
        while self._running:
            try:
                item = self._queue.get()
                if item is None or not self._running:
                    break
                ts, frame = item
                if self.process_chunk(frame, timestamp=ts):
                    self._drain()
                    try:
                        self._on_detect()
                    except Exception as e:
                        self._logger(f"Clap wake: on_detect error — {e}")
            except Exception as e:
                self._logger(f"Clap wake: analysis error — {e}")

    def _drain(self) -> None:
        try:
            while True:
                self._queue.get_nowait()
        except Exception:
            pass
