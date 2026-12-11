"""
Reads contact information (phone number, URL) from the text of a barcode.

Pure Python, no Paperless or Django imports, so it can be tested on its own.
"""

from __future__ import annotations

import re
from enum import StrEnum
from urllib.parse import unquote


class ContactKind(StrEnum):
    """
    The kinds of contact information read from a barcode, which are also the
    keys of the field mapping
    """

    PHONE = "phone"
    URL = "url"


# A phone number as written on a card, with an optional extension. Anything
# containing other letters is not a phone number.
PHONE_RE = re.compile(r"\+?[\d\s().\-/]+(?:\s*(?:ext\.?|x)\s*\d{1,6})?", re.IGNORECASE)
MIN_PHONE_DIGITS = 5
MAX_PHONE_DIGITS = 20

URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)

# Longest barcode text that is parsed, so a huge payload can't make parsing slow
MAX_PARSED_LENGTH = 4096


def _phone(text: str) -> str | None:
    """
    The phone number in a value, e.g. of a tel: URI or a TEL property, if it
    looks like one
    """
    text = unquote(text.strip())
    if text.lower().startswith("tel:"):
        text = text[4:].strip()
    # Parameters of the URI such as ;ext=12 or ;phone-context=...
    text = text.partition(";")[0].strip()
    digits = sum(c.isdigit() for c in text)
    if PHONE_RE.fullmatch(text) and MIN_PHONE_DIGITS <= digits <= MAX_PHONE_DIGITS:
        return text
    return None


def _url(text: str) -> str | None:
    text = text.strip()
    return text if URL_RE.fullmatch(text) else None


def _unescape(value: str) -> str:
    return re.sub(r"\\(.)", r"\1", value)


def _first(found: dict[ContactKind, str], prop: str, value: str) -> None:
    """Adds the first phone number or URL of a TEL or URL property"""
    if prop == "TEL" and ContactKind.PHONE not in found:
        if (phone := _phone(value)) is not None:
            found[ContactKind.PHONE] = phone
    elif prop == "URL" and ContactKind.URL not in found:
        if (url := _url(value)) is not None:
            found[ContactKind.URL] = url


def _parse_vcard(text: str) -> dict[ContactKind, str]:
    found: dict[ContactKind, str] = {}
    # Long lines are folded onto lines starting with whitespace
    for line in re.sub(r"\r?\n[ \t]", "", text).splitlines():
        name, _, value = line.partition(":")
        # Drop a group (item1.TEL) and the parameters (TEL;TYPE=CELL)
        prop = name.rpartition(".")[2].partition(";")[0].strip().upper()
        _first(found, prop, _unescape(value))
    return found


def _parse_mecard(text: str) -> dict[ContactKind, str]:
    """
    MECARD:N:Doe,John;TEL:5551234567;URL:https://example.com;;
    """
    found: dict[ContactKind, str] = {}
    # Fields are separated by semicolons, which are escaped in values
    for item in re.split(r"(?<!\\);", text[len("MECARD:") :]):
        key, _, value = item.partition(":")
        _first(found, key.strip().upper(), _unescape(value))
    return found


def extract_contact_values(text: str) -> dict[ContactKind, str]:
    """
    Reads contact information from the text of a barcode.

    Understands vCards, MECARDs, tel: URIs and plain http(s) URLs. A bare
    number is not read as a phone number, as it can't be told apart from
    product, document or other numbers in barcodes.
    """
    text = text.strip()[:MAX_PARSED_LENGTH]
    upper = text.upper()
    if upper.startswith("BEGIN:VCARD"):
        return _parse_vcard(text)
    if upper.startswith("MECARD:"):
        return _parse_mecard(text)
    if upper.startswith("TEL:"):
        phone = _phone(text)
        return {ContactKind.PHONE: phone} if phone is not None else {}
    url = _url(text)
    return {ContactKind.URL: url} if url is not None else {}
