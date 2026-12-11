import pytest

from paperless_qr_code_parser import config
from paperless_qr_code_parser.contacts import ContactKind
from paperless_qr_code_parser.contacts import extract_contact_values

PHONE = ContactKind.PHONE
URL = ContactKind.URL

VCARD = (
    "BEGIN:VCARD\r\nVERSION:3.0\r\nN:Doe;Jane\r\nFN:Jane Doe\r\n"
    "ORG:Example Corp\r\nTEL;TYPE=WORK,VOICE:+1 (555) 123-4567\r\n"
    "TEL;TYPE=CELL:+1 555 000 0000\r\nURL:https://example.com/jane\r\n"
    "END:VCARD"
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (VCARD, {PHONE: "+1 (555) 123-4567", URL: "https://example.com/jane"}),
        (
            "begin:vcard\nitem1.TEL;type=pref:+49 30 1234567\n"
            "URL;VALUE=uri:https\\://example.org\nend:vcard",
            {PHONE: "+49 30 1234567", URL: "https://example.org"},
        ),
        (
            "BEGIN:VCARD\nTEL;VALUE=uri:tel:+1-555-123-4567;ext=12\nEND:VCARD",
            {PHONE: "+1-555-123-4567"},
        ),
        (
            "BEGIN:VCARD\nURL:https://example.com/a-very-long-\n path/continued\nEND:VCARD",
            {URL: "https://example.com/a-very-long-path/continued"},
        ),
        (
            "MECARD:N:Doe,Jane;TEL:555 123 4567;URL:https\\://example.com;;",
            {PHONE: "555 123 4567", URL: "https://example.com"},
        ),
        ("MECARD:N:Doe,Jane;URL:www.example.com;;", {}),
        ("tel:+15551234567", {PHONE: "+15551234567"}),
        ("TEL:+1%20555%20123%204567", {PHONE: "+1 555 123 4567"}),
        ("tel:1234", {}),
        ("tel:call-me-maybe", {}),
        ("https://example.com/a?b=c", {URL: "https://example.com/a?b=c"}),
        ("  HTTP://EXAMPLE.COM  ", {URL: "HTTP://EXAMPLE.COM"}),
        ("https://example.com is great", {}),
        ("javascript:alert(1)", {}),
        ("5551234567", {}),
        ("4006381333931", {}),
        ("ASN00123", {}),
        ("", {}),
    ],
)
def test_extract_contact_values(text: str, expected: dict) -> None:
    assert extract_contact_values(text) == expected


def test_disabled_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(config.ENV_ENABLED, raising=False)
    assert not config.is_enabled()
    monkeypatch.setenv(config.ENV_ENABLED, "True")
    assert config.is_enabled()


def test_mapping(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(config.ENV_MAPPING, raising=False)
    assert config.get_mapping() == {"phone": "Phone number", "url": "URL"}
    monkeypatch.setenv(config.ENV_MAPPING, '{"phone": "Mobile"}')
    assert config.get_mapping() == {"phone": "Mobile"}
    for invalid in ("nonsense", '["phone"]', '{"phone": 1}'):
        monkeypatch.setenv(config.ENV_MAPPING, invalid)
        assert config.get_mapping() == config.DEFAULT_MAPPING


def test_numbers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(config.ENV_MAX_PAGES, raising=False)
    monkeypatch.delenv(config.ENV_DPI, raising=False)
    assert config.get_max_pages() == 3
    assert config.get_dpi() == 300
    monkeypatch.setenv(config.ENV_MAX_PAGES, "0")
    monkeypatch.setenv(config.ENV_DPI, "abc")
    assert config.get_max_pages() == 0
    assert config.get_dpi() == 300
