"""Spreadsheet parser (.xlsx/.xlsm/.xls/.csv).

Spreadsheets break naive RAG: a row like "Gold | 4h | 99.9%" means nothing
without its column headers. So every row is written as
"Header: value | Header: value", and the sheet name + column list is kept as
the section heading so it is repeated in every chunk.
"""
import csv
import io
from datetime import date, datetime, time

from app.models import Section
from app.parsers import decode_text

ROWS_PER_SECTION = 40


def _fmt(v) -> str:
    if v is None:
        return ""
    if isinstance(v, datetime):
        return v.date().isoformat() if v.time() == time(0) else v.isoformat(sep=" ", timespec="minutes")
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, float):
        return f"{int(v)}" if v.is_integer() else f"{round(v, 4)}"
    if isinstance(v, bool):
        return "Yes" if v else "No"
    return " ".join(str(v).split())


def _rows_to_sections(sheet_name: str, rows: list[list[str]], label: str = "Sheet") -> list[Section]:
    # Keep each row's real spreadsheet row number (1-based) so citations point to the right rows.
    numbered = [(n, r) for n, r in enumerate(rows, start=1) if any(c for c in r)]
    if not numbered:
        return []
    # Header = first row with at least two filled cells (skips title rows above a table).
    header_idx = next((i for i, (_, r) in enumerate(numbered) if sum(1 for c in r if c) >= 2), 0)
    preamble = [" ".join(c for c in r if c) for _, r in numbered[:header_idx]]
    header = [h or f"Column {i + 1}" for i, h in enumerate(numbered[header_idx][1])]
    body = numbered[header_idx + 1:]

    where = f"{label} '{sheet_name}'" if sheet_name else label
    heading = f"{where}. Columns: {', '.join(header)}"
    if preamble:
        heading = f"{' / '.join(preamble)}. {heading}"

    if not body:  # a list of values without a header/body split
        return [Section(text=" | ".join(header), heading=heading, location=where, kind="table")]

    sections = []
    for start in range(0, len(body), ROWS_PER_SECTION):
        block = body[start:start + ROWS_PER_SECTION]
        lines = []
        for _, r in block:
            pairs = [f"{h}: {v}" for h, v in zip(header, r) if v]
            if pairs:
                lines.append(" | ".join(pairs))
        if lines:
            sections.append(Section(
                text="\n".join(lines),
                heading=heading,
                location=f"{where}, rows {block[0][0]}-{block[-1][0]}",
                kind="table",
            ))
    return sections


def parse_xlsx(data: bytes) -> list[Section]:
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    sections = []
    try:
        for ws in wb.worksheets:
            if getattr(ws, "sheet_state", "visible") != "visible":
                continue
            rows = [[_fmt(c) for c in row] for row in ws.iter_rows(values_only=True)]
            sections += _rows_to_sections(ws.title, rows)
    finally:
        wb.close()
    return sections


def parse_xls(data: bytes) -> list[Section]:
    import xlrd
    book = xlrd.open_workbook(file_contents=data)
    sections = []
    for sh in book.sheets():
        if sh.visibility != 0:
            continue
        rows = []
        for r in range(sh.nrows):
            out = []
            for c in range(sh.ncols):
                cell = sh.cell(r, c)
                if cell.ctype == xlrd.XL_CELL_DATE:
                    out.append(_fmt(xlrd.xldate.xldate_as_datetime(cell.value, book.datemode)))
                else:
                    out.append(_fmt(cell.value if cell.value != "" else None))
            rows.append(out)
        sections += _rows_to_sections(sh.name, rows)
    return sections


def parse_csv(data: bytes) -> list[Section]:
    text = decode_text(data)
    rows = [[_fmt(c) for c in r] for r in csv.reader(io.StringIO(text))]
    return _rows_to_sections("", rows, label="Table")
