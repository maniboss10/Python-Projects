import json

from langchain_core.documents import Document
from langchain_openai import OpenAIEmbeddings
from langchain_community.vectorstores import FAISS
from langchain_text_splitters import (
    RecursiveCharacterTextSplitter
)

from config import (
    DATA_PATH,
    FAISS_INDEX_PATH,
    OPENAI_API_KEY,
    EMBEDDING_MODEL,
    CHUNK_SIZE,
    CHUNK_OVERLAP,
    TOP_K
)


# 1. Load scheme data
def load_schemes():

    with open(DATA_PATH, "r", encoding="utf-8") as file:
        schemes = json.load(file)

    if not schemes:
        raise ValueError("No scheme data available.")

    return schemes


# 2. Convert JSON into LangChain Documents
def create_documents(schemes):

    documents = []

    excluded_fields = {
        "scheme_id",
        "scheme_name",
        "source_url",
        "scraped_at"
    }

    for scheme in schemes:

        lines = [
            f"Scheme Name: {scheme['scheme_name']}"
        ]

        for key, value in scheme.items():

            if key in excluded_fields or not value:
                continue

            label = key.replace("_", " ").title()

            lines.append(f"{label}: {value}")

        content = "\n".join(lines)

        document = Document(
            page_content=content,
            metadata={
                "scheme_id": scheme["scheme_id"],
                "scheme_name": scheme["scheme_name"],
                "department": scheme.get("department", ""),
                "source_url": scheme["source_url"]
            }
        )

        documents.append(document)

    return documents


# 3. Split documents into chunks
def split_documents(documents):

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP
    )

    chunks = splitter.split_documents(documents)

    # Preserve scheme identity in every chunk
    for chunk in chunks:

        scheme_name = chunk.metadata["scheme_name"]

        chunk.page_content = (
            f"Scheme: {scheme_name}\n"
            f"{chunk.page_content}"
        )

    return chunks


# 4. Initialize embedding model
def get_embeddings():

    if not OPENAI_API_KEY:
        raise ValueError("OpenAI API key is not configured.")

    return OpenAIEmbeddings(
        model=EMBEDDING_MODEL,
        api_key=OPENAI_API_KEY
    )


# 5. Create and save FAISS index
def build_vector_store():

    schemes = load_schemes()

    print(f"Total schemes: {len(schemes)}")

    documents = create_documents(schemes)

    print(f"Total documents: {len(documents)}")

    chunks = split_documents(documents)

    print(f"Total chunks: {len(chunks)}")

    print("\nGenerating embeddings...")

    embeddings = get_embeddings()

    vector_store = FAISS.from_documents(
        chunks,
        embeddings
    )

    FAISS_INDEX_PATH.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    vector_store.save_local(
        str(FAISS_INDEX_PATH)
    )

    print("\nFAISS index created successfully.")
    print(f"Index location: {FAISS_INDEX_PATH}")
    print(f"Total vectors: {vector_store.index.ntotal}")

    return vector_store


# 6. Load existing FAISS index
def load_vector_store():

    embeddings = get_embeddings()

    return FAISS.load_local(
        str(FAISS_INDEX_PATH),
        embeddings,
        allow_dangerous_deserialization=True
    )


# 7. Search relevant documents
def vector_search(vector_store, question, k=TOP_K):

    return vector_store.similarity_search(
        question,
        k=k
    )


if __name__ == "__main__":

    build_vector_store()