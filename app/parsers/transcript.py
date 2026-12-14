"""Meeting transcript parser for WebVTT (.vtt, e.g. Teams exports) and SubRip (.srt).

Cues are grouped into time windows so each chunk is a coherent stretch of the
conversation, keeps who said what ("Priya: ..."), and cites a timestamp range.
"""
import re

from app.models import Section
from app.parsers import decode_text

WINDOW_WORDS = 250

_TS = re.compile(
    r"(?P<start>(?:\d+:)?\d{1,2}:\d{2}[.,]\d{3})\s*-->\s*(?P<end>(?:\d+:)?\d{1,2}:\d{2}[.,]\d{3})"
)
_VOICE = re.compile(r"<v(?:\.[^ >]*)?\s+([^>]+)>")
_TAG = re.compile(r"</?[^>]+>")


def _short_ts(ts: str) -> str:
    ts = ts.replace(",", ".").split(".")[0]
    parts = ts.split(":")
    if len(parts) == 2:
        parts = ["00"] + parts
    return ":".join(p.zfill(2) for p in parts)


def _cues(text: str):
    """Yield (start, end, speaker, words) for each cue."""
    blocks = re.split(r"\n\s*\n", text.replace("\r\n", "\n"))
    for block in blocks:
        lines = [l.strip() for l in block.strip().split("\n") if l.strip()]
        ts_idx = next((i for i, l in enumerate(lines) if _TS.search(l)), None)
        if ts_idx is None:
            continue
        m = _TS.search(lines[ts_idx])
        speaker, parts = "", []
        for raw in lines[ts_idx + 1:]:
            v = _VOICE.search(raw)
            if v:
                speaker = v.group(1).strip()
            parts.append(_TAG.sub("", raw).strip())
        words = " ".join(p for p in parts if p)
        if not speaker:  # "Name: text" style
            sm = re.match(r"^([A-Z][\w.' -]{1,40}):\s+(.*)$", words)
            if sm:
                speaker, words = sm.group(1), sm.group(2)
        if words:
            yield _short_ts(m.group("start")), _short_ts(m.group("end")), speaker, words


def parse_subtitles(data: bytes) -> list[Section]:
    text = decode_text(data)
    sections: list[Section] = []
    lines: list[str] = []
    start = end = None
    count = 0
    last_speaker = None
    speakers: set[str] = set()

    def flush():
        nonlocal lines, start, count, last_speaker
        if lines:
            sections.append(Section(
                text="\n".join(lines),
                location=f"Transcript {start}-{end}",
                heading="Meeting transcript",
                kind="table",  # split on whole lines only, never mid-utterance
            ))
        lines, start, count, last_speaker = [], None, 0, None

    for s, e, speaker, words in _cues(text):
        if start is None:
            start = s
        end = e
        if speaker:
            speakers.add(speaker)
        if speaker and speaker == last_speaker and lines:
            lines[-1] += " " + words  # merge consecutive cues from the same person
        else:
            lines.append(f"{speaker}: {words}" if speaker else words)
        last_speaker = speaker
        count += len(words.split())
        if count >= WINDOW_WORDS:
            flush()
    flush()

    if speakers:
        names = ", ".join(sorted(speakers))
        for sec in sections:
            sec.heading = f"Meeting transcript. Participants: {names}"
    return sections
