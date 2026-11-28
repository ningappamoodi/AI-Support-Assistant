"""Unit tests for the DocumentProcessor service."""

from datetime import timezone
from pathlib import Path
from uuid import UUID

import fitz
import pytest

from app.models.document import DocumentType, ProcessingStatus
from app.services.document_processor import (
    CorruptedPDFError,
    DocumentProcessor,
    EmptyFileError,
    FileTooLargeError,
    NoExtractableTextError,
    TextEncodingError,
    UnsafeFilenameError,
    UnsupportedFileTypeError,
)


def _build_pdf_bytes(
    page_texts: list[str],
    encrypt_password: str | None = None,
) -> bytes:
    """Create an in-memory PDF document with the given per-page text."""
    doc = fitz.open()
    try:
        for text in page_texts:
            page = doc.new_page()
            if text:
                page.insert_text((72, 72), text)
        if encrypt_password:
            return doc.tobytes(
                encryption=fitz.PDF_ENCRYPT_AES_256,
                user_pw=encrypt_password,
                owner_pw=encrypt_password,
            )
        return doc.tobytes()
    finally:
        doc.close()


class TestPDFProcessing:
    """Tests covering PDF validation and page-by-page extraction."""

    def test_extracts_multipage_pdf_and_preserves_page_numbers(self) -> None:
        processor = DocumentProcessor()
        pdf_bytes = _build_pdf_bytes(
            [
                "Page one: Account setup instructions.",
                "Page two: Password recovery steps.",
            ]
        )

        result = processor.process_bytes(
            filename="support_guide.pdf",
            content=pdf_bytes,
            content_type="application/pdf",
        )

        assert isinstance(result.document_id, UUID)
        assert result.original_filename == "support_guide.pdf"
        assert result.file_type is DocumentType.PDF
        assert result.processing_status is ProcessingStatus.PROCESSED
        assert result.upload_timestamp.tzinfo == timezone.utc
        assert result.total_pages == 2
        assert len(result.pages) == 2
        assert result.pages[0].page_number == 1
        assert "Account setup instructions." in result.pages[0].text
        assert result.pages[1].page_number == 2
        assert "Password recovery steps." in result.pages[1].text
        assert result.character_count == len(result.extracted_text)
        assert result.character_count > 0

    def test_handles_empty_pages_while_preserving_citation_page_numbers(self) -> None:
        processor = DocumentProcessor()
        pdf_bytes = _build_pdf_bytes(
            [
                "First page content.",
                "",
                "Third page content after blank page.",
            ]
        )

        result = processor.process_bytes(
            filename="manual_with_blank_page.pdf",
            content=pdf_bytes,
        )

        assert result.total_pages == 3
        assert len(result.pages) == 3
        assert result.pages[1].page_number == 2
        assert result.pages[1].is_empty is True

        rag_segments = result.to_rag_segments()
        assert len(rag_segments) == 2
        assert [seg["page_number"] for seg in rag_segments] == [1, 3]
        assert rag_segments[0]["filename"] == "manual_with_blank_page.pdf"
        assert rag_segments[0]["document_id"] == str(result.document_id)

    def test_rejects_pdf_with_no_extractable_text(self) -> None:
        processor = DocumentProcessor()
        blank_pdf = _build_pdf_bytes(["", ""])

        with pytest.raises(NoExtractableTextError, match="no extractable text"):
            processor.process_bytes(filename="scanned.pdf", content=blank_pdf)

    def test_rejects_corrupted_pdf_without_header(self) -> None:
        processor = DocumentProcessor()

        with pytest.raises(CorruptedPDFError):
            processor.process_bytes(
                filename="corrupt.pdf",
                content=b"not a real pdf document",
            )

    def test_rejects_corrupted_pdf_with_broken_structure(self) -> None:
        processor = DocumentProcessor()

        with pytest.raises(CorruptedPDFError):
            processor.process_bytes(
                filename="truncated.pdf",
                content=b"%PDF-1.7\n%broken-binary-body-without-eof",
            )

    def test_rejects_encrypted_pdf(self) -> None:
        processor = DocumentProcessor()
        encrypted_pdf = _build_pdf_bytes(
            ["Secret support guide."],
            encrypt_password="secret",
        )

        with pytest.raises(CorruptedPDFError, match="encrypted"):
            processor.process_bytes(
                filename="protected.pdf",
                content=encrypted_pdf,
            )


