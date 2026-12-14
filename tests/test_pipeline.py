"""Fast tests for parsing and chunking (no models, no database, no Claude)."""
import importlib.util
from pathlib import Path

import pytest

from app.chunking import chunk_sections
from app.models import Section
from app.parsers import parse_file

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session")
def docs(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("docs")
    spec = importlib.util.spec_from_file_location("mk", ROOT / "scripts" / "make_sample_docs.py")
    mk = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mk)
    mk.leave_policy_docx(out / "leave.docx")
    mk.it_sla_pdf(out / "sla.pdf")
    mk.scanned_expense_pdf(out / "scan.pdf")
    mk.rate_card_xlsx(out / "plans.xlsx")
    mk.ops_meeting_vtt(out / "meeting.vtt")
    mk.onboarding_txt(out / "onboarding.md")
    return out


def _parse(docs: Path, name: str):
    return parse_file(name, (docs / name).read_bytes())


def test_docx_keeps_headings_and_tables(docs):
    secs = _parse(docs, "leave.docx")
    assert any("Annual leave > Requesting leave" in s.heading for s in secs)
    table_text = "\n".join(s.text for s in secs if "Other leave types" in s.heading)
    assert "Leave type: Parental leave | Entitlement: 16 weeks paid" in table_text


def test_pdf_pages(docs):
    secs = _parse(docs, "sla.pdf")
    assert [s.location for s in secs] == ["Page 1", "Page 2"]
    assert "15 minutes" in secs[1].text


def test_scanned_pdf_uses_ocr(docs):
    secs = _parse(docs, "scan.pdf")
    assert secs and "OCR" in secs[0].location
    assert "1,500" in secs[0].text or "1500" in secs[0].text


def test_excel_rows_keep_headers(docs):
    secs = _parse(docs, "plans.xlsx")
    plans = next(s for s in secs if "Support Plans" in s.location)
    assert "Plan: Premium | Monthly price (USD): 3999" in plans.text
    assert "Columns: Plan, Monthly price (USD)" in plans.heading
    assert plans.location == "Sheet 'Support Plans', rows 4-7"
    assert any("Mei Lin" in s.text for s in secs if "Escalation" in s.location)


def test_transcript_speakers_and_times(docs):
    secs = _parse(docs, "meeting.vtt")
    assert secs[0].location.startswith("Transcript 00:00:05")
    assert "Daniel Okafor: The chat backlog peaked at 340" in secs[0].text
    assert "Participants: Daniel Okafor, Mei Lin, Priya Sharma" in secs[0].heading


def test_markdown_sections(docs):
    secs = _parse(docs, "onboarding.md")
    assert any(s.location == "Section: First 90 days" for s in secs)


def test_chunking_respects_size_and_context():
    text = "\n\n".join(f"Paragraph {i} " + "word " * 60 for i in range(20))
    chunks = chunk_sections("Doc.docx", [Section(text=text, location="Page 1", heading="Intro")], 300, 50)
    assert len(chunks) > 1
    assert all(len(c.text.split()) <= 300 + 70 for c in chunks)
    assert chunks[0].embed_text.startswith("Document: Doc.docx\nIntro\nPage 1")
    # overlap: chunk 1 starts with the last 50 words of chunk 0
    assert chunks[1].text.split("\n\n")[0] == " ".join(chunks[0].text.split()[-50:])


def test_table_chunks_never_split_rows():
    rows = "\n".join(f"Name: Person {i} | Role: Agent | Team: {i % 3}" for i in range(200))
    chunks = chunk_sections("t.xlsx", [Section(text=rows, kind="table")], 100, 50)
    for c in chunks:
        for line in c.text.split("\n"):
            assert line.startswith("Name: Person") and line.endswith(("0", "1", "2"))


def test_pdf_header_footer_cleanup():
    from app.parsers.pdf import _clean_pages
    header = "P a g e | {n}\n______________________\nDoc No.: X/015 Rev. No.: 01 Approved By: CEO"
    filler = "\n".join(f"Clause {c}: unique wording {c * 7}" for c in range(8))
    pages = [header.format(n=i) + f"\n{filler}\nBody text of page {i}.\nPurpose ........ {i}\n{filler}"
             for i in range(1, 5)]
    out = _clean_pages(pages)
    assert "Doc No.: X/015" in out[0]                        # kept once, still searchable
    assert all("Doc No." not in p for p in out[1:])          # removed from later pages
    assert all("Page" not in p and "____" not in p for p in out)
    assert "Purpose … 2" in out[1] and "Body text of page 3." in out[2]


@pytest.mark.parametrize("q,small,doc", [
    ("How are you?", True, False), ("what can you do", True, False),
    ("Read the document", False, True), ("summarize this document", False, True),
    ("What is this document about?", False, True),
    ("What does the policy say about patch deadlines?", False, False),
    ("What is the capital of France?", False, False),
])
def test_intents(q, small, doc):
    from app.assistant import _DOC_LEVEL, _SMALL_TALK
    assert bool(_SMALL_TALK.match(q)) is small
    assert bool(_DOC_LEVEL.search(q)) is doc
