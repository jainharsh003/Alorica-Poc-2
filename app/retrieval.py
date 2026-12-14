"""Finds the passages that answer a question, or decides that none exist.

Steps:
1. Embed the question (bge-m3).
2. Hybrid search in Pinecone: vector + keyword indexes, merged with RRF (top 30, best 12 kept).
3. Re-rank the candidates with a cross-encoder (MiniLM) -> relevance 0-1.
4. Keep the best TOP_K passages that clear RELEVANCE_THRESHOLD.
   If none clear it, the question is outside the knowledge base: the caller
   refuses WITHOUT calling the LLM (cheap, fast, and no chance of a made-up answer).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from app import store
from app.config import settings
from app.embeddings import get_embedder, get_reranker
from app.models import Passage


@dataclass
class RetrievalResult:
    passages: list[Passage] = field(default_factory=list)   # relevant passages, best first
    top_score: float = 0.0                                   # best re-rank score seen (even if below threshold)
    candidates: int = 0

    @property
    def found(self) -> bool:
        return bool(self.passages)


def retrieve(question: str, top_k: int | None = None, threshold: float | None = None,
             doc_ids: list[str] | None = None) -> RetrievalResult:
    """doc_ids: limit the search to these documents (None or empty = the whole knowledge base)."""
    top_k = top_k or settings.top_k
    threshold = settings.relevance_threshold if threshold is None else threshold

    query_vec = get_embedder().embed_query(question)
    candidates = store.hybrid_search(query_vec, question, settings.retrieval_candidates, doc_ids=doc_ids)
    # Only the best fused candidates go to the re-ranker: it dominates CPU time.
    candidates = candidates[:settings.rerank_candidates]
    if not candidates:
        return RetrievalResult()

    # The re-ranker sees the same context the embedder saw (heading + text).
    scores = get_reranker().score(
        question, [f"{c.doc_name}\n{c.heading}\n{c.text}".strip() for c in candidates]
    )
    for c, s in zip(candidates, scores):
        c.rerank_score = s
    ranked = sorted(candidates, key=lambda c: c.rerank_score, reverse=True)

    relevant = [c for c in ranked[:top_k] if c.rerank_score >= threshold]
    return RetrievalResult(passages=relevant, top_score=ranked[0].rerank_score, candidates=len(candidates))
