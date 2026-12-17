"""Serve the local index with uvicorn src.app:app."""
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from requests import RequestException

from src.clean import clean
from src.index import ROOT, Index
from src.match import match

app = FastAPI(title="PolyFact")
engine = Index()


class Forward(BaseModel):
    query: str = Field(min_length=1, max_length=4000)


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(ROOT / "src/static/index.html")


@app.post("/api/match")
def search(message: Forward):
    if not any(c.isalnum() for c in clean(message.query)):
        raise HTTPException(422, "Include a claim with words or numbers.")
    try:
        return match(engine, message.query)
    except (RequestException, RuntimeError):
        raise HTTPException(503, "Search is unavailable. Try a cached example or try again later.") from None
