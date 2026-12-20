"""Grades real answers from Claude, so every run costs money (the total is printed at the end)."""
import argparse
import json
import statistics
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

EVALS = Path(__file__).parent
sys.path.insert(0, str(EVALS.parent / "api"))

from answer import MODEL, answer, normalise  # noqa: E402
from run_info import git_sha  # noqa: E402

INPUT_PRICE, OUTPUT_PRICE = 4 / 1_000_000, 20 / 1_000_000  # claude-opus-5-5, USD per token


def grade(q, result):
    text = normalise(result["answer"])
    missing = [p for p in q["must_include"] if normalise(p) not in text]
    forbidden = [p for p in q["must_not_include"] if normalise(p) in text]
    cited = {s["chunk_id"].split("#")[0] for s in result["sources"]}
    return {
        "pass": not missing and not forbidden,
        "missing": missing,
        "forbidden": forbidden,
        "citation_hit": bool(cited & set(q["expected_docs"])) if q["expected_docs"] else None,
        "dont_know": "i don't know" in text,
        "cost_usd": result["input_tokens"] * INPUT_PRICE + result["output_tokens"] * OUTPUT_PRICE,
    }


def rate(values):
    return round(sum(values) / len(values), 3)


def run(q):
    result = answer(q["question"], access=q["access"])
    return {**q, **result, **grade(q, result)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, help="file name in evals/results, e.g. answers-keyword-search.json")
    out = EVALS / "results" / parser.parse_args().out
    meta = {"git_sha": git_sha(), "model": MODEL}  # read before the run, in case files change during it

    fake = {"answer": "I DON’T know [1]", "sources": [{"chunk_id": "a#1"}], "input_tokens": 1_000_000, "output_tokens": 0}
    checked = grade({"must_include": ["I don't know"], "must_not_include": ["200"], "expected_docs": ["a"]}, fake)
    assert checked["pass"] and checked["citation_hit"] and checked["dont_know"] and checked["cost_usd"] == 4
    assert not grade({"must_include": [], "must_not_include": ["know"], "expected_docs": []}, fake)["pass"]

    lines = (EVALS / "questions.jsonl").read_text(encoding="utf-8").splitlines()
    questions = [json.loads(line) for line in lines]
    with ThreadPoolExecutor(4) as pool:  # a few at once, so the run takes about a minute
        results = list(pool.map(run, questions))

    types = list(dict.fromkeys(r["type"] for r in results))
    of_type = {t: [r for r in results if r["type"] == t] for t in types}
    total = sum(r["cost_usd"] for r in results)
    summary = {
        "questions": len(results),
        "pass_rate": rate([r["pass"] for r in results]),
        "pass_rate_by_type": {t: rate([r["pass"] for r in rows]) for t, rows in of_type.items()},
        "citation_hit_rate": rate([r["citation_hit"] for r in results if r["citation_hit"] is not None]),
        "dont_know_rate_unanswerable": rate([r["dont_know"] for r in of_type["unanswerable"]]),
        "false_dont_know_rate_answerable": rate([r["dont_know"] for r in of_type["answerable"]]),
        **{f: {"p50": round(statistics.median(xs)), "p95": round(statistics.quantiles(xs, n=20)[18])}
           for f in ("retrieval_ms", "llm_ms") for xs in [[r[f] for r in results]]},
        "avg_input_tokens": round(statistics.mean(r["input_tokens"] for r in results)),
        "avg_output_tokens": round(statistics.mean(r["output_tokens"] for r in results)),
        "cost_per_question_usd": round(total / len(results), 5),
        "total_cost_usd": round(total, 4),
    }

    print(f"pass rate      {summary['pass_rate']:.1%} of {len(results)}")
    for t, rows in of_type.items():
        print(f"  {t:13}{summary['pass_rate_by_type'][t]:.1%} of {len(rows)}")
    print(f"citation hit   {summary['citation_hit_rate']:.1%}")
    print(f"I don't know   {summary['dont_know_rate_unanswerable']:.1%} of unanswerable (want 100%)")
    print(f"               {summary['false_dont_know_rate_answerable']:.1%} of answerable (want 0%)")
    for f in ("retrieval_ms", "llm_ms"):
        print(f"{f:15}p50 {summary[f]['p50']}, p95 {summary[f]['p95']}")
    print(f"tokens         {summary['avg_input_tokens']} in, {summary['avg_output_tokens']} out on average")
    print(f"cost           ${summary['cost_per_question_usd']:.4f} per question, ${total:.2f} total")

    for r in results:
        if not r["pass"] or r["citation_hit"] is False:
            print(f"\n{r['id']} [{r['type']}, {r['access']}] {r['question']}\n  pass: {r['pass']}, "
                  f"missing: {r['missing']}, forbidden: {r['forbidden']}, citation hit: {r['citation_hit']}\n  {r['answer']}")

    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"run": meta, "summary": summary, "results": results}, indent=2, ensure_ascii=False) + "\n",
                   encoding="utf-8")
    print(f"\nsaved {out}\n{meta['model']} at {meta['git_sha']}")
