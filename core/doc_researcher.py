"""
core/doc_researcher.py — Document question extraction, internet research, and document builder.

Extracts questions/prompts from documents (PDF, Word, TXT, images) or text,
researches verified answers across the internet using web search and Gemini intelligence,
and generates a publication-ready report in PDF or TXT format.
"""
from __future__ import annotations

import json
import os
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

from core import gemini
from core.pdf_generator import create_pdf


def extract_text_from_file(path: Union[str, Path], max_chars: int = 60000) -> str:
    """Extract plain text from PDF, DOCX, TXT, or image files."""
    file_path = Path(path).resolve()
    if not file_path.exists():
        return ""

    ext = file_path.suffix.lower()

    # 1. PDF
    if ext == ".pdf":
        text = ""
        try:
            import pdfplumber
            with pdfplumber.open(file_path) as pdf:
                for page in pdf.pages:
                    text += (page.extract_text() or "") + "\n"
        except Exception:
            try:
                import PyPDF2
                with open(file_path, "rb") as f:
                    reader = PyPDF2.PdfReader(f)
                    for page in reader.pages:
                        text += (page.extract_text() or "") + "\n"
            except Exception:
                pass
        return text[:max_chars].strip()

    # 2. Word (.docx)
    if ext == ".docx":
        try:
            import docx
            doc = docx.Document(file_path)
            paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
            for table in doc.tables:
                for row in table.rows:
                    row_txt = " | ".join(c.text.strip() for c in row.cells if c.text.strip())
                    if row_txt:
                        paragraphs.append(row_txt)
            return "\n\n".join(paragraphs)[:max_chars].strip()
        except Exception:
            pass

    # 3. Plain text / Markdown / Code / JSON / CSV
    if ext in (".txt", ".md", ".rtf", ".log", ".json", ".csv", ".py", ".html"):
        try:
            return file_path.read_text(encoding="utf-8", errors="ignore")[:max_chars].strip()
        except Exception:
            pass

    # 4. Images (OCR fallback)
    if ext in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
        try:
            from PIL import Image
            import pytesseract
            img = Image.open(file_path)
            return pytesseract.image_to_string(img)[:max_chars].strip()
        except Exception:
            # Fall back to Gemini multimodal if pytesseract is unavailable
            try:
                model = gemini.call([
                    "Extract all text, questions, or problems visible in this image accurately.",
                    file_path.read_bytes()
                ], tier=gemini.SMART)
                if model and hasattr(model, "text"):
                    return model.text.strip()
            except Exception:
                pass

    return ""


def extract_questions(text: str, instruction: str = "") -> List[Dict[str, Any]]:
    """
    Identifies questions or problem statements from document text using fast regex parsing,
    falling back to Gemini when questions are unstructured or implicit.
    """
    if not text.strip():
        return []

    # 1. Fast heuristic / regex pass for numbered questions (e.g. 1., Question 1, Q1, ?...)
    questions: List[Dict[str, Any]] = []
    lines = text.splitlines()
    q_pattern = re.compile(r"^(?:Q(?:uestion)?\s*\d+|[\d]+[\.\)]|\([a-z\d]+\))\s*(.+)", re.IGNORECASE)

    current_q: Optional[Dict[str, Any]] = None
    count = 1

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        m = q_pattern.match(stripped)
        if m:
            if current_q:
                questions.append(current_q)
            current_q = {
                "number": count,
                "question": m.group(1).strip(),
                "context": "",
            }
            count += 1
        elif stripped.endswith("?") and len(stripped) > 15:
            if current_q:
                questions.append(current_q)
            current_q = {
                "number": count,
                "question": stripped,
                "context": "",
            }
            count += 1
        elif current_q and len(current_q["context"]) < 500:
            current_q["context"] += (" " + stripped)

    if current_q:
        questions.append(current_q)

    # If fast regex found multiple structured questions, return them directly
    if len(questions) >= 2:
        return questions

    # 2. Intelligent AI extraction for unstructured documents or implicit topics
    prompt = (
        "You are an academic and technical analysis engine. Your task is to extract every question, "
        "exercise, problem, or discussion prompt that needs answering from the document text below.\n\n"
        f"Optional User Instruction: {instruction}\n\n"
        "Return ONLY a valid JSON list of objects with this exact structure:\n"
        "[\n"
        '  {"number": 1, "question": "Full question text", "context": "Any formulas, options (A/B/C/D), or context"}\n'
        "]\n\n"
        "If the document is study material or an informational article without explicit questions, "
        "formulate 3 to 6 essential, high-yield research questions that comprehensively cover its key themes.\n\n"
        f"Document Content Preview:\n{text[:25000]}"
    )

    try:
        data = gemini.as_json(prompt, tier=gemini.FAST, timeout_ms=5000)
        if isinstance(data, list) and data:
            cleaned = []
            for i, item in enumerate(data, 1):
                if isinstance(item, dict) and item.get("question"):
                    cleaned.append({
                        "number": item.get("number", i),
                        "question": str(item["question"]).strip(),
                        "context": str(item.get("context", "")).strip(),
                    })
            if cleaned:
                return cleaned
    except Exception:
        pass

    if questions:
        return questions

    # If still no questions, create default research questions from text summary
    snippet = text[:300].strip().replace("\n", " ")
    return [{
        "number": 1,
        "question": f"Key concepts and analysis of: {snippet[:120]}...",
        "context": "General document research",
    }]


