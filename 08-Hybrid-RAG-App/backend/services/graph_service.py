import json
import re
from contextlib import contextmanager
from threading import Lock
from urllib.parse import urlsplit
from uuid import NAMESPACE_URL, uuid5

from fastapi import HTTPException
from neo4j import GraphDatabase
from neo4j.exceptions import ConstraintError, DriverError, Neo4jError

from backend import config
from backend.services import llm_service
from backend.services.pdf_service import get_collection_dir


CONSTRAINTS = (
    "CREATE CONSTRAINT hybrid_rag_document_id IF NOT EXISTS "
    "FOR (d:Document) REQUIRE d.document_id IS UNIQUE",
    "CREATE CONSTRAINT hybrid_rag_chunk_id IF NOT EXISTS "
    "FOR (c:Chunk) REQUIRE c.chunk_id IS UNIQUE",
    "CREATE CONSTRAINT hybrid_rag_entity_id IF NOT EXISTS "
    "FOR (e:Entity) REQUIRE e.entity_id IS UNIQUE",
)

SYNC_DOCUMENTS = """
UNWIND $documents AS document
MERGE (d:Document {document_id: document.document_id, collection_id: $collection_id})
SET d.filename = document.filename,
    d.page_count = document.page_count,
    d.chunk_count = document.chunk_count
WITH d, document
UNWIND document.chunks AS chunk
MERGE (c:Chunk {chunk_id: chunk.chunk_id, document_id: d.document_id,
                collection_id: $collection_id})
SET c.page = chunk.page, c.content = chunk.content, c.filename = chunk.filename
MERGE (d)-[:HAS_CHUNK]->(c)
"""

INDEXED_CHUNKS = """
MATCH (c:Chunk {collection_id: $collection_id, graph_indexed: true})
RETURN c.chunk_id AS chunk_id
"""

WRITE_FACTS = """
UNWIND $extractions AS extraction
MATCH (c:Chunk {collection_id: $collection_id, chunk_id: extraction.chunk_id})
// The read-dependent SET takes a write lock before checking the marker.
SET c.graph_indexed = coalesce(c.graph_indexed, false)
WITH c, extraction WHERE NOT c.graph_indexed
FOREACH (entity IN extraction.entities |
    MERGE (e:Entity {collection_id: $collection_id, entity_id: entity.entity_id})
    ON CREATE SET e.name = entity.name, e.entity_type = entity.entity_type,
                  e.name_tokens = entity.name_tokens
    MERGE (c)-[:MENTIONS]->(e)
)
WITH c, extraction
CALL {
    WITH c, extraction
    UNWIND extraction.relationships AS fact
    MATCH (subject:Entity {collection_id: $collection_id, entity_id: fact.subject_id})
    MATCH (target:Entity {collection_id: $collection_id, entity_id: fact.object_id})
    MERGE (subject)-[r:RELATES_TO {collection_id: $collection_id,
            relation_type: fact.relation_type, source_chunk_id: c.chunk_id}]->(target)
    ON CREATE SET r.quote = fact.quote
}
SET c.graph_indexed = true
RETURN count(c) AS indexed
"""

SEARCH_GRAPH = """
MATCH (e:Entity {collection_id: $collection_id})
WITH e, size([token IN $tokens WHERE token IN e.name_tokens]) AS matches
WHERE matches > 0
ORDER BY matches DESC, e.entity_id
LIMIT 20
CALL {
    WITH e
    MATCH (c:Chunk {collection_id: $collection_id, graph_indexed: true})-[:MENTIONS]->(e)
    RETURN c AS chunk, null AS fact
    UNION ALL
    WITH e
    MATCH (e)-[r:RELATES_TO {collection_id: $collection_id}]-
          (:Entity {collection_id: $collection_id})
    MATCH (c:Chunk {collection_id: $collection_id, graph_indexed: true,
                    chunk_id: r.source_chunk_id})
    RETURN c AS chunk, {subject: startNode(r).name, relation_type: r.relation_type,
                        object: endNode(r).name, quote: r.quote} AS fact
}
WITH chunk, max(matches) AS score, collect(DISTINCT fact)[..8] AS facts
RETURN chunk.content AS content, facts, chunk {
    .filename, .page, .document_id, .chunk_id
} AS metadata
ORDER BY score DESC, size(facts) DESC, metadata.chunk_id
LIMIT $top_k
"""

STOP_WORDS = frozenset(
    "a an and are as at be by can could did do does for from had has have how in is it "
    "of on or should that the their this to was were what when where which who why will with would you"
    .split()
)

