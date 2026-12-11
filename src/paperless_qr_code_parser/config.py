"""
Settings of the plugin, read from the environment (or paperless.conf) each
time they are needed, so the plugin needs no changes to Paperless-ngx.
"""

from __future__ import annotations

import json
import logging
import os

logger = logging.getLogger("paperless.barcode_fields")

ENV_ENABLED = "paperless_qr_code_parser_ENABLED"
ENV_MAPPING = "paperless_qr_code_parser_MAPPING"
ENV_MAX_PAGES = "paperless_qr_code_parser_MAX_PAGES"
ENV_DPI = "paperless_qr_code_parser_DPI"

DEFAULT_MAPPING = {"phone": "Phone number", "url": "URL"}
DEFAULT_MAX_PAGES = 3
DEFAULT_DPI = 300


def is_enabled() -> bool:
    return os.getenv(ENV_ENABLED, "").strip().lower() in {"1", "true", "t", "yes", "y"}


def get_mapping() -> dict[str, str]:
    """
    The name of the custom field for each kind of value (phone, url)
    """
    raw = os.getenv(ENV_MAPPING)
    if not raw:
        return dict(DEFAULT_MAPPING)
    try:
        mapping = json.loads(raw)
    except ValueError:
        mapping = None
    if not isinstance(mapping, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in mapping.items()
    ):
        logger.warning(
            f"{ENV_MAPPING} must be a JSON object of strings, using the default",
        )
        return dict(DEFAULT_MAPPING)
    return mapping


def _int(name: str, default: int) -> int:
    try:
        return max(int(os.getenv(name, default)), 0)
    except ValueError:
        logger.warning(f"{name} must be a number, using {default}")
        return default


def get_max_pages() -> int:
    """The number of pages to scan, 0 for all"""
    return _int(ENV_MAX_PAGES, DEFAULT_MAX_PAGES)


def get_dpi() -> int:
    return _int(ENV_DPI, DEFAULT_DPI) or DEFAULT_DPI
