"""Unit tests for core/clap_wake.py double-clap wake detection and UI hooks."""
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from core.clap_wake import ClapWakeDetector, SAMPLE_RATE


def _make_silence(seconds: float) -> np.ndarray:
    n = int(SAMPLE_RATE * seconds)
    rng = np.random.default_rng(42)
    # Mild room noise (~0.005 RMS)
    return (rng.normal(0.0, 0.005, size=n) * 32767.0).astype(np.int16)


def _make_clap(amplitude: float = 0.75) -> np.ndarray:
    # Sharp 35 ms transient burst with fast exponential decay (characteristic hand clap)
    n = int(SAMPLE_RATE * 0.035)
    t = np.arange(n, dtype=np.float32) / SAMPLE_RATE
    rng = np.random.default_rng(7)
    noise = rng.normal(0.0, 1.0, size=n).astype(np.float32)
    env = np.exp(-t / 0.006)
    wave = np.clip(noise * env * amplitude, -1.0, 1.0)
    # Ensure a crisp spike at the front
    wave[0:4] = amplitude
    return (wave * 32767.0).astype(np.int16)


def _feed_stream(det: ClapWakeDetector, audio: np.ndarray, block: int = 512) -> int:
    hits = 0
    t = 0.0
    dt = block / float(SAMPLE_RATE)
    for i in range(0, len(audio), block):
        chunk = audio[i : i + block]
        if det.process_chunk(chunk, timestamp=t):
            hits += 1
        t += dt
    return hits


def test_double_clap_triggers_once():
    det = ClapWakeDetector(on_detect=lambda: None)
    stream = np.concatenate([
        _make_silence(0.25),
        _make_clap(0.75),
        _make_silence(0.32),
        _make_clap(0.70),
        _make_silence(0.30),
    ])
    hits = _feed_stream(det, stream)
    assert hits == 1, f"Expected 1 double-clap trigger, got {hits}"
    print("✓ Double clap detected cleanly (1 trigger).")


def test_single_clap_does_not_trigger():
    det = ClapWakeDetector(on_detect=lambda: None)
    stream = np.concatenate([
        _make_silence(0.25),
        _make_clap(0.80),
        _make_silence(1.30),
    ])
    hits = _feed_stream(det, stream)
    assert hits == 0, f"Single clap must not trigger, got {hits}"
    print("✓ Single clap ignored cleanly.")


def test_sustained_speech_or_tone_does_not_trigger():
    det = ClapWakeDetector(on_detect=lambda: None)
    # 0.5s continuous speech-like modulated tone (low crest factor, long duration)
    n = int(SAMPLE_RATE * 0.5)
    t = np.arange(n, dtype=np.float32) / SAMPLE_RATE
    tone = (0.35 * np.sin(2 * math.pi * 240 * t) * 32767.0).astype(np.int16)
    stream = np.concatenate([
        _make_silence(0.2),
        tone,
        _make_silence(0.3),
        tone,
        _make_silence(0.2),
    ])
    hits = _feed_stream(det, stream)
    assert hits == 0, f"Sustained tone/speech must not trigger, got {hits}"
    print("✓ Sustained speech/tone rejected cleanly.")


def test_too_far_apart_claps_do_not_trigger():
    det = ClapWakeDetector(on_detect=lambda: None)
    stream = np.concatenate([
        _make_silence(0.2),
        _make_clap(0.75),
        _make_silence(1.2),  # > 950ms window
        _make_clap(0.75),
        _make_silence(0.2),
    ])
    hits = _feed_stream(det, stream)
    assert hits == 0, f"Claps 1.2s apart should not trigger, got {hits}"
    print("✓ Slow/unrelated claps outside window ignored.")


def test_background_thread_feed():
    import threading
    ev = threading.Event()
    det = ClapWakeDetector(on_detect=ev.set)
    assert det.start()
    try:
        import time
        det.feed(_make_silence(0.1))
        det.feed(_make_clap(0.8))
        time.sleep(0.28)
        det.feed(_make_clap(0.8))
        assert ev.wait(timeout=1.5), "Background thread did not fire on_detect for double clap"
        print("✓ Background thread non-blocking feed() triggered on_detect.")
    finally:
        det.stop()


def test_ui_button_present():
    from PyQt6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication(sys.argv)
    from gui.window import MainWindow
    # Do not show window; just verify _clap_btn exists and toggles cleanly
    win = MainWindow("face.png")
    try:
        assert hasattr(win, "_clap_btn"), "Missing _clap_btn in Controls drawer"
        txt = win._clap_btn.text()
        assert "CLAP WAKE" in txt, f"Unexpected button text: {txt}"
        print(f"✓ Controls drawer button verified: '{txt}'")
    finally:
        win.close()


if __name__ == "__main__":
    test_double_clap_triggers_once()
    test_single_clap_does_not_trigger()
    test_sustained_speech_or_tone_does_not_trigger()
    test_too_far_apart_claps_do_not_trigger()
    test_background_thread_feed()
    test_ui_button_present()
    print("\nALL CLAP WAKE TESTS PASSED!")
