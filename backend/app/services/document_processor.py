"""Document ingestion service for validating and extracting text from PDF and TXT files."""

from collections.abc import Mapping
import logging
from pathlib import Path
import threading
from typing import Protocol
from uuid import UUID

import fitz  # PyMuPDF

from app.config import settings
from app.models.document import (
    DocumentType,
    PageContent,
    ProcessedDocument,
    ProcessingStatus,
)
from app.schemas.document import DocumentChunk

logger = logging.getLogger(__name__)

MAX_FILENAME_LENGTH = 255
PDF_MAGIC_HEADER = b"%PDF-"

_PDF_CONTENT_TYPES = frozenset({"application/pdf", "application/x-pdf"})
_TXT_CONTENT_TYPES = frozenset({"text/plain"})
_GENERIC_CONTENT_TYPES = frozenset({"", "application/octet-stream"})


class DocumentProcessingError(Exception):
    """Base exception for document validation and text extraction failures."""


class UnsafeFilenameError(DocumentProcessingError):
    """Raised when an uploaded filename is missing, malformed, or attempts path traversal."""


class UnsupportedFileTypeError(DocumentProcessingError):
    """Raised when an uploaded file is not a supported PDF or TXT format."""


class EmptyFileError(DocumentProcessingError):
    """Raised when an uploaded file contains zero bytes."""


class FileTooLargeError(DocumentProcessingError):
    """Raised when an uploaded file exceeds the configured maximum size."""


class CorruptedPDFError(DocumentProcessingError):
    """Raised when a PDF file is invalid, corrupted, or encrypted."""


class TextEncodingError(DocumentProcessingError):
    """Raised when a TXT file cannot be decoded as valid UTF-8 text."""


class NoExtractableTextError(DocumentProcessingError):
    """Raised when a document contains no extractable text content."""


class TextExtractor(Protocol):
    """Strategy interface for format-specific text extractors."""

    def extract(self, content: bytes) -> tuple[tuple[PageContent, ...], int | None]:
        """Extract page-level text and optional total page count from raw bytes."""
        ...


class PDFTextExtractor:
    """Extracts page-by-page text from PDF files using PyMuPDF (fitz)."""

    def extract(self, content: bytes) -> tuple[tuple[PageContent, ...], int]:
        """Extract text page by page while preserving 1-based page numbers.

        Raises:
            CorruptedPDFError: If the bytes do not form a valid, readable PDF.
            NoExtractableTextError: If no page contains extractable text.
        """
        if PDF_MAGIC_HEADER not in content[:1024]:
            raise CorruptedPDFError(
                "Invalid PDF file: missing standard PDF header signature."
            )

        try:
            with fitz.open(stream=content, filetype="pdf") as pdf_doc:
                if pdf_doc.is_encrypted and not pdf_doc.authenticate(""):
                    raise CorruptedPDFError(
                        "PDF file is encrypted or password-protected and cannot be read."
                    )

                total_pages = pdf_doc.page_count
                if total_pages == 0:
                    raise CorruptedPDFError("PDF file contains no pages.")

                pages: list[PageContent] = []
                for page_number, page in enumerate(pdf_doc, start=1):
                    raw_text = page.get_text("text") or ""
                    cleaned_text = raw_text.strip()
                    if not cleaned_text:
                        logger.debug(
                            "PDF page %d of %d contains no extractable text.",
                            page_number,
                            total_pages,
                        )
                    pages.append(PageContent(page_number=page_number, text=cleaned_text))
        except (CorruptedPDFError, NoExtractableTextError):
            raise
        except (fitz.FileDataError, fitz.EmptyFileError, RuntimeError, ValueError) as exc:
            logger.warning("Failed to parse PDF document: %s", exc)
            raise CorruptedPDFError(
                "Uploaded PDF file is corrupted or unreadable."
            ) from exc

        if not any(not page.is_empty for page in pages):
            raise NoExtractableTextError(
                "PDF contains no extractable text. Scanned or image-only PDFs are not supported."
            )

        return tuple(pages), total_pages


