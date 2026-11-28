from app.config import settings


class EmbeddingService:
    """Generates vector embeddings for text chunks and queries."""

    def __init__(self, model: str = settings.embedding_model) -> None:
        self.model = model

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Generate embeddings for a batch of texts."""
        raise NotImplementedError("Embedding provider integration not implemented yet.")

    async def embed_query(self, query: str) -> list[float]:
        """Generate an embedding for a single query string."""
        embeddings = await self.embed_texts([query])
        return embeddings[0]