_driver = None
_driver_lock = Lock()


def get_driver():
    global _driver
    with _driver_lock:
        if _driver is None:
            if not all(
                value and value.strip()
                for value in (
                    config.NEO4J_URI,
                    config.NEO4J_USERNAME,
                    config.NEO4J_PASSWORD,
                    config.NEO4J_DATABASE,
                )
            ):
                raise HTTPException(503, "Neo4j configuration is incomplete")
            try:
                uri = urlsplit(config.NEO4J_URI)
                if (
                    uri.scheme not in {"neo4j+s", "bolt"}
                    or not uri.hostname
                    or uri.username is not None
                ):
                    raise ValueError
                _driver = GraphDatabase.driver(
                    config.NEO4J_URI,
                    auth=(config.NEO4J_USERNAME, config.NEO4J_PASSWORD),
                    connection_timeout=5,
                    connection_acquisition_timeout=10,
                )
            except ValueError:
                raise HTTPException(503, "Invalid Neo4j connection configuration") from None
        return _driver


def close_driver():
    global _driver
    with _driver_lock:
        if _driver is not None:
            driver, _driver = _driver, None
            driver.close()


@contextmanager
def graph_session(error_detail):
    try:
        with get_driver().session(database=config.NEO4J_DATABASE) as session:
            yield session
    except ConstraintError:
        raise HTTPException(409, "Neo4j data conflicts with a graph constraint") from None
    except (DriverError, Neo4jError):
        raise HTTPException(503, error_detail) from None


def check_connection():
    with graph_session("Unable to connect to the configured Neo4j database") as session:
        session.run("RETURN 1").consume()
    return {"status": "connected", "message": "Neo4j connection verified"}


def initialize_schema():
    with graph_session("Unable to initialize Neo4j graph constraints") as session:
        for statement in CONSTRAINTS:
            session.run(statement).consume()
    return {"status": "initialized", "message": "Neo4j graph schema initialized"}


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise HTTPException(422, f"Missing {path.name} for document {path.parent.name}") from None
    except (OSError, ValueError):
        raise HTTPException(422, f"Cannot read {path.name} for document {path.parent.name}") from None


def load_graph_documents(collection_id):
    directory = get_collection_dir(collection_id)
    documents = []
    seen_chunks = set()
    for document_dir in sorted(directory.iterdir()):
        if not document_dir.is_dir() or document_dir.name == "faiss_index":
            continue
        document_id = document_dir.name
        metadata = read_json(document_dir / "metadata.json")
        if (
            not isinstance(metadata, dict)
            or metadata.get("document_id") != document_id
            or metadata.get("collection_id", collection_id) != collection_id
            or not isinstance(metadata.get("filename"), str)
            or not metadata["filename"].lower().endswith(".pdf")
            or type(metadata.get("page_count")) is not int
            or metadata["page_count"] < 1
            or type(metadata.get("chunk_count")) is not int
        ):
            raise HTTPException(422, f"Invalid metadata.json for document {document_id}")

        records = read_json(document_dir / "chunks.json")
        if not isinstance(records, list) or not records:
            raise HTTPException(422, f"chunks.json must contain a non-empty list for document {document_id}")
        if len(records) != metadata["chunk_count"]:
            raise HTTPException(422, f"Chunk count does not match metadata for document {document_id}")

        for record in records:
            if (
                not isinstance(record, dict)
                or record.get("collection_id") != collection_id
                or record.get("document_id") != document_id
                or record.get("filename") != metadata["filename"]
                or not isinstance(record.get("chunk_id"), str)
                or not record["chunk_id"].strip()
                or record["chunk_id"] in seen_chunks
                or type(record.get("page")) is not int
                or not 1 <= record["page"] <= metadata["page_count"]
                or not isinstance(record.get("content"), str)
                or not record["content"].strip()
            ):
                raise HTTPException(422, f"Invalid chunk record for document {document_id}")
            seen_chunks.add(record["chunk_id"])
        documents.append({**metadata, "chunks": records})

    if not documents:
        raise HTTPException(422, "Collection has no PDF documents to synchronize")
    return documents


def write_collection(transaction, collection_id, documents, include_entities=False):
    constraints = transaction.run(
        "SHOW NODE UNIQUENESS CONSTRAINTS YIELD labelsOrTypes, properties"
    )
    identities = {
        (tuple(record["labelsOrTypes"]), tuple(record["properties"]))
        for record in constraints
    }
    required = {
        (("Document",), ("document_id",)),
        (("Chunk",), ("chunk_id",)),
    }
    if include_entities:
        required.add((("Entity",), ("entity_id",)))
    if not required.issubset(identities):
        raise HTTPException(409, "Initialize the Neo4j graph schema before synchronizing")
    transaction.run(
        SYNC_DOCUMENTS, collection_id=collection_id, documents=documents
    ).consume()