class TXTTextExtractor:
    """Extracts UTF-8 text from plain-text files."""

    def extract(self, content: bytes) -> tuple[tuple[PageContent, ...], None]:
        """Decode UTF-8 bytes and validate that extractable text is present.

        Raises:
            TextEncodingError: If the content contains null bytes or invalid UTF-8.
            NoExtractableTextError: If the decoded text is blank or whitespace-only.
        """
        if b"\x00" in content:
            raise TextEncodingError(
                "TXT file contains binary null bytes and is not valid plain text."
            )

        try:
            decoded = content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            logger.warning("UTF-8 decoding error while reading TXT file: %s", exc)
            raise TextEncodingError(
                "TXT file must be valid UTF-8 encoded text."
            ) from exc

        normalized = decoded.replace("\r\n", "\n").replace("\r", "\n").strip()
        if not normalized:
            raise NoExtractableTextError(
                "TXT file contains no extractable text."
            )

        return (PageContent(page_number=None, text=normalized),), None


class DocumentStore(Protocol):
    """Repository interface for storing and retrieving processed document metadata."""

    def save(self, document: ProcessedDocument) -> None:
        """Persist a processed document."""
        ...

    def get(self, document_id: UUID) -> ProcessedDocument | None:
        """Retrieve a processed document by its UUID."""
        ...

    def list_all(self) -> list[ProcessedDocument]:
        """Return all stored processed documents."""
        ...


class InMemoryDocumentStore:
    """Thread-safe in-memory document store attached to application state."""

    def __init__(self) -> None:
        self._documents: dict[UUID, ProcessedDocument] = {}
        self._lock = threading.Lock()

    def save(self, document: ProcessedDocument) -> None:
        """Store a processed document keyed by its UUID."""
        with self._lock:
            self._documents[document.document_id] = document

    def get(self, document_id: UUID) -> ProcessedDocument | None:
        """Fetch a processed document by ID, or None if not found."""
        with self._lock:
            return self._documents.get(document_id)

    def list_all(self) -> list[ProcessedDocument]:
        """Return a snapshot list of all stored documents."""
        with self._lock:
            return list(self._documents.values())


