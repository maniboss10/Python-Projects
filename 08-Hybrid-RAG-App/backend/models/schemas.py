
from typing import Annotated, Literal

from pydantic import BaseModel, StringConstraints


class CollectionResponse(BaseModel):
    collection_id: str
    message: str


class DocumentSummary(BaseModel):
    document_id: str
    filename: str
    page_count: int
    chunk_count: int


class UploadResponse(BaseModel):
    collection_id: str
    document_count: int
    total_chunks: int
    documents: list[DocumentSummary]


RAGType = Literal["VECTOR", "GRAPH"]


class ChatRequest(BaseModel):
    collection_id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    rag_type: RAGType


class PDFSource(BaseModel):
    filename: str
    page: int
    document_id: str
    chunk_id: str


class ChatResponse(BaseModel):
    question: str
    rag_type: RAGType
    answer: str
    sources: list[PDFSource]
