from pathlib import Path

import frontmatter

FIELDS = ("id", "title", "url", "access", "updated")
# Citations link here. The docs' own URLs are made up, and yap.app is someone else's real site.
DOCS_URL = "https://github.com/prunellaparisa/receipts/blob/main/data/yap-docs"


def load_docs(folder):
    docs = []
    for path in sorted(Path(folder).rglob("*.md")):
        if path.name == "README.md":
            continue
        meta, text = frontmatter.parse(path.read_text(encoding="utf-8"))
        meta["updated"] = str(meta.get("updated") or "")  # YAML gives a date; keep it JSON-safe
        missing = [f for f in FIELDS if not meta.get(f)]
        if missing:
            raise ValueError(f"{path}: missing front matter {missing}")
        meta["url"] = f"{DOCS_URL}/{path.relative_to(folder).as_posix()}"
        docs.append({**{f: meta[f] for f in FIELDS},
                     "status": meta.get("status", "active"), "text": text})
    return docs


def chunk_words(text, size=120, overlap=30):
    if not 0 <= overlap < size:
        raise ValueError(f"overlap ({overlap}) must be at least 0 and smaller than size ({size})")
    words = text.split()
    step = size - overlap
    chunks = []
    for start in range(0, len(words), step):
        chunks.append(" ".join(words[start:start + size]))
        if start + size >= len(words):
            break
    return chunks


def make_chunks(docs):
    return [
        {"chunk_id": f"{d['id']}#{i}", "doc_id": d["id"], "title": d["title"],
         "url": d["url"], "access": d["access"], "text": f"{d['title']}\n\n{chunk}"}
        for d in docs if d["status"] != "archived"
        for i, chunk in enumerate(chunk_words(d["text"]))
    ]


if __name__ == "__main__":
    docs = load_docs(Path(__file__).parent.parent / "data" / "yap-docs")
    assert len(docs) == 49, len(docs)
    assert len({d["id"] for d in docs}) == 49
    assert sum(d["access"] == "staff" for d in docs) == 8
    rb = next(d for d in docs if d["id"] == "rb-002")
    assert rb["title"] == "Runbook: creator payout holds", rb["title"]
    assert next(d for d in docs if d["id"] == "help-023")["status"] == "archived"
    assert all(d["text"] and not d["text"].startswith("---") for d in docs)
    assert all(isinstance(d["updated"], str) for d in docs)
    assert next(d for d in docs if d["id"] == "help-005")["url"] == f"{DOCS_URL}/help/account-locked.md"

    assert len(chunk_words("w " * 50)) == 1
    assert len(chunk_words("w " * 120)) == 1  # exact fit: no overlap-only tail
    nums = [str(n) for n in range(130)]
    assert chunk_words(" ".join(nums)) == [" ".join(nums[:120]), " ".join(nums[90:])]
    for overlap in (-5, 120, 121):
        try:
            chunk_words("w", size=120, overlap=overlap)
        except ValueError:
            pass
        else:
            raise AssertionError(f"overlap={overlap} should raise ValueError")

    chunks = make_chunks(docs)
    assert all(c["doc_id"] != "help-023" for c in chunks)
    first = next(c for c in chunks if c["chunk_id"] == "help-022#0")
    assert first.keys() == {"chunk_id", "doc_id", "title", "url", "access", "text"}
    assert first["text"].startswith("Refund policy\n\n"), first["text"][:40]
    assert len({c["chunk_id"] for c in chunks}) == len(chunks)
    assert len(chunks) == 62, len(chunks)
    print(f"ok: {len(docs)} docs, {len(chunks)} chunks")
