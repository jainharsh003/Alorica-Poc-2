"""HTTP API + web UI for the KB Assistant.

The knowledge base is managed on the server only: documents are added, changed and
removed with `python -m ingestion.run`. The UI can list the indexed documents (id and
name only) to choose which one to ask about; it cannot upload, delete, open or
download files.

Run:   uv run uvicorn app.api:app --port 8000
Open:  http://localhost:8000        (chat UI)
Docs:  http://localhost:8000/docs   (API reference)
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app import assistant, store
from app.config import settings
from app.embeddings import get_embedder, get_reranker

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("kb-api")

WEB_DIR = Path(__file__).resolve().parent.parent / "web"


@asynccontextmanager
async def lifespan(_: FastAPI):
    store.init_store()
    log.info("Loading embedding model and re-ranker...")
    get_embedder()
    get_reranker()
    log.info("Ready: open http://localhost:8000")
    yield


app = FastAPI(title="KB Assistant API", version="0.2.0", lifespan=lifespan)


# ---------- request models ----------
class Turn(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    history: list[Turn] = Field(default_factory=list, max_length=40)
    doc_ids: list[str] = Field(default_factory=list, max_length=200,
                               description="Answer only from these documents (empty = all documents)")


class FeedbackRequest(BaseModel):
    query_id: str = Field(min_length=1, max_length=64)
    rating: Literal[-1, 1]
    comment: str | None = Field(default=None, max_length=2000)


# ---------- chat ----------
@app.get("/health")
def health():
    try:
        llm = (f"Local · {settings.ollama_model}" if settings.llm_provider == "ollama"
               else f"Claude · {settings.anthropic_model}")
        return {"status": "ok", "llm": llm, "llm_provider": settings.llm_provider, **store.stats()}
    except Exception as e:
        raise HTTPException(503, f"Pinecone unavailable: {e}")


@app.post("/chat")
async def chat(req: ChatRequest):
    # The models and Claude calls are blocking; run them off the event loop.
    resp = await run_in_threadpool(
        assistant.ask, req.question, [t.model_dump() for t in req.history], True, req.doc_ids or None
    )
    return resp.to_dict()


@app.post("/feedback")
def feedback(req: FeedbackRequest):
    store.add_feedback(req.query_id, req.rating, req.comment)
    return {"status": "saved"}


# ---------- documents (read-only) ----------
@app.get("/documents")
def documents():
    """Documents the user can choose to ask about: indexed ones only, id and name only
    (no paths, links or file contents)."""
    return [{"id": d["id"], "name": d["name"]} for d in store.list_documents() if d["status"] == "indexed"]


# ---------- web UI ----------
@app.get("/", include_in_schema=False)
def index():
    return FileResponse(WEB_DIR / "index.html")


app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")
