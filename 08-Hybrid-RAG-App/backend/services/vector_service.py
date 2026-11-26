
import json

from fastapi import HTTPException
from langchain_core.documents import Document
from langchain_openai import OpenAIEmbeddings
from langchain_community.vectorstores import FAISS
from openai import OpenAIError

from backend.config import (
    EMBEDDING_MODEL,
    OPENAI_API_KEY,
    VECTOR_TOP_K,
)
from backend.services.pdf_service import get_collection_dir


# -----------------------------------
# 1. Initialize embedding model
# -----------------------------------

def get_embeddings():
    if not OPENAI_API_KEY or not OPENAI_API_KEY.strip():
        raise HTTPException(
            status_code=503,
            detail="OpenAI API key is not configured",
        )

    return OpenAIEmbeddings(
        model=EMBEDDING_MODEL,
        api_key=OPENAI_API_KEY,
    )


# -----------------------------------
# 2. Load PDF chunks
# -----------------------------------

def load_collection_chunks(collection_id: str):
    collection_dir = get_collection_dir(collection_id)

    documents = []

    for chunk_file in collection_dir.glob("*/chunks.json"):
        records = json.loads(
            chunk_file.read_text(encoding="utf-8")
        )

        for record in records:
            documents.append(
                Document(
                    page_content=record["content"],
                    metadata={
                        "chunk_id": record["chunk_id"],
                        "document_id": record["document_id"],
                        "collection_id": record["collection_id"],
                        "filename": record["filename"],
                        "page": record["page"],
                    },
                )
            )

    return documents


# -----------------------------------
# 3. Build FAISS vector index
# -----------------------------------

def build_vector_index(collection_id: str):
    collection_dir = get_collection_dir(collection_id)

    documents = load_collection_chunks(collection_id)

    if not documents:
        raise HTTPException(
            status_code=400,
            detail="No PDF chunks found for indexing",
        )

    embeddings = get_embeddings()

    try:
        vector_store = FAISS.from_documents(
            documents=documents,
            embedding=embeddings,
        )
    except OpenAIError:
        raise HTTPException(502, "OpenAI could not embed the PDF chunks") from None

    index_path = collection_dir / "faiss_index"

    vector_store.save_local(str(index_path))

    return {
        "collection_id": collection_id,
        "indexed_chunks": len(documents),
        "embedding_model": EMBEDDING_MODEL,
        "message": "FAISS index created successfully",
    }


# -----------------------------------
# 4. Search FAISS index
# -----------------------------------

def search_vector_index(
    collection_id: str,
    question: str,
    top_k: int = VECTOR_TOP_K,
):
    collection_dir = get_collection_dir(collection_id)

    index_path = collection_dir / "faiss_index"

    if not all((index_path / name).is_file() for name in ("index.faiss", "index.pkl")):
        raise HTTPException(
            status_code=404,
            detail="FAISS index not found. Index documents first.",
        )

    embeddings = get_embeddings()

    vector_store = FAISS.load_local(
        str(index_path),
        embeddings,
        allow_dangerous_deserialization=True,
    )

    try:
        results = vector_store.similarity_search_with_score(query=question, k=top_k)
    except OpenAIError:
        raise HTTPException(502, "OpenAI could not embed the question") from None

    return [
        {
            "content": document.page_content,
            "score": float(score),
            "metadata": document.metadata,
        }
        for document, score in results
    ]
