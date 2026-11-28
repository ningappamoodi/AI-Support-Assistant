"""Domain models representing ingested documents and page-level content."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from uuid import UUID, uuid4


class DocumentType(str, Enum):
    """Supported document file formats."""

    PDF = "pdf"
    TXT = "txt"


class ProcessingStatus(str, Enum):
    """Lifecycle status of a document during ingestion."""

    PENDING = "pending"
    PROCESSED = "processed"
    FAILED = "failed"


@dataclass(frozen=True)
class PageContent:
    """Extracted text for a single logical page or text unit.

    Attributes:
        page_number: 1-based page number for paginated documents (PDF),
            or None for unpaginated formats (TXT).
        text: Extracted text content for this page.
    """

    page_number: int | None
    text: str

    @property
    def is_empty(self) -> bool:
        """Return True if the page has no non-whitespace text."""
        return not self.text.strip()

    @property
    def character_count(self) -> int:
        """Return the number of extracted characters on this page."""
        return len(self.text)


@dataclass(frozen=True)
class ProcessedDocument:
    """Immutable domain representation of an ingested support document.

    Preserves both document-level metadata and page-level text so downstream
    RAG stages (chunking, embedding, FAISS indexing, retrieval) can produce
    accurate document and page citations.
    """

    original_filename: str
    file_type: DocumentType
    extracted_text: str
    pages: tuple[PageContent, ...]
    processing_status: ProcessingStatus = ProcessingStatus.PROCESSED
    total_pages: int | None = None
    document_id: UUID = field(default_factory=uuid4)
    upload_timestamp: datetime = field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    @property
    def character_count(self) -> int:
        """Return the total number of extracted characters."""
        return len(self.extracted_text)

    @property
    def non_empty_pages(self) -> tuple[PageContent, ...]:
        """Return only pages containing non-whitespace text."""
        return tuple(page for page in self.pages if not page.is_empty)

    def to_rag_segments(self) -> list[dict[str, object]]:
        """Export non-empty page segments with citation metadata for RAG chunking."""
        return [
            {
                "document_id": str(self.document_id),
                "filename": self.original_filename,
                "file_type": self.file_type.value,
                "page_number": page.page_number,
                "upload_timestamp": self.upload_timestamp.isoformat(),
                "text": page.text,
            }
            for page in self.non_empty_pages
        ]
