"""
enroll_my_face.py — Live Interactive Biometric Face Enrollment for JARVIS.

Run this script directly:
    python enroll_my_face.py

A camera window will open showing real-time face detection.
Align your face in the center and press SPACE to capture each sample.
Once 3 samples are collected, your biometric profile will be saved.
"""

import datetime
import json
import os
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
    print("  J.A.R.V.I.S — BIOMETRIC FACE ENROLLMENT")
    print("=" * 72)

    # Prompt user for their name or title (defaulting to configured user_name or 'User')
    try:
        from memory.config_manager import get_user_name
        default_name = str(get_user_name() or "").strip() or "User"
    except Exception:
        default_name = "User"
    user_name = input(f"\nEnter your identity name (default: {default_name}): ").strip() or default_name
    print(f"  Biometric Identity: {user_name}")

    print(f"\n[1/3] Initializing local neural models (YuNet + SFace)...")
    try:
        detector, recognizer = fe._get_models()
        print("  ✓ Neural models loaded successfully.")
    except Exception as e:
        print(f"  ❌ Failed to load models: {e}")
        return

    print(f"\n[2/3] Opening webcam...")
    cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    if not cap.isOpened():
        cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("  ❌ Could not open webcam. Make sure your camera is connected.")
        return

    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

    window_name = "JARVIS // Biometric Face Enrollment (Press SPACE to Capture, Q to Quit)"
    cv2.namedWindow(window_name, cv2.WINDOW_AUTOSIZE)

    samples_needed = 3
    collected_embeddings = []
    flash_frames = 0

    print("\n[3/3] Live Camera Feed Active!")
    print("  👉 Look directly at your camera.")
    print("  👉 Press [SPACEBAR] to capture a face sample (need 3 clean samples).")
    print("  👉 Press [Q] or [ESC] to cancel anytime.\n")

    while len(collected_embeddings) < samples_needed:
        ret, frame = cap.read()
        if not ret or frame is None:
            time.sleep(0.02)
            continue

        h, w = frame.shape[:2]
        detector.setInputSize((w, h))

        # Run face detection
        faces = detector.detect(frame)
        face_detected = faces[1] is not None and len(faces[1]) > 0

        display_frame = frame.copy()

        # HUD Overlay: Draw face box & landmarks
        if face_detected:
            # Sort by confidence
            best_face = sorted(faces[1], key=lambda f: f[-1], reverse=True)[0]
            score = best_face[-1]

            if score >= 0.65:
                bx, by, bw, bh = map(int, best_face[:4])
                # Draw neon cyan box
                cv2.rectangle(display_frame, (bx, by), (bx + bw, by + bh), (255, 220, 0), 2)

                # Draw landmark points (eyes, nose, mouth corners)
                landmarks = best_face[4:14].reshape((5, 2)).astype(int)
                for lx, ly in landmarks:
                    cv2.circle(display_frame, (lx, ly), 3, (0, 255, 128), -1)

                label = f"FACE DETECTED ({int(score * 100)}%)"
                cv2.putText(display_frame, label, (bx, max(20, by - 10)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 220, 0), 2)
            else:
                cv2.putText(display_frame, "LOW CONFIDENCE — MOVE CLOSER", (20, 30),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 165, 255), 2)
        else:
            cv2.putText(display_frame, "SEARCHING FOR FACE...", (20, 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)

        # Draw UI Status Banner
        banner_text = f"Subject: {user_name} | Progress: {len(collected_embeddings)}/{samples_needed} Samples"
        cv2.rectangle(display_frame, (0, h - 45), (w, h), (15, 15, 20), -1)
        cv2.putText(display_frame, banner_text, (15, h - 22),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 1)

        instr_text = "Press [SPACEBAR] to Capture Sample | [Q] to Quit"
        cv2.putText(display_frame, instr_text, (15, h - 8),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.42, (180, 180, 180), 1)

        # White screen flash effect on capture
        if flash_frames > 0:
            display_frame = cv2.addWeighted(display_frame, 0.5, np.full_like(display_frame, 255), 0.5, 0)
            flash_frames -= 1

        cv2.imshow(window_name, display_frame)
        key = cv2.waitKey(1) & 0xFF

        if key in (27, ord('q'), ord('Q')):
            print("  ⚠️ Enrollment canceled by user.")
            cap.release()
            cv2.destroyAllWindows()
            return

        elif key == 32:  # SPACEBAR
            if face_detected and best_face[-1] >= 0.65:
                aligned = recognizer.alignCrop(frame, best_face)
                emb = recognizer.feature(aligned)
                collected_embeddings.append(np.asarray(emb, dtype=np.float32).flatten())
                flash_frames = 4
                print(f"  📸 Captured sample {len(collected_embeddings)} of {samples_needed}!")
            else:
                print("  ⚠️ No clear face detected in frame. Please align your face and try again.")

    cap.release()
    cv2.destroyAllWindows()

    # Process and save biometric profile
    print("\n  ⚙️ Averaging and normalizing biometric embeddings...")
    mean_embedding = np.mean(collected_embeddings, axis=0)
    norm = np.linalg.norm(mean_embedding)
    if norm > 0:
        mean_embedding = mean_embedding / norm

    data = fe._load_profiles_data()
    profiles = data.setdefault("profiles", {})
    profiles[user_name.lower()] = {
        "display_name": user_name,
        "enrolled_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "samples_count": len(collected_embeddings),
        "embedding": mean_embedding.tolist(),
    }
    fe._save_profiles_data(data)

    print("\n" + "=" * 72)
    print(f"  🎉 SUCCESS: Biometric profile for '{user_name}' successfully enrolled!")
    print(f"  Saved in: memory/face_profiles.json")
    print("=" * 72)
    print("\nYou can now test it anytime by saying to JARVIS:")
    print("  • 'Who is at the desk?'")
    print("  • 'Verify my identity'")
    print("  • 'Start presence guard'")


if __name__ == "__main__":
    main()
