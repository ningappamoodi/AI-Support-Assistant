from fastapi import APIRouter

from app.schemas.chat import ChatRequest, ChatResponse

router = APIRouter()


@router.post("/", response_model=ChatResponse)
async def chat(request: ChatRequest) -> ChatResponse:
    """Answer a user support query using retrieved context."""
    # TODO: Retrieve relevant chunks via RetrievalService and generate answer via LLMService
    return ChatResponse(
        answer="Not implemented yet.",
        sources=[],
    )
