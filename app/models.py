"""Plain data objects passed between the pipeline stages."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class SourceFile:
    """A file as listed by a connector (before download)."""

    source: str            # "local" | "sharepoint"
    item_id: str           # stable id inside the source (relative path, Graph item id)
    name: str              # file name, e.g. "Leave Policy.docx"
    path: str              # human-readable location, e.g. "KB/HR/Leave Policy.docx"
    url: str               # link users click in citations (SharePoint webUrl or file:// URI)
    version: str           # changes whenever the file changes (mtime+size, or SharePoint cTag)
    modified_at: datetime | None = None
    size: int = 0
    acl: list[dict] = field(default_factory=list)  # who may read it (stored now, enforced in prod)

    @property
    def doc_id(self) -> str:
        return f"{self.source}:{self.item_id}"

    @property
    def extension(self) -> str:
        return "." + self.name.rsplit(".", 1)[-1].lower() if "." in self.name else ""


@dataclass
class Section:
    """A logical piece of a parsed document (a page, a heading section, a block of sheet rows...)."""

    text: str
    location: str = ""   # shown in citations: "Page 3", "Sheet 'Rates', rows 2-26", "00:04:10-00:07:55"
    heading: str = ""    # context repeated in every chunk: heading path, sheet + column names, speaker info
    kind: str = "text"   # "text" -> split on paragraphs; "table" -> split on whole rows only


@dataclass
class Chunk:
    index: int
    text: str            # what the LLM reads
    embed_text: str      # what gets embedded: text + document/section context
    location: str
    heading: str = ""


@dataclass
class Passage:
    """A retrieved chunk with its document metadata and scores."""

    chunk_id: str        # Pinecone record id: "<document key>#<chunk number>"
    doc_id: str
    doc_name: str
    doc_path: str
    url: str
    location: str
    heading: str
    text: str
    rrf_score: float = 0.0
    rerank_score: float = 0.0
