"""
Writes values read from barcodes to the custom fields of documents.

While a new document is consumed, the parser has no document yet to write to.
It remembers the values, and the consumption finished signal writes them once
the document is stored. Files that already are stored documents, i.e. when
reprocessing, are written to right away.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING

from paperless_qr_code_parser.config import get_mapping
from paperless_qr_code_parser.contacts import ContactKind

if TYPE_CHECKING:
    from documents.models import CustomField
    from documents.models import Document

logger = logging.getLogger("paperless.barcode_fields")

# The custom field types each kind of value may be stored in
SUPPORTED_FIELD_TYPES: dict[ContactKind, set[str]] = {
    ContactKind.PHONE: {"string", "longtext"},
    ContactKind.URL: {"url", "string", "longtext"},
}

# Values of the document being consumed, by file name. A worker consumes one
# document at a time, so this holds at most one entry.
_pending: dict[str, dict[ContactKind, str]] = {}


def remember(path: Path, found: dict[ContactKind, str]) -> None:
    _pending.clear()
    _pending[Path(path).name] = found


def _on_consumption_started(sender, **kwargs) -> None:
    # Forget values of a consumption that failed
    _pending.clear()


def _on_consumption_finished(sender, document, **kwargs) -> None:
    found = _pending.pop(Path(document.original_filename or "").name, None)
    if not found:
        return
    try:
        apply_to_document(document, found)
    except Exception:
        # The document is stored, don't fail its consumption over this
        logger.exception(f"Could not set custom fields of document {document.pk}")


def connect_signals() -> None:
    from documents.signals import document_consumption_finished
    from documents.signals import document_consumption_started

    document_consumption_started.connect(
        _on_consumption_started,
        dispatch_uid="paperless_qr_code_parser_started",
    )
    document_consumption_finished.connect(
        _on_consumption_finished,
        dispatch_uid="paperless_qr_code_parser_finished",
    )


def find_stored_document(path: Path) -> Document | None:
    """
    The document the file is the original of, or None if it is not a stored
    original, e.g. a file being consumed
    """
    from django.conf import settings

    from documents.models import Document

    originals = Path(settings.ORIGINALS_DIR).resolve()
    resolved = Path(path).resolve()
    if not resolved.is_relative_to(originals):
        return None
    relative = resolved.relative_to(originals)
    return Document.objects.filter(
        filename__in={str(relative), relative.as_posix()},
    ).first()


def _clean(field: CustomField, value: str) -> str | None:
    """
    The value as it is stored in the custom field, or None if it is not valid
    """
    from django.core.exceptions import ValidationError

    from documents.models import CustomFieldInstance

    value_field = CustomFieldInstance._meta.get_field(
        CustomFieldInstance.get_value_field_name(field.data_type),
    )
    try:
        return value_field.clean(value, None)
    except ValidationError:
        return None


def apply_to_document(document: Document, found: dict[ContactKind, str]) -> bool:
    """
    Sets the custom fields of a document from the values found in its barcodes.

    Custom fields belong to the root document, and only its newest version is
    read, as older ones no longer reflect it. Fields that already have a value,
    fields that don't exist and fields that can't hold the value are skipped.

    Returns whether any field was set.
    """
    from django.db import transaction
    from django.utils import timezone

    from documents.models import CustomField
    from documents.models import CustomFieldInstance
    from documents.models import Document as DocumentModel
    from documents.versioning import get_latest_version_for_root
    from documents.versioning import get_root_document

    root = get_root_document(document)
    if get_latest_version_for_root(root).pk != document.pk:
        return False

    mapping = get_mapping()
    existing = {
        x.field_id: x.value
        for x in CustomFieldInstance.objects.filter(document=root).select_related(
            "field",
        )
    }
    to_write: list[tuple[CustomField, str]] = []
    for kind, value in found.items():
        name = mapping.get(kind.value)
        if not name:
            continue
        field = CustomField.objects.filter(name__iexact=name).order_by("pk").first()
        if field is None:
            logger.warning(
                f"Found {kind.value} in barcode, but the custom field "
                f"'{name}' does not exist",
            )
        elif field.data_type not in SUPPORTED_FIELD_TYPES[kind]:
            logger.warning(
                f"Found {kind.value} in barcode, but the custom field "
                f"'{name}' is of type {field.data_type}, which can't hold it",
            )
        elif existing.get(field.pk) not in (None, ""):
            logger.info(
                f"Found {kind.value} in barcode, but custom field '{name}' "
                f"already has a value",
            )
        elif (cleaned := _clean(field, value)) is None:
            logger.warning(
                f"Found {kind.value} in barcode, but it is not valid for the "
                f"custom field '{name}'",
            )
        else:
            to_write.append((field, cleaned))

    if not to_write:
        return False

    with transaction.atomic():
        for field, value in to_write:
            CustomFieldInstance.objects.update_or_create(
                document=root,
                field=field,
                defaults={CustomFieldInstance.get_value_field_name(field.data_type): value},
            )
            logger.info(
                f"Set custom field '{field.name}' of document {root.pk} from a barcode",
            )
        # metadata_etag includes modified
        DocumentModel.objects.filter(pk=root.pk).update(modified=timezone.now())

    _refresh(root)
    return True


def _refresh(root: Document) -> None:
    """
    Makes the new values searchable and drops cached copies of the document.
    The index was written before them when the document was consumed.
    """
    from documents.caching import clear_document_caches
    from documents.models import Document as DocumentModel
    from documents.search import get_backend

    get_backend().add_or_update(DocumentModel.objects.get(pk=root.pk))
    clear_document_caches(root.pk)