class TestTXTProcessing:
    """Tests covering UTF-8 TXT reading, normalization, and error handling."""

    def test_extracts_utf8_txt_and_normalizes_line_endings(self) -> None:
        processor = DocumentProcessor()
        raw_text = "Support FAQ\r\nResetting MFA — café naïve\r\n"

        result = processor.process_bytes(
            filename="faq.txt",
            content=raw_text.encode("utf-8"),
            content_type="text/plain; charset=utf-8",
        )

        assert result.file_type is DocumentType.TXT
        assert result.total_pages is None
        assert result.processing_status is ProcessingStatus.PROCESSED
        assert result.extracted_text == "Support FAQ\nResetting MFA — café naïve"
        assert len(result.pages) == 1
        assert result.pages[0].page_number is None

    def test_strips_utf8_bom(self) -> None:
        processor = DocumentProcessor()
        bom_bytes = "Billing policy details.".encode("utf-8-sig")

        result = processor.process_bytes(filename="billing.txt", content=bom_bytes)

        assert result.extracted_text == "Billing policy details."
        assert not result.extracted_text.startswith("\ufeff")

    def test_rejects_invalid_utf8_encoding(self) -> None:
        processor = DocumentProcessor()

        with pytest.raises(TextEncodingError, match="UTF-8"):
            processor.process_bytes(
                filename="latin1.txt",
                content=b"Invalid bytes: \xff\xfe\xfd",
            )

    def test_rejects_binary_null_bytes_in_txt(self) -> None:
        processor = DocumentProcessor()

        with pytest.raises(TextEncodingError, match="null bytes"):
            processor.process_bytes(
                filename="disguised.txt",
                content=b"hello\x00world",
            )

    def test_rejects_whitespace_only_txt(self) -> None:
        processor = DocumentProcessor()

        with pytest.raises(NoExtractableTextError):
            processor.process_bytes(
                filename="blank.txt",
                content=b"   \n\t\r\n  ",
            )

    def test_process_file_and_load_text_from_disk(self, tmp_path: Path) -> None:
        processor = DocumentProcessor()
        sample_file = tmp_path / "runbook.txt"
        sample_file.write_text("Step 1: Restart service.", encoding="utf-8")

        loaded = processor.load_text(sample_file)
        processed = processor.process_file(sample_file)

        assert loaded == "Step 1: Restart service."
        assert processed.original_filename == "runbook.txt"
        assert processed.extracted_text == "Step 1: Restart service."


class TestValidationRules:
    """Tests covering filename safety, size limits, empty files, and allowed types."""

    @pytest.mark.parametrize(
        "unsafe_name",
        [
            None,
            "",
            "   ",
            "../secret.txt",
            "..\\secret.pdf",
            "/etc/passwd.txt",
            "nested/dir/doc.pdf",
            "nested\\dir\\doc.txt",
            "foo..bar.txt",
            ".hidden.txt",
            "bad\x00name.txt",
            "newline\nname.txt",
            "C:drive.txt",
            "a" * 252 + ".txt",
        ],
    )
    def test_rejects_unsafe_filenames(self, unsafe_name: str | None) -> None:
        processor = DocumentProcessor()

        with pytest.raises(UnsafeFilenameError):
            processor.process_bytes(filename=unsafe_name, content=b"valid text")

    @pytest.mark.parametrize(
        "safe_name",
        [
            "Support Guide (v2.1).PDF",
            "release_notes-2026.TXT",
            "faq.txt",
        ],
    )
    def test_accepts_safe_filenames_case_insensitive_extension(
        self,
        safe_name: str,
    ) -> None:
        processor = DocumentProcessor()
        content = (
            _build_pdf_bytes(["Hello from PDF."])
            if safe_name.lower().endswith(".pdf")
            else b"Hello from TXT."
        )

        result = processor.process_bytes(filename=safe_name, content=content)

        assert result.original_filename == safe_name

    @pytest.mark.parametrize(
        "filename",
        ["report.docx", "image.png", "script.py", "no_extension"],
    )
    def test_rejects_unsupported_extensions(self, filename: str) -> None:
        processor = DocumentProcessor()

        with pytest.raises(UnsupportedFileTypeError):
            processor.process_bytes(filename=filename, content=b"content")

    def test_rejects_mismatched_content_type(self) -> None:
        processor = DocumentProcessor()
        pdf_bytes = _build_pdf_bytes(["Content"])

        with pytest.raises(UnsupportedFileTypeError):
            processor.process_bytes(
                filename="guide.pdf",
                content=pdf_bytes,
                content_type="image/png",
            )

    def test_rejects_empty_file(self) -> None:
        processor = DocumentProcessor()

        with pytest.raises(EmptyFileError):
            processor.process_bytes(filename="empty.txt", content=b"")

    def test_rejects_file_exceeding_max_size(self) -> None:
        processor = DocumentProcessor(max_upload_size_bytes=16)

        with pytest.raises(FileTooLargeError):
            processor.process_bytes(filename="large.txt", content=b"x" * 17)
