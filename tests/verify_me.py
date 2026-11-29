"""
verify_me.py — Live Biometric Verification Test for JARVIS.

Run this script:
    python verify_me.py

A live camera window will open:
- Detects your face in real-time
- Computes your 128-d biometric embedding
- Matches against your enrolled profile (Nikhil)
- Displays match confidence percentage (e.g. 96%) and authentication status
- Press [Q] or [ESC] to exit anytime.
"""

import sys
import time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import core.face_engine as fe


def main():
    print("=" * 72)
    print("  J.A.R.V.I.S — LIVE BIOMETRIC VERIFICATION TEST")
    print("=" * 72)

    profiles_data = fe._load_profiles_data()
    profiles = profiles_data.get("profiles", {})
    if not profiles:
        print("❌ No biometric profiles found in memory/face_profiles.json.")
        print("Please run 'python enroll_my_face.py' first.")
        return

    print(f"Enrolled profiles loaded: {', '.join(profiles.keys())}")

    try:
        detector, recognizer = fe._get_models()
    except Exception as e:
        print(f"❌ Failed to load neural models: {e}")
        return

    cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    if not cap.isOpened():
        cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("❌ Could not access webcam.")
        return

    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

    window_name = "JARVIS // Live Biometric Verification (Press Q to Exit)"
    cv2.namedWindow(window_name, cv2.WINDOW_AUTOSIZE)

    threshold = profiles_data.get("settings", {}).get("confidence_threshold", 0.38)
    print("\nStarting live verification. Look at the camera window...")
    print("Press [Q] or [ESC] to exit.\n")

    while True:
        ret, frame = cap.read()
        if not ret or frame is None:
            time.sleep(0.02)
            continue

        h, w = frame.shape[:2]
        detector.setInputSize((w, h))

        faces = detector.detect(frame)
        face_detected = faces[1] is not None and len(faces[1]) > 0

        display_frame = frame.copy()

        if face_detected:
            best_face = sorted(faces[1], key=lambda f: f[-1], reverse=True)[0]
            det_score = best_face[-1]

            if det_score >= 0.60:
                bx, by, bw, bh = map(int, best_face[:4])

                # Extract embedding
                aligned = recognizer.alignCrop(frame, best_face)
                live_emb = np.asarray(recognizer.feature(aligned), dtype=np.float32).flatten()

                # Match against enrolled profiles
                best_name = ""
                best_sim = -1.0
                for pid, pdata in profiles.items():
                    stored_emb = np.array(pdata.get("embedding", []), dtype=np.float32)
                    if stored_emb.size == 0:
                        continue
                    sim = fe.compare_embeddings(live_emb, stored_emb)
                    if sim > best_sim:
                        best_sim = sim
                        best_name = pdata.get("display_name", "Nikhil")

                is_authenticated = (best_sim >= threshold)
                match_pct = int(min(1.0, max(0.0, (best_sim - 0.20) / 0.55)) * 100) if is_authenticated else int(max(0, best_sim * 100))

                # Color: Green if matched, Red if unknown
                box_color = (0, 255, 128) if is_authenticated else (0, 80, 255)
                cv2.rectangle(display_frame, (bx, by), (bx + bw, by + bh), box_color, 2)

                # Draw 5 landmarks
                landmarks = best_face[4:14].reshape((5, 2)).astype(int)
                for lx, ly in landmarks:
                    cv2.circle(display_frame, (lx, ly), 3, (0, 255, 255), -1)

                if is_authenticated:
                    status_text = f"ACCESS GRANTED: {best_name.upper()} ({match_pct}%)"
                    salutation_text = "STATUS: RECOGNIZED // SIR"
                else:
                    status_text = f"UNKNOWN INDIVIDUAL ({match_pct}%)"
                    salutation_text = "STATUS: ACCESS DENIED"

                cv2.putText(display_frame, status_text, (bx, max(24, by - 12)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.55, box_color, 2)
                cv2.putText(display_frame, salutation_text, (bx, by + bh + 22),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.48, box_color, 1)

            else:
                cv2.putText(display_frame, "LOW DETECTION CONFIDENCE", (20, 30),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 165, 255), 2)
        else:
            cv2.putText(display_frame, "SEARCHING FOR FACE...", (20, 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (120, 120, 120), 2)

        # Footer banner
        cv2.rectangle(display_frame, (0, h - 35), (w, h), (15, 15, 20), -1)
        cv2.putText(display_frame, "J.A.R.V.I.S Neural Biometric Scanner | SFace 128-d | Press Q to Exit",
                    (15, h - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (200, 200, 200), 1)

        cv2.imshow(window_name, display_frame)
        key = cv2.waitKey(1) & 0xFF
        if key in (27, ord('q'), ord('Q')):
            break

    cap.release()
    cv2.destroyAllWindows()
    print("Verification test finished.")


if __name__ == "__main__":
    main()
