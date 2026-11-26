from fastapi import APIRouter

from backend.services import graph_service


router = APIRouter(prefix="/api/graph", tags=["Neo4j Knowledge Graph"])


@router.get("/health")
def graph_health():
    return graph_service.check_connection()


@router.post("/initialize")
def initialize_graph():
    return graph_service.initialize_schema()


@router.post("/collections/{collection_id}/sync")
def sync_graph_collection(collection_id: str):
    return graph_service.sync_collection(collection_id)


@router.post("/collections/{collection_id}/index")
def build_knowledge_graph(collection_id: str):
    return graph_service.build_graph_index(collection_id)
