"""Ingest documents into the knowledge base from the command line.

    uv run python -m ingestion.run                      # the documents folder (LOCAL_DOCS_DIR)
    uv run python -m ingestion.run --source sharepoint  # SharePoint library from .env
    uv run python -m ingestion.run --force              # re-index everything
    uv run python -m ingestion.run --reset              # wipe the index first (after changing the embedding model)

Files can also be added from the chat UI (upload) - both paths use app/ingest.py.

Incremental: unchanged files are skipped, changed files re-indexed, files removed
from the source are removed from the index (the source stays the source of truth).
Files that fail are recorded with the reason and reported - never silently skipped.
"""
from __future__ import annotations

import argparse
import sys
import time

from app import store
from app.connectors.base import get_connector
from app.embeddings import get_embedder
from app.ingest import FileResult, sync_source


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Ingest KB documents")
    ap.add_argument("--source", choices=["local", "sharepoint"], default="local")
    ap.add_argument("--force", action="store_true", help="Re-index even unchanged files")
    ap.add_argument("--reset", action="store_true", help="Drop and rebuild the whole index first")
    ap.add_argument("--no-delete", action="store_true", help="Keep indexed files that are gone from the source")
    args = ap.parse_args(argv)

    store.reset_store() if args.reset else store.init_store()
    connector = get_connector(args.source)
    started = time.perf_counter()
    print(f"Source: {args.source}   Embedding model: {get_embedder().model_name}\n")

    def show(r: FileResult):
        if r.status == "unchanged":
            return
        detail = f"({r.sections} sections, {r.chunks} chunks, {r.seconds}s)" if r.status != "failed" else f"-> {r.error}"
        print(f"  [{r.status:7}] {r.path}  {detail}")

    result = sync_source(connector, force=args.force, delete_missing=not args.no_delete, on_file=show)
    for doc_id in result.removed:
        print(f"  [removed] {doc_id.split(':', 1)[1]}")

    s = store.stats()
    summary = ", ".join(f"{k} {v}" for k, v in sorted(result.counts().items()))
    print(f"\nSummary: {summary or 'nothing to do'}")
    print(f"Index now holds {s['documents']} documents / {s['chunks']} chunks "
          f"({time.perf_counter() - started:.0f}s)")
    problems = [r for r in result.files if r.error]
    if problems:
        print("\nFiles needing attention:")
        for r in problems:
            print(f"  - {r.path}: {r.error}")
    return 1 if any(r.status == "failed" for r in result.files) else 0


if __name__ == "__main__":
    sys.exit(main())
