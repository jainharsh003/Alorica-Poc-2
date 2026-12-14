"""The question-answering flow used by the API, the UI and the evaluation script.

    question
      -> greeting / small talk? -> friendly reply
      -> follow-up? -> rewrite as a standalone question (LLM)
      -> retrieve (hybrid search + re-rank)
      -> "summarize / read the document"? -> use passages spread over the whole document
      -> CHECK 1: nothing relevant?            -> refusal (LLM not called)
      -> generate grounded answer (LLM: local Ollama model or Claude)
      -> CHECK 2: model says not answerable?   -> refusal
      -> CHECK 3: answer has no valid citation -> refusal
      -> answer + citations (document name, page/section and the passage used)
"""
from __future__ import annotations

import logging
import re
import time
from dataclasses import asdict, dataclass, field

import anthropic

from app import llm, store
from app.config import settings
from app.retrieval import retrieve

log = logging.getLogger(__name__)

_GREETING = re.compile(
    r"^\s*(hi|hii+|hello|hey|hey there|good (morning|afternoon|evening)|thanks|thank you|thx|"
    r"ok|okay|cool|great|bye|goodbye)\b[\s!.,:)]*(there|team|bot|assistant)?[\s!.,:)]*$",
    re.IGNORECASE,
)

# "How are you?", "who are you", "what can you do", "help" -> a friendly reply, not a refusal.
_SMALL_TALK = re.compile(
    r"^\s*(hi|hello|hey)?[\s,!]*(how are you( doing)?|how('s| is) it going|what'?s up|who are you|"
    r"what are you|what can you do|what do you do|how can you help( me)?|help|help me|"
    r"what can i ask( you)?)\s*(today)?[\s?!.]*$",
    re.IGNORECASE,
)

# Requests about a whole document match no single passage, so they need their own path.
_DOC = r"(the |this |that |my |these |those )?(whole |entire )?(doc|document|file|pdf|policy|policies)s?"
# Always a whole-document request.
_DOC_LEVEL = re.compile(
    r"\b(summari[sz]e|summary|overview|gist|tl;?dr|key (points|takeaways|highlights)|main points|"
    rf"read {_DOC}|(what('s| is)|tell me) {_DOC} (is )?about)\b",
    re.IGNORECASE,
)
# Whole-document only when focused search finds nothing ("what does the policy say about X?"
# is a specific question and should keep its focused passages).
_DOC_LEVEL_WEAK = re.compile(
    rf"\b(what (does|do) {_DOC} (say|contain|cover)|(explain|describe|outline) {_DOC})\b",
    re.IGNORECASE,
)
DOC_LEVEL_MAX_DOCS = 3      # with no scope, summarize all documents only if there are this few
DOC_LEVEL_CHUNKS = 8        # passages sent to the LLM for a document-level request


def _small_talk_reply() -> str:
    try:
        docs = [d["name"] for d in store.list_documents() if d["status"] == "indexed"]
    except Exception:
        docs = []
    if not docs:
        return ("I'm doing well, thanks! I'm the Knowledge Base Assistant. The knowledge base is "
                "empty right now: upload a document and I'll answer questions about it.")
    shown = ", ".join(f"**{n}**" for n in docs[:5]) + (f" and {len(docs) - 5} more" if len(docs) > 5 else "")
    return ("I'm doing well, thanks! I'm the Knowledge Base Assistant. I answer questions using only "
            f"the documents in the knowledge base ({shown}), and I cite the page or section each "
            "answer comes from. Try asking me to *summarize the document*, or ask a specific question.")


@dataclass
class Citation:
    id: str            # "S1" - matches the [S1] markers in the answer
    document: str
    location: str
    score: float
    excerpt: str


