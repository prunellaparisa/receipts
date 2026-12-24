# Receipts 🧾

> Answers with receipts: a RAG assistant that answers questions about a help centre, cites its sources, says "I don't know" when the docs don't cover it, and never shows staff-only docs to the public.

**Live demo:** https://receipts-blue-xi.vercel.app · **API:** Cloud Run (Sydney)

![Asking "What does error E-4012 mean?" and getting an answer with numbered citations and its source](docs/demo.gif)

## Results (44-question golden set)

| | Dense only | + Hybrid (BM25 + RRF) | + Plural stemming |
|---|---|---|---|
| Retrieval hit@5 | 0.972 | 1.000 | **1.000** |
| Retrieval recall@5 | 0.972 | 0.986 | **1.000** |
| Retrieval MRR | 0.940 | 0.949 | **0.954** |
| Error-code questions, hit@5 | 0.667 | 1.000 | **1.000** |
| Answer pass rate | 97.7% | 97.7% | **100%** |
| Citation hit rate | 97.2% | 100% | **100%** |
| "I don't know" on unanswerable | 100% | 100% | **100%** |
| False "I don't know" on answerable | 5% | 0% | **0%** |
| LLM latency p50 / p95 | 1.8 s / 3.7 s | 2.0 s / 3.6 s | **1.9 s / 4.0 s** |
| Retrieval latency p50 | 14 ms | 17 ms | **17 ms** |
| Cost per question | $0.0091 | $0.0094 | **$0.0093** |

Model: `claude-opus-5-5`, effort low. Retrieval is scored on the 36 questions that have an expected doc. Every results file in `evals/results/` records the model and git SHA that produced it, with a note where that commit was later replaced by an identical one.

**How to read these numbers:** the corpus is only 62 chunks, so a high hit@5 is easier here than it would be on a real help centre. One question is worth about 2.3 points of pass rate, so small differences are noise; what matters is which questions flipped, and why. I tuned against these same 44 questions, so I stopped once the known failures were fixed: 100% means "no known failures", not "never wrong".

## The story: what broke and how I fixed it

1. **Dense search missed an error code.** For "what does error E-3301 mean", the right doc ranked 7th, behind a page about *other* error codes. To the embedding model, one code looks much like another. Claude never saw the right page, so it said "I don't know".
2. **I added keyword search.** I wrote BM25 from scratch, with an inverted index and a tokenizer that keeps `E-3301` as one word, then merged both rankings with Reciprocal Rank Fusion (RRF). RRF only uses rank positions, so I never have to compare a cosine score with a BM25 score.
3. **It fixed one question and broke another.** E-3301 now passed, but "what day do creators get paid and what day do eats couriers get paid" lost half its answer. The pass rate stayed at exactly 97.7%, so the average alone would have hidden both changes.
4. **The cause was one letter.** The question says "creators" and the doc says "Creator", so BM25 gave the right page zero. Dense search had it 2nd, but with no BM25 points it fell to 9th after fusion.
5. **Stripping plurals fixed it.** The page came back into the top 5 and all 44 questions passed. Passing Claude 10 chunks instead of 5 also worked, but cost 50% more per question. One catch: the stopwords had to be stemmed too, or "does" becomes "doe" and stops being ignored.

**What I took from it:** change one thing per eval run, and read the individual questions, not just the average.

## How it works

```mermaid
flowchart LR
  U[Browser: Next.js on Vercel] -->|POST /ask| A[FastAPI on Cloud Run]
  A --> RL[Per-IP rate limit]
  RL --> P[Permission filter: public / staff]
  P --> D[Dense: bge-small, cosine]
  P --> B[BM25: inverted index]
  D --> F[RRF fusion, top 5]
  B --> F
  F --> C[Pack chunks into tags]
  C --> L[Claude Opus 5.5: cite or say I don't know]
  L --> U
```

- **Ingest:** 49 markdown docs with front matter, archived docs dropped, 120-word chunks with 30-word overlap and the title on top of each chunk -> 62 chunks.
- **Embeddings:** `BAAI/bge-small-en-v1.5` via fastembed, normalised so dot product = cosine.
- **Index and model are baked into the Docker image** at build time, so each image carries a frozen index and rollback = redeploy the old image.
- **Why brute force, not a vector DB:** 62 x 384 is about 24k multiply-adds per query, so a database would add a service to run and save no noticeable time.
- **Why fastembed, not sentence-transformers:** it runs the model on ONNX without PyTorch, which keeps the Docker image much smaller.

## Security and safety

