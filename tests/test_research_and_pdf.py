"""
test_research_and_pdf.py — Verification suite for Document Research & PDF/TXT generation in JARVIS.
Run via:
    python test_research_and_pdf.py
"""
import sys
import tempfile
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

print("=" * 65)
print("  JARVIS RESEARCH & PDF/TXT GENERATION VERIFICATION SUITE")
print("=" * 65)

# 1. PDF Generator Verification
print("\n[1/5] Testing core/pdf_generator...")
try:
    from core.pdf_generator import create_pdf, create_pdf_from_text
    
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        
        # Test 1A: Structured Q&A items to PDF
        qa_data = [
            {
                "number": 1,
                "question": "What is the speed of light in vacuum?",
                "answer": "The speed of light in vacuum is exactly 299,792,458 metres per second (approximately 3.0 x 10^8 m/s).",
                "sources": ["CODATA Recommended Values of the Fundamental Physical Constants"]
            },
            {
                "number": 2,
                "question": "What are Maxwell's equations?",
                "answer": "Maxwell's equations are a set of four coupled partial differential equations that describe classical electromagnetism: Gauss's law, Gauss's law for magnetism, Faraday's law of induction, and the Ampère-Maxwell law.",
                "sources": ["Feynman Lectures on Physics, Vol 2"]
            }
        ]
        pdf_out1 = create_pdf(
            output_path=tmp_path / "test_qa.pdf",
            title="Physics Exam Answers",
            content_or_items=qa_data,
            subtitle="Web Research Report",
            source_name="Exam.pdf"
        )
        assert pdf_out1.exists(), "PDF file was not created!"
        assert pdf_out1.stat().st_size > 1000, f"PDF file size too small: {pdf_out1.stat().st_size} bytes"
        print(f"  ✓ Structured Q&A PDF generated successfully ({pdf_out1.stat().st_size} bytes).")

        # Test 1B: Markdown text to PDF
        md_text = (
            "# Advanced Computing\n"
            "## Quantum Gate Architectures\n"
            "Superconducting transmon qubits operate at millikelvin temperatures.\n"
            "- Qubit coherence times\n"
            "- Error mitigation and fault-tolerance\n"
        )
        pdf_out2 = create_pdf_from_text(
            output_path=tmp_path / "test_md.pdf",
            text=md_text,
            title="Quantum Gate Architectures"
        )
        assert pdf_out2.exists(), "Markdown PDF was not created!"
        assert pdf_out2.stat().st_size > 1000, f"Markdown PDF size too small: {pdf_out2.stat().st_size} bytes"
        print(f"  ✓ Markdown-to-PDF generated successfully ({pdf_out2.stat().st_size} bytes).")

except Exception as e:
    print(f"  ✗ PDF generator test failed: {e}")
    sys.exit(1)

# 2. Document Researcher Engine
print("\n[2/5] Testing core/doc_researcher...")
try:
    from core.doc_researcher import (
        extract_questions,
        format_qa_text,
        save_research_document
    )

    sample_doc = (
        "Midterm Examination — Computer Architecture\n\n"
        "1. Explain the difference between Von Neumann and Harvard architectures.\n"
        "2. What is cache coherency and how does the MESI protocol resolve it?\n"
        "3. Describe the stages of a classic RISC pipeline.\n"
    )

    qs = extract_questions(sample_doc)
    print(f"  ✓ Questions extracted: {len(qs)} question(s) identified.")
    assert len(qs) >= 3, f"Expected at least 3 questions, got {len(qs)}"

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        test_items = [
            {
                "number": 1,
                "question": "What is Von Neumann architecture?",
                "answer": "A computer architecture with a shared memory structure for both program instructions and data.",
                "sources": ["Patterson & Hennessy"]
            }
        ]

        # Save as PDF
        pdf_f = save_research_document(test_items, tmp_path / "answers.pdf", fmt="pdf", title="Architecture Answers")
        assert pdf_f.exists() and pdf_f.stat().st_size > 1000
        print(f"  ✓ Saved research as PDF ({pdf_f.name}, {pdf_f.stat().st_size} bytes).")

        # Save as TXT
        txt_f = save_research_document(test_items, tmp_path / "answers.txt", fmt="txt", title="Architecture Answers")
        assert txt_f.exists() and txt_f.stat().st_size > 100
        txt_content = txt_f.read_text(encoding="utf-8")
        assert "Von Neumann" in txt_content
        print(f"  ✓ Saved research as TXT ({txt_f.name}, {txt_f.stat().st_size} bytes).")

except Exception as e:
    print(f"  ✗ Document researcher test failed: {e}")
    sys.exit(1)

# 3. File Controller PDF support
print("\n[3/5] Testing actions/file_controller with PDF creation...")
try:
    from actions.file_controller import create_file
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        res = create_file(str(tmp_path), "report.pdf", "# Research Report\n\nAnswers to key questions.")
        target_file = tmp_path / "report.pdf"
        assert target_file.exists(), "Target PDF does not exist!"
        # Verify it's a real PDF header (%PDF-)
        header = target_file.read_bytes()[:5]
        assert header == b"%PDF-", f"Expected valid PDF header, got: {header}"
        print(f"  ✓ file_controller create_file created valid PDF with %PDF- header ({target_file.stat().st_size} bytes).")
except Exception as e:
    print(f"  ✗ file_controller PDF test failed: {e}")
    sys.exit(1)

# 4. File Processor Action Tool Declaration & Discovery
print("\n[4/5] Testing actions/file_processor tool routing...")
try:
    from actions.file_processor import TOOL as fp_tool
    desc = fp_tool["description"]
    assert "answer_questions" in desc or "research_answers" in desc, "Missing research/answer description in file_processor TOOL!"
    print("  ✓ file_processor TOOL correctly advertises research_answers and answer_questions capabilities.")
except Exception as e:
    print(f"  ✗ file_processor tool test failed: {e}")
    sys.exit(1)

# 5. Document Researcher Plugin
print("\n[5/5] Testing plugins/document_researcher...")
try:
    from plugins.document_researcher import PLUGIN as dr_plugin, run as dr_run
    assert dr_plugin["name"] == "document_researcher"
    assert "pdf" in dr_plugin["description"].lower()
    assert "txt" in dr_plugin["description"].lower()
    print(f"  ✓ Plugin '{dr_plugin['name']}' declaration verified.")

    # Test run with empty parameters asks for document
    ask_res = dr_run({})
    assert "Please provide" in ask_res or "valid file" in ask_res
    print(f"  ✓ Graceful prompt on empty input verified: '{ask_res[:60]}...'")
except Exception as e:
    print(f"  ✗ document_researcher plugin test failed: {e}")
    sys.exit(1)

print("\n" + "=" * 65)
print("  ALL VERIFICATION TESTS PASSED: RESEARCH & PDF/TXT READY")
print("=" * 65)
