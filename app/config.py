"""Central configuration. Every value can be overridden in `.env`.

Keeping all switchable choices here (embedding model, Pinecone indexes, LLM,
thresholds) is what lets the same code move from the local PoC to production
by changing configuration rather than code.
"""
from pathlib import Path

from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Also export .env into os.environ so libraries that read the environment
# directly (the Anthropic SDK, Hugging Face) see the same values.
load_dotenv(PROJECT_ROOT / ".env")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    # Storage: Pinecone only (both indexes are created on first run if missing).
    # Dense index: chunk vectors + text, plus document records, query log and feedback.
    # Sparse index: keyword vectors for exact-term search.
    pinecone_api_key: str = ""
    pinecone_index: str = "kb-chunks"
    pinecone_sparse_index: str = "kb-chunks-sparse"
    pinecone_sparse_model: str = "pinecone-sparse-english-v0"
    pinecone_namespace: str = "kb"
    pinecone_cloud: str = "aws"
    pinecone_region: str = "us-east-1"

    # Embeddings / re-ranker
    embedding_provider: str = "local"
    embedding_model: str = "BAAI/bge-m3"
    embedding_dim: int = 1024
    embedding_batch_size: int = 8
    embedding_max_seq_length: int = 1024
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L6-v2"

    # Chunking
    chunk_size_words: int = 300
    chunk_overlap_words: int = 50

    # Retrieval and the out-of-scope gate
    retrieval_candidates: int = 30      # from hybrid search
    rerank_candidates: int = 12         # best of those sent to the (slow on CPU) re-ranker
    top_k: int = 6
    relevance_threshold: float = 0.1

    # LLM that writes the answers: "ollama" (free, local) or "anthropic" (Claude API, paid)
    llm_provider: str = "ollama"
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3:8b"
    ollama_num_ctx: int = 8192          # context window; must fit rules + 6 passages + history
    ollama_timeout_s: int = 600        # CPU-only answers can take a while
    anthropic_model: str = "claude-opus-5-5"
    llm_effort: str = "medium"
    llm_max_tokens: int = 4000
    refusal_message: str = (
        "This is outside my knowledge base. I can only answer questions about the KB documents."
    )
    greeting_message: str = (
        "Hi! I'm the Knowledge Base Assistant. Ask me anything about the documents in the knowledge base."
    )

    # Sources
    local_docs_dir: Path = PROJECT_ROOT / "documents"   # indexed with `python -m ingestion.run`
    sharepoint_tenant_id: str = ""
    sharepoint_client_id: str = ""
    sharepoint_client_secret: str = ""
    sharepoint_hostname: str = ""
    sharepoint_site_path: str = ""
    sharepoint_library: str = "Documents"
    sharepoint_folder: str = ""


    def resolved_docs_dir(self) -> Path:
        p = Path(self.local_docs_dir)
        return p if p.is_absolute() else PROJECT_ROOT / p


settings = Settings()
