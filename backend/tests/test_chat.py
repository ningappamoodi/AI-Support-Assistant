from app.schemas.chat import ChatRequest, ChatResponse


def test_chat_schema_defaults() -> None:
    request = ChatRequest(query="How do I reset my password?")
    response = ChatResponse(answer="Use the password reset link on the login page.")

    assert request.top_k == 5
    assert response.sources == []
