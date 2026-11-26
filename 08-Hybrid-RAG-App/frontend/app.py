
import streamlit as st

from api_client import (
    ask_pdf,
    build_knowledge_graph,
    check_backend_health,
    check_neo4j_connection,
    create_collection,
    upload_documents,
    create_vector_index,
    initialize_graph_schema,
    search_vectors,
    select_collection,
    sync_graph_collection,
)

st.set_page_config(
    page_title="Hybrid RAG Assistant",
    page_icon="🧠",
    layout="wide",
)

st.title("🧠 Hybrid RAG Assistant")
st.caption("PDF question answering with FAISS or Neo4j")

# ------------------------------------
# Session State
# ------------------------------------

if "collection_id" not in st.session_state:
    st.session_state.collection_id = None

if "uploaded_documents" not in st.session_state:
    st.session_state.uploaded_documents = []

# ------------------------------------
# Sidebar
# ------------------------------------

with st.sidebar:
    st.header("Backend Connection")

    if st.button("Check Connection"):
        result = check_backend_health()

        if result["success"]:
            st.success("Backend Connected")
            st.json(result["data"])
        else:
            st.error("Backend connection failed")

    st.divider()

    st.header("Current Collection")

    if st.session_state.collection_id:
        st.code(st.session_state.collection_id)
    else:
        st.warning("No collection created")

# ------------------------------------
# Collection Creation
# ------------------------------------

st.header("1. Document Collection")

if st.button("Create New Collection"):

    with st.spinner("Creating collection..."):
        result = create_collection()

    if result["success"]:

        collection_id = result["data"]["collection_id"]

        st.session_state.collection_id = collection_id

        st.session_state.uploaded_documents = []

        st.success("Collection created successfully!")

        st.rerun()

    else:
        st.error("Failed to create collection")

with st.form("select_collection"):
    existing_id = st.text_input("Existing collection ID")
    if st.form_submit_button("Select Collection"):
        if not existing_id.strip():
            st.error("Enter a collection ID.")
        else:
            result = select_collection(existing_id.strip())
            if result["success"]:
                if st.session_state.collection_id != result["data"]["collection_id"]:
                    st.session_state.uploaded_documents = []
                st.session_state.collection_id = result["data"]["collection_id"]
                st.rerun()
            else:
                st.error(result["error"])

# ------------------------------------
# PDF Upload
# ------------------------------------

st.divider()

st.header("2. Upload PDF Documents")

uploaded_files = st.file_uploader(
    "Choose PDF files",
    type=["pdf"],
    accept_multiple_files=True,
)

if uploaded_files:
    st.write(
        f"Selected files: {len(uploaded_files)}"
    )

    for uploaded_file in uploaded_files:
        st.write(
            f"📄 {uploaded_file.name}"
        )

MAX_FILE_SIZE = 10 * 1024 * 1024

oversized_files = [
    file.name
    for file in uploaded_files
    if file.size > MAX_FILE_SIZE
]

if oversized_files:
    st.error(
        "These files exceed the 10 MB limit: "
        + ", ".join(oversized_files)
    )

upload_disabled = (
    not st.session_state.collection_id
    or not uploaded_files
    or bool(oversized_files)
)

if st.button(
    "Upload and Process PDFs",
    disabled=upload_disabled,
):

    with st.spinner(
        "Uploading PDFs and extracting text..."
    ):

        result = upload_documents(
            st.session_state.collection_id,
            uploaded_files,
        )

    if result["success"]:

        data = result["data"]

        st.session_state.uploaded_documents.extend(
            data["documents"]
        )

        st.success(
            "PDF documents processed successfully!"
        )

        st.write(
            "Documents processed:",
            data["document_count"],
        )

        st.write(
            "Total chunks:",
            data["total_chunks"],
        )

    else:
        st.error(
            f"PDF upload failed: {result['error']}"
        )

# ------------------------------------
# Uploaded Documents Summary
# ------------------------------------

st.divider()

