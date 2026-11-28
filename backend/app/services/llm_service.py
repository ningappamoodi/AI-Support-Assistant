from app.config import settings
from app.schemas.chat import SourceReference


class LLMService:
    """Generates grounded answers from retrieved support context."""

    def __init__(self, model: str = settings.llm_model) -> None:
        self.model = model

    async def generate_answer(
        self,
        query: str,
        context: list[SourceReference],
    ) -> str:
        """Generate an answer grounded in the provided context snippets."""
        raise NotImplementedError("LLM provider integration not implemented yet.")
