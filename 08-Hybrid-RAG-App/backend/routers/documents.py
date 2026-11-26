
from fastapi import APIRouter, File, UploadFile

from backend.models.schemas import (
    CollectionResponse,
    UploadResponse,
)

from backend.services.pdf_service import (
    create_collection,
    process_pdf,
    get_collection_dir,
)


router = APIRouter(
    prefix="/api/collections",
    tags=["Documents"],
)


@router.post("", response_model=CollectionResponse)
def create_new_collection():

    collection_id = create_collection()

    return CollectionResponse(
        collection_id=collection_id,
        message="Collection created successfully",
    )


@router.get("/{collection_id}", response_model=CollectionResponse)
def select_collection(collection_id: str):
    get_collection_dir(collection_id)
    return CollectionResponse(collection_id=collection_id, message="Collection found")


@router.post(
    "/{collection_id}/documents",
    response_model=UploadResponse,
)
async def upload_documents(
    collection_id: str,
    files: list[UploadFile] = File(...),
):

    # Validate the collection before processing uploads.
    get_collection_dir(collection_id)

    if not files:
        from fastapi import HTTPException

        raise HTTPException(
            status_code=400,
            detail="At least one PDF is required",
        )

    documents = []

    for file in files:
        result = await process_pdf(
            file=file,
            collection_id=collection_id,
        )

        documents.append(result)

    return UploadResponse(
        collection_id=collection_id,
        document_count=len(documents),
        total_chunks=sum(
            document["chunk_count"]
            for document in documents
        ),
        documents=documents,
    )