@dataclass
class AssistantResponse:
    answer: str
    answerable: bool
    outcome: str                       # answered | refused_no_match | refused_by_llm | greeting | error
    citations: list[Citation] = field(default_factory=list)
    standalone_question: str | None = None
    top_score: float | None = None
    latency_ms: int = 0
    query_id: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def ask(question: str, history: list[dict] | None = None, log_to_db: bool = True,
        doc_ids: list[str] | None = None) -> AssistantResponse:
    """doc_ids: answer only from these documents (None/empty = the whole knowledge base)."""
    started = time.perf_counter()
    history = history or []
    question = question.strip()

    if _GREETING.match(question):
        resp = AssistantResponse(settings.greeting_message, True, "greeting")
    elif _SMALL_TALK.match(question):
        resp = AssistantResponse(_small_talk_reply(), True, "greeting")
    else:
        resp = _answer(question, history, doc_ids)

    resp.latency_ms = int((time.perf_counter() - started) * 1000)
    if log_to_db:
        try:
            resp.query_id = store.log_query(
                question, resp.standalone_question, resp.answer, resp.answerable, resp.outcome,
                resp.top_score, [asdict(c) | {"excerpt": c.excerpt[:300]} for c in resp.citations],
                resp.latency_ms,
            )
        except Exception:  # logging must never break answering
            log.exception("Could not write query log")
    return resp


def _refuse(outcome: str, standalone: str | None, top_score: float | None) -> AssistantResponse:
    return AssistantResponse(settings.refusal_message, False, outcome,
                             standalone_question=standalone, top_score=top_score)


def _answer(question: str, history: list[dict], doc_ids: list[str] | None) -> AssistantResponse:
    try:
        standalone = llm.condense_question(question, history) if history else question
    except (anthropic.APIError, llm.LLMError):
        log.warning("Question rewrite failed; using the original question", exc_info=True)
        standalone = question

    result = retrieve(standalone, doc_ids=doc_ids)
    passages, prompt = result.passages, standalone
    texts = (question, standalone)
    if any(_DOC_LEVEL.search(t) for t in texts) or (
            not result.found and any(_DOC_LEVEL_WEAK.search(t) for t in texts)):
        # "Summarize / read the document": use passages spread over the whole document(s)
        # instead of the few that happen to match the words of the request.
        doc_passages = _document_level_passages(doc_ids)
        if doc_passages:
            names = ", ".join(sorted({p.doc_name for p in doc_passages}))
            passages = doc_passages
            prompt = (f"{standalone}\n\n(The sources are excerpts spread across the whole of: {names}. "
                      "Give a concise overview of about 200 words: one sentence on what the document is "
                      "and its purpose, then 5-8 bullet points with its key rules, roles, and figures.)")
    elif not result.found:                                                # CHECK 1
        return _refuse("refused_no_match", standalone, result.top_score)
    if not passages:
        return _refuse("refused_no_match", standalone, result.top_score)

    try:
        out = llm.generate_answer(prompt, passages, history)
    except llm.LLMError as e:              # Ollama not running, model missing, no Claude key...
        return AssistantResponse(str(e), False, "error",
                                 standalone_question=standalone, top_score=result.top_score)
    except anthropic.AuthenticationError:
        return AssistantResponse(
            "The Claude API key was rejected. Check ANTHROPIC_API_KEY in .env, then restart.",
            False, "error", standalone_question=standalone, top_score=result.top_score,
        )
    except anthropic.APIError as e:
        log.exception("Claude call failed")
        return AssistantResponse(
            f"Sorry, the answer service is unavailable right now ({type(e).__name__}). Please try again.",
            False, "error", standalone_question=standalone, top_score=result.top_score,
        )

    if not out.answerable or not out.answer:                              # CHECK 2
        return _refuse("refused_by_llm", standalone, result.top_score)
    if not out.source_ids:                                                # CHECK 3
        return _refuse("refused_by_llm", standalone, result.top_score)

    citations = []
    for sid in out.source_ids:
        p = passages[int(sid[1:]) - 1]
        citations.append(Citation(
            id=sid, document=p.doc_name, location=p.location,
            score=round(p.rerank_score, 3), excerpt=p.text,
        ))
    return AssistantResponse(out.answer, True, "answered", citations, standalone, result.top_score)


def _document_level_passages(doc_ids: list[str] | None):
    """Which documents a 'summarize the document' request means: the ones in scope, else every
    document if there are only a few, else the most recently added one."""
    if doc_ids:
        targets = list(doc_ids)
    else:
        indexed = [d["id"] for d in store.list_documents() if d["status"] == "indexed"]  # newest first
        targets = indexed if len(indexed) <= DOC_LEVEL_MAX_DOCS else indexed[:1]
    return store.document_passages(targets, DOC_LEVEL_CHUNKS)