class DocumentProcessor:
    """Validates uploaded documents, extracts text, and prepares RAG-ready structures."""

    def __init__(
        self,
        max_upload_size_bytes: int = settings.max_upload_size_bytes,
        allowed_extensions: tuple[str, ...] = settings.allowed_extensions,
        chunk_size: int = settings.chunk_size,
        chunk_overlap: int = settings.chunk_overlap,
        extractors: Mapping[DocumentType, TextExtractor] | None = None,
    ) -> None:
        self.max_upload_size_bytes = max_upload_size_bytes
        self.allowed_extensions = tuple(ext.lower() for ext in allowed_extensions)
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self._extractors: dict[DocumentType, TextExtractor] = (
            dict(extractors)
            if extractors is not None
            else {
                DocumentType.PDF: PDFTextExtractor(),
                DocumentType.TXT: TXTTextExtractor(),
            }
        )

    def validate_filename(self, filename: str | None) -> str:
        """Validate that a filename is safe and free of path traversal characters.

        Raises:
            UnsafeFilenameError: If the filename is empty, too long, hidden,
                or contains path separators, traversal sequences, or control chars.
        """
        if filename is None:
            raise UnsafeFilenameError("Filename is required.")

        candidate = filename.strip()
        if not candidate:
            raise UnsafeFilenameError("Filename must not be empty.")

        if len(candidate) > MAX_FILENAME_LENGTH:
            raise UnsafeFilenameError(
                f"Filename exceeds the maximum allowed length of {MAX_FILENAME_LENGTH} characters."
            )

        if any(ord(ch) < 32 or ord(ch) == 127 for ch in candidate):
            raise UnsafeFilenameError("Filename contains invalid control characters.")

        if "/" in candidate or "\\" in candidate or ":" in candidate:
            raise UnsafeFilenameError(
                "Filename must not contain directory separators or drive specifiers."
            )

        if ".." in candidate:
            raise UnsafeFilenameError(
                "Filename must not contain path traversal sequences ('..')."
            )

        if candidate.startswith("."):
            raise UnsafeFilenameError("Hidden filenames starting with '.' are not allowed.")

        if Path(candidate).name != candidate:
            raise UnsafeFilenameError("Filename must be a plain basename without paths.")

        return candidate

    def resolve_file_type(
        self,
        safe_filename: str,
        content_type: str | None = None,
    ) -> DocumentType:
        """Determine and validate the document type from filename and optional MIME type.

        Raises:
            UnsupportedFileTypeError: If the extension or MIME type is unsupported.
        """
        extension = Path(safe_filename).suffix.lower()
        if extension not in self.allowed_extensions:
            allowed = ", ".join(self.allowed_extensions)
            raise UnsupportedFileTypeError(
                f"Unsupported file type '{extension or 'unknown'}'. Allowed types: {allowed}."
            )

        doc_type = DocumentType.PDF if extension == ".pdf" else DocumentType.TXT

        if content_type is not None:
            normalized_mime = content_type.split(";", maxsplit=1)[0].strip().lower()
            if normalized_mime not in _GENERIC_CONTENT_TYPES:
                expected_mimes = (
                    _PDF_CONTENT_TYPES if doc_type is DocumentType.PDF else _TXT_CONTENT_TYPES
                )
                if normalized_mime not in expected_mimes:
                    raise UnsupportedFileTypeError(
                        f"Content type '{normalized_mime}' does not match '{extension}' files."
                    )

        return doc_type

    def validate_upload_metadata(
        self,
        filename: str | None,
        content_type: str | None = None,
    ) -> tuple[str, DocumentType]:
        """Validate filename safety and file type before reading the full payload."""
        safe_filename = self.validate_filename(filename)
        doc_type = self.resolve_file_type(safe_filename, content_type)
        return safe_filename, doc_type

    def process_bytes(
        self,
        filename: str | None,
        content: bytes,
        content_type: str | None = None,
    ) -> ProcessedDocument:
        """Validate and extract text from raw uploaded document bytes.

        Args:
            filename: Original uploaded filename.
            content: Raw bytes of the uploaded file.
            content_type: Optional MIME type supplied by the client.

        Returns:
            A ProcessedDocument containing document metadata, full extracted text,
            and page-level segments ready for downstream RAG chunking.
        """
        safe_filename, doc_type = self.validate_upload_metadata(filename, content_type)

        if len(content) == 0:
            raise EmptyFileError("Uploaded file is empty.")

        if len(content) > self.max_upload_size_bytes:
            max_mb = self.max_upload_size_bytes / (1024 * 1024)
            raise FileTooLargeError(
                f"File exceeds the maximum allowed size of {max_mb:.0f} MB."
            )

        extractor = self._extractors.get(doc_type)
        if extractor is None:
            raise UnsupportedFileTypeError(
                f"No text extractor registered for '{doc_type.value}' files."
            )

        pages, total_pages = extractor.extract(content)
        extracted_text = "\n\n".join(page.text for page in pages if not page.is_empty)

        document = ProcessedDocument(
            original_filename=safe_filename,
            file_type=doc_type,
            extracted_text=extracted_text,
            pages=pages,
            processing_status=ProcessingStatus.PROCESSED,
            total_pages=total_pages,
        )

        logger.info(
            "Processed document id=%s filename=%s type=%s pages=%s chars=%d",
            document.document_id,
            document.original_filename,
            document.file_type.value,
            document.total_pages,
            document.character_count,
        )
        return document

    def process_file(self, file_path: str | Path) -> ProcessedDocument:
        """Read a local PDF or TXT file from disk and process it.

        Uses Python's standard file handling with an upper size bound.
        """
        path = Path(file_path)
        with path.open("rb") as file_obj:
            content = file_obj.read(self.max_upload_size_bytes + 1)
        return self.process_bytes(filename=path.name, content=content)

    def load_text(self, file_path: str | Path) -> str:
        """Read UTF-8 text content from a local file using standard Python file handling."""
        path = Path(file_path)
        try:
            with path.open("r", encoding="utf-8-sig") as file_obj:
                return file_obj.read()
        except UnicodeDecodeError as exc:
            raise TextEncodingError(
                f"File '{path.name}' is not valid UTF-8 encoded text."
            ) from exc

    def chunk_text(
        self,
        text: str,
        document_id: str,
        filename: str,
        page_number: int | None = None,
    ) -> list[DocumentChunk]:
        """Split text into overlapping chunks for downstream RAG stages."""
        cleaned = text.strip()
        if not cleaned:
            return []

        chunks: list[DocumentChunk] = []
        step = max(1, self.chunk_size - self.chunk_overlap)
        for index, start in enumerate(range(0, len(cleaned), step)):
            content = cleaned[start : start + self.chunk_size].strip()
            if content:
                chunks.append(
                    DocumentChunk(
                        document_id=document_id,
                        filename=filename,
                        chunk_index=index,
                        content=content,
                        page_number=page_number,
                    )
                )
        return chunks
