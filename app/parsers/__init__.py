"""Turns raw file bytes into a list of Sections, choosing the parser by file extension."""
from app.models import Section


class UnsupportedFileError(Exception):
    pass


def parse_file(name: str, data: bytes) -> list[Section]:
    ext = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext == ".pdf":
        from app.parsers.pdf import parse_pdf
        sections = parse_pdf(data)
    elif ext == ".docx":
        from app.parsers.docx_parser import parse_docx
        sections = parse_docx(data)
    elif ext in (".xlsx", ".xlsm"):
        from app.parsers.excel import parse_xlsx
        sections = parse_xlsx(data)
    elif ext == ".xls":
        from app.parsers.excel import parse_xls
        sections = parse_xls(data)
    elif ext == ".csv":
        from app.parsers.excel import parse_csv
        sections = parse_csv(data)
    elif ext in (".vtt", ".srt"):
        from app.parsers.transcript import parse_subtitles
        sections = parse_subtitles(data)
    elif ext in (".txt", ".md"):
        from app.parsers.text import parse_text
        sections = parse_text(data)
    else:
        raise UnsupportedFileError(f"No parser for '{ext}' files")
    return [s for s in sections if s.text.strip()]


def decode_text(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-16", "cp1252"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")
