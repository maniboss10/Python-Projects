
from fastapi import APIRouter
from pydantic import BaseModel, Field

from backend.services.vector_service import (
    build_vector_index,
    search_vector_index,
)

router = APIRouter(
    prefix="/api/collections",
    tags=["Vector RAG"],
)


class VectorSearchRequest(BaseModel):
    question: str = Field(min_length=1)
    top_k: int = Field(default=5, ge=1, le=20)


@router.post("/{collection_id}/vector-index")
def create_vector_index(collection_id: str):
    return build_vector_index(collection_id)


@router.post("/{collection_id}/vector-search")
def search_vectors(
    collection_id: str,
    request: VectorSearchRequest,
):
    results = search_vector_index(
        collection_id=collection_id,
        question=request.question,
        top_k=request.top_k,
    )

    return {
        "collection_id": collection_id,
        "question": request.question,
        "results": results,
    }
