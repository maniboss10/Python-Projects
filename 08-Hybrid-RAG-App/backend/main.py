from contextlib import asynccontextmanager

from fastapi import FastAPI


from backend.routers.health import router as health_router
from backend.routers.documents import router as documents_router
from backend.routers.vector import router as vector_router
from backend.routers.graph import router as graph_router
from backend.routers.chat import router as chat_router
from backend.services.graph_service import close_driver


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        yield
    finally:
        close_driver()


app = FastAPI(
    title="Hybrid RAG API",
    version="0.4.0",
    lifespan=lifespan,
)

app.include_router(health_router)
app.include_router(documents_router)
app.include_router(vector_router)
app.include_router(graph_router)
app.include_router(chat_router)


@app.get("/")
def root():
    return {"message": "Welcome to Hybrid RAG API"}
