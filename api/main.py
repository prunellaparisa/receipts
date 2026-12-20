from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict, Field

from search import search

app = FastAPI()


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=500)
    k: int = Field(default=5, ge=1, le=20)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/search")
def search_docs(body: SearchRequest):
    # Access is fixed here, never read from the request, so callers can't ask for staff docs.
    return search(body.query, k=body.k, access="public")
