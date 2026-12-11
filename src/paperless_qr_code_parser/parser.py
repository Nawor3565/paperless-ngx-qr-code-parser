from __future__ import annotations

import logging
from pathlib import Path

from paperless.parsers.tesseract import RasterisedDocumentParser
from paperless_qr_code_parser import fields
from paperless_qr_code_parser.config import get_mapping
from paperless_qr_code_parser.config import is_enabled
from paperless_qr_code_parser.contacts import ContactKind
from paperless_qr_code_parser.contacts import extract_contact_values
from paperless_qr_code_parser.scan import iter_barcode_texts

logger = logging.getLogger("paperless.barcode_fields")

fields.connect_signals()


class QrCodeParser(RasterisedDocumentParser):
    """
    The Tesseract parser, which also reads contact information from the QR
    codes in the file and stores it in custom fields.

    It only takes over PDFs and images while it is enabled, and parses them
    exactly like the Tesseract parser. Reading the barcodes can't make parsing
    fail.
    """

    name = "Paperless-ngx Tesseract OCR Parser with QR code custom fields"
    version = "0.1.0"
    author = "Nawor3565"
    url = "https://github.com/Nawor3565/paperless-ngx-qr-code-parser"

    @classmethod
    def supported_mime_types(cls) -> dict[str, str]:
        # HEIC is not read by the barcode scan, leave it to the original parser
        supported = super().supported_mime_types()
        return {k: v for k, v in supported.items() if k != "image/heic"}

    @classmethod
    def score(
        cls,
        mime_type: str,
        filename: str,
        path: Path | None = None,
    ) -> int | None:
        if not is_enabled() or mime_type not in cls.supported_mime_types():
            return None
        score = super().score(mime_type, filename, path)
        # Wins against the Tesseract parser, but not against a remote parser
        return None if score is None else score + 1

    def parse(
        self,
        document_path: Path,
        mime_type: str,
        *,
        produce_archive: bool = True,
    ) -> None:
        super().parse(document_path, mime_type, produce_archive=produce_archive)
        if not is_enabled():
            return
        try:
            self._read_barcodes(Path(document_path), mime_type)
        except Exception:
            logger.exception(f"Could not read barcodes of {document_path}")

    def _read_barcodes(self, path: Path, mime_type: str) -> None:
        mapping = get_mapping()
        wanted = {kind for kind in ContactKind if kind.value in mapping}
        found: dict[ContactKind, str] = {}
        for text in iter_barcode_texts(path, mime_type):
            for kind, value in extract_contact_values(text).items():
                found.setdefault(kind, value)
            if wanted <= found.keys():
                break
        if not found:
            return

        document = fields.find_stored_document(path)
        if document is not None:
            # Reprocessing a stored document
            fields.apply_to_document(document, found)
        else:
            fields.remember(path, found)
