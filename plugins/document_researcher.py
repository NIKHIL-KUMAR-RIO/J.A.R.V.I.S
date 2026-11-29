"""
plugins/document_researcher.py — Researches questions from documents or queries and outputs PDF or TXT.

Drop-in plugin for J.A.R.V.I.S.:
- Automatically extracts questions from an uploaded or specified PDF, Word, or TXT file
- Researches authoritative answers across the internet using Google/DDG search and Gemini
- Generates a beautifully styled PDF or formatted TXT file saved to Desktop
- Thread-safe UI integration via player.write_log and player.show_content
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Optional

from core import doc_researcher
from core import outcome


PLUGIN = {
    "name": "document_researcher",
    "description": (
        "Researches questions or topics across the internet and writes out complete, verified answers "
        "into a styled PDF or TXT document saved on the user's Desktop. Can extract questions directly "
        "from an uploaded or specified PDF, DOCX, or text file, or take questions spoken by the user. "
        "Use whenever the user asks to 'research and get answers from the internet', 'answer questions from a PDF', "
        "'extract questions and research answers', 'generate an answer sheet/study guide', or 'write down answers in a txt or pdf format'."
    ),
    "brief": "Researches answers to questions from documents or queries on the web and saves to PDF or TXT.",
    "tier": "core",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "file_path": {
                "type": "STRING",
                "description": "Path to the document (PDF, DOCX, TXT) containing questions. Leave empty if a file is already uploaded.",
            },
            "questions": {
                "type": "STRING",
                "description": "Direct question(s), problem list, or research topic if not extracting from a file.",
            },
            "format": {
                "type": "STRING",
                "description": "Target output format: 'pdf' (default, styled document) or 'txt' (plain text).",
            },
            "output_path": {
                "type": "STRING",
                "description": "Optional custom file path to save the generated document.",
            },
            "instruction": {
                "type": "STRING",
                "description": "Special instructions (e.g. 'focus on practical examples', 'brief answers only').",
            },
        },
        "required": [],
    },
}


def run(parameters: dict, player: Any = None, session_memory: Any = None) -> str:
    """Execute document question research and generate output file."""
    params = parameters or {}
    raw_path = (params.get("file_path") or "").strip()
    questions_text = (params.get("questions") or "").strip()
    fmt = (params.get("format") or "").strip().lower() or "pdf"
    output_path = (params.get("output_path") or "").strip()
    instruction = (params.get("instruction") or "").strip()

    # If no file path was given, check if a file is currently active in the UI dropzone
    if not raw_path and player and hasattr(player, "current_file"):
        try:
            active_file = player.current_file
            if active_file:
                raw_path = str(active_file)
        except Exception:
            pass

    resolved_path: Optional[Path] = None
    if raw_path:
        p = Path(os.path.expandvars(os.path.expanduser(raw_path))).resolve()
        if p.exists() and p.is_file():
            resolved_path = p
        elif not questions_text:
            return outcome.failed(
                "document_researcher",
                f"File not found: {raw_path}. Please provide a valid file path or specify the questions directly.",
            )

    if not resolved_path and not questions_text:
        return outcome.ask(
            "document_researcher",
            "Please provide a document or state the questions you would like me to research, Sir.",
        )

    # Log to player UI
    if player:
        src_label = resolved_path.name if resolved_path else "provided questions"
        try:
            player.write_log(f"JARVIS: Beginning web research on {src_label}...")
        except Exception:
            pass

    try:
        res = doc_researcher.process_document_research(
            file_path=resolved_path,
            text_content=questions_text,
            output_format=fmt,
            instruction=instruction,
            output_path=output_path or None,
            player=player,
        )

        if not res.get("success"):
            err_msg = res.get("error", "Failed to extract or research questions.")
            return outcome.failed("document_researcher", err_msg)

        file_name = res.get("file_name", "document")
        count = res.get("count", 0)
        saved_path = res.get("file_path", "")

        spoken_confirm = (
            f"I have researched the answers across the web for {count} question{'s' if count != 1 else ''}, Sir, "
            f"and saved the complete document as {file_name} on your Desktop."
        )

        # Output with untrusted data marker for model consumption
        return (
            outcome.done("document_researcher", file=file_name, count=count, path=saved_path)
            + "\n"
            + outcome.untrusted("research-document", f"Generated document saved at {saved_path}\n\nSummary:\n{res.get('preview', '')}")
        )

    except Exception as e:
        return outcome.failed("document_researcher", f"An error occurred while researching: {e}")
