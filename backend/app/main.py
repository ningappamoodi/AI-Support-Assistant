"""FastAPI application entrypoint and factory."""

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import chat, documents
from app.config import Settings, get_settings
from app.services.document_processor import DocumentProcessor, InMemoryDocumentStore


def configure_logging(level: str) -> None:
    """Configure application-wide structured logging."""
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )


def create_app(app_settings: Settings | None = None) -> FastAPI:
    """Create and wire a FastAPI application instance with isolated state."""
    resolved_settings = app_settings or get_settings()
    configure_logging(resolved_settings.log_level)

    application = FastAPI(
        title=resolved_settings.app_name,
        version="0.1.0",
        debug=resolved_settings.debug,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Attach dependencies to app.state to avoid module-level global mutable state.
    application.state.settings = resolved_settings
    application.state.document_processor = DocumentProcessor(
        max_upload_size_bytes=resolved_settings.max_upload_size_bytes,
        allowed_extensions=resolved_settings.allowed_extensions,
        chunk_size=resolved_settings.chunk_size,
        chunk_overlap=resolved_settings.chunk_overlap,
    )
    application.state.document_store = InMemoryDocumentStore()

    application.include_router(
        documents.router,
        prefix="/documents",
        tags=["documents"],
    )
    # Preserve backwards compatibility with existing /api/documents routes.
    application.include_router(
        documents.router,
        prefix="/api/documents",
        include_in_schema=False,
    )
    application.include_router(chat.router, prefix="/api/chat", tags=["chat"])

    @application.get("/health", tags=["health"])
    async def health_check() -> dict[str, str]:
        """Basic health check endpoint."""
        return {"status": "ok"}

    return application


app = create_app()
