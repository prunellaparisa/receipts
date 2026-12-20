import argparse
import json
import sys
from pathlib import Path

EVALS = Path(__file__).parent
sys.path.insert(0, str(EVALS.parent / "api"))

from embed import MODEL_NAME  # noqa: E402
from run_info import git_sha  # noqa: E402
from search import MODES, search  # noqa: E402

K = 5
METRICS = ("hit@5", "recall@5", "mrr")


def score(expected, got):
    """Score one question. `got` is the doc ID of each retrieved chunk, best first."""
    ranks = [i for i, doc in enumerate(got, 1) if doc in expected]
    return {
        "hit@5": int(bool(ranks)),
        "recall@5": len(set(expected) & set(got)) / len(expected),
        "mrr": 1 / ranks[0] if ranks else 0.0,
    }


def average(rows):
    return {"questions": len(rows), **{m: round(sum(r[m] for r in rows) / len(rows), 3) for m in METRICS}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, help="file name in evals/results, e.g. retrieval-keyword-search.json")
    parser.add_argument("--mode", choices=MODES, default="hybrid")
    args = parser.parse_args()
    out = EVALS / "results" / args.out
    meta = {"git_sha": git_sha(), "model": MODEL_NAME, "mode": args.mode}

    assert score(["a", "b"], ["x", "a", "a"]) == {"hit@5": 1, "recall@5": 0.5, "mrr": 0.5}
    assert score(["a"], ["x", "y"]) == {"hit@5": 0, "recall@5": 0.0, "mrr": 0.0}

    lines = (EVALS / "questions.jsonl").read_text(encoding="utf-8").splitlines()
    questions = [q for q in map(json.loads, lines) if q["expected_docs"]]
    results = []
    for q in questions:
        hits = search(q["question"], k=K, access=q["access"], mode=args.mode)
        got = [h["chunk_id"].split("#")[0] for h in hits]
        results.append({**{f: q[f] for f in ("id", "type", "access", "question", "expected_docs")},
                        "retrieved": got, **score(q["expected_docs"], got)})

    overall = average(results)
    by_type = {t: average([r for r in results if r["type"] == t])
               for t in dict.fromkeys(r["type"] for r in results)}

    print(f"{'':12}{'questions':>10}" + "".join(f"{m:>10}" for m in METRICS))
    for name, avg in {"overall": overall, **by_type}.items():
        print(f"{name:12}{avg['questions']:>10}" + "".join(f"{avg[m]:>10.3f}" for m in METRICS))

    # A miss is any expected doc that didn't show up, so half-found multi-doc questions count.
    misses = [r for r in results if r["recall@5"] < 1]
    print(f"\n{len(misses)} with missing docs")
    for r in misses:
        missing = [d for d in r["expected_docs"] if d not in r["retrieved"]]
        print(f"  {r['id']} [{r['type']}] {r['question']}\n"
              f"    missing: {', '.join(missing)}\n    got:     {', '.join(r['retrieved'])}")

    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"run": meta, "k": K, "overall": overall, "by_type": by_type, "results": results},
                              indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\nsaved {out}\n{meta['model']} ({meta['mode']}) at {meta['git_sha']}")
