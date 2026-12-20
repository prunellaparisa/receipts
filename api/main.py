import anthropic
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from answer import answer
from search import search

app = FastAPI()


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


@app.post("/ask")
def ask(body: AskRequest):
    # Same rule as /search: access is never the caller's choice.
    try:
        return answer(body.question, access="public")
    except (anthropic.RateLimitError, anthropic.APIConnectionError) as e:
        raise HTTPException(503, "The assistant is busy right now. Please try again in a minute.") from e