def sync_collection(collection_id):
    documents = load_graph_documents(collection_id)
    with graph_session(
        "Unable to synchronize the collection. Check Neo4j connectivity and write permissions."
    ) as session:
        session.execute_write(write_collection, collection_id, documents)
    return {
        "status": "synchronized",
        "collection_id": collection_id,
        "document_count": len(documents),
        "chunk_count": sum(len(document["chunks"]) for document in documents),
    }


def word_tokens(value):
    return re.findall(r"[^\W_]+", value.casefold())


def normalized_text(value):
    return " ".join(value.casefold().split())


def validate_extraction(collection_id, chunk, extraction):
    text = normalized_text(chunk["content"])
    entities = {}
    for entity in extraction.entities:
        name = entity.name.strip()
        key = normalized_text(name)
        tokens = word_tokens(name)
        entity_type = normalized_text(entity.entity_type)
        if not tokens or len(name) > 120 or not 0 < len(entity_type) <= 60:
            continue
        if not re.search(rf"(?<!\w){re.escape(key)}(?!\w)", text):
            continue
        entities.setdefault(key, {
            "entity_id": str(uuid5(NAMESPACE_URL, f"pdf-rag:{collection_id}:{key}")),
            "name": name,
            "name_tokens": tokens,
            "entity_type": entity_type,
        })

    relationships = {}
    for relationship in extraction.relationships:
        subject = normalized_text(relationship.subject)
        object_name = normalized_text(relationship.object)
        quote = normalized_text(relationship.quote)
        relation_type = "_".join(word_tokens(relationship.relation_type))
        if (
            subject == object_name or subject not in entities or object_name not in entities
            or not 0 < len(relation_type) <= 80 or not quote or quote not in text
            or not re.search(rf"(?<!\w){re.escape(subject)}(?!\w)", quote)
            or not re.search(rf"(?<!\w){re.escape(object_name)}(?!\w)", quote)
        ):
            continue
        relationships.setdefault((subject, relation_type, object_name), {
            "subject_id": entities[subject]["entity_id"],
            "object_id": entities[object_name]["entity_id"],
            "relation_type": relation_type,
            "quote": relationship.quote.strip(),
        })
    return {
        "chunk_id": chunk["chunk_id"],
        "entities": list(entities.values()),
        "relationships": list(relationships.values()),
    }


def write_graph_index(transaction, collection_id, documents, extractions):
    write_collection(transaction, collection_id, documents, include_entities=True)
    record = transaction.run(
        WRITE_FACTS, collection_id=collection_id, extractions=extractions
    ).single(strict=True)
    return record["indexed"]


def build_graph_index(collection_id):
    documents = load_graph_documents(collection_id)
    initialize_schema()
    with graph_session("Unable to read the Neo4j graph index") as session:
        indexed = {
            record["chunk_id"]
            for record in session.run(INDEXED_CHUNKS, collection_id=collection_id)
        }

    chunks = [chunk for document in documents for chunk in document["chunks"]]
    pending = [chunk for chunk in chunks if chunk["chunk_id"] not in indexed]
    extractions = []
    if pending:
        with llm_service.open_chat_client() as client:
            for chunk in pending:
                extraction = llm_service.extract_graph(client, chunk["content"])
                extractions.append(validate_extraction(collection_id, chunk, extraction))

    with graph_session("Unable to write the Neo4j graph index") as session:
        newly_indexed = session.execute_write(
            write_graph_index, collection_id, documents, extractions
        )
    return {
        "status": "indexed",
        "collection_id": collection_id,
        "document_count": len(documents),
        "chunk_count": len(chunks),
        "newly_indexed_chunks": newly_indexed,
    }


def search_graph(collection_id, question, top_k=5):
    get_collection_dir(collection_id)
    tokens = list(dict.fromkeys(
        token for token in word_tokens(question) if token not in STOP_WORDS
    ))
    with graph_session("Unable to search the Neo4j graph index") as session:
        if session.run(INDEXED_CHUNKS + " LIMIT 1", collection_id=collection_id).single() is None:
            raise HTTPException(404, "Neo4j graph index not found. Build the knowledge graph first.")
        if not tokens:
            return []
        return session.run(
            SEARCH_GRAPH, collection_id=collection_id, tokens=tokens, top_k=top_k
        ).data()
