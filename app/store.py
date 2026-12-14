"""Storage: everything lives in Pinecone (no database server).

Two serverless indexes:

  PINECONE_INDEX (dense, cosine, EMBEDDING_DIM)
    namespace "<ns>"            one record per chunk: bge-m3 vector + metadata
                                (doc_id, doc_name, chunk_index, location, heading, text, ...)
    namespace "<ns>-documents"  one record per document: status, version, content hash, ...
    namespace "<ns>-queries"    query log (question, answer, outcome, sources, latency)
    namespace "<ns>-feedback"   thumbs up / down on answers

  PINECONE_SPARSE_INDEX (sparse, dotproduct)
    namespace "<ns>"            one keyword vector per chunk (Pinecone's hosted
                                pinecone-sparse-english-v0 model): finds exact terms such
                                as ticket IDs, employee IDs and policy codes.

Records that are not chunks (documents, queries, feedback) carry a constant placeholder
vector: Pinecone needs one, but they are only ever read by id, never searched.

Chunk ids are "<document key>#<chunk number>", so all chunks of a document can be
listed by prefix and replaced or removed together.
"""
from __future__ import annotations

import hashlib
import json
import logging
import time
import uuid
from datetime import datetime, timezone
from functools import lru_cache

from pinecone import NotFoundException, Pinecone, PineconeApiException, ServerlessSpec

from app.config import settings
from app.models import Chunk, Passage, SourceFile

log = logging.getLogger("kb-store")

UPSERT_BATCH = 100     # keeps each request well under Pinecone's 2 MB limit
FETCH_BATCH = 100      # ids are sent in the URL
DELETE_BATCH = 1000    # Pinecone's maximum ids per delete call
SPARSE_BATCH = 96      # the sparse model's maximum inputs per call
MAX_TEXT = 30_000      # characters kept in one metadata field (Pinecone allows 40 KB per record)


# ---------------------------------------------------------------- clients and namespaces
@lru_cache(maxsize=1)
def _pinecone() -> Pinecone:
    if not settings.pinecone_api_key:
        raise RuntimeError("PINECONE_API_KEY is not set. Add it to .env (https://app.pinecone.io).")
    return Pinecone(api_key=settings.pinecone_api_key)


@lru_cache(maxsize=1)
def _dense():
    return _pinecone().Index(settings.pinecone_index)


@lru_cache(maxsize=1)
def _sparse():
    return _pinecone().Index(settings.pinecone_sparse_index)


def _ns(kind: str = "") -> str:
    return f"{settings.pinecone_namespace}-{kind}" if kind else settings.pinecone_namespace


CHUNKS, DOCS, QUERIES, FEEDBACK = "", "documents", "queries", "feedback"


@lru_cache(maxsize=1)
def _placeholder() -> list[float]:
    return [1.0] + [0.0] * (settings.embedding_dim - 1)


def _doc_key(doc_id: str) -> str:
    """Pinecone ids must be plain ASCII; document ids are file paths, so hash them."""
    return hashlib.sha1(doc_id.encode("utf-8")).hexdigest()[:24]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _iso(value) -> str:
    return value.isoformat() if isinstance(value, datetime) else (value or "")


def _clean(meta: dict) -> dict:
    """Pinecone metadata cannot hold nulls."""
    return {k: v for k, v in meta.items() if v is not None}


# ---------------------------------------------------------------- low-level helpers
def _retry(fn, *args, **kwargs):
    """Retry briefly on rate limits and transient server errors."""
    for attempt in range(5):
        try:
            return fn(*args, **kwargs)
        except PineconeApiException as e:
            status = getattr(e, "status", None)
            if status in (429, 500, 502, 503, 504) and attempt < 4:
                time.sleep(2 ** attempt)
                continue
            raise


def _upsert(index, records: list[dict], namespace: str) -> None:
    for start in range(0, len(records), UPSERT_BATCH):
        _retry(index.upsert, vectors=records[start:start + UPSERT_BATCH], namespace=namespace, show_progress=False)


def _list_ids(index, namespace: str, prefix: str | None = None) -> list[str]:
    try:
        ids: list[str] = []
        for page in index.list(prefix=prefix, namespace=namespace):
            ids.extend(getattr(item, "id", item) for item in getattr(page, "vectors", page))
        return ids
    except NotFoundException:
        return []           # namespace not created yet


