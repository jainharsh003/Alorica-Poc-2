"""Word parser: keeps the heading structure and turns tables into readable rows.

Each heading starts a new Section, and the heading path ("Leave Policy > Annual
leave") is kept so every chunk knows which part of the document it came from.
"""
import io

import docx
from docx.table import Table
from docx.text.paragraph import Paragraph

from app.models import Section


def _heading_level(p: Paragraph) -> int | None:
    style = (p.style.name or "").lower() if p.style is not None else ""
    if style == "title":
        return 0
    if style.startswith("heading"):
        try:
            return int(style.split()[-1])
        except ValueError:
            return 1
    return None


def table_to_rows(table: Table) -> list[str]:
    """Render a table as 'Header: value | Header: value' lines, one per row."""
    rows = []
    for r in table.rows:
        cells = []
        for c in r.cells:
            t = " ".join(c.text.split())
            if not cells or cells[-1] != t:  # merged cells repeat their text
                cells.append(t)
        rows.append(cells)
    if not rows:
        return []
    header, body = rows[0], rows[1:]
    if not body:
        return [" | ".join(header)]
    out = []
    for cells in body:
        pairs = [f"{h}: {v}" if h else v for h, v in zip(header, cells) if v]
        if pairs:
            out.append(" | ".join(pairs))
    return out


def parse_docx(data: bytes) -> list[Section]:
    document = docx.Document(io.BytesIO(data))
    sections: list[Section] = []
    path: list[tuple[int, str]] = []   # stack of (level, heading text)
    buffer: list[str] = []

    def flush():
        text = "\n\n".join(b for b in buffer if b.strip())
        if text.strip():
            heading = " > ".join(h for _, h in path)
            sections.append(Section(
                text=text,
                heading=heading,
                location=f"Section: {path[-1][1]}" if path else "",
            ))
        buffer.clear()

    for child in document.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            p = Paragraph(child, document)
            text = p.text.strip()
            if not text:
                continue
            level = _heading_level(p)
            if level is not None:
                flush()
                while path and path[-1][0] >= level:
                    path.pop()
                path.append((level, text))
            else:
                buffer.append(text)
        elif tag == "tbl":
            rows = table_to_rows(Table(child, document))
            if rows:
                buffer.append("\n".join(rows))
    flush()
    return sections
