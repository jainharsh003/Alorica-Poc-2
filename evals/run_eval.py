"""Measures the assistant against a question set (evals/questions.json).

    uv run python -m evals.run_eval --retrieval-only   # no Claude calls: search quality + refusal gate
    uv run python -m evals.run_eval                    # full: answers graded by the configured LLM

Targets from the spec:
  in-scope answered correctly with a correct citation  >= 80%
  out-of-scope refused                                  >= 90%
  latency                                                < 15 s

Question format: {"question", "expected_answer", "expected_source" (part of the file name), "in_scope"}
"""
from __future__ import annotations

import argparse
import json
import statistics
import time
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel

from app.config import settings

HERE = Path(__file__).resolve().parent


class Grade(BaseModel):
    correct: bool
    reason: str


def judge(question: str, expected: str, answer: str) -> Grade:
    """Grades an answer with the configured LLM (local model or Claude)."""
    from app.llm import ask_structured
    g = ask_structured(
        "You grade answers from a knowledge-base assistant. An answer is correct if it states the "
        "key facts of the expected answer without contradicting it. Extra correct detail is fine. "
        "Wording does not matter.",
        f"Question: {question}\nExpected answer: {expected}\nAssistant answer: {answer}",
        Grade,
    )
    return g or Grade(correct=False, reason="judge returned no verdict")


def run(path: Path, retrieval_only: bool) -> int:
    from app import store
    store.init_store()
    items = json.loads(path.read_text(encoding="utf-8"))
    rows = []

    for i, q in enumerate(items, 1):
        t0 = time.perf_counter()
        row = {"question": q["question"], "in_scope": q["in_scope"]}
        if retrieval_only:
            from app.retrieval import retrieve
            res = retrieve(q["question"])
            names = [p.doc_name for p in res.passages]
            row.update(top_score=round(res.top_score, 3), sources=names)
            if q["in_scope"]:
                row["pass"] = any(q["expected_source"].lower() in n.lower() for n in names)
                row["note"] = "expected source retrieved" if row["pass"] else "expected source NOT retrieved"
            else:
                row["pass"] = not res.found
                row["note"] = "gate refused" if row["pass"] else "gate let it through (LLM would decide)"
        else:
            from app.assistant import ask
            resp = ask(q["question"], log_to_db=False)
            names = [c.document for c in resp.citations]
            row.update(answer=resp.answer, outcome=resp.outcome, top_score=resp.top_score, sources=names)
            if q["in_scope"]:
                cited_ok = any(q["expected_source"].lower() in n.lower() for n in names)
                g = judge(q["question"], q["expected_answer"], resp.answer) if resp.answerable else \
                    Grade(correct=False, reason=f"not answered ({resp.outcome})")
                row["pass"] = g.correct and cited_ok
                row["note"] = g.reason if cited_ok else f"wrong/missing citation; {g.reason}"
            else:
                row["pass"] = not resp.answerable
                row["note"] = resp.outcome
        row["latency_s"] = round(time.perf_counter() - t0, 2)
        rows.append(row)
        mark = "PASS" if row["pass"] else "FAIL"
        print(f"[{i:>2}/{len(items)}] {mark}  {'in ' if q['in_scope'] else 'out'}  "
              f"{row['latency_s']:>5.1f}s  score={row.get('top_score')}  {q['question'][:60]}  -> {row['note']}")

    ins = [r for r in rows if r["in_scope"]]
    outs = [r for r in rows if not r["in_scope"]]
    pct = lambda rs: 100 * sum(r["pass"] for r in rs) / len(rs) if rs else 0.0
    lat = [r["latency_s"] for r in rows]
    label_in = "expected source retrieved" if retrieval_only else "answered correctly + cited"
    label_out = "refused by relevance gate" if retrieval_only else "refused"
    print("\n=========== RESULTS ===========")
    print(f"In-scope  ({len(ins)}): {pct(ins):5.1f}% {label_in}   (target >= 80%)")
    print(f"Out-scope ({len(outs)}): {pct(outs):5.1f}% {label_out}   (target >= 90%)")
    if lat:
        print(f"Latency: median {statistics.median(lat):.1f}s, max {max(lat):.1f}s   (target < 15s)")
    if retrieval_only:
        in_scores = [r["top_score"] for r in ins]
        out_scores = [r["top_score"] for r in outs]
        if in_scores and out_scores:
            print(f"Re-rank top score: in-scope min {min(in_scores):.3f} | out-of-scope max {max(out_scores):.3f} "
                  f"| current RELEVANCE_THRESHOLD {settings.relevance_threshold}")
            print("  Tip: set the threshold between those two numbers.")

    out_dir = HERE / "results"
    out_dir.mkdir(exist_ok=True)
    out_file = out_dir / f"eval_{'retrieval_' if retrieval_only else ''}{datetime.now():%Y%m%d_%H%M%S}.json"
    out_file.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Details saved to {out_file}")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--questions", default=str(HERE / "questions.json"))
    ap.add_argument("--retrieval-only", action="store_true")
    args = ap.parse_args()
    raise SystemExit(run(Path(args.questions), args.retrieval_only))


if __name__ == "__main__":
    main()
