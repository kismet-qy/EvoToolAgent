"""RAG API — standalone offline flight knowledge query endpoint.

POST /rag/query — query the offline flight knowledge base.
"""

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter()


class RAGQueryRequest(BaseModel):
    query: str
    top_k: int = 3


class RAGSource(BaseModel):
    source_file: str
    page: int
    chunk_id: str
    flight_no: str
    score: float


class RAGChunk(BaseModel):
    chunk_id: str
    text: str
    page: int
    score: float


class RAGQueryResponse(BaseModel):
    answer: str
    sources: list[RAGSource]
    retrieved_chunks: list[RAGChunk]
    is_realtime: bool = False


@router.post("/rag/query", response_model=RAGQueryResponse)
async def query_rag(req: RAGQueryRequest):
    """Query the offline flight knowledge base.

    This endpoint is independent of the /chat order-management runtime.
    It does not create pending_action, does not execute business tools,
    and does not modify any database state.
    """
    from app.rag.flight_retriever import search_flight_docs
    from app.rag.answer_builder import build_rag_answer

    chunks = search_flight_docs(req.query, top_k=req.top_k)
    result = build_rag_answer(req.query, chunks)

    return RAGQueryResponse(
        answer=result["answer"],
        sources=[RAGSource(**s) for s in result["sources"]],
        retrieved_chunks=[RAGChunk(**c) for c in result["retrieved_chunks"]],
        is_realtime=False,
    )
