import json
import math
import re
from collections import Counter, defaultdict

import numpy as np

from embed import INDEX

K1 = 1.5  # how quickly repeating a word stops helping
B = 0.75  # how much long chunks are marked down

CHUNKS = json.loads((INDEX / "chunks.json").read_text(encoding="utf-8"))


def stem(word):
    # ponytail: only plurals, so "paid" still won't match "payout". Try snowballstemmer if that matters.
    plural = len(word) > 3 and word.isalpha() and word.endswith("s") and not word.endswith("ss")
    return word[:-1] if plural else word


def tokenize(text):
    # Hyphenated words stay whole, so "E-3301" is one term, not "e" and "3301".
    return [stem(w) for w in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", text.lower())]


# Skipped in queries. With so few chunks, IDF takes "what" for a rare word, and a title like
# "Upload errors and what they mean" then beats the chunk that has the actual error code.
STOPWORDS = set(tokenize("""a an the is are was be do does did what how why when where who which i my me
you your it its of to in on for and or if can"""))


def build_index(texts):
    """Return ({term: {chunk_index: count}}, [chunk length in terms])."""
    postings, lengths = defaultdict(dict), []
    for i, text in enumerate(texts):
        terms = tokenize(text)
        lengths.append(len(terms))
        for term, count in Counter(terms).items():
            postings[term][i] = count
    return dict(postings), lengths


POSTINGS, LENGTHS = build_index(c["text"] for c in CHUNKS)


def bm25_scores(query, postings=POSTINGS, lengths=LENGTHS):
    """Score every chunk, in chunk order. Includes staff chunks: callers must filter by access."""
    n = len(lengths)
    scores = np.zeros(n)
    avg_len = sum(lengths) / n
    for term in tokenize(query):
        if term in STOPWORDS:
            continue
        matches = postings.get(term, {})
        df = len(matches)
        idf = math.log((n - df + 0.5) / (df + 0.5) + 1)
        for i, tf in matches.items():
            scores[i] += idf * tf * (K1 + 1) / (tf + K1 * (1 - B + B * lengths[i] / avg_len))
    return scores


if __name__ == "__main__":
    assert tokenize("Error **E-3301** means: don't") == ["error", "e-3301", "mean", "don", "t"]

    assert tokenize("Creators' address is 30s") == ["creator", "address", "is", "30s"]
    assert "doe" in STOPWORDS, "stopwords must be stemmed like queries"

    postings, lengths = build_index(["cat cat dog", "dog"])
    assert postings == {"cat": {0: 2}, "dog": {0: 1, 1: 1}} and lengths == [3, 1]
    # By hand: idf = ln(1.5/1.5 + 1), tf part = 2*2.5 / (2 + 1.5*(0.25 + 0.75*3/2))
    expected = math.log(2) * 5 / 4.0625
    assert np.allclose(bm25_scores("cat", postings, lengths), [expected, 0])

    scores = bm25_scores("what does error E-3301 mean")
    top = np.argsort(-scores)[:5]
    for i in top:
        print(f"{scores[i]:.3f}  {CHUNKS[i]['chunk_id']:10}  {CHUNKS[i]['title']}")
    assert CHUNKS[top[0]]["doc_id"] == "help-024"
    assert not bm25_scores("what is the").any(), "stopwords should score 0"
    assert not bm25_scores("zzzz").any(), "unknown words should score 0"
    print("ok")
