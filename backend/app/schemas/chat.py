from pydantic import BaseModel, Field


class SourceReference(BaseModel):
    """Reference to a retrieved document chunk used in the answer."""

    document_id: str
    filename: str
    chunk_index: int
    score: float = Field(ge=0.0, le=1.0)
    snippet: str = ""


class ChatRequest(BaseModel):
    """Incoming support chat query."""

    query: str = Field(..., min_length=1, description="User question")
    top_k: int = Field(default=5, ge=1, le=20)


class ChatResponse(BaseModel):
    """Assistant response grounded in retrieved documents."""

    answer: str
    sources: list[SourceReference] = Field(default_factory=list)