- **The server decides access, never the request.** Sending `{"access": "staff"}` gets a 422, so nobody can ask their way into staff docs.
- **Permissions are applied before ranking and fusion**, so staff chunks can't leak or take a public user's slots.
- **Doc text is data, not instructions.** A prompt injection planted in `help-041` is one of the eval questions, and chunk text is escaped so a doc can't close its own tag.
- **Answers are treated as untrusted in the browser:** no raw HTML, no images (they could phone home), and only our own source links are clickable.
- **Rate limited per IP**, using the *last* `X-Forwarded-For` entry because callers can fake the earlier ones. Cloud Run is also limited to 1 instance, which caps the cost of a traffic spike.
- **CORS allowlist** for the demo site. This only stops other websites' pages calling the API from a browser; it isn't authentication.
- **The API key lives in Secret Manager** and the container runs as a non-root user.

## Run it locally

Needs a recent Python (the Docker image uses 3.13).

```bash
cd api
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python embed.py                 # builds index/
export ANTHROPIC_API_KEY=...    # or: ant auth login
uvicorn main:app --reload       # http://127.0.0.1:8000/docs

python ../evals/run_retrieval.py --out retrieval-local.json     # free
python ../evals/run_answers.py --out answers-local.json         # about $0.41
```

## MCP server

`api/mcp_server.py` lets an MCP client such as Claude Code or Claude Desktop use Receipts as tools. It runs locally over stdio. The first two tools are read-only; `create_ticket` writes, so it's off by default.

| Tool | What it does |
|---|---|
| `search_docs(query, k=4)` | Hybrid search over the public help docs. Returns passages with their URLs to cite. |
| `get_refund_status(order_id)` | Refund status, amount and expected date for one of the signed-in user's own orders. |
| `create_ticket(subject, details, idempotency_key)` | Opens a support ticket, saved in `tickets.json`. Only exists when `RECEIPTS_ENABLE_CREATE_TICKET=1`. |

- **The model can't choose whose data it sees.** No tool has an access or user argument: search is fixed to public docs, and the user comes from `RECEIPTS_USER_ID`, which the client app sets when it starts the server. A hosted version would take the user from their OAuth token instead.
- **"Not yours" and "doesn't exist" get the same reply**, so nobody can probe which order ids are real.
- **Only the needed fields are returned**, never the whole order record.
- **A retry can't open a second ticket.** The same `idempotency_key` returns the ticket it already made. Keys are per user, so reusing someone else's key never returns their ticket.
- **With the flag off, the model never sees `create_ticket`**, which beats showing it and then refusing.
- **The "yes" lives in the client app, not the server.** The two read tools are allow-listed in `.claude/settings.json` and `create_ticket` isn't, so by default Claude Code asks before opening a ticket. The server can't see the human, so it can't be the one asking.

**What surprised me:** Claude followed a help doc over my tool description. The doc says to tap "Talk to a person", so I fixed the description to say that this tool is that button.

To add it to Claude Code, do the local setup above (no API key needed for this part), then from `api/` with the venv active:

```bash
pip install -r requirements-dev.txt   # adds pytest
pytest -q                             # tests all the tools
claude mcp add receipts --env RECEIPTS_USER_ID=user-ana -- "$(which python)" "$PWD/mcp_server.py"
```

Then ask "what's the refund status of ord-1001?". `ord-2001` belongs to the other fake user, `user-ben`, so it comes back as not found. To turn on tickets, add `--env RECEIPTS_ENABLE_CREATE_TICKET=1` right after the other `--env`.

## Trade-offs and what I'd do next

- **Chunks can split mid-sentence.** The App Store refund rule is cut in half, so some refund answers say the docs don't cover it, and the evals still pass them. Next: split at headings, and add an eval question that catches this.
- **Grading is rule-based.** Checking for required phrases is cheap and repeatable, but misses problems like the one above. An LLM judge could cover what rules can't.
- **Cheaper model.** Claude Haiku 5.5 costs about 40x less per token. The evals can show whether quality holds.
- **Cold starts.** When scaled to zero, a new instance takes around 15 seconds to start. `--min-instances 1` fixes that, but costs money while idle.
- **Rate-limit counts live in memory**, which only works with one instance, and a burst across the minute reset can reach double the limit. At scale I'd use a token bucket in Redis.
- **The MCP server is local only**, because it runs over stdio. A hosted version needs Streamable HTTP and OAuth, with the user taken from the token.
- **Tickets live in a JSON file with a lock**, which is fine for a demo. For real use I'd move them to SQLite or Postgres.
- **The idempotency key only protects a retry of the same call.** If the model decides again and sends a new key, that's a new ticket.

## About the data

Yap is a fictional social app (posts, DMs, Yap Plus, a Creator Program, Yap Eats). The corpus has 41 public help articles and 8 staff-only runbooks, with deliberate traps: an outdated archived policy, staff-only numbers, a hidden prompt injection, error codes and look-alike topics. `data/orders.json` has 5 made-up orders across 2 users for the MCP server.

The runbooks are public in this repo because the data is fictional; the access control being demonstrated is in the API.
