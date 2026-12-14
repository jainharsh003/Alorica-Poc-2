"""Splits parsed Sections into retrieval-sized Chunks.

Rules:
- Never mix two sections in one chunk, so every chunk has one precise citation location.
- "text" sections: pack whole paragraphs up to the size limit, with a small overlap
  so a fact sitting on a boundary is still found.
- "table" sections (sheet rows, transcript lines): split on whole lines only, no overlap,
  so a row is never cut in half.
- The text that gets embedded is prefixed with the document title, location and heading,
  which makes chunks like "Gold: 4h" findable by a question about "the support SLA".
"""
from app.models import Chunk, Section


def _words(s: str) -> int:
    return len(s.split())


def _split_long(unit: str, size: int) -> list[str]:
    """Break a unit that alone exceeds the size: by lines first, then by words."""
    if _words(unit) <= size:
        return [unit]
    lines = [l for l in unit.split("\n") if l.strip()]
    if len(lines) > 1:
        out = []
        for l in lines:
            out += _split_long(l, size)
        return out
    words = unit.split()
    return [" ".join(words[i:i + size]) for i in range(0, len(words), size)]


def _pack(units: list[str], size: int, overlap: int, joiner: str) -> list[str]:
    chunks: list[str] = []
    current: list[str] = []
    count = 0
    for u in units:
        n = _words(u)
        if current and count + n > size:
            chunks.append(joiner.join(current))
            # Carry the tail of the previous chunk forward as overlap.
            carry, carried = [], 0
            if overlap > 0:
                for prev in reversed(current):
                    if carried + _words(prev) > overlap:
                        break
                    carry.insert(0, prev)
                    carried += _words(prev)
                if not carry:  # last unit is longer than the overlap: carry its tail words
                    tail = current[-1].split()[-overlap:]
                    carry, carried = [" ".join(tail)], len(tail)
            current, count = carry, carried
        current.append(u)
        count += n
    if current:
        chunks.append(joiner.join(current))
    return chunks


def chunk_sections(doc_title: str, sections: list[Section], size: int = 300, overlap: int = 50) -> list[Chunk]:
    chunks: list[Chunk] = []
    for sec in sections:
        if sec.kind == "table":
            units = []
            for line in sec.text.split("\n"):
                if line.strip():
                    units += _split_long(line, size)
            pieces = _pack(units, size, 0, "\n")
        else:
            units = []
            for para in sec.text.split("\n\n"):
                if para.strip():
                    units += _split_long(para.strip(), size)
            pieces = _pack(units, size, overlap, "\n\n")

        for piece in pieces:
            context = [f"Document: {doc_title}"]
            if sec.heading:
                context.append(sec.heading)
            if sec.location and sec.location not in sec.heading:
                context.append(sec.location)
            chunks.append(Chunk(
                index=len(chunks),
                text=piece,
                embed_text="\n".join(context) + "\n\n" + piece,
                location=sec.location,
                heading=sec.heading,
            ))
    return chunks
