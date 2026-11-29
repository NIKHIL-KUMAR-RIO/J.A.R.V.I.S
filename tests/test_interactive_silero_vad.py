"""
test_interactive_silero_vad.py — Real-time interactive test for Silero Neural VAD.

Runs local microphone stream at 16kHz and displays:
- Speech Probability (0.0 to 1.0)
- Human Voice vs Ambient Noise / Typing discrimination
- Sub-300ms Turn Completion triggering
"""

import sys
import time
import numpy as np

try:
    import sounddevice as sd
except ImportError:
    print("sounddevice not installed.")
    sys.exit(1)

from core.silero_vad import get_global_vad, is_available

def main():
    if not is_available():
        print("❌ Silero VAD ONNX model not found in models/silero_vad.onnx.")
        return

    vad = get_global_vad()
    print("=" * 65)
    print("🎙️ JARVIS SILERO NEURAL VAD — LIVE MICROPHONE TEST")
    print("=" * 65)
    print("Try speaking normally, whispering, clicking your mouse, typing on")
    print("your keyboard, or clapping. Notice how noise is rejected while your")
    print("voice immediately triggers [SPEECH ACTIVE]!")
    print("Press Ctrl+C to stop.\n")

    sample_rate = 16000
    chunk_size = 1024

    def callback(indata, frames, time_info, status):
        res = vad.process_chunk(indata)
        prob = res["prob"]
        active = res["speech_active"]
        turn = res["turn_complete"]

        bars = int(prob * 30)
        bar_str = "█" * bars + "-" * (30 - bars)

        status_str = "🗣️ SPEECH ACTIVE" if active else "🤫 SILENCE / NOISE"
        if turn:
            status_str = "⚡ TURN COMPLETE (Speech Ended)"

        sys.stdout.write(f"\r[{bar_str}] Prob: {prob*100:5.1f}% | {status_str:<32}")
        sys.stdout.flush()

    try:
        with sd.InputStream(samplerate=sample_rate, channels=1, dtype="int16",
                            blocksize=chunk_size, callback=callback):
            while True:
                time.sleep(0.1)
    except KeyboardInterrupt:
        print("\n\n✅ Live VAD test finished.")

if __name__ == "__main__":
    main()
