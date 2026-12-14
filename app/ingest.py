"""Indexing of one file and of a whole source.

Used by both the command line (ingestion/run.py) and the upload / sync endpoints
of the API, so a file is processed exactly the same way however it arrives.
"""
from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field

from app import store
from app.chunking import chunk_sections
from app.config import settings
from app.connectors.base import Connector
from app.embeddings import get_embedder
from app.models import SourceFile
from app.parsers import parse_file


@dataclass
class FileResult:
    doc_id: str
    name: str
    path: str
    status: str            # added | updated | unchanged | empty | failed
    sections: int = 0
    chunks: int = 0
    seconds: float = 0.0
    error: str | None = None


@dataclass
class SyncResult:
    files: list[FileResult] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)

    def counts(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for f in self.files:
            out[f.status] = out.get(f.status, 0) + 1
        if self.removed:
            out["removed"] = len(self.removed)
        return out


def _is_current(prev: dict | None, model: str) -> bool:
    return bool(prev) and prev["status"] != "failed" and prev["embed_model"] == model


def ingest_file(connector: Connector, f: SourceFile, prev: dict | None = None, force: bool = False) -> FileResult:
    """Download, parse, chunk, embed and store one file. Never raises: failures are recorded."""
    embedder = get_embedder()
    t0 = time.perf_counter()
    result = FileResult(doc_id=f.doc_id, name=f.name, path=f.path, status="unchanged")

    if not force and _is_current(prev, embedder.model_name) and prev["version"] == f.version:
        return result
    try:
        data = connector.read_bytes(f)
        digest = hashlib.sha256(data).hexdigest()
        if not force and _is_current(prev, embedder.model_name) and prev["content_hash"] == digest:
            store.update_document_version(f)          # touched, but the same bytes
            return result

        sections = parse_file(f.name, data)
        chunks = chunk_sections(f.name, sections, settings.chunk_size_words, settings.chunk_overlap_words)
        vectors = embedder.embed_documents([c.embed_text for c in chunks]) if chunks else []
        store.upsert_document(f, digest, chunks, vectors, embedder.model_name)

        result.sections, result.chunks = len(sections), len(chunks)
        if chunks:
            result.status = "updated" if prev else "added"
        else:
            result.status = "empty"
            result.error = "No readable text found (blank, image-only without legible text, or unsupported layout)"
    except Exception as e:  # one bad file must never stop the others
        result.status, result.error = "failed", f"{type(e).__name__}: {e}"
        store.mark_failed(f, result.error)
    result.seconds = round(time.perf_counter() - t0, 1)
    return result


def sync_source(connector: Connector, force: bool = False, delete_missing: bool = True,
                on_file=None) -> SyncResult:
    """Bring the index in line with the source: add new, re-index changed, remove deleted files."""
    known = store.get_document_states(connector.name)
    out = SyncResult()
    seen: set[str] = set()
    for f in connector.list_files():
        seen.add(f.doc_id)
        r = ingest_file(connector, f, known.get(f.doc_id), force)
        out.files.append(r)
        if on_file:
            on_file(r)
    if delete_missing:
        out.removed = [doc_id for doc_id in known if doc_id not in seen]
        store.delete_documents(out.removed)
    return out
