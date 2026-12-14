"""Plain text / Markdown parser. Markdown headings become section boundaries."""
import re

from app.models import Section
from app.parsers import decode_text

_MD_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")


def parse_text(data: bytes) -> list[Section]:
    text = decode_text(data).replace("\r\n", "\n")
    sections: list[Section] = []
    path: list[tuple[int, str]] = []
    buffer: list[str] = []

    def flush():
        body = "\n".join(buffer).strip()
        if body:
            sections.append(Section(
                text=body,
                heading=" > ".join(h for _, h in path),
                location=f"Section: {path[-1][1]}" if path else "",
            ))
        buffer.clear()

    for line in text.split("\n"):
        m = _MD_HEADING.match(line.strip())
        if m:
            flush()
            level = len(m.group(1))
            while path and path[-1][0] >= level:
                path.pop()
            path.append((level, m.group(2).strip()))
        else:
            buffer.append(line)
    flush()
    return sections
