import json
from pathlib import Path

import numpy as np
from fastembed import TextEmbedding

from ingest import load_docs, make_chunks

ROOT = Path(__file__).parent.parent
INDEX = ROOT / "index"
MODEL_NAME = "BAAI/bge-small-en-v1.5"


def embed(texts):
    model = TextEmbedding(MODEL_NAME)
    vectors = np.array(list(model.embed(texts)), dtype=np.float32)
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


if __name__ == "__main__":
    chunks = make_chunks(load_docs(ROOT / "data" / "yap-docs"))
    vectors = embed([c["text"] for c in chunks])

    INDEX.mkdir(exist_ok=True)
    np.save(INDEX / "vectors.npy", vectors)
    (INDEX / "chunks.json").write_text(json.dumps(chunks, indent=2), encoding="utf-8")

    assert vectors.shape == (62, 384), vectors.shape
    assert np.allclose(np.linalg.norm(vectors, axis=1), 1, atol=1e-5)
    saved = json.loads((INDEX / "chunks.json").read_text(encoding="utf-8"))
    assert len(saved) == 62, len(saved)
    assert np.array_equal(np.load(INDEX / "vectors.npy"), vectors)
    print(f"ok: {vectors.shape[0]} vectors x {vectors.shape[1]} dims -> {INDEX}")
