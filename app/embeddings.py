"""Embedding model and re-ranker, behind small interfaces.

PoC: BAAI/bge-m3 (free, local, 1024-dim) + ms-marco-MiniLM-L6-v2 re-ranker (local, fast on CPU).
Production: add an AzureOpenAIEmbedder with the same methods and set
EMBEDDING_PROVIDER=azure_openai - nothing else changes (then re-index once).
"""
from __future__ import annotations

import os
from abc import ABC, abstractmethod
from functools import lru_cache

from app.config import settings

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")


class Embedder(ABC):
    model_name: str
    dim: int

    @abstractmethod
    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    @abstractmethod
    def embed_query(self, text: str) -> list[float]: ...


class LocalEmbedder(Embedder):
    def __init__(self, model_name: str, dim: int):
        from sentence_transformers import SentenceTransformer
        self.model_name = model_name
        self.model = SentenceTransformer(model_name, device="cpu")
        # bge-m3 accepts 8192 tokens, but our chunks are ~400 tokens; a lower cap keeps CPU fast.
        self.model.max_seq_length = settings.embedding_max_seq_length
        get_dim = getattr(self.model, "get_embedding_dimension", None) or self.model.get_sentence_embedding_dimension
        self.dim = get_dim()
        if self.dim != dim:
            raise ValueError(
                f"{model_name} produces {self.dim}-dim vectors but EMBEDDING_DIM={dim}. "
                "Fix EMBEDDING_DIM (and re-create the database) so they match."
            )

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        vecs = self.model.encode(
            texts,
            batch_size=settings.embedding_batch_size,
            normalize_embeddings=True,   # unit vectors -> cosine similarity
            show_progress_bar=len(texts) > 32,
        )
        return vecs.tolist()

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]


@lru_cache(maxsize=1)
def get_embedder() -> Embedder:
    if settings.embedding_provider == "local":
        return LocalEmbedder(settings.embedding_model, settings.embedding_dim)
    raise NotImplementedError(
        f"EMBEDDING_PROVIDER='{settings.embedding_provider}' is planned for production. "
        "Use 'local' for the PoC."
    )


class Reranker:
    """Cross-encoder: reads the question and a passage together and scores relevance 0-1.

    Much more accurate than vector similarity alone, and its score is what the
    out-of-scope gate uses to decide "nothing relevant in the KB".
    """

    def __init__(self, model_name: str):
        from sentence_transformers import CrossEncoder
        self.model = CrossEncoder(model_name, device="cpu", max_length=512)

    def score(self, query: str, passages: list[str]) -> list[float]:
        if not passages:
            return []
        import torch
        with torch.inference_mode():
            raw = self.model.predict(
                [(query, p) for p in passages], batch_size=16, show_progress_bar=False,
                activation_fn=torch.nn.Sigmoid(),   # always a 0-1 relevance probability
            )
        return [float(s) for s in raw]


@lru_cache(maxsize=1)
def get_reranker() -> Reranker:
    return Reranker(settings.reranker_model)