st.header("3. Uploaded Documents")

documents = st.session_state.uploaded_documents

if documents:

    total_pages = sum(
        doc["page_count"]
        for doc in documents
    )

    total_chunks = sum(
        doc["chunk_count"]
        for doc in documents
    )

    col1, col2, col3 = st.columns(3)

    col1.metric(
        "Documents",
        len(documents),
    )

    col2.metric(
        "Pages",
        total_pages,
    )

    col3.metric(
        "Chunks",
        total_chunks,
    )

    st.dataframe(documents, width="stretch", hide_index=True)

else:
    st.info(
        "No PDF uploads to display from this session."
    )

st.divider()
st.header("4. Build Retrieval Indexes")

collection_id = st.session_state.collection_id

if st.button(
    "Build FAISS Index",
    disabled=not collection_id,
):
    with st.spinner("Generating embeddings and building FAISS index..."):
        result = create_vector_index(collection_id)

    if result["success"]:
        st.success("FAISS index created successfully!")
        st.json(result["data"])
    else:
        st.error(result["error"])

if st.button("Build Knowledge Graph", disabled=not collection_id):
    with st.spinner("Extracting PDF entities and relationships..."):
        result = build_knowledge_graph(collection_id)
    if result["success"]:
        data = result["data"]
        st.success(
            f"Knowledge graph ready for {data['chunk_count']} chunks "
            f"({data['newly_indexed_chunks']} newly indexed)."
        )
    else:
        st.error(result["error"])

with st.expander("Neo4j Administration"):
    if st.button("Check Neo4j Connection"):
        result = check_neo4j_connection()
        if result["success"]:
            st.success(result["data"]["message"])
        else:
            st.error(result["error"])

    if st.button("Initialize Graph Schema"):
        result = initialize_graph_schema()
        if result["success"]:
            st.success(result["data"]["message"])
        else:
            st.error(result["error"])

    if st.button("Sync Collection to Neo4j", disabled=not collection_id):
        with st.spinner("Synchronizing saved PDF chunks..."):
            result = sync_graph_collection(collection_id)
        if result["success"]:
            st.success("Collection synchronized to Neo4j.")
            st.json(result["data"])
        else:
            st.error(result["error"])

st.divider()
st.header("5. Ask Your PDF")
rag_type = st.radio(
    "RAG Type",
    ["VECTOR", "GRAPH"],
    format_func={"VECTOR": "Vector RAG (FAISS)", "GRAPH": "Knowledge Graph RAG (Neo4j)"}.get,
)
question = st.text_input("Question", max_chars=2000)
question_disabled = not collection_id or not question.strip()

if st.button("Ask", disabled=question_disabled):
    with st.spinner("Retrieving PDF evidence and generating an answer..."):
        result = ask_pdf(collection_id, question.strip(), rag_type)
    if result["success"]:
        data = result["data"]
        st.text(data["answer"])
        if data["sources"]:
            st.subheader("PDF sources")
            seen_pages = set()
            for source in data["sources"]:
                page_key = (source["document_id"], source["page"])
                if page_key not in seen_pages:
                    st.text(f"{source['filename']} (Page {source['page']})")
                    seen_pages.add(page_key)
    else:
        st.error(result["error"])

if rag_type == "VECTOR":
    with st.expander("Inspect FAISS matches"):
        top_k = st.slider("Number of relevant chunks", min_value=1, max_value=10, value=5)
        if st.button("Search Documents", disabled=question_disabled):
            with st.spinner("Searching FAISS..."):
                result = search_vectors(collection_id, question.strip(), top_k)
            if result["success"]:
                results = result["data"]["results"]
                if not results:
                    st.warning("No matching chunks found.")
                for item in results:
                    metadata = item["metadata"]
                    st.text(f"{metadata['filename']} (Page {metadata['page']})")
                    st.text(item["content"])
                    st.caption(f"FAISS distance: {item['score']:.4f}")
            else:
                st.error(result["error"])
