import json
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from neo4j.exceptions import ConstraintError, ServiceUnavailable

from backend.main import app
from backend.services import graph_service, pdf_service


@pytest.fixture
def driver(monkeypatch):
    monkeypatch.setattr(graph_service, "_driver", None)
    for key, value in {
        "NEO4J_URI": "bolt://localhost:7687",
        "NEO4J_USERNAME": "neo4j",
        "NEO4J_PASSWORD": "test-password",
        "NEO4J_DATABASE": "test-db",
    }.items():
        monkeypatch.setattr(graph_service.config, key, value)
    factory = MagicMock()
    monkeypatch.setattr(graph_service.GraphDatabase, "driver", factory)
    return factory


@pytest.fixture
def client(driver, tmp_path, monkeypatch):
    monkeypatch.setattr(pdf_service, "DATA_DIR", tmp_path)
    with TestClient(app) as test_client:
        yield test_client


def store_document(root):
    collection_id, document_id, chunk_id = [str(uuid4()) for _ in range(3)]
    directory = root / collection_id / document_id
    directory.mkdir(parents=True)
    (directory.parent / "faiss_index").mkdir()
    metadata = {
        "document_id": document_id,
        "filename": "spotify_web_app_architecture.pdf",
        "page_count": 6,
        "chunk_count": 1,
    }
    chunk = {
        "document_id": document_id,
        "collection_id": collection_id,
        "chunk_id": chunk_id,
        "filename": metadata["filename"],
        "page": 5,
        "content": "Saved PDF text",
    }
    (directory / "metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
    (directory / "chunks.json").write_text(json.dumps([chunk]), encoding="utf-8")
    return directory, metadata, chunk


def test_missing_configuration(client, driver, monkeypatch):
    monkeypatch.setattr(graph_service.config, "NEO4J_PASSWORD", None)
    response = client.get("/api/graph/health")
    assert response.status_code == 503
    assert response.json() == {
        "detail": "Neo4j configuration is incomplete"
    }
    driver.assert_not_called()
    assert client.get("/api/health").status_code == 200


@pytest.mark.parametrize("uri", ["bolt://localhost:7687", "neo4j+s://example.test"])
def test_connection_and_shutdown(driver, monkeypatch, uri):
    monkeypatch.setattr(graph_service.config, "NEO4J_URI", uri)
    session = driver.return_value.session.return_value.__enter__.return_value
    with TestClient(app) as client:
        for _ in range(2):
            response = client.get("/api/graph/health")
            assert response.status_code == 200
            assert response.json()["status"] == "connected"
    assert driver.call_count == 1
    assert driver.call_args.args == (uri,)
    driver.return_value.session.assert_called_with(database="test-db")
    session.run.assert_called_with("RETURN 1")
    assert session.run.return_value.consume.call_count == 2
    driver.return_value.close.assert_called_once()


def test_connection_failure(client, driver):
    session = driver.return_value.session.return_value.__enter__.return_value
    session.run.side_effect = ServiceUnavailable("sensitive driver detail")
    response = client.get("/api/graph/health")
    assert response.status_code == 503
    assert response.json() == {"detail": "Unable to connect to the configured Neo4j database"}


def test_initialize_constraints(client, driver):
    session = driver.return_value.session.return_value.__enter__.return_value
    assert client.post("/api/graph/initialize").json()["status"] == "initialized"
    queries = [call.args[0] for call in session.run.call_args_list]
    for label, property_name in (
        ("Document", "document_id"), ("Chunk", "chunk_id"), ("Entity", "entity_id")
    ):
        assert any(
            f":{label}) REQUIRE" in query and f".{property_name} IS UNIQUE" in query
            and "IF NOT EXISTS" in query for query in queries
        )
    assert session.run.return_value.consume.call_count == 3


def test_sync_retries_and_collection_isolation(client, driver, tmp_path):
    session = driver.return_value.session.return_value.__enter__.return_value
    transaction = MagicMock()
    session.execute_write.side_effect = lambda work, *args: work(transaction, *args)
    documents, chunks, relationships = {}, {}, set()

    def run(query, **parameters):
        if query.startswith("SHOW NODE UNIQUENESS CONSTRAINTS"):
            return [
                {"labelsOrTypes": ["Document"], "properties": ["document_id"]},
                {"labelsOrTypes": ["Chunk"], "properties": ["chunk_id"]},
            ]
        # Model the MERGE keys and writes without connecting to a server.
        assert "MERGE (d:Document {document_id: document.document_id, collection_id: $collection_id})" in query
        assert "MERGE (c:Chunk {chunk_id: chunk.chunk_id, document_id: d.document_id," in query
        assert "collection_id: $collection_id})" in query
        assert "MERGE (d)-[:HAS_CHUNK]->(c)" in query
        collection_id = parameters["collection_id"]
        for document in parameters["documents"]:
            document_key = (collection_id, document["document_id"])
            documents[document_key] = document
            for chunk in document["chunks"]:
                chunk_key = (collection_id, chunk["chunk_id"])
                chunks[chunk_key] = chunk
                relationships.add((document_key, chunk_key))
        return MagicMock()

    transaction.run.side_effect = run
    for _ in range(2):
        _, metadata, chunk = store_document(tmp_path)
        collection_id = chunk["collection_id"]
        for _ in range(2):
            response = client.post(f"/api/graph/collections/{collection_id}/sync")
            assert response.status_code == 200
            assert response.json() == {
                "status": "synchronized", "collection_id": collection_id,
                "document_count": 1, "chunk_count": 1,
            }
        document_key = (collection_id, metadata["document_id"])
        chunk_key = (collection_id, chunk["chunk_id"])
        assert documents[document_key]["filename"] == metadata["filename"]
        assert chunks[chunk_key] == chunk
        assert (document_key, chunk_key) in relationships
    assert len(documents) == len(chunks) == len(relationships) == 2
    assert session.execute_write.call_count == 4


@pytest.mark.parametrize(
    ("filename", "payload", "expected"),
    [
        ("chunks.json", None, "Missing chunks.json"),
        ("chunks.json", "[", "Cannot read chunks.json"),
        ("chunks.json", "[]", "non-empty list"),
        ("chunks.json", "[{}]", "Invalid chunk record"),
        ("metadata.json", "{}", "Invalid metadata.json"),
    ],
)
def test_invalid_saved_data(client, driver, tmp_path, filename, payload, expected):
    directory, _, chunk = store_document(tmp_path)
    path = directory / filename
    if payload is None:
        path.unlink()
    else:
        path.write_text(payload, encoding="utf-8")
    response = client.post(f"/api/graph/collections/{chunk['collection_id']}/sync")
    assert response.status_code == 422
    assert expected in response.json()["detail"]
    driver.assert_not_called()


def test_foreign_chunk_rejected(client, driver, tmp_path):
    directory, _, chunk = store_document(tmp_path)
    foreign_chunk = {**chunk, "collection_id": str(uuid4())}
    (directory / "chunks.json").write_text(json.dumps([foreign_chunk]), encoding="utf-8")
    assert client.post(f"/api/graph/collections/{chunk['collection_id']}/sync").status_code == 422
    driver.assert_not_called()


def test_collection_lookup(client, driver, tmp_path):
    base = "/api/graph/collections"
    assert client.post(f"{base}/invalid/sync").status_code == 400
    collection_id = str(uuid4())
    assert client.post(f"{base}/{collection_id}/sync").status_code == 404
    (tmp_path / collection_id).mkdir()
    assert client.post(f"{base}/{collection_id}/sync").status_code == 422
    driver.assert_not_called()


def test_sync_requires_schema(client, driver, tmp_path):
    _, _, chunk = store_document(tmp_path)
    session = driver.return_value.session.return_value.__enter__.return_value
    transaction = MagicMock()
    transaction.run.return_value = []
    session.execute_write.side_effect = lambda work, *args: work(transaction, *args)
    response = client.post(f"/api/graph/collections/{chunk['collection_id']}/sync")
    assert response.status_code == 409
    assert "Initialize" in response.json()["detail"]
    transaction.run.assert_called_once()


def test_sync_constraint_conflict(client, driver, tmp_path):
    _, _, chunk = store_document(tmp_path)
    session = driver.return_value.session.return_value.__enter__.return_value
    session.execute_write.side_effect = ConstraintError("sensitive driver detail")
    response = client.post(f"/api/graph/collections/{chunk['collection_id']}/sync")
    assert response.status_code == 409
    assert response.json() == {"detail": "Neo4j data conflicts with a graph constraint"}