def _fetch(index, ids: list[str], namespace: str) -> dict:
    out = {}
    for start in range(0, len(ids), FETCH_BATCH):
        try:
            out.update(_retry(index.fetch, ids=ids[start:start + FETCH_BATCH], namespace=namespace).vectors)
        except NotFoundException:
            pass
    return out


def _delete(index, ids: list[str], namespace: str) -> None:
    for start in range(0, len(ids), DELETE_BATCH):
        try:
            _retry(index.delete, ids=ids[start:start + DELETE_BATCH], namespace=namespace)
        except NotFoundException:
            pass


def _sparse_embed(texts: list[str], input_type: str) -> list[dict]:
    out = []
    for start in range(0, len(texts), SPARSE_BATCH):
        res = _retry(
            _pinecone().inference.embed, model=settings.pinecone_sparse_model,
            inputs=texts[start:start + SPARSE_BATCH],
            parameters={"input_type": input_type, "truncate": "END", "max_tokens_per_sequence": 2048},
        )
        out.extend({"indices": list(e.sparse_indices), "values": list(e.sparse_values)} for e in res.data)
    return out


# ---------------------------------------------------------------- setup
def init_store() -> None:
    """Create both indexes on first run; refuse to start if the dense dimension is wrong."""
    pc = _pinecone()
    spec = ServerlessSpec(cloud=settings.pinecone_cloud, region=settings.pinecone_region)
    if not pc.has_index(settings.pinecone_index):
        log.info("Creating Pinecone index '%s' (%s-dim, cosine)...", settings.pinecone_index, settings.embedding_dim)
        pc.create_index(name=settings.pinecone_index, dimension=settings.embedding_dim, metric="cosine", spec=spec)
    if not pc.has_index(settings.pinecone_sparse_index):
        log.info("Creating Pinecone keyword index '%s' (sparse)...", settings.pinecone_sparse_index)
        pc.create_index(name=settings.pinecone_sparse_index, metric="dotproduct", vector_type="sparse", spec=spec)
    dim = pc.describe_index(settings.pinecone_index).dimension
    if dim != settings.embedding_dim:
        raise RuntimeError(
            f"Pinecone index '{settings.pinecone_index}' holds {dim}-dim vectors but "
            f"EMBEDDING_DIM={settings.embedding_dim}. Point PINECONE_INDEX at a new index name "
            "(or delete this one), then run `python -m ingestion.run --reset`."
        )


def reset_store(keep_logs: bool = True) -> None:
    """Remove every document and chunk (and, unless keep_logs, the query log and feedback)."""
    init_store()
    targets = [(_dense(), _ns(CHUNKS)), (_dense(), _ns(DOCS)), (_sparse(), _ns(CHUNKS))]
    if not keep_logs:
        targets += [(_dense(), _ns(QUERIES)), (_dense(), _ns(FEEDBACK))]
    for index, ns in targets:
        try:
            index.delete(delete_all=True, namespace=ns)
        except NotFoundException:
            pass


# ---------------------------------------------------------------- documents
def _doc_record(f: SourceFile, **fields) -> dict:
    meta = {
        "doc_id": f.doc_id, "source": f.source, "name": f.name, "path": f.path, "url": f.url,
        "version": f.version, "modified_at": _iso(f.modified_at), "size_bytes": int(f.size or 0),
        "acl": json.dumps(f.acl), "indexed_at": _now(), "chunk_count": 0, "error": "",
        "content_hash": "", "embed_model": "",
    }
    meta.update(fields)
    return {"id": _doc_key(f.doc_id), "values": _placeholder(), "metadata": _clean(meta)}


def _all_documents() -> list[dict]:
    recs = _fetch(_dense(), _list_ids(_dense(), _ns(DOCS)), _ns(DOCS))
    docs = []
    for rec in recs.values():
        m = dict(rec.metadata or {})
        m["id"] = m.pop("doc_id", rec.id)
        m["chunk_count"] = int(m.get("chunk_count", 0))
        m["size_bytes"] = int(m.get("size_bytes", 0))
        docs.append(m)
    return docs


def _delete_chunks(doc_id: str, keep: set[str] | None = None) -> None:
    prefix = _doc_key(doc_id) + "#"
    for index in (_dense(), _sparse()):
        stale = [i for i in _list_ids(index, _ns(CHUNKS), prefix) if not keep or i not in keep]
        _delete(index, stale, _ns(CHUNKS))


