"""
test_silero_vad.py — Comprehensive unit tests for Silero Neural VAD engine and plugin.
"""

import time
import unittest
import numpy as np
from pathlib import Path

from core.silero_vad import (
    SileroVAD,
    get_global_vad,
    is_available,
    DEFAULT_THRESHOLD,
    DEFAULT_SILENCE_TIMEOUT_MS,
    SAMPLE_RATE,
    WINDOW_SIZE,
)
from plugins import silero_vad as silero_plugin
from memory.config_manager import (
    get_vad_enabled,
    save_vad_enabled,
    get_vad_threshold,
    save_vad_threshold,
)


class MockPlayer:
    """Mock JarvisUI player object following AGENTS.md."""
    def __init__(self):
        self.logs = []
        self.contents = []

    def write_log(self, text: str):
        self.logs.append(text)

    def show_content(self, title: str, text: str):
        self.contents.append((title, text))


class TestSileroVAD(unittest.TestCase):

    def setUp(self):
        self.player = MockPlayer()
        self.orig_enabled = get_vad_enabled()
        self.orig_threshold = get_vad_threshold()

    def tearDown(self):
        save_vad_enabled(self.orig_enabled)
        save_vad_threshold(self.orig_threshold)

    def test_01_model_availability(self):
        """Verify ONNX model exists and engine reports available."""
        self.assertTrue(is_available(), "Silero VAD ONNX model should be installed.")

    def test_02_silence_and_noise_rejection(self):
        """Verify pure silence / flat noise yields low speech probability."""
        vad = SileroVAD(threshold=0.5)
        # 1024 samples of zero PCM (silence)
        silence_chunk = np.zeros(1024, dtype=np.int16)
        res = vad.process_chunk(silence_chunk)

        self.assertIn("prob", res)
        self.assertIn("is_speech", res)
        self.assertIn("speech_active", res)
        self.assertIn("turn_complete", res)

        self.assertFalse(res["is_speech"], "Silence should not be classified as speech.")
        self.assertFalse(res["speech_active"], "Silence should not trigger active speech.")
        self.assertLess(res["prob"], 0.1, "Silence probability should be near 0.0.")

    def test_03_2d_and_bytes_input_handling(self):
        """Verify process_chunk accepts 2D (frames, 1) and raw bytes."""
        vad = SileroVAD(threshold=0.5)
        
        # Test (1024, 1) 2D array from sounddevice
        arr_2d = np.zeros((1024, 1), dtype=np.int16)
        res_2d = vad.process_chunk(arr_2d)
        self.assertIsInstance(res_2d["prob"], float)

        # Test raw PCM bytes
        pcm_bytes = bytes(1024 * 2)
        res_bytes = vad.process_chunk(pcm_bytes)
        self.assertIsInstance(res_bytes["prob"], float)

    def test_04_turn_completion_timing(self):
        """Verify turn_complete flag triggers after silence elapsed."""
        vad = SileroVAD(threshold=0.4, silence_timeout_ms=160)
        now = time.monotonic()

        # Simulate speech active manually
        vad._speech_active = True
        vad._last_speech_time = now - 0.20  # 200ms ago (> 160ms timeout)

        silence = np.zeros(512, dtype=np.int16)
        res = vad.process_chunk(silence)
        self.assertTrue(res["turn_complete"], "Should trigger turn_complete after silence timeout.")
        self.assertFalse(res["speech_active"], "speech_active should reset to False.")

        # Next chunk should NOT trigger turn_complete again
        res2 = vad.process_chunk(silence)
        self.assertFalse(res2["turn_complete"], "turn_complete should be a single-frame pulse.")

    def test_05_reset_clears_state(self):
        """Verify reset() clears internal state and buffers."""
        vad = SileroVAD()
        vad._speech_active = True
        vad._consecutive_speech = 5
        vad._last_prob = 0.95
        vad._buffer = np.ones(256, dtype=np.float32)
        vad._context = np.ones((1, 64), dtype=np.float32)

        vad.reset()
        self.assertFalse(vad._speech_active)
        self.assertEqual(vad._consecutive_speech, 0)
        self.assertEqual(vad._last_prob, 0.0)
        self.assertEqual(len(vad._buffer), 0)
        self.assertTrue(np.all(vad._context == 0.0))

    def test_05b_speech_detection_with_v5_context(self):
        """Verify Silero VAD v5 detects real 16kHz speech (context window regression test)."""
        try:
            from providers.tts_piper import PiperTTS
            from providers import audio as prov_audio
        except Exception as e:
            self.skipTest(f"Piper TTS unavailable: {e}")

        tts = PiperTTS({"voice": "en_GB-alan-medium"})
        model = tts._load("en_GB-alan-medium")
        sr = int(model.config.sample_rate)
        pcm = tts._synth(model, "Hello Jarvis, what is the weather today?")
        pcm16 = prov_audio.resample(pcm, sr, SAMPLE_RATE)

        vad = SileroVAD(threshold=0.5)
        max_prob = 0.0
        speech_hits = 0
        for i in range(0, len(pcm16), 2048):
            res = vad.process_chunk(pcm16[i:i + 2048])
            max_prob = max(max_prob, res["prob"])
            if res["is_speech"]:
                speech_hits += 1

        self.assertGreater(max_prob, 0.85, f"Expected high speech prob with v5 context, got {max_prob}")
        self.assertGreater(speech_hits, 3, f"Expected multiple speech frames, got {speech_hits}")

    def test_06_plugin_status(self):
        """Verify plugin status action."""
        resp = silero_plugin.run({"action": "status"}, player=self.player)
        self.assertIsInstance(resp, str)
        self.assertIn("Silero neural voice detection", resp)
        self.assertTrue(len(self.player.contents) > 0)
        self.assertTrue(len(self.player.logs) > 0)

    def test_07_plugin_enable_disable(self):
        """Verify plugin enable and disable actions."""
        # Enable
        resp_en = silero_plugin.run({"action": "enable"}, player=self.player)
        self.assertIn("enabled", resp_en)
        self.assertTrue(get_vad_enabled())

        # Disable
        resp_dis = silero_plugin.run({"action": "disable"}, player=self.player)
        self.assertIn("disabled", resp_dis)
        self.assertFalse(get_vad_enabled())

    def test_08_plugin_tune_sensitivity(self):
        """Verify plugin sensitivity tuning."""
        resp = silero_plugin.run({"action": "tune", "threshold": 0.65}, player=self.player)
        self.assertIn("0.65", resp)
        self.assertAlmostEqual(get_vad_threshold(), 0.65, places=2)


if __name__ == "__main__":
    unittest.main()
