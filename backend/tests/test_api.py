from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_check() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_list_documents() -> None:
    response = client.get("/api/documents/")
    assert response.status_code == 200
    assert response.json() == {"documents": []}


def test_chat_endpoint() -> None:
    response = client.post("/api/chat/", json={"query": "How do I reset my password?"})
    assert response.status_code == 200
    payload = response.json()
    assert "answer" in payload
    assert "sources" in payload
