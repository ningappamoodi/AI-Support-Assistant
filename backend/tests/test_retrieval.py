from app.services.document_processor import DocumentProcessor


def test_document_chunking_creates_chunks() -> None:
    processor = DocumentProcessor(chunk_size=20, chunk_overlap=5)
    chunks = processor.chunk_text(
        text="This is a sample support document used to verify text chunking.",
        document_id="doc-1",
        filename="sample.txt",
    )

    assert len(chunks) > 1
    assert all(chunk.document_id == "doc-1" for chunk in chunks)
