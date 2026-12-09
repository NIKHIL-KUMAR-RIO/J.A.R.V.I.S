"""
Local wake-word detection for JARVIS ("Hey Jarvis").

Design goals:
  • ZERO cost when the feature is off — openwakeword is imported ONLY inside
    start()/install helpers, never at module load. If the user never enables
    wake word, none of this touches the app.
  • ZERO latency on the audio path — the microphone callback only ever does a
    cheap, non-blocking queue push (feed()); the actual model inference runs in
    this module's own background thread, so the real-time audio thread and the
    Gemini stream are never slowed.
  • Fully local & offline — audio fed here never leaves the machine; there is no
    network call except the one-time model download the user triggers from the UI.

openwakeword ships small ONNX models (a few MB each) and runs comfortably on a
CPU. The pretrained wake phrase used here is "Hey Jarvis".
"""
from __future__ import annotations

import queue
import subprocess
import sys
import threading
from pathlib import Path
from typing import Callable

# Pretrained openwakeword model that listens for "Hey Jarvis".
WAKE_MODEL = "hey_jarvis"
# Score in [0,1]; above this counts as a detection. Tunable per environment.
DEFAULT_THRESHOLD = 0.5
# Mic frames arrive at 16 kHz int16; this is just the detector's input rate.
SAMPLE_RATE = 16000


def is_installed() -> bool:
    """True if the openwakeword package is importable (no model check)."""
    try:
        import importlib.util
        return importlib.util.find_spec("openwakeword") is not None
    except Exception:
        return False


_START_LOCK = threading.Lock()


def is_ready() -> bool:
    """True if openwakeword is installed AND its model files are present on disk.

    This is a cheap, DETERMINISTIC file-existence check using find_spec without
    importing openwakeword — avoiding slow model loading and multi-threaded
    circular import collisions at application startup. Never raises.
    """
    if not is_installed():
        return False
    try:
        import importlib.util
        spec = importlib.util.find_spec("openwakeword")
        if spec is None or not spec.origin:
            return False
        models_dir = Path(spec.origin).resolve().parent / "resources" / "models"
        if not models_dir.is_dir():
            return False
        def _valid(pattern: str) -> bool:
            return any(p.is_file() and p.stat().st_size > 50_000 for p in models_dir.glob(pattern))

        has_wake = _valid(f"{WAKE_MODEL}*.onnx") or _valid(f"{WAKE_MODEL}*.tflite")
        has_mel  = _valid("melspectrogram*.onnx") or _valid("melspectrogram*.tflite")
        has_emb  = _valid("embedding_model*.onnx") or _valid("embedding_model*.tflite")
        return bool(has_wake and has_mel and has_emb)
    except Exception:
        return False


def install_and_download(logger: Callable[[str], None] = print,
                         notify: Callable[[str], None] | None = None) -> tuple[bool, str]:
    """
    One-click setup for the UI button: pip-install openwakeword if missing, then
    download the wake model. Returns (ok, message). Never raises — every failure
    is reported through the returned message and the logger.
    """
    import io

    _tell = notify or (lambda _msg: None)

    class _SafeNull:
        encoding = "utf-8"
        def write(self, data): return len(data) if data else 0
        def writelines(self, lines): pass
        def flush(self): pass
        def isatty(self): return False

    try:
        if not is_installed():
            if getattr(sys, "frozen", False):
                return False, "openwakeword is not bundled in this build."
            logger("Wake word: installing openwakeword (one-time)…")
            _tell("Wake word: installing openwakeword (one-time)…")
            r = subprocess.run(
                [sys.executable, "-m", "pip", "install", "openwakeword"],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
            )
            if r.returncode != 0:
                tail = (r.stderr or r.stdout or "").strip().splitlines()[-1:] or [""]
                return False, f"pip install failed: {tail[0][:160]}"

        # Download the pretrained melspectrogram/embedding + wake models.
        logger("Wake word: downloading models…")
        _tell("Wake word: downloading models…")

        orig_stdout, orig_stderr = sys.stdout, sys.stderr
        if sys.stdout is None:
            sys.stdout = _SafeNull()
        if sys.stderr is None:
            sys.stderr = _SafeNull()

        try:
            import openwakeword.utils as _u
            orig_tqdm = getattr(_u, "tqdm", None)

            def _ui_tqdm(*args, **kwargs):
                desc = str(kwargs.get("desc") or "model").strip()
                total = int(kwargs.get("total") or 0)
                # Force tqdm to write to a valid in-memory stream so console-less
                # builds (sys.stderr is None) never crash with NoneType.write.
                kwargs["file"] = io.StringIO()
                kwargs.setdefault("disable", False)
                if desc:
                    logger(f"Wake word: downloading {desc}…")

                bar = orig_tqdm(*args, **kwargs) if orig_tqdm else None
                if bar is None:
                    class _DummyBar:
                        def update(self, n=1): pass
                        def close(self): pass
                    return _DummyBar()

                orig_update = bar.update
                orig_close = bar.close
                state = {"half": False, "n": 0}

                def _update(n=1):
                    state["n"] += n
                    if total > 0 and not state["half"] and state["n"] >= total * 0.5:
                        state["half"] = True
                        pct = min(99, int(state["n"] * 100 / total))
                        logger(f"Wake word: {desc} ({pct}%)…")
                    return orig_update(n)

                def _close():
                    try:
                        return orig_close()
                    finally:
                        if desc:
                            logger(f"Wake word: downloaded {desc}.")

                bar.update = _update
                bar.close = _close
                return bar

            if orig_tqdm is not None:
                _u.tqdm = _ui_tqdm
            try:
                try:
                    _u.download_models([WAKE_MODEL])
                except TypeError:
                    _u.download_models()   # older signature downloads the default set
            finally:
                if orig_tqdm is not None:
                    _u.tqdm = orig_tqdm
        except Exception as e:
            return False, f"model download failed: {e}"
        finally:
            sys.stdout = orig_stdout
            sys.stderr = orig_stderr

        if not is_ready():
            return False, "installed, but the wake model could not be loaded."
        logger("Wake word: ready.")
        return True, "Wake word installed and ready."
    except Exception as e:
        return False, f"setup error: {e}"


