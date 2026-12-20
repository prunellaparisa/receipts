import json

import numpy as np
from fastembed import TextEmbedding

from bm25 import bm25_scores
from embed import INDEX, MODEL_NAME

VECTORS = np.load(INDEX / "vectors.npy")
CHUNKS = json.loads((INDEX / "chunks.json").read_text(encoding="utf-8"))
PUBLIC = np.array([c["access"] == "public" for c in CHUNKS])
MODEL = TextEmbedding(MODEL_NAME)

MODES = ("dense", "bm25", "hybrid")
FUSE_DEPTH = 20  # how many results each search gives the fusion
RRF_K = 60  # higher means less of a gap between rank 1 and rank 10


def dense_scores(query):
    q = next(iter(MODEL.query_embed(query)))
    return VECTORS @ (q / np.linalg.norm(q))


def rank(scores, allowed, k):
    """The k best allowed chunks, best first."""
    return allowed[np.argsort(-scores[allowed], kind="stable")[:k]]


def rrf(rankings):
    """Reciprocal Rank Fusion: each chunk scores the sum of 1 / (60 + rank) over the lists it's in."""
    scores = np.zeros(len(CHUNKS))
    for ranking in rankings:
        scores[ranking] += 1 / (RRF_K + np.arange(1, len(ranking) + 1))
    return scores


def search(query, k=5, access="public", mode="hybrid"):
    """Best chunks first. `score` depends on the mode, so don't compare it across modes.

    bm25 returns fewer than k if few chunks share a word with the query; hybrid returns at most 40.
    """
    if access not in ("public", "staff"):
        raise ValueError(f"access must be 'public' or 'staff', got {access!r}")
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}, got {mode!r}")

    # Filter first, then rank, so staff chunks never take a public user's places, even before fusion.
    allowed = np.flatnonzero(PUBLIC) if access == "public" else np.arange(len(CHUNKS))
    if mode == "dense":
        scores = dense_scores(query)
    else:
        scores = bm25_scores(query)
        # A chunk sharing no words with the query isn't a match, so it gets no rank.
        matched = allowed[scores[allowed] > 0]
        if mode == "bm25":
            allowed = matched
        else:
            scores = rrf([rank(dense_scores(query), allowed, FUSE_DEPTH), rank(scores, matched, FUSE_DEPTH)])
            allowed = allowed[scores[allowed] > 0]
    top = rank(scores, allowed, k)
    return [{"chunk_id": CHUNKS[i]["chunk_id"], "title": CHUNKS[i]["title"],
             "url": CHUNKS[i]["url"], "text": CHUNKS[i]["text"],
             "score": float(scores[i])} for i in top]


if __name__ == "__main__":
    query = "how do refunds work"
    public = search(query)
    staff = search(query, access="staff")
    for r in staff:
        print(f"{r['score']:.3f}  {r['chunk_id']:10}  {r['title']}")

    assert len(public) == 5 and len(staff) == 5
    assert public[0].keys() == {"chunk_id", "title", "url", "text", "score"}
    public_ids = {c["chunk_id"] for c in CHUNKS if c["access"] == "public"}
    assert all(r["chunk_id"] in public_ids for r in public), "staff chunk leaked to public"
    assert all(a["score"] >= b["score"] for a, b in zip(staff, staff[1:]))
    assert search("goodwill credits refund exceptions", k=1, access="staff")[0]["chunk_id"].startswith("rb-001")
    # More results than public chunks must not pad with staff ones.
    assert len(search(query, k=100, mode="dense")) == len(public_ids)
    for mode in MODES:
        for q in (query, "goodwill credits refund exceptions"):
            assert all(r["chunk_id"] in public_ids for r in search(q, k=100, mode=mode)), f"{mode} leaked staff"

    # Chunk 7 is 1st and 2nd, chunk 3 is 2nd only, chunk 5 is 1st only.
    fused = rrf([np.array([7, 3]), np.array([5, 7])])
    assert np.allclose(fused[[7, 5, 3]], [1 / 61 + 1 / 62, 1 / 61, 1 / 62]) and np.count_nonzero(fused) == 3

    assert search("what does error E-3301 mean", mode="bm25")[0]["chunk_id"] == "help-024#0"
    assert "help-024#0" in [r["chunk_id"] for r in search("what does error E-3301 mean")]
    # No words in common: bm25 finds nothing, hybrid falls back to dense order.
    assert search("zzzz", mode="bm25") == []
    assert [r["chunk_id"] for r in search("zzzz")] == [r["chunk_id"] for r in search("zzzz", mode="dense")]

    for bad in ({"access": "admin"}, {"mode": "magic"}):
        try:
            search(query, **bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"{bad} should raise")
    print("ok")
