import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from langchain_core.embeddings import Embeddings
from neo4j.exceptions import ServiceUnavailable
from openai import OpenAIError

from backend import config
from backend.main import app
from backend.services import graph_service, llm_service, pdf_service, vector_service


class OfflineEmbeddings(Embeddings):
    document_calls = 0
    query_calls = 0

    def embed_documents(self, texts):
        self.document_calls += 1
        return [[float("notification" in text.casefold()), 1.0] for text in texts]

    def embed_query(self, text):
        self.query_calls += 1
        return [float("notification" in text.casefold()), 1.0]


def completion(parsed):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(parsed=parsed))])


@pytest.fixture
def chat_model(monkeypatch):
    sdk = MagicMock()
    monkeypatch.setattr(config, "OPENAI_API_KEY", "offline-test")
    monkeypatch.setattr(llm_service, "OpenAI", sdk)
    return sdk.return_value.__enter__.return_value.chat.completions.parse


@pytest.fixture
def neo4j_session(monkeypatch):
    driver = MagicMock()
    monkeypatch.setattr(graph_service, "_driver", driver)
    return driver.session.return_value.__enter__.return_value


@pytest.fixture
def uploaded_pdf(tmp_path, monkeypatch):
    monkeypatch.setattr(pdf_service, "DATA_DIR", tmp_path)
    with TestClient(app) as client:
        collection_id = client.post("/api/collections").json()["collection_id"]
        path = config.PROJECT_ROOT / "spotify_web_app_architecture.pdf"
        with path.open("rb") as pdf:
            upload = client.post(
                f"/api/collections/{collection_id}/documents",
                files={"files": (path.name, pdf, "application/pdf")},
            )
        assert upload.status_code == 200, upload.text
        assert upload.json()["total_chunks"] == 16
        assert client.get(f"/api/collections/{collection_id}").status_code == 200
        yield client, collection_id


def ask(environment, rag_type, question="What is the Notification Service?"):
    client, collection_id = environment
    return client.post("/api/chat", json={
        "collection_id": collection_id, "question": question, "rag_type": rag_type,
    })


def test_vector_chat_uses_saved_faiss_index(uploaded_pdf, chat_model, monkeypatch):
    client, collection_id = uploaded_pdf
    embeddings = OfflineEmbeddings()
    monkeypatch.setattr(vector_service, "get_embeddings", lambda: embeddings)
    graph_search = MagicMock(side_effect=AssertionError("Neo4j is outside this retrieval path"))
    monkeypatch.setattr(graph_service, "search_graph", graph_search)
    chat_model.return_value = completion(
        llm_service.GroundedAnswer(answer="The service handles notifications.", evidence_ids=[1, 1])
    )
    assert client.post(f"/api/collections/{collection_id}/vector-index").status_code == 200
    response = ask(uploaded_pdf, "VECTOR", "  What is the Notification Service?  ")
    assert response.status_code == 200, response.text
    request = chat_model.call_args.kwargs
    context = json.loads(request["messages"][1]["content"])
    assert "untrusted" in request["messages"][0]["content"]
    assert response.json() == {
        "question": "What is the Notification Service?",
        "rag_type": "VECTOR",
        "answer": "The service handles notifications.",
        "sources": [context["evidence"][0]["source"]],
    }
    source = response.json()["sources"][0]
    assert source["filename"] == "spotify_web_app_architecture.pdf"
    assert 1 <= source["page"] <= 6
    saved = vector_service.load_collection_chunks(collection_id)
    assert any(all(doc.metadata[key] == value for key, value in source.items()) for doc in saved)
    assert embeddings.document_calls == embeddings.query_calls == 1
    graph_search.assert_not_called()
    raw = client.post(f"/api/collections/{collection_id}/vector-search", json={"question": "Service"})
    assert raw.status_code == 200 and raw.json()["results"]


