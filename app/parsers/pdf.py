"""PDF parser: one Section per page, with OCR for scanned (image-only) pages.

Real policy PDFs repeat a header/footer on every page ("Page 2", "Doc No.: ... Rev. No.: ...",
"Prepared By / Approved By") and contain table-of-contents dot leaders and wide spacing.
That noise would end up in every chunk and blur search, so it is cleaned here:
repeated header/footer lines are kept on the first page only (their details stay searchable once).
"""
import re
from collections import Counter

import pymupdf as fitz

from app.models import Section

# A page with less real text than this is treated as scanned and sent to OCR.
MIN_TEXT_CHARS = 40
OCR_DPI = 200
# How many lines at the top and bottom of a page can be a running header/footer.
EDGE_LINES = 6

_ocr_engine = None


def _ocr(page: "fitz.Page") -> str:
    global _ocr_engine
    if _ocr_engine is None:
        from rapidocr_onnxruntime import RapidOCR  # loaded only when a scanned page appears
        _ocr_engine = RapidOCR()
    png = page.get_pixmap(dpi=OCR_DPI).tobytes("png")
    result, _ = _ocr_engine(png)
    if not result:
        return ""
    # result rows: [box, text, confidence]; box[0] is the top-left corner.
    # Group words into lines by their vertical position, then read left to right.
    rows = sorted(result, key=lambda r: (round(r[0][0][1] / 15), r[0][0][0]))
    lines, current, current_y = [], [], None
    for box, text, _conf in rows:
        y = round(box[0][1] / 15)
        if current_y is not None and y != current_y:
            lines.append(" ".join(current))
            current = []
        current.append(text)
        current_y = y
    if current:
        lines.append(" ".join(current))
    return "\n".join(lines)


_RULE_LINE = re.compile(r"^[\s_\-=.*·•]{3,}$")       # ______ / ----- / ..... lines
_DOT_LEADER = re.compile(r"(\s*\.){4,}\s*")          # "Purpose ........ 3"
_SPACED_WORD = re.compile(r"\b(?:[A-Za-z] ){2,}[A-Za-z]\b")   # "P a g e" -> "Page"


def _clean_line(line: str) -> str:
    line = _SPACED_WORD.sub(lambda m: m.group(0).replace(" ", ""), line)
    line = _DOT_LEADER.sub(" … ", line)
    line = re.sub(r"\s*[�…]+\s*", " … ", line)    # tab-leader glyphs PyMuPDF can't map
    return re.sub(r"[ \t ]+", " ", line).strip()


def _key(line: str) -> str:
    """Line identity ignoring numbers, so 'Page 2' and 'Page 3' count as the same header line."""
    return re.sub(r"\d+", "#", line.lower())


def _clean_pages(pages: list[str]) -> list[str]:
    split = [[_clean_line(l) for l in p.split("\n")] for p in pages]
    split = [[l for l in lines if not _RULE_LINE.match(l)] for lines in split]

    # Lines at the top/bottom of the page that appear on most pages are headers/footers.
    def edges(lines: list[str]) -> set[str]:
        body = [l for l in lines if l]
        return {_key(l) for l in body[:EDGE_LINES] + body[-EDGE_LINES:]}

    repeated: set[str] = set()
    if len(split) >= 3:
        counts = Counter(k for lines in split for k in edges(lines))
        limit = max(3, int(len(split) * 0.6))
        repeated = {k for k, c in counts.items() if c >= limit}

    cleaned = []
    seen_on_first: set[str] = set()
    for i, lines in enumerate(split):
        kept = []
        page_edges = edges(lines)
        for l in lines:
            k = _key(l)
            if l and k in repeated and k in page_edges:
                if i > 0 or k in seen_on_first or re.fullmatch(r"page ?\| ?#|page #( of #)?|#", k):
                    continue          # drop repeats (and bare page numbers everywhere)
                seen_on_first.add(k)
            kept.append(l)
        text = "\n".join(kept)
        cleaned.append(re.sub(r"\n{3,}", "\n\n", text).strip())
    return cleaned


def parse_pdf(data: bytes) -> list[Section]:
    raw_pages: list[str] = []
    locations: list[str] = []
    with fitz.open(stream=data, filetype="pdf") as doc:
        if doc.needs_pass:
            raise ValueError("PDF is password-protected")
        for i, page in enumerate(doc, start=1):
            text = page.get_text("text").strip()
            location = f"Page {i}"
            if len(text) < MIN_TEXT_CHARS and page.get_images():
                ocr_text = _ocr(page).strip()
                if ocr_text:
                    text = ocr_text
                    location = f"Page {i} (scanned, OCR)"
            raw_pages.append(text)
            locations.append(location)

    return [
        Section(text=text, location=loc)
        for text, loc in zip(_clean_pages(raw_pages), locations)
        if text
    ]