# ---------- ingestion
def get_document_states(source: str) -> dict[str, dict]:
    return {d["id"]: d for d in _all_documents() if d.get("source") == source}


def upsert_document(f: SourceFile, content_hash: str, chunks: list[Chunk],
                    embeddings: list[list[float]], embed_model: str) -> None:
    """Replace a document and all its chunks.

    Chunk ids are stable (document key + chunk number), so the new version overwrites
    the old one in place; leftover chunks of a longer old version are removed after.
    The document record is written last: if anything fails before it, the record still
    shows the old version and the next sync re-indexes the file.
    """
    key = _doc_key(f.doc_id)
    ids = [f"{key}#{c.index:05d}" for c in chunks]
    if chunks:
        common = {"doc_id": f.doc_id, "doc_name": f.name, "doc_path": f.path, "url": f.url}
        dense = [
            {"id": i, "values": list(map(float, e)),
             "metadata": common | {"chunk_index": c.index, "location": c.location, "heading": c.heading,
                                   "text": c.text[:MAX_TEXT]}}
            for i, c, e in zip(ids, chunks, embeddings)
        ]
        sparse = [
            {"id": i, "sparse_values": sv, "metadata": {"doc_id": f.doc_id}}
            for i, sv in zip(ids, _sparse_embed([c.embed_text for c in chunks], "passage"))
            if sv["indices"]
        ]
        _upsert(_dense(), dense, _ns(CHUNKS))
        _upsert(_sparse(), sparse, _ns(CHUNKS))
    _delete_chunks(f.doc_id, keep=set(ids))
    _upsert(_dense(), [_doc_record(f, status="indexed" if chunks else "empty", chunk_count=len(chunks),
                                   content_hash=content_hash, embed_model=embed_model)], _ns(DOCS))


def update_document_version(f: SourceFile) -> None:
    """File touched but bytes identical: record the new version, skip re-embedding."""
    _retry(_dense().update, id=_doc_key(f.doc_id), namespace=_ns(DOCS), set_metadata=_clean({
        "version": f.version, "modified_at": _iso(f.modified_at), "url": f.url, "path": f.path,
        "name": f.name, "acl": json.dumps(f.acl),
    }))


def mark_failed(f: SourceFile, error: str) -> None:
    _delete_chunks(f.doc_id)
    _upsert(_dense(), [_doc_record(f, status="failed", error=error[:2000])], _ns(DOCS))


def delete_documents(doc_ids: list[str]) -> None:
    for doc_id in doc_ids:
        _delete_chunks(doc_id)
        _delete(_dense(), [_doc_key(doc_id)], _ns(DOCS))


def list_documents() -> list[dict]:
    """All documents, newest first."""
    return sorted(_all_documents(), key=lambda d: (d.get("indexed_at", ""), d.get("name", "")), reverse=True)


def get_document(doc_id: str) -> dict | None:
    rec = _fetch(_dense(), [_doc_key(doc_id)], _ns(DOCS)).get(_doc_key(doc_id))
    if not rec:
        return None
    m = dict(rec.metadata or {})
    m["id"] = m.pop("doc_id", doc_id)
    return m


def stats() -> dict:
    docs = _all_documents()
    return {
        "documents": sum(d.get("status") == "indexed" for d in docs),
        "failed": sum(d.get("status") == "failed" for d in docs),
        "chunks": sum(d["chunk_count"] for d in docs if d.get("status") == "indexed"),
    }


# ---------------------------------------------------------------- retrieval
def _passage(rec_id: str, m: dict, rrf: float = 0.0, rerank: float = 0.0) -> Passage:
    return Passage(
        chunk_id=rec_id, doc_id=m.get("doc_id", ""), doc_name=m.get("doc_name", ""),
        doc_path=m.get("doc_path", ""), url=m.get("url", ""), location=m.get("location", ""),
        heading=m.get("heading", ""), text=m.get("text", ""), rrf_score=rrf, rerank_score=rerank,
    )


