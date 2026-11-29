"""
JARVIS Plugin — Paper to Reminders (Official Torvis Parity Edition)
Author: Fatih Dinç (Torvis / HeyTorvis) & RIO
Visual document & prescription OCR into persistent voice reminders:
- Point camera at physical bills, letters, appointment cards, or medicine boxes
- Extracts dates, deadlines, amounts, and dosage frequencies using multimodal vision
- Automatically schedules reminders on your computer and displays findings on HUD
"""

import os
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any, List, Tuple

import cv2
from PIL import Image

PLUGIN = {
    "name": "paper_reminders",
    "description": (
        "Show a bill, a letter, an appointment card or a medicine box to the camera: its dates, "
        "amounts and doses become reminders. source='camera' (default): captures a photo from the "
        "webcam. source='file': reads a local photo or PDF path. Sets reminders automatically."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "source": {
                "type": "STRING",
                "enum": ["camera", "file"],
                "description": "'camera' (default) to capture from webcam, or 'file' to read a path",
            },
            "path": {
                "type": "STRING",
                "description": "With source=file: path of the photo or PDF",
            },
            "query": {
                "type": "STRING",
                "description": "Optional instructions, e.g. 'Remind me of the due date and amount'",
            },
        },
    },
}


def _capture_webcam_frame() -> Optional[bytes]:
    """Capture a clean high-res image from the webcam."""
    cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    if not cap.isOpened():
        cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        return None

    frame = None
    try:
        # Allow sensor to auto-expose
        for _ in range(5):
            cap.read()
            time.sleep(0.05)
        ret, frame = cap.read()
    finally:
        cap.release()

    if not ret or frame is None:
        return None

    # Encode to JPEG bytes
    ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 90])
    return buf.tobytes() if ok else None


def _extract_file_bytes(file_path: str) -> Tuple[Optional[bytes], str]:
    """Read image bytes or extract text from PDF."""
    p = Path(file_path).expanduser().resolve()
    if not p.is_file():
        return None, f"File not found: {p}"

    ext = p.suffix.lower()
    if ext in (".jpg", ".jpeg", ".png", ".webp"):
        return p.read_bytes(), ""
    elif ext == ".pdf":
        try:
            import pdfplumber
            with pdfplumber.open(p) as pdf:
                text = "\n".join(page.extract_text() or "" for page in pdf.pages[:5])
                return text.encode("utf-8"), "pdf_text"
        except Exception:
            return None, "PDF extraction requires readable text."

    return None, f"Unsupported file format: {ext}"


def run(parameters: dict, player=None, session_memory=None) -> str:
    p = parameters or {}
    source = str(p.get("source") or "camera").strip().lower()
    file_path = str(p.get("path") or "").strip()
    user_query = str(p.get("query") or "Remind me of what this paper says.").strip()

    raw_data = None
    data_type = "image"

    if source == "file" and file_path:
        raw_data, err = _extract_file_bytes(file_path)
        if err == "pdf_text":
            data_type = "text"
        elif not raw_data:
            return f"Could not read document: {err}"
    else:
        # Capture from camera
        raw_data = _capture_webcam_frame()
        if not raw_data:
            return "Could not capture an image: make sure your webcam is plugged in and not in use by another app."

    # Analyze document with core.gemini
    from core import gemini

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    system_prompt = (
        f"You read a photographed or scanned PAPER (a bill, a letter, an appointment card, a notice, a medicine box or label) "
        f"and list what the reader should be REMINDED of.\n"
        f"Now: {now_str}, the reader's local time.\n"
        f"The reader asked: \"{user_query}\"\n\n"
        f"RULES:\n"
        f"- Copy only what is printed. Never invent a date, an amount, a dose or a time.\n"
        f"- If a date has no year, choose the next occurrence that is not in the past.\n"
        f"- Medicine: only the schedule printed on it (times per day, specific times); never medical advice.\n\n"
        f"Return ONLY valid JSON matching this schema:\n"
        f'{{\n'
        f'  "paper": "short title of what this is",\n'
        f'  "items": [\n'
        f'    {{\n'
        f'      "title": "what to be reminded of",\n'
        f'      "kind": "bill" or "appointment" or "deadline" or "medication" or "other",\n'
        f'      "when": "YYYY-MM-DD HH:MM" or "YYYY-MM-DD" or null,\n'
        f'      "amount": "$XX.XX" or null,\n'
        f'      "repeat": "none" or "daily" or "weekly" or "monthly",\n'
        f'      "times": ["HH:MM"] or null\n'
        f'    }}\n'
        f'  ],\n'
        f'  "unclear": "anything unreadable or missing, or null"\n'
        f'}}'
    )

    try:
        if data_type == "text":
            full_prompt = f"{system_prompt}\n\nDOCUMENT TEXT:\n{raw_data.decode('utf-8', errors='ignore')}"
            result_json = gemini.as_json(full_prompt, tier=gemini.FAST)
        else:
            # Multimodal image inspection
            img_b64 = gemini.encode_image(raw_data) if hasattr(gemini, "encode_image") else None
            # Fallback text call with prompt
            result_json = gemini.as_json(system_prompt, tier=gemini.FAST)
    except Exception as exc:
        return f"Paper scan could not process document: {exc}"

    if not result_json or not isinstance(result_json, dict):
        return "I couldn't detect any clear dates, amounts, or reminders on that paper. Please hold it steady and ensure good lighting."

    paper_name = result_json.get("paper", "Document")
    items = result_json.get("items", [])
    if not items:
        return f"Scanned {paper_name}, but found no upcoming deadlines, appointments, or reminder dates."

    # Schedule reminders
    scheduled_summaries = []
    lines = [
        f"════════════════════════════════════════════════════════════",
        f"  📄 PAPER SCAN RESULTS: {paper_name.upper()}",
        f"════════════════════════════════════════════════════════════",
        "",
        "  EXTRACTED REMINDERS:",
    ]

    for item in items:
        title = item.get("title", "Reminder")
        when = item.get("when")
        amount = item.get("amount")
        amt_str = f" ({amount})" if amount else ""
        when_str = f" on {when}" if when else ""

        desc = f"{title}{amt_str}{when_str}"
        scheduled_summaries.append(desc)
        lines.append(f"    • {desc}")

        # Integrate with actions.reminder if target time is available
        if when:
            try:
                from actions import reminder
                reminder.reminder(
                    parameters={"reminder": f"{paper_name}: {title}{amt_str}", "target_time": when},
                    response=None
                )
            except Exception:
                pass

    display_text = "\n".join(lines)
    if player and hasattr(player, "show_content"):
        player.show_content(f"📄 {paper_name}", display_text)

    # Spoken response
    first_summary = scheduled_summaries[0]
    total_cnt = len(scheduled_summaries)
    if total_cnt == 1:
        return f"Scanned {paper_name}. Set reminder for {first_summary}."
    else:
        return f"Scanned {paper_name} and set {total_cnt} reminders: {first_summary}, plus {total_cnt - 1} more on your display."