def _perform_web_search(query: str) -> Tuple[str, List[str]]:
    """Search the web for query context using web_search action utilities."""
    from actions.web_search import _ddg_search, _gemini_search

    sources: List[str] = []
    text_results = ""

    # Attempt Gemini grounded search first
    try:
        grounded = _gemini_search(query)
        if grounded and len(grounded) > 80:
            return grounded, ["Google Grounded Web Search"]
    except Exception:
        pass

    # Fallback to DDG search
    try:
        ddg_items = _ddg_search(query, max_results=4)
        snippets = []
        for item in ddg_items:
            title = item.get("title", "")
            snippet = item.get("snippet", "")
            url = item.get("url", "")
            if url:
                sources.append(url)
            if title or snippet:
                snippets.append(f"- {title}: {snippet}")
        if snippets:
            text_results = "\n".join(snippets)
    except Exception:
        pass

    return text_results, sources[:3]


def _answer_single_question(q_item: Dict[str, Any]) -> Dict[str, Any]:
    """Research internet findings and generate an authoritative answer for one question."""
    q_num = q_item.get("number", 1)
    q_text = q_item.get("question", "")
    q_context = q_item.get("context", "")

    # Perform internet search
    search_context, sources = _perform_web_search(q_text)

    prompt = (
        "You are JARVIS, an articulate and authoritative AI research assistant. "
        "Answer the following question thoroughly, accurately, and with academic clarity.\n\n"
        f"Question #{q_num}: {q_text}\n"
    )
    if q_context:
        prompt += f"Context / Constraints: {q_context}\n"
    if search_context:
        prompt += f"\nInternet Research Findings:\n{search_context}\n"

    prompt += (
        "\nProvide a complete, structured answer. Use clear paragraphs, bullet points for key facts, "
        "and concrete data where applicable. Maintain a professional, British English tone."
    )

    answer_text = gemini.text(prompt, tier=gemini.SMART)
    if not answer_text or len(answer_text.strip()) < 20:
        # Fallback if model call fails
        if search_context:
            answer_text = f"Researched findings:\n{search_context}"
        else:
            answer_text = f"Answer generated for Question #{q_num}: {q_text}"

    return {
        "number": q_num,
        "question": q_text,
        "answer": answer_text.strip(),
        "sources": sources,
    }


def research_questions(
    questions: List[Dict[str, Any]],
    max_workers: int = 3,
    log_fn: Optional[Callable[[str], None]] = None,
) -> List[Dict[str, Any]]:
    """Research and generate answers for a list of questions in parallel."""
    if not questions:
        return []

    if log_fn:
        log_fn(f"Researching {len(questions)} question(s) via web and AI...")

    results: List[Dict[str, Any]] = [None] * len(questions)  # type: ignore

    with ThreadPoolExecutor(max_workers=min(max_workers, len(questions))) as executor:
        future_map = {
            executor.submit(_answer_single_question, q): idx
            for idx, q in enumerate(questions)
        }
        for future in as_completed(future_map):
            idx = future_map[future]
            try:
                res = future.result()
                results[idx] = res
                if log_fn:
                    log_fn(f"Answered Q{res.get('number')}: {res.get('question')[:45]}...")
            except Exception as e:
                q_fallback = questions[idx]
                results[idx] = {
                    "number": q_fallback.get("number", idx + 1),
                    "question": q_fallback.get("question", ""),
                    "answer": f"Research could not be completed: {e}",
                    "sources": [],
                }

    return [r for r in results if r is not None]


def format_qa_text(
    qa_items: List[Dict[str, Any]],
    title: str = "J.A.R.V.I.S. Research & Q&A Report",
    source_name: str = "",
) -> str:
    """Format structured Q&A items as a clean plain-text document."""
    divider = "=" * 80
    sub_divider = "-" * 80
    now_str = datetime.now().strftime("%A, %B %d, %Y — %I:%M %p")

    lines = [
        divider,
        f"  {title.upper()}",
        f"  Generated by J.A.R.V.I.S. on {now_str}",
    ]
    if source_name:
        lines.append(f"  Source Document: {source_name}")
    lines.extend([divider, ""])

    for item in qa_items:
        q_num = item.get("number", "")
        q_text = item.get("question", "")
        a_text = item.get("answer", "")
        sources = item.get("sources") or []

        lines.append(f"[QUESTION {q_num}]")
        lines.append(q_text)
        lines.append("")
        lines.append("[ANSWER]")
        lines.append(a_text)
        lines.append("")
        if sources:
            lines.append("Sources / Citations:")
            for s in sources:
                lines.append(f"  • {s}")
            lines.append("")
        lines.append(sub_divider)
        lines.append("")

    return "\n".join(lines).strip()


