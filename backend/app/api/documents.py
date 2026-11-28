"""REST API endpoints for uploading and inspecting support documents."""

import logging
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status
from fastapi.concurrency import run_in_threadpool

from app.config import Settings
from app.schemas.document import (
    DocumentListResponse,
    DocumentMetadata,
    DocumentUploadResponse,
)
from app.services.document_processor import (
    CorruptedPDFError,
    DocumentProcessingError,
    DocumentProcessor,
    DocumentStore,
    EmptyFileError,
    FileTooLargeError,
    NoExtractableTextError,
    TextEncodingError,
    UnsafeFilenameError,
    UnsupportedFileTypeError,
)

logger = logging.getLogger(__name__)

router = APIRouter()

_EXCEPTION_STATUS_MAP: dict[type[DocumentProcessingError], int] = {
    UnsafeFilenameError: status.HTTP_400_BAD_REQUEST,
    EmptyFileError: status.HTTP_400_BAD_REQUEST,
    CorruptedPDFError: status.HTTP_400_BAD_REQUEST,
    TextEncodingError: status.HTTP_400_BAD_REQUEST,
    FileTooLargeError: status.HTTP_413_CONTENT_TOO_LARGE,
    UnsupportedFileTypeError: status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
    NoExtractableTextError: status.HTTP_422_UNPROCESSABLE_CONTENT,
}


def get_app_settings(request: Request) -> Settings:
    """Resolve application settings from FastAPI app state."""
    return request.app.state.settings


def get_document_processor(request: Request) -> DocumentProcessor:
    """Resolve the DocumentProcessor service from FastAPI app state."""
    return request.app.state.document_processor


def get_document_store(request: Request) -> DocumentStore:
    """Resolve the DocumentStore repository from FastAPI app state."""
    return request.app.state.document_store


async def _read_upload_with_limit(
    upload: UploadFile,
    max_size_bytes: int,
    read_chunk_size: int,
) -> bytes:
    """Stream uploaded file content into memory while enforcing a hard size cap."""
    max_mb = max_size_bytes / (1024 * 1024)
    if upload.size is not None and upload.size > max_size_bytes:
        raise FileTooLargeError(
            f"File exceeds the maximum allowed size of {max_mb:.0f} MB."
        )

    buffer = bytearray()
    try:
        while chunk := await upload.read(read_chunk_size):
            buffer.extend(chunk)
            if len(buffer) > max_size_bytes:
                raise FileTooLargeError(
                    f"File exceeds the maximum allowed size of {max_mb:.0f} MB."
                )
    finally:
        await upload.close()

    return bytes(buffer)


@router.post(
    "",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and process a PDF or TXT support document",
)
async def upload_document(
    file: UploadFile = File(...),
    app_settings: Settings = Depends(get_app_settings),
    processor: DocumentProcessor = Depends(get_document_processor),
    store: DocumentStore = Depends(get_document_store),
) -> DocumentUploadResponse:
    """Accept a multipart PDF/TXT upload, extract text, and persist metadata."""
    try:
        # Fail fast on unsafe filenames or unsupported extensions before reading payload.
        processor.validate_upload_metadata(
            filename=file.filename,
            content_type=file.content_type,
        )

        content = await _read_upload_with_limit(
            upload=file,
            max_size_bytes=app_settings.max_upload_size_bytes,
            read_chunk_size=app_settings.upload_read_chunk_size,
        )

        processed_document = await run_in_threadpool(
            processor.process_bytes,
            file.filename,
            content,
            file.content_type,
        )
        store.save(processed_document)
    except DocumentProcessingError as exc:
        await file.close()
        http_status = _EXCEPTION_STATUS_MAP.get(
            type(exc),
            status.HTTP_400_BAD_REQUEST,
        )
        logger.warning(
            "Document upload rejected (status=%d, filename=%r): %s",
            http_status,
            file.filename,
            exc,
        )
        raise HTTPException(status_code=http_status, detail=str(exc)) from exc
    except Exception as exc:
        await file.close()
        logger.exception(
            "Unexpected error while processing uploaded document %r",
            file.filename,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred while processing the document.",
        ) from exc

    return DocumentUploadResponse.from_document(processed_document)


@router.get(
    "",
    response_model=DocumentListResponse,
    summary="List uploaded support documents",
)
async def list_documents(
    store: DocumentStore = Depends(get_document_store),
) -> DocumentListResponse:
    """Return metadata for all ingested support documents."""
    documents = [
        DocumentMetadata.from_document(doc) for doc in store.list_all()
    ]
    return DocumentListResponse(documents=documents)


@router.get(
    "/{document_id}",
    response_model=DocumentMetadata,
    summary="Retrieve metadata for a single uploaded document",
)
async def get_document(
    document_id: UUID,
    store: DocumentStore = Depends(get_document_store),
) -> DocumentMetadata:
    """Fetch metadata for a previously uploaded document by its UUID."""
    document = store.get(document_id)
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{document_id}' not found.",
        )
    return DocumentMetadata.from_document(document)