def test_graph_build_validates_facts_and_skips_indexed_chunks(uploaded_pdf, chat_model, neo4j_session):
    client, collection_id = uploaded_pdf
    documents = graph_service.load_graph_documents(collection_id)
    chunks = documents[0]["chunks"]
    chunk = next(record for record in chunks if "Notification Service" in record["content"])
    # Use two names actually present on the same page excerpt.
    quote = chunk["content"]
    second = next(token for token in ("Spotify", "User", "Service", "API") if token in quote)
    chat_model.return_value = completion(llm_service.ExtractedGraph(
        entities=[
            {"name": "Notification Service", "entity_type": "Component"},
            {"name": second, "entity_type": "Component"},
            {"name": "Invented Name", "entity_type": "Component"},
        ],
        relationships=[
            {"subject": "Notification Service", "object": second,
             "relation_type": "mentions", "quote": quote},
            {"subject": "Notification Service", "object": second,
             "relation_type": "unsupported", "quote": "invented quotation"},
        ],
    ))
    indexed = {record["chunk_id"] for record in chunks if record != chunk}
    saved_extractions = []
    transaction = MagicMock()
    neo4j_session.execute_write.side_effect = lambda work, *args: work(transaction, *args)

    def session_run(query, **params):
        if query == graph_service.INDEXED_CHUNKS:
            assert params["collection_id"] == collection_id
            return [{"chunk_id": chunk_id} for chunk_id in indexed]
        assert query in graph_service.CONSTRAINTS
        return MagicMock()

    def transaction_run(query, **params):
        if query.startswith("SHOW NODE"):
            return [
                {"labelsOrTypes": [label], "properties": [prop]}
                for label, prop in (("Document", "document_id"), ("Chunk", "chunk_id"), ("Entity", "entity_id"))
            ]
        assert params["collection_id"] == collection_id
        if query == graph_service.SYNC_DOCUMENTS:
            assert params["documents"] == documents
            return MagicMock()
        assert query == graph_service.WRITE_FACTS
        assert "MERGE (c)-[:MENTIONS]->(e)" in query and "source_chunk_id: c.chunk_id" in query
        records = params["extractions"]
        saved_extractions.extend(records)
        indexed.update(record["chunk_id"] for record in records)
        result = MagicMock()
        result.single.return_value = {"indexed": len(records)}
        return result

    neo4j_session.run.side_effect = session_run
    transaction.run.side_effect = transaction_run
    path = f"/api/graph/collections/{collection_id}/index"
    response = client.post(path)
    assert response.status_code == 200, response.text
    assert response.json()["newly_indexed_chunks"] == 1
    assert client.post(path).json()["newly_indexed_chunks"] == 0
    assert chat_model.call_count == 1
    [extraction] = saved_extractions
    assert extraction["chunk_id"] == chunk["chunk_id"]
    assert {item["name"] for item in extraction["entities"]} == {"Notification Service", second}
    assert [fact["relation_type"] for fact in extraction["relationships"]] == ["mentions"]
    same_extraction = chat_model.return_value.choices[0].message.parsed
    other = graph_service.validate_extraction("other-collection", chunk, same_extraction)
    assert other["entities"][0]["entity_id"] != extraction["entities"][0]["entity_id"]


def test_graph_chat_returns_graph_evidence_and_pdf_sources(
    uploaded_pdf, chat_model, neo4j_session, monkeypatch
):
    _, collection_id = uploaded_pdf
    chunk = graph_service.load_graph_documents(collection_id)[0]["chunks"][0]
    source = llm_service.PDFSource.model_validate(chunk).model_dump()
    facts = [{"subject": "Notification Service", "relation_type": "sends", "object": "Notifications"}]
    vector = MagicMock(side_effect=AssertionError("FAISS is outside this retrieval path"))
    monkeypatch.setattr(vector_service, "search_vector_index", vector)
    result = MagicMock()
    result.single.return_value = {"chunk_id": chunk["chunk_id"]}
    result.data.return_value = [{"content": chunk["content"], "metadata": source, "facts": facts}]
    neo4j_session.run.return_value = result
    chat_model.return_value = completion(llm_service.GroundedAnswer(answer="Graph answer", evidence_ids=[1]))
    response = ask(uploaded_pdf, "GRAPH")
    assert response.status_code == 200, response.text
    assert response.json()["sources"] == [source]
    assert response.json()["answer"] == "Graph answer"
    assert response.json()["rag_type"] == "GRAPH"
    neo4j_session.run.assert_called_with(
        graph_service.SEARCH_GRAPH, collection_id=collection_id,
        tokens=["notification", "service"], top_k=5,
    )
    prompt = json.loads(chat_model.call_args.kwargs["messages"][1]["content"])
    assert prompt["evidence"][0]["graph_facts"] == facts
    vector.assert_not_called()


