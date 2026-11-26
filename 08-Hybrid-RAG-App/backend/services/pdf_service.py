
import json
import shutil
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException, UploadFile
from langchain_community.document_loaders import PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter

from backend.config import (
    DATA_DIR,
    MAX_FILE_SIZE,
    CHUNK_SIZE,
    CHUNK_OVERLAP,
)


def create_collection() -> str:
    collection_id = str(uuid4())

    collection_dir = DATA_DIR / collection_id
    collection_dir.mkdir(parents=True, exist_ok=False)

    return collection_id


def get_collection_dir(collection_id: str) -> Path:
    try:
        from uuid import UUID
        UUID(collection_id)
    except (ValueError, AttributeError, TypeError):
        raise HTTPException(
            status_code=400,
            detail="Invalid collection ID",
        )

    collection_dir = DATA_DIR / collection_id

    if not collection_dir.is_dir():
        raise HTTPException(
            status_code=404,
            detail="Collection not found",
        )

    return collection_dir


async def process_pdf(
    file: UploadFile,
    collection_id: str,
) -> dict:

    collection_dir = get_collection_dir(collection_id)

    filename = Path(file.filename or "").name

    if not filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=400,
            detail="Only PDF files are supported",
        )

    document_id = str(uuid4())

    document_dir = collection_dir / document_id
    document_dir.mkdir(parents=True, exist_ok=False)

    pdf_path = document_dir / "document.pdf"

    try:
        # Save upload in bounded chunks.
        total_size = 0

        with pdf_path.open("wb") as destination:
            while True:
                data = await file.read(1024 * 1024)

                if not data:
                    break

                total_size += len(data)

                if total_size > MAX_FILE_SIZE:
                    raise HTTPException(
                        status_code=413,
                        detail="PDF exceeds the 10 MB limit",
                    )

                destination.write(data)

        # Basic PDF signature validation.
        with pdf_path.open("rb") as saved_file:
            if not saved_file.read(5).startswith(b"%PDF-"):
                raise HTTPException(
                    status_code=400,
                    detail="Invalid PDF file",
                )

        # Load PDF pages.
        loader = PyPDFLoader(str(pdf_path))
        pages = loader.load()

        if not pages:
            raise HTTPException(
                status_code=422,
                detail="PDF contains no readable pages",
            )

        # Split pages into chunks.
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=CHUNK_SIZE,
            chunk_overlap=CHUNK_OVERLAP,
        )

        chunks = splitter.split_documents(pages)

        records = []

        for chunk in chunks:
            content = chunk.page_content.strip()

            if not content:
                continue

            page_index = chunk.metadata.get("page", 0)

            records.append({
                "chunk_id": str(uuid4()),
                "document_id": document_id,
                "collection_id": collection_id,
                "filename": filename,
                "page": page_index + 1,
                "content": content,
            })

        if not records:
            raise HTTPException(
                status_code=422,
                detail="PDF has no extractable text",
            )

        # Persist chunks for future RAG stages.
        chunks_path = document_dir / "chunks.json"

        chunks_path.write_text(
            json.dumps(records, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        metadata = {
            "document_id": document_id,
            "filename": filename,
            "page_count": len(pages),
            "chunk_count": len(records),
        }

        (document_dir / "metadata.json").write_text(
            json.dumps(metadata, indent=2),
            encoding="utf-8",
        )

        return metadata

    except HTTPException:
        shutil.rmtree(document_dir, ignore_errors=True)
        raise

    except Exception as error:
        shutil.rmtree(document_dir, ignore_errors=True)

        raise HTTPException(
            status_code=422,
            detail="Unable to process PDF",
        ) from error

    finally:
        await file.close()