class WakeWordDetector:
    """
    Runs the wake model in a dedicated thread. The mic thread calls feed() with
    raw int16 frames; detections invoke on_detect() (called from this thread —
    the callback must marshal to whatever loop/UI it needs).
    """

    def __init__(self, on_detect: Callable[[], None],
                 threshold: float = DEFAULT_THRESHOLD,
                 logger: Callable[[str], None] = print,
                 notify: Callable[[str], None] | None = None):
        self._on_detect = on_detect
        self._threshold = threshold
        self._logger    = logger
        # See PluginRegistry: `logger` is the console and gets everything,
        # `notify` is the activity log and gets only what the user must act on.
        self._notify    = notify or (lambda _msg: None)
        self._queue: queue.Queue = queue.Queue(maxsize=50)
        self._thread: threading.Thread | None = None
        self._running = False
        self._model = None
        self._ready = False

    def start(self) -> bool:
        """Load the model and spawn the inference thread. Returns True on success.
        Safe to call again — a no-op if already running. Never raises."""
        with _START_LOCK:
            if self._running:
                return True
            try:
                import openwakeword
                from openwakeword.model import Model
                self._model = Model(wakeword_models=[WAKE_MODEL], inference_framework="onnx")
            except Exception as e:
                self._logger(f"Wake word: could not load model — {e}")
                self._notify(f"Wake word unavailable ({e}) — use the WAKE NOW button.")
                self._model = None
                return False
            self._running = True
            self._ready = True
            self._thread = threading.Thread(target=self._loop, daemon=True, name="WakeWordThread")
            self._thread.start()
            self._logger("Wake word: listening for 'Hey Jarvis'.")
            return True

    def stop(self) -> None:
        self._running = False
        # unblock the thread if it's waiting on the queue
        try:
            self._queue.put_nowait(None)
        except Exception:
            pass
        self._model = None
        self._ready = False

    @property
    def ready(self) -> bool:
        return self._ready

    def feed(self, frame_int16) -> None:
        """Called from the mic callback (real-time thread). Must stay cheap and
        never block — the frame is copied and dropped if the queue is backed up."""
        if not self._running:
            return
        try:
            # frame_int16 is a numpy int16 array (possibly 2-D mono) — flatten to 1-D
            data = frame_int16[:, 0].copy() if getattr(frame_int16, "ndim", 1) > 1 else frame_int16.copy()
            self._queue.put_nowait(data)
        except queue.Full:
            pass
        except Exception:
            pass

    def _loop(self) -> None:
        import numpy as np
        while self._running:
            try:
                frame = self._queue.get()
                if frame is None or not self._running:
                    break
                scores = self._model.predict(np.asarray(frame, dtype=np.int16))
                score = 0.0
                if isinstance(scores, dict):
                    # match the jarvis model regardless of exact key suffix
                    for k, v in scores.items():
                        if "jarvis" in k.lower():
                            score = max(score, float(v))
                    if score == 0.0 and scores:
                        score = max(float(v) for v in scores.values())
                if score >= self._threshold:
                    # drain any backlog so we don't double-fire on the same utterance
                    self._drain()
                    try:
                        self._on_detect()
                    except Exception as e:
                        self._logger(f"Wake word: on_detect error — {e}")
            except Exception as e:
                self._logger(f"Wake word: inference error — {e}")

    def _drain(self) -> None:
        try:
            while True:
                self._queue.get_nowait()
        except Exception:
            pass
