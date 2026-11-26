from fastapi import APIRouter

from backend.models.schemas import ChatRequest, ChatResponse
from backend.services import graph_service, llm_service, vector_service


router = APIRouter(prefix="/api", tags=["PDF Question Answering"])


@router.post("/chat", response_model=ChatResponse)
def ask_pdf(request: ChatRequest):
    if request.rag_type == "VECTOR":
        results = vector_service.search_vector_index(request.collection_id, request.question)
    else:
        results = graph_service.search_graph(request.collection_id, request.question)

    answer, sources = llm_service.generate_answer(request.question, results)
    return ChatResponse(
        question=request.question, rag_type=request.rag_type, answer=answer, sources=sources
    )
