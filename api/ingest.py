from pathlib import Path

FIELDS = ("id", "title", "url", "access", "updated")


def parse(raw):
    """Split '---' front matter (flat key: value) from the body."""
    _, head, body = raw.split("---\n", 2)
    meta = {}
    for line in head.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.split(" #")[0].strip().strip('"\'')
    return meta, body.strip()


def load_docs(folder):
    docs = []
    for path in sorted(Path(folder).rglob("*.md")):
        if path.name == "README.md":
            continue
        meta, text = parse(path.read_text(encoding="utf-8"))
        missing = [f for f in FIELDS if not meta.get(f)]
        if missing:
            raise ValueError(f"{path}: missing front matter {missing}")
        docs.append({**{f: meta[f] for f in FIELDS},
                     "status": meta.get("status", "active"), "text": text})
    return docs


if __name__ == "__main__":
    docs = load_docs(Path(__file__).parent.parent / "data" / "yap-docs")
    assert len(docs) == 49, len(docs)
    assert len({d["id"] for d in docs}) == 49
    assert sum(d["access"] == "staff" for d in docs) == 8
    rb = next(d for d in docs if d["id"] == "rb-002")
    assert rb["title"] == "Runbook: creator payout holds", rb["title"]
    assert next(d for d in docs if d["id"] == "help-023")["status"] == "archived"
    assert all(d["text"] and not d["text"].startswith("---") for d in docs)
    print(f"ok: {len(docs)} docs")
