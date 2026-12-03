import logging

from app.redaction import REDACTED, RedactionFilter, fingerprint, redact_fields, redact_text

FAKE_TOKEN = "eyJhbGciOiJSUzI1NiIsImtpZCI6ImsifQ.eyJzdWIiOiJhIn0.c2lnbmF0dXJlLWJ5dGVz"


def test_jwt_and_bearer_values_are_masked_in_text():
    text = redact_text(f"sent Authorization: Bearer {FAKE_TOKEN} and {FAKE_TOKEN}")
    assert FAKE_TOKEN not in text and REDACTED in text


def test_secret_named_fields_are_masked_recursively():
    value = redact_fields({"x-api-key": "k", "nested": [{"token": FAKE_TOKEN, "ok": "fine"}]})
    assert value == {"x-api-key": REDACTED, "nested": [{"token": REDACTED, "ok": "fine"}]}


def test_fingerprint_is_short_and_does_not_contain_the_token():
    fp = fingerprint(FAKE_TOKEN)
    assert len(fp) == 12 and FAKE_TOKEN not in fp and fp == fingerprint(FAKE_TOKEN)


def test_log_filter_scrubs_the_rendered_message():
    record = logging.LogRecord("p32", logging.INFO, __file__, 1, "token=%s", (FAKE_TOKEN,), None)
    assert RedactionFilter().filter(record)
    assert FAKE_TOKEN not in record.getMessage()
