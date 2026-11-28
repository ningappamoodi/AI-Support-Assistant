"""Integration tests for the document ingestion REST API."""

from uuid import UUID, uuid4

from fastapi.testclient import TestClient
import fitz
import pytest

from app.config import Settings
from app.main import create_app


def _make_pdf_bytes(page_texts: list[str]) -> bytes:
    """Build an in-memory PDF with one page per text entry."""
    doc = fitz.open()
    try:
        for text in page_texts:
            page = doc.new_page()
            if text:
                page.insert_text((72, 72), text)
        return doc.tobytes()
    finally:
        doc.close()


@pytest.fixture
def client() -> TestClient:
    """Provide a TestClient backed by a fresh, isolated FastAPI application."""
    app = create_app(Settings())
    return TestClient(app)


class TestDocumentUploadAPI:
    """End-to-end API tests for POST /documents and metadata retrieval endpoints."""

    def test_upload_valid_pdf_returns_structured_metadata(
        self,
        client: TestClient,
    ) -> None:
        pdf_bytes = _make_pdf_bytes(
            [
                "Welcome to Support Portal.",
                "Contact support@example.com for billing issues.",
            ]
        )

        response = client.post(
            "/documents",
            files={"file": ("support_manual.pdf", pdf_bytes, "application/pdf")},
        )

        assert response.status_code == 201
        payload = response.json()
        assert UUID(payload["document_id"])
        assert payload["filename"] == "support_manual.pdf"
        assert payload["file_type"] == "pdf"
        assert payload["processing_status"] == "processed"
        assert payload["total_pages"] == 2
        assert payload["extracted_characters"] > 0
        assert "upload_timestamp" in payload
        assert "uploaded and processed successfully" in payload["message"]

    def test_upload_pdf_with_empty_page_preserves_page_count(
        self,
        client: TestClient,
    ) -> None:
        pdf_bytes = _make_pdf_bytes(["Page 1 text", "", "Page 3 text"])

        response = client.post(
            "/documents",
            files={"file": ("sparse.pdf", pdf_bytes, "application/pdf")},
        )

        assert response.status_code == 201
        payload = response.json()
        assert payload["total_pages"] == 3
        assert payload["extracted_characters"] > 0

    def test_upload_valid_txt_returns_structured_metadata(
        self,
        client: TestClient,
    ) -> None:
        txt_bytes = b"How to reset your password:\n1. Click Forgot Password."

        response = client.post(
            "/documents",
            files={"file": ("password_reset.txt", txt_bytes, "text/plain")},
        )

        assert response.status_code == 201
        payload = response.json()
        assert UUID(payload["document_id"])
        assert payload["filename"] == "password_reset.txt"
        assert payload["file_type"] == "txt"
        assert payload["processing_status"] == "processed"
        assert payload["total_pages"] is None
        assert payload["extracted_characters"] == len(txt_bytes.decode("utf-8"))
        assert "message" in payload

    def test_uploaded_document_is_retrievable_by_list_and_id(
        self,
        client: TestClient,
    ) -> None:
        upload_response = client.post(
            "/documents",
            files={"file": ("faq.txt", b"Support hours: 9am-5pm UTC.", "text/plain")},
        )
        assert upload_response.status_code == 201
        doc_id = upload_response.json()["document_id"]

        list_response = client.get("/documents")
        assert list_response.status_code == 200
        listed_docs = list_response.json()["documents"]
        assert len(listed_docs) == 1
        assert listed_docs[0]["document_id"] == doc_id

        detail_response = client.get(f"/documents/{doc_id}")
        assert detail_response.status_code == 200
        assert detail_response.json()["filename"] == "faq.txt"

        missing_response = client.get(f"/documents/{uuid4()}")
        assert missing_response.status_code == 404

    def test_rejects_unsupported_file_type(self, client: TestClient) -> None:
        response = client.post(
            "/documents",
            files={
                "file": (
                    "notes.docx",
                    b"fake docx content",
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            },
        )

        assert response.status_code == 415
        assert "Unsupported file type" in response.json()["detail"]

    def test_rejects_mismatched_content_type(self, client: TestClient) -> None:
        pdf_bytes = _make_pdf_bytes(["Valid PDF content"])
        response = client.post(
            "/documents",
            files={"file": ("manual.pdf", pdf_bytes, "image/png")},
        )

        assert response.status_code == 415
        assert "Content type" in response.json()["detail"]

    def test_rejects_empty_file(self, client: TestClient) -> None:
        response = client.post(
            "/documents",
            files={"file": ("empty.txt", b"", "text/plain")},
        )

        assert response.status_code == 400
        assert "empty" in response.json()["detail"].lower()

    def test_rejects_file_exceeding_10mb_limit(self, client: TestClient) -> None:
        oversized_payload = b"a" * (10 * 1024 * 1024 + 1)

        response = client.post(
            "/documents",
            files={"file": ("huge.txt", oversized_payload, "text/plain")},
        )

        assert response.status_code == 413
        assert "10 MB" in response.json()["detail"]

    def test_rejects_corrupted_pdf(self, client: TestClient) -> None:
        response = client.post(
            "/documents",
            files={"file": ("broken.pdf", b"%PDF-1.7\ncorrupted", "application/pdf")},
        )

        assert response.status_code == 400
        assert "corrupted" in response.json()["detail"].lower()

    def test_rejects_pdf_with_no_extractable_text(self, client: TestClient) -> None:
        blank_pdf = _make_pdf_bytes(["", ""])

        response = client.post(
            "/documents",
            files={"file": ("scanned_only.pdf", blank_pdf, "application/pdf")},
        )

        assert response.status_code == 422
        assert "no extractable text" in response.json()["detail"].lower()

    def test_rejects_invalid_utf8_txt(self, client: TestClient) -> None:
        response = client.post(
            "/documents",
            files={"file": ("bad_encoding.txt", b"\xff\xfe\x80", "text/plain")},
        )

        assert response.status_code == 400
        assert "UTF-8" in response.json()["detail"]

    def test_rejects_whitespace_only_txt(self, client: TestClient) -> None:
        response = client.post(
            "/documents",
            files={"file": ("spaces.txt", b"   \n\t  ", "text/plain")},
        )

        assert response.status_code == 422
        assert "no extractable text" in response.json()["detail"].lower()

    @pytest.mark.parametrize(
        "unsafe_filename",
        [
            "../etc/passwd.txt",
            "folder/sub.pdf",
            "..\\windows.txt",
            ".secret.txt",
        ],
    )
    def test_rejects_path_traversal_and_unsafe_filenames(
        self,
        client: TestClient,
        unsafe_filename: str,
    ) -> None:
        response = client.post(
            "/documents",
            files={"file": (unsafe_filename, b"hello world", "text/plain")},
        )

        assert response.status_code == 400
        assert "filename" in response.json()["detail"].lower()

    def test_app_instances_do_not_share_mutable_state(self) -> None:
        client_a = TestClient(create_app(Settings()))
        client_b = TestClient(create_app(Settings()))

        upload = client_a.post(
            "/documents",
            files={"file": ("isolated.txt", b"Isolated content.", "text/plain")},
        )
        assert upload.status_code == 201
        assert len(client_a.get("/documents").json()["documents"]) == 1
        assert client_b.get("/documents").json()["documents"] == []
