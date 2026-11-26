# PDF Question Answering with FAISS and Neo4j

Use either FAISS Vector RAG or Neo4j Knowledge Graph RAG to ask questions about the same PDF collection. Run these commands from `08-Hybrid-RAG-App` with the project's Python environment activated.

```powershell
python -m pip install -r backend/requirements.txt -r frontend/requirements.txt
```

Add `OPENAI_API_KEY` to the project’s `.env`. `OPENAI_CHAT_MODEL` defaults to `gpt-4o-mini`. If you override it, use an OpenAI model that supports Chat Completions Structured Outputs. Vector indexing and query embedding use the existing `text-embedding-3-small` model. [OpenAI Structured Outputs](https://platform.openai.com/docs/guides/structured-outputs)

## Configure Neo4j

1. Sign in to the [Neo4j Aura Console](https://console.neo4j.io/) and select an existing **AuraDB** instance, or choose **Create instance**, select **AuraDB** and the desired tier, then choose **Next**. Download the credentials file when prompted and wait for the instance to run. [Aura instance setup](https://neo4j.com/docs/aura/getting-started/create-instance/)
2. Add the following variables to the project's existing `.env`, using the instance’s credentials. If there is no `.env`, copy `.env.example` to `.env` first. Use the database name from Aura, typically `neo4j`. Keep the credentials file and `.env` private. [Aura connection details](https://neo4j.com/docs/aura/getting-started/connect-instance/)

   ```dotenv
   NEO4J_URI=neo4j+s://<instance-id>.databases.neo4j.io
   NEO4J_USERNAME=neo4j
   NEO4J_PASSWORD=<instance-password>
   NEO4J_DATABASE=neo4j
   ```

   For an existing local Neo4j 5+ server, use `NEO4J_URI=bolt://localhost:7687` and the server's credentials. `NEO4J_DATABASE` defaults to `neo4j`.

3. Start or restart FastAPI so it reads the updated environment. Start Streamlit in a second terminal.

   ```powershell
   python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
   python -m streamlit run frontend/app.py
   ```

4. Open [Swagger](http://127.0.0.1:8000/docs) or expand **Neo4j Administration** in Streamlit to check the connection. **Build Knowledge Graph** initializes the schema and indexes the selected collection. Aura indexing sends the stored PDF text to the configured instance.

## Ask your PDF

1. Create a collection and upload one or more PDFs, or use **Select Collection** with an existing collection ID.
2. Select **Build FAISS Index** for Vector RAG and **Build Knowledge Graph** for Knowledge Graph RAG. Build the indexes again after adding PDFs. An existing FAISS index can be reused. The graph build skips extraction for chunks that already completed it.
3. Under **Ask Your PDF**, select either method, enter a question, and click **Ask**. The answer shows the supporting filenames and page numbers when evidence is available.

Vector RAG embeds each question and searches the saved FAISS index. Graph RAG uses question words to match entity names, follows their mentions and one-hop relationships, then retrieves the supporting chunks. Both methods send the retrieved evidence to the same chat model. The API includes document and chunk IDs from the original PDF metadata. Graph matching is lexical, so synonyms and aliases may miss evidence. Extracted relations are model-generated and checked against quotations in the source chunk. The answer model is instructed to verify graph facts against the PDF excerpts.

Live indexing and chat use OpenAI and may incur charges. FAISS queries use one question embedding and, when evidence exists, one answer-generation request. New graph chunks each use an extraction request. A graph build runs synchronously and large collections can exceed the client request timeout.

## API

| Endpoint | Behavior |
| --- | --- |
| `GET /api/collections/{collection_id}` | Validate and select a saved collection. |
| `POST /api/chat` | Accepts `collection_id`, `question`, and `rag_type` (`VECTOR` or `GRAPH`). Returns `question`, `rag_type`, `answer`, and `sources`. |
| `GET /api/graph/health` | Executes a small query against the configured database. |
| `POST /api/graph/initialize` | Creates the three uniqueness constraints if absent. Safe to retry. |
| `POST /api/graph/collections/{collection_id}/sync` | Validates saved records and returns `status`, `collection_id`, `document_count`, and `chunk_count`. |
| `POST /api/graph/collections/{collection_id}/index` | Builds the graph index and returns processed and newly indexed chunk counts. |

`backend/routers/graph.py` registers the graph endpoints. `backend/services/graph_service.py` manages the lazy driver, schema, storage validation, and writes. Neo4j configuration and connectivity failures are reported by the graph endpoints independently of the API's general health.

These endpoints currently have no application authentication and are for local development. Before deploying them, require authentication and restrict schema management to administrators. Authorize sync per collection on the server and assign least-privilege database credentials. Schema initialization requires permission to create constraints. Sync requires permission to show constraints and read/write the graph data. [Neo4j constraint privileges](https://neo4j.com/docs/cypher-manual/current/schema/syntax/)

## Graph schema and sync

| Node | Unique ID | Other properties |
| --- | --- | --- |
| `Document` | `document_id` | `collection_id`, `filename`, `page_count`, `chunk_count` |
| `Chunk` | `chunk_id` | `collection_id`, `document_id`, `filename`, `page` (one-based), `content` |
| `Entity` | `entity_id` | `collection_id`, `name`, `entity_type`, `name_tokens` |

Sync creates `(:Document)-[:HAS_CHUNK]->(:Chunk)`. Graph indexing adds `(:Chunk)-[:MENTIONS]->(:Entity)` and `(:Entity)-[:RELATES_TO]->(:Entity)`. Each `RELATES_TO` edge carries `relation_type`, `source_chunk_id`, and a supporting PDF quotation. Entity identity uses a normalized name and the collection ID. The `graph_indexed` flag on a chunk records completed extraction in the same transaction as the facts.

Sync and graph indexing read `metadata.json` and `chunks.json`. Empty collections and invalid, missing, or empty records return HTTP 422 before data writes. Graph indexing validates extractions before committing the document, chunk, entity, and relationship writes together. The writes are collection-scoped and additive. Stable IDs and `MERGE` preserve existing nodes and edges on retry. Very large collections must fit in one transaction.

## Verify the Spotify PDF

1. With the default data directory, use the existing indexed Spotify collection `043f922e-8489-428e-92ac-0fe18c08a193`. After checking connectivity and initializing the schema, use Swagger to call `POST /api/graph/collections/043f922e-8489-428e-92ac-0fe18c08a193/sync`. The expected response is `synchronized`, one document, and 16 chunks. Call it again to verify the same summary.
2. In Aura Query or Neo4j Browser, run the queries below. For a database with several collections, add `WHERE d.collection_id = '043f922e-8489-428e-92ac-0fe18c08a193'` before each `RETURN`. Expect `spotify_web_app_architecture.pdf`, source pages 1–6, and a count of 16 after both sync calls.
3. To verify Q&A in Streamlit, select that collection ID, reuse the FAISS index, and click **Build Knowledge Graph**. Ask “What is the Notification Service?” with each RAG type. Check that any cited pages in `spotify_web_app_architecture.pdf` support the answer.

```cypher
MATCH (d:Document)
RETURN d.document_id, d.filename, d.collection_id;
```

```cypher
MATCH (d:Document)-[:HAS_CHUNK]->(c:Chunk)
RETURN d.filename, c.page, left(c.content, 120) AS preview
LIMIT 20;
```

```cypher
MATCH (d:Document)-[:HAS_CHUNK]->(c:Chunk)
RETURN d.filename, count(c) AS chunk_count;
```

## Automated checks

```powershell
python -m pytest -p no:cacheprovider backend/tests
python -m pip check
python -c "from backend.main import app; print(app.version)"
```

The tests exercise real Spotify PDF ingestion and FAISS save/load with deterministic fake embeddings. Chat and Neo4j interactions are mocked. Use the Spotify procedure above to verify live answers and citations with your configured services.