def save_research_document(
    qa_items: List[Dict[str, Any]],
    output_path: Optional[Union[str, Path]] = None,
    fmt: str = "pdf",
    title: str = "JARVIS Research & Answers",
    source_name: str = "",
) -> Path:
    """
    Saves researched Q&A items to disk in either .pdf, .txt, or .docx format.
    """
    fmt = fmt.lower().strip().lstrip(".")
    if fmt not in ("pdf", "txt", "docx"):
        fmt = "pdf"

    if output_path:
        out_p = Path(output_path).resolve()
        if out_p.is_dir():
            out_p = out_p / f"JARVIS_Research_Answers.{fmt}"
        else:
            out_p = out_p.with_suffix(f".{fmt}")
    else:
        # Default to Desktop or Documents
        desktop = Path.home() / "Desktop"
        if not desktop.exists():
            desktop = Path.home() / "Documents"
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        stem = re.sub(r"[^\w\-]", "_", source_name) if source_name else "Research"
        out_p = desktop / f"{stem}_Answers_{timestamp}.{fmt}"

    out_p.parent.mkdir(parents=True, exist_ok=True)

    if fmt == "pdf":
        return create_pdf(
            output_path=out_p,
            title=title,
            content_or_items=qa_items,
            subtitle="Web Research & Question Answering",
            source_name=source_name,
        )

    if fmt == "docx":
        try:
            import docx
            doc = docx.Document()
            doc.add_heading(title, 0)
            doc.add_paragraph(f"Generated by JARVIS on {datetime.now().strftime('%A, %B %d, %Y — %I:%M %p')}")
            if source_name:
                doc.add_paragraph(f"Source: {source_name}")
            doc.add_heading("Questions & Researched Answers", level=1)

            for item in qa_items:
                doc.add_heading(f"Q{item.get('number')}: {item.get('question')}", level=2)
                doc.add_paragraph(item.get("answer", ""))
                sources = item.get("sources") or []
                if sources:
                    p = doc.add_paragraph()
                    p.add_run(f"Sources: {', '.join(sources)}").italic = True
            doc.save(out_p)
            return out_p
        except Exception:
            # Fall back to text if docx fails
            fmt = "txt"
            out_p = out_p.with_suffix(".txt")

    # Plain text (.txt)
    text_content = format_qa_text(qa_items, title=title, source_name=source_name)
    out_p.write_text(text_content, encoding="utf-8")
    return out_p


def process_document_research(
    file_path: Optional[Union[str, Path]] = None,
    text_content: str = "",
    output_format: str = "pdf",
    instruction: str = "",
    output_path: Optional[Union[str, Path]] = None,
    player: Any = None,
    speak: Optional[Callable[[str], None]] = None,
) -> Dict[str, Any]:
    """
    Complete end-to-end workflow:
    1. Extract questions from file or direct text.
    2. Research answers across the internet using web search and Gemini intelligence.
    3. Generate a formatted PDF, TXT, or DOCX document.
    4. Update player UI and return status report.
    """
    source_name = ""
    raw_text = text_content or ""

    if file_path:
        p = Path(file_path).resolve()
        if p.exists() and p.is_file():
            source_name = p.name
            if player:
                player.write_log(f"JARVIS: Reading document '{p.name}'...")
            raw_text = extract_text_from_file(p)

    if not raw_text.strip():
        return {
            "success": False,
            "error": "No readable text or questions could be found.",
            "file_path": None,
            "count": 0,
        }

    # Extract questions
    if player:
        player.write_log("JARVIS: Identifying questions from document...")
    questions = extract_questions(raw_text, instruction=instruction)

    if not questions:
        return {
            "success": False,
            "error": "Could not identify any questions to research in this document.",
            "file_path": None,
            "count": 0,
        }

    if player:
        player.write_log(f"JARVIS: Found {len(questions)} question(s). Starting web research...")

    # Research each question
    log_fn = (lambda msg: player.write_log(f"JARVIS: {msg}")) if player else None
    qa_results = research_questions(questions, log_fn=log_fn)

    # Determine output format and file path
    fmt = output_format.lower().strip().lstrip(".")
    if not fmt or fmt not in ("pdf", "txt", "docx"):
        fmt = "pdf"

    # Default output path adjacent to original file if available
    target_out = output_path
    if not target_out and file_path:
        p = Path(file_path).resolve()
        target_out = p.parent / f"{p.stem}_answers.{fmt}"

    saved_file = save_research_document(
        qa_items=qa_results,
        output_path=target_out,
        fmt=fmt,
        title=f"Research Answers: {source_name}" if source_name else "JARVIS Research & Answers",
        source_name=source_name,
    )

    # UI updates
    if player:
        player.write_log(f"JARVIS: Research complete. Saved {len(qa_results)} answered questions to {saved_file.name}")
        preview_txt = format_qa_text(qa_results[:3], title=f"Preview: {saved_file.name}", source_name=source_name)
        try:
            player.show_content(f"Answers: {saved_file.name}", preview_txt)
        except Exception:
            pass

    return {
        "success": True,
        "file_path": str(saved_file),
        "file_name": saved_file.name,
        "count": len(qa_results),
        "format": fmt,
        "preview": format_qa_text(qa_results, title="Answers", source_name=source_name)[:600],
    }
