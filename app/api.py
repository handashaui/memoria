from __future__ import annotations

import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

TOOLS_DIR = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS_DIR))

from rebuild_index import rebuild_controls, search_pages


class SearchRequest(BaseModel):
    query: str
    allowed_sensitivity: str = "personal"
    top_k_text: int = 5
    top_k_images: int = 0


class TextSearchResult(BaseModel):
    chunk_id: str
    document_id: str
    score: float
    content: str
    file_path: str
    sensitivity: str = "local"


class SearchResponse(BaseModel):
    query: str
    text_results: list[TextSearchResult]
    image_results: list[dict] = []


class AskRequest(BaseModel):
    query: str
    allowed_sensitivity: str = "personal"
    save_audit: bool = False


class Citation(BaseModel):
    type: str
    document_id: str
    chunk_id: str | None = None
    file_path: str
    snippet: str | None = None


class AskResponse(BaseModel):
    answer: str
    citations: list[Citation]
    requires_elevation: bool = False
    audit_log_id: str | None = None


app = FastAPI(
    title="Memoria Wiki Compiler API",
    version="0.1.0",
    description="Thin API shell over the Memoria V1 compiled wiki.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _text_result(result: dict, index: int) -> TextSearchResult:
    return TextSearchResult(
        chunk_id=f"{result['path']}#result-{index}",
        document_id=result["path"],
        score=result["score"],
        content=result["excerpt"],
        file_path=result["path"],
    )


@app.get("/health")
def health() -> dict[str, str | int]:
    result = rebuild_controls()
    return {
        "status": "ok",
        "mode": "compiled-wiki",
        "pages": result["pages"],
        "unresolved_links": result["unresolved_links"],
    }


@app.post("/search", response_model=SearchResponse)
def search(payload: SearchRequest) -> SearchResponse:
    results = search_pages(payload.query, top_k=payload.top_k_text)
    return SearchResponse(
        query=payload.query,
        text_results=[_text_result(result, index) for index, result in enumerate(results, start=1)],
        image_results=[],
    )


@app.post("/ask", response_model=AskResponse)
def ask(payload: AskRequest) -> AskResponse:
    results = search_pages(payload.query, top_k=5)
    citations = [
        Citation(
            type="wiki",
            document_id=result["path"],
            chunk_id=f"{result['path']}#result-{index}",
            file_path=result["path"],
            snippet=result["excerpt"],
        )
        for index, result in enumerate(results, start=1)
    ]

    if not results:
        answer = (
            "I do not have enough compiled wiki context to answer yet. "
            "Ingest sources, absorb them into wiki pages, then ask again."
        )
    else:
        page_list = ", ".join(result["title"] for result in results[:3])
        answer = (
            "Memoria V1 found relevant compiled wiki pages: "
            f"{page_list}. Use these pages as the evidence packet for LLM synthesis; "
            "the API layer intentionally does not perform model inference yet."
        )

    return AskResponse(answer=answer, citations=citations)
