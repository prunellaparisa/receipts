import json

import numpy as np
from fastembed import TextEmbedding

from embed import INDEX, MODEL_NAME

VECTORS = np.load(INDEX / "vectors.npy")
CHUNKS = json.loads((INDEX / "chunks.json").read_text(encoding="utf-8"))
PUBLIC = np.array([c["access"] == "public" for c in CHUNKS])
MODEL = TextEmbedding(MODEL_NAME)


def search(query, k=5, access="public"):
    if access not in ("public", "staff"):
        raise ValueError(f"access must be 'public' or 'staff', got {access!r}")
    q = next(iter(MODEL.query_embed(query)))
    q = q / np.linalg.norm(q)
    scores = VECTORS @ q

    # Filter first, then rank, so a public user still gets k results.
    allowed = np.flatnonzero(PUBLIC) if access == "public" else np.arange(len(CHUNKS))
    top = allowed[np.argsort(-scores[allowed])[:k]]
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
    assert len(search(query, k=100)) == len(public_ids)
    try:
        search(query, access="admin")
    except ValueError:
        pass
    else:
        raise AssertionError("unknown access level should raise")
    print("ok")
