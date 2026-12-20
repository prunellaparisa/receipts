import math
import os
import time

import anthropic
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field

from answer import answer
from search import search

ALLOWED_ORIGINS = ["http://localhost:3000", "https://receipts-blue-xi.vercel.app"]  # no trailing slashes

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_methods=["POST"], allow_headers=["Content-Type"])

ASKS_PER_MINUTE = 10
asks = {}  # IP -> questions asked in the current minute
minute_start = time.monotonic()


def client_ip(request):
    # On Cloud Run every connection comes from Google's proxy, which adds the visitor's IP to the end of
    # X-Forwarded-For. Earlier entries can be faked by the caller. A load balancer in front would change this.
    forwarded = ",".join(request.headers.getlist("x-forwarded-for"))
    if "K_SERVICE" in os.environ and forwarded:  # Cloud Run sets K_SERVICE
        return forwarded.split(",")[-1].strip()
    return request.client.host


# async, so calls run one at a time on the event loop and the counts need no lock.
# ponytail: everyone's count resets together each minute, so a burst across the reset can reach 20.
# Counts are per process: move them to Redis if this ever runs as more than one.
async def limit_asks(request: Request):
    global minute_start
    now = time.monotonic()
    if now - minute_start >= 60:
        asks.clear()  # also stops the dict growing forever
        minute_start = now
    ip = client_ip(request)
    if asks.get(ip, 0) >= ASKS_PER_MINUTE:
        wait = math.ceil(60 - (now - minute_start))
        raise HTTPException(429, "Too many questions. Please wait a minute and try again.", {"Retry-After": str(wait)})
    asks[ip] = asks.get(ip, 0) + 1


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=500)
    k: int = Field(default=5, ge=1, le=20)


class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=500)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/search")
def search_docs(body: SearchRequest):
    # Access is fixed here, never read from the request, so callers can't ask for staff docs.
    return search(body.query, k=body.k, access="public")


@app.post("/ask", dependencies=[Depends(limit_asks)])
def ask(body: AskRequest):
    # Same rule as /search: access is never the caller's choice.
    try:
        return answer(body.question, access="public")
    except (anthropic.RateLimitError, anthropic.APIConnectionError) as e:
        raise HTTPException(503, "The assistant is busy right now. Please try again in a minute.") from e


if __name__ == "__main__":
    from fastapi.testclient import TestClient

    # Empty bodies fail validation, so this exercises the limit without calling Claude.
    def ask_from(ip, forwarded=None):
        headers = {"X-Forwarded-For": forwarded} if forwarded else {}
        return TestClient(app, client=(ip, 1)).post("/ask", json={}, headers=headers)

    assert [ask_from("1.1.1.1").status_code for _ in range(11)] == [422] * 10 + [429]
    assert 1 <= int(ask_from("1.1.1.1").headers["Retry-After"]) <= 60
    assert ask_from("2.2.2.2").status_code == 422, "one IP's limit blocked another"
    minute_start -= 60
    assert ask_from("1.1.1.1").status_code == 422, "limit didn't reset after a minute"
    assert len(asks) == 1, "old IPs weren't cleared"

    asks.clear()
    os.environ.pop("K_SERVICE", None)
    ask_from("1.1.1.1", "9.9.9.9")
    assert list(asks) == ["1.1.1.1"], "trusted X-Forwarded-For outside Cloud Run"
    asks.clear()
    os.environ["K_SERVICE"] = "test"
    codes = [ask_from("10.0.0.1", f"6.6.6.{n}, 3.3.3.3").status_code for n in range(11)]
    assert codes[-1] == 429 and list(asks) == ["3.3.3.3"], "faked IPs got around the limit"
    assert ask_from("10.0.0.1", "4.4.4.4").status_code == 422, "visitors share one limit on Cloud Run"

    def preflight(origin):
        headers = {"Origin": origin, "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type"}
        return TestClient(app).options("/ask", headers=headers).headers.get("access-control-allow-origin")

    assert all(preflight(origin) == origin for origin in ALLOWED_ORIGINS)
    assert preflight("https://evil.example") is None, "CORS allows any site"
    print("ok")
