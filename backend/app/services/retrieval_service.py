from app.config import settings
from app.schemas.chat import SourceReference
from app.schemas.document import DocumentChunk


class RetrievalService:
    """Stores document chunk embeddings and retrieves relevant context for a query."""

    def __init__(self, top_k: int = settings.top_k) -> None:
        self.top_k = top_k

    async def index_chunks(
        self,
        chunks: list[DocumentChunk],
        embeddings: list[list[float]],
    ) -> int:
        """Persist chunks and their embeddings in the vector store."""
        raise NotImplementedError("Vector store indexing not implemented yet.")

    async def search(
        self,
        query_embedding: list[float],
        top_k: int | None = None,
    ) -> list[SourceReference]:
        """Return the top-k most similar document chunks."""
        raise NotImplementedError("Vector similarity search not implemented yet.")
