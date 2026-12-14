# KB Assistant — local PoC

An AI assistant that answers questions from the organization's knowledge-base documents,
with citations showing the passages used, follow-up questions understood in context, and a
refusal message for anything the documents don't cover. Documents live on the server only:
users pick a document from a list in the chat and ask about it. They cannot upload, delete,
open or download files from the UI.

## Quick start

Prerequisites: Python 3.12, [uv](https://docs.astral.sh/uv/), a **Pinecone API key** (`PINECONE_API_KEY` in `.env`),
**[Ollama](https://ollama.com) (running)** for the free local LLM.

```powershell
uv sync                                   # once: install everything into .venv
copy .env.example .env                    # once: then set PINECONE_API_KEY in .env
ollama pull qwen3:8b                      # once: the free local model that writes answers (~5 GB)

uv run uvicorn app.api:app --port 8000    # start the app
```

Open **http://localhost:8000**. The first start downloads the local search models (~2.3 GB, cached afterwards).

### Which LLM writes the answers

Set in `.env` (restart the app after changing):

| `LLM_PROVIDER` | Cost | Speed on a laptop CPU | Notes |
|---|---|---|---|
| `ollama` (default) | Free | ~40 s per answer (first answer after start ~2 min while the model loads) | Runs on this computer; documents never leave it. Model: `OLLAMA_MODEL` (default `qwen3:8b`). A smaller model such as `qwen3:4b` is faster but less accurate. |
| `anthropic` | Paid per use | a few seconds | Claude API: best answer quality. Needs `ANTHROPIC_API_KEY` in `.env` (or `ant auth login`). Model: `ANTHROPIC_MODEL`. |

## Using the chat

| Do this | How |
|---|---|
| Choose a document | Pick it from the **Document** list at the top (or a card on the start screen). Answers then come only from that document. **All documents** searches the whole knowledge base. |
| Ask | Type a question. Answers cite sources as **S1, S2…** — click a chip to see the exact passage used. |
| Follow up | Just keep asking ("what about contractors?", "summarise that as a table"). The previous turns are used to understand the question. |
| Switch document mid-chat | Pick another one from the list; the chat marks the switch and answers from the new document. |
| Chats | Kept in your browser, each with the document it is about; **New chat** starts a fresh conversation. |
| Feedback | 👍 / 👎 under each answer is stored in Pinecone (namespace `kb-feedback`, linked to the question in `kb-queries`). |

## Adding, updating and removing documents (server side)

Put the files in `documents/` (or the SharePoint library) and run the ingestion command:

```powershell
uv run python -m ingestion.run          # adds new files, re-indexes changed ones, removes deleted ones
```

The chat's document list refreshes on its own within 30 seconds.

Supported: PDF (incl. scanned, via OCR), Word `.docx`, Excel `.xlsx/.xlsm/.xls`, `.csv`, `.txt`, `.md`,
transcripts `.vtt/.srt`.

## How it works

```
INGESTION (ingestion/run.py -> app/ingest.py)
  file -> parser (PDF+OCR | Word | Excel/CSV | VTT/SRT | TXT/MD) -> chunks (~300 words, context header)
       -> embeddings (BAAI/bge-m3, local) + keyword vectors (Pinecone-hosted sparse model)
       -> Pinecone: dense index (vectors + chunk text + document records) and sparse index

QUESTION (app/assistant.py)
  greeting? -> friendly reply
  follow-up? -> rewritten as a standalone question using the conversation (LLM)
  hybrid search in Pinecone (dense + sparse index, RRF), limited to the selected document if one is chosen
  -> re-rank (MiniLM cross-encoder) -> top 6
  CHECK 1  nothing above RELEVANCE_THRESHOLD -> refusal (no LLM call)
  the LLM (local Ollama model or Claude) answers ONLY from the passages (+ conversation context),
  as JSON {answerable, answer, source_ids}
  CHECK 2  answerable=false -> refusal
  CHECK 3  no valid citation -> refusal
  -> answer with [S1] markers + sources (document, page/sheet/section, passage)
```

## Project layout

| Path | What it does |
|---|---|
| `web/` | The chat UI (`index.html`, `styles.css`, `app.js`) — served by the API, no build step |
| `app/api.py` | FastAPI: `/chat`, `/feedback`, `/documents` (read-only list: id + name), `/health`; serves the UI |
| `app/assistant.py` | The question flow and the three refusal checks |
| `app/retrieval.py` | Search → re-rank → relevance gate (optional document filter) |
| `app/llm.py` | LLM prompt, structured answer, follow-up rewriting (Ollama or Claude) |
| `app/ingest.py` | Index one file / sync a whole source |
| `app/connectors/` | `local_folder.py` (the `documents/` folder), `sharepoint.py` (Microsoft Graph) |
| `app/parsers/` | One parser per format |
| `app/chunking.py` | Splits sections into chunks; keeps rows and utterances whole |
| `app/embeddings.py` | Local embedding model + re-ranker |
| `app/store.py` | All storage, in Pinecone: chunks, documents, hybrid search, query log, feedback |
| `app/config.py` | All settings, read from `.env` |
| `ingestion/run.py` | Command-line ingestion (folder or SharePoint) |
| `documents/` | The knowledge-base files (server only; never served to the browser) |
| `evals/` | Test questions + evaluation script |
| `scripts/make_sample_docs.py` | Re-creates the fictional sample documents |
| `scripts/make_demo_docs.py` | Creates large fictional demo files (`*_DEMO.docx/.xlsx/.csv`: handbook, security policy, SOP, 600-employee directory, 2,500 sales orders, 1,200 IT assets, 3,000 tickets, ~3,000 training records) |
| `tests/` | Parser and chunker tests |

## Command line

```powershell
uv run python -m ingestion.run                       # sync documents/ (new, changed, deleted files)
uv run python -m ingestion.run --source sharepoint   # sync the SharePoint library from .env
uv run python -m ingestion.run --force               # re-index everything
uv run python -m ingestion.run --reset               # rebuild the index (after changing the embedding model)

uv run pytest                                        # parser/chunker tests
uv run python -m evals.run_eval --retrieval-only     # search quality + refusal gate (no LLM calls)
uv run python -m evals.run_eval                      # full run, answers graded by the configured LLM
```

Replace `evals/questions.json` with 30–50 real questions (about 10 out of scope). The retrieval-only
report prints the lowest in-scope and highest out-of-scope re-rank score: set `RELEVANCE_THRESHOLD`
between them.

## Connecting SharePoint

1. IT creates an Entra ID app registration with the **`Sites.Selected`** application permission
   and grants it read access on the KB site.
2. Fill the `SHAREPOINT_*` values in `.env`.
3. `uv run python -m ingestion.run --source sharepoint`

Each document's permissions are stored in
the `acl` field of its document record in Pinecone (enforced per user in production).

## Moving to production (not in this PoC)

Entra ID SSO and per-user permission filtering · Azure OpenAI embeddings (`EMBEDDING_PROVIDER`)
· Pinecone (dedicated read capacity) or Azure AI Search · Azure AI Document Intelligence for parsing
· scheduled SharePoint sync · Key Vault · monitoring · CI/CD · Teams bot.