def test_invalid_request_missing_indexes_and_empty_evidence(uploaded_pdf, neo4j_session, chat_model):
    client, _ = uploaded_pdf
    assert ask(uploaded_pdf, "HYBRID").status_code == 422
    assert ask(uploaded_pdf, "VECTOR", "   ").status_code == 422
    assert client.post("/api/chat", json={
        "collection_id": "invalid", "question": "What?", "rag_type": "VECTOR",
    }).status_code == 400
    assert ask(uploaded_pdf, "VECTOR").status_code == 404
    result = neo4j_session.run.return_value
    result.single.return_value = None
    assert ask(uploaded_pdf, "GRAPH").status_code == 404
    result.single.return_value = {"chunk_id": "indexed-chunk"}
    result.data.return_value = []
    response = ask(uploaded_pdf, "GRAPH")
    assert response.status_code == 200
    assert response.json()["answer"] == llm_service.NO_ANSWER
    assert response.json()["sources"] == []
    chat_model.assert_not_called()


def test_openai_and_neo4j_errors_are_clear(uploaded_pdf, chat_model, neo4j_session, monkeypatch):
    client, collection_id = uploaded_pdf
    neo4j_session.run.side_effect = ServiceUnavailable("private Neo4j details")
    response = ask(uploaded_pdf, "GRAPH")
    assert response.status_code == 503
    assert response.json() == {"detail": "Unable to search the Neo4j graph index"}
    chunk = graph_service.load_graph_documents(collection_id)[0]["chunks"][0]
    monkeypatch.setattr(vector_service, "search_vector_index", lambda *_: [{
        "metadata": chunk, "content": chunk["content"],
    }])
    chat_model.side_effect = OpenAIError("private OpenAI details")
    response = ask(uploaded_pdf, "VECTOR")
    assert response.status_code == 502
    assert response.json() == {"detail": "OpenAI could not complete the request"}
    monkeypatch.setattr(config, "OPENAI_API_KEY", "")
    assert ask(uploaded_pdf, "VECTOR").json() == {"detail": "OpenAI API key is not configured"}
    assert client.get("/api/health").status_code == 200


def test_graph_extraction_failure_leaves_collection_writes_unstarted(
    uploaded_pdf, chat_model, neo4j_session
):
    client, collection_id = uploaded_pdf
    neo4j_session.run.return_value = MagicMock()
    chat_model.side_effect = OpenAIError("private OpenAI details")
    response = client.post(f"/api/graph/collections/{collection_id}/index")
    assert response.status_code == 502
    assert response.json() == {"detail": "OpenAI could not complete the request"}
    neo4j_session.execute_write.assert_not_called()


@pytest.mark.parametrize("cited_ids", [[], [99], [1, 99]])
def test_answer_without_valid_citations_is_rejected(chat_model, cited_ids):
    chat_model.return_value = completion(
        llm_service.GroundedAnswer(answer="Unsupported answer", evidence_ids=cited_ids)
    )
    result = {
        "content": "PDF excerpt",
        "metadata": {"filename": "file.pdf", "page": 3, "document_id": "document", "chunk_id": "chunk"},
    }
    assert llm_service.generate_answer("A question?", [result]) == (llm_service.NO_ANSWER, [])
