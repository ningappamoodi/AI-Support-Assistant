"""Pydantic schemas for document ingestion API requests and responses."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.document import DocumentType, ProcessedDocument, ProcessingStatus


class DocumentMetadata(BaseModel):
    """Public metadata describing an ingested document."""

    document_id: UUID
    filename: str
    file_type: DocumentType
    upload_timestamp: datetime
    total_pages: int | None = None
    extracted_characters: int = Field(ge=0)
    processing_status: ProcessingStatus

    @classmethod
    def from_document(cls, document: ProcessedDocument) -> "DocumentMetadata":
        """Build API metadata from a ProcessedDocument domain object."""
        return cls(
            document_id=document.document_id,
            filename=document.original_filename,
            file_type=document.file_type,
            upload_timestamp=document.upload_timestamp,
            total_pages=document.total_pages,
            extracted_characters=document.character_count,
            processing_status=document.processing_status,
        )


class DocumentChunk(BaseModel):
    """A single chunk extracted from a document for downstream RAG stages."""

    document_id: str
    filename: str
    chunk_index: int
    content: str
    page_number: int | None = None


class DocumentUploadResponse(BaseModel):
    """Structured response returned after uploading and processing a document."""

    document_id: UUID
    filename: str
    file_type: DocumentType
    processing_status: ProcessingStatus
    total_pages: int | None = None
    extracted_characters: int = Field(ge=0)
    upload_timestamp: datetime
    message: str

    @classmethod
    def from_document(
        cls,
        document: ProcessedDocument,
        message: str | None = None,
    ) -> "DocumentUploadResponse":
        """Build an upload response from a ProcessedDocument domain object."""
        default_message = (
            f"Document '{document.original_filename}' uploaded and processed successfully."
        )
        return cls(
            document_id=document.document_id,
            filename=document.original_filename,
            file_type=document.file_type,
            processing_status=document.processing_status,
            total_pages=document.total_pages,
            extracted_characters=document.character_count,
            upload_timestamp=document.upload_timestamp,
            message=message or default_message,
        )


class DocumentListResponse(BaseModel):
    """Response listing ingested documents."""

    documents: list[DocumentMetadata] = Field(default_factory=list)