def hybrid_search(query_vec: list[float], query_text: str, k: int, rrf_k: int = 60,
                  doc_ids: list[str] | None = None) -> list[Passage]:
    """Vector search + keyword search (both in Pinecone), merged with Reciprocal Rank Fusion.

    Vectors find paraphrases ("time off" ~ "annual leave"); keywords find exact
    terms vectors miss (policy codes, product names, ticket IDs). RRF merges the
    two rankings without needing their scores to be comparable.
    """
    scope = list(doc_ids or [])
    flt = {"doc_id": {"$in": scope}} if scope else None
    try:
        res = _retry(_dense().query, vector=list(map(float, query_vec)), top_k=k, namespace=_ns(CHUNKS),
                     filter=flt, include_metadata=True)
        dense = [(m.id, m.metadata or {}) for m in res.matches]
    except NotFoundException:
        dense = []               # nothing indexed yet
    try:
        sv = _sparse_embed([query_text], "query")[0]
        res = _retry(_sparse().query, sparse_vector=sv, top_k=k, namespace=_ns(CHUNKS), filter=flt) \
            if sv["indices"] else None
        keyword_ids = [m.id for m in res.matches] if res else []
    except NotFoundException:
        keyword_ids = []
    except Exception:           # keyword search is a booster: answer from vectors alone if it fails
        log.warning("Keyword search failed; using vector search only", exc_info=True)
        keyword_ids = []

    dense_ids = [i for i, _ in dense]
    fused: dict[str, float] = {}
    for ranking in (dense_ids, keyword_ids):
        for rank, cid in enumerate(ranking):
            fused[cid] = fused.get(cid, 0.0) + 1.0 / (rrf_k + rank + 1)
    # The best few hits of EACH search always come first: an exact keyword match (a ticket or
    # employee ID) that vectors miss entirely would otherwise sink below chunks both searches
    # rank as merely "ok", and fall outside the candidates the re-ranker gets to see.
    protected = set(dense_ids[:3]) | set(keyword_ids[:3])
    top = sorted(fused, key=lambda c: (c not in protected, -fused[c]))[:k]
    meta = dict(dense)
    missing = [i for i in top if i not in meta]          # keyword-only hits: text lives with the dense record
    meta.update({i: r.metadata or {} for i, r in _fetch(_dense(), missing, _ns(CHUNKS)).items()})
    return [_passage(cid, meta[cid], rrf=fused[cid]) for cid in top if cid in meta]


def document_passages(doc_ids: list[str], max_chunks: int = 8) -> list[Passage]:
    """Evenly spaced chunks covering whole documents, in reading order.
    Used for "summarize / read this document" requests, which match no single passage."""
    if not doc_ids:
        return []
    rows = []
    for doc_id in doc_ids:
        ids = _list_ids(_dense(), _ns(CHUNKS), _doc_key(doc_id) + "#")
        rows += [(r.id, r.metadata or {}) for r in _fetch(_dense(), ids, _ns(CHUNKS)).values()]
    rows.sort(key=lambda r: (r[1].get("doc_name", ""), int(r[1].get("chunk_index", 0))))
    if len(rows) > max_chunks:
        step = len(rows) / max_chunks
        rows = [rows[int(i * step)] for i in range(max_chunks)]
    return [_passage(i, m, rerank=1.0) for i, m in rows]


# ---------------------------------------------------------------- logging
def log_query(question: str, standalone: str | None, answer: str, answerable: bool, outcome: str,
              top_score: float | None, sources: list[dict], latency_ms: int) -> str:
    query_id = f"q-{uuid.uuid4().hex}"
    _upsert(_dense(), [{"id": query_id, "values": _placeholder(), "metadata": _clean({
        "asked_at": _now(), "question": question[:4000], "standalone_question": (standalone or "")[:4000],
        "answer": answer[:MAX_TEXT // 2], "answerable": answerable, "outcome": outcome,
        "top_score": float(top_score) if top_score is not None else None,
        "sources": json.dumps(sources)[:MAX_TEXT // 3], "latency_ms": int(latency_ms),
    })}], _ns(QUERIES))
    return query_id


def add_feedback(query_id: str, rating: int, comment: str | None) -> None:
    _upsert(_dense(), [{"id": f"fb-{uuid.uuid4().hex}", "values": _placeholder(), "metadata": _clean({
        "query_id": query_id, "rating": int(rating), "comment": comment, "created_at": _now(),
    })}], _ns(FEEDBACK))
