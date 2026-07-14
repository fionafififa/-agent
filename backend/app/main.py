"""FastAPI application entry point.

Start with:
    cd backend
    uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

Or directly:
    python -m app.main
"""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import init_db
from app.routers import auth, users, courses
from app.routers.materials import router as materials_router, material_router
from app.routers.chat import router as chat_router
from app.routers.plans import router as plans_router
from app.routers.tasks import router as tasks_router
from app.routers.search import router as search_router
from app.utils.exceptions import register_exception_handlers
from app.utils.embedding import set_embedding_client, EmbeddingClient
from app.utils.llm_client import set_llm_client, LLMClient


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan: startup and shutdown events."""
   
    # Verify DB connection and enable PRAGMAs
    await init_db()

    # Create data directories
    upload_dir = Path(settings.UPLOAD_DIR).resolve()
    upload_dir.mkdir(parents=True, exist_ok=True)

    chroma_dir = Path(settings.CHROMA_PERSIST_DIR).resolve()
    chroma_dir.mkdir(parents=True, exist_ok=True)

    # Initialize ChromaDB persistent client
    import chromadb
    from chromadb.config import Settings as ChromaSettings

    chroma_client = chromadb.PersistentClient(
        path=str(chroma_dir),
        settings=ChromaSettings(anonymized_telemetry=False),
    )
    # Create the global collection (idempotent)
    collection = chroma_client.get_or_create_collection(
        name=settings.CHROMA_COLLECTION_NAME,
        metadata={"description": "课程资料向量库 — course materials vector store"},
    )
    app.state.chromadb_client = chroma_client
    app.state.chromadb_collection = collection

    # Initialize API clients as singletons
    set_embedding_client(EmbeddingClient())
    set_llm_client(LLMClient())

    yield

     
    # ChromaDB PersistentClient auto-persists; no explicit shutdown needed
    pass


def create_app() -> FastAPI:
    """Factory function - builds and configures the FastAPI app."""
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        lifespan=lifespan,
    )

    # CORSallow frontend dev servers
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Register global exception handlers
    register_exception_handlers(app)

    # Mount API routers under /api/v1
    app.include_router(auth.router, prefix="/api/v1")
    app.include_router(users.router, prefix="/api/v1")
    app.include_router(courses.router, prefix="/api/v1")
    app.include_router(materials_router, prefix="/api/v1")
    app.include_router(material_router, prefix="/api/v1")
    app.include_router(chat_router, prefix="/api/v1")
    app.include_router(plans_router, prefix="/api/v1")
    app.include_router(tasks_router, prefix="/api/v1")
    app.include_router(search_router, prefix="/api/v1")

    # Health check (no auth required)
    @app.get("/api/v1/health")
    async def health_check():
        return {"status": "ok", "version": settings.APP_VERSION}

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
    )

