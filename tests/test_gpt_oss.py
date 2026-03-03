"""Tests for pii_redactor.gpt_oss module."""

from __future__ import annotations

import json

import pytest

from pii_redactor.gpt_oss import _parse_entities_json, classify_pii, redact_with_gpt_oss
from pii_redactor.types import PiiEntity


def _json_entities_payload(*entities: dict) -> str:
    return json.dumps({"entities": list(entities)})


class _FakeBedrockClient:
    """Fake bedrock-runtime client for testing."""

    def __init__(self, content_blocks: list[dict], stop_reason: str = "end_turn"):
        self._response = {
            "output": {"message": {"content": content_blocks}},
            "stopReason": stop_reason,
        }

    def converse(self, **kwargs):
        return self._response


class _FakeErrorClient:
    """Fake client that raises ClientError."""

    def __init__(self, code: str, message: str = "error"):
        self._code = code
        self._message = message

    def converse(self, **kwargs):
        from botocore.exceptions import ClientError
        raise ClientError(
            {"Error": {"Code": self._code, "Message": self._message}},
            "Converse",
        )


class TestParseEntitiesJson:
    def test_valid_json_with_spans(self):
        raw = _json_entities_payload(
            {"type": "NAME", "text": "John", "start": 6, "end": 10},
            {"type": "EMAIL", "text": "john@example.com", "start": 12, "end": 28},
        )
        result = _parse_entities_json(raw)
        assert result.status == "ok"
        assert len(result.entities) == 2
        assert result.entities[0] == PiiEntity("NAME", "John", start=6, end=10)

    def test_empty_entities(self):
        result = _parse_entities_json(_json_entities_payload())
        assert result.status == "no_pii"
        assert result.entities == []

    def test_markdown_code_block(self):
        raw = '```json\n{"entities":[{"type":"NAME","text":"Alice","start":0,"end":5}]}\n```'
        result = _parse_entities_json(raw)
        assert result.status == "ok"
        assert result.entities[0] == PiiEntity("NAME", "Alice", start=0, end=5)

    def test_extracts_first_json_object(self):
        raw = (
            "Here is the answer:\n"
            '{"entities":[{"type":"PHONE","text":"+1234","start":0,"end":5}]}\n'
            "Thank you."
        )
        result = _parse_entities_json(raw)
        assert result.status == "ok"
        assert result.entities[0].pii_type == "PHONE"

    def test_parse_error_on_malformed_json(self):
        result = _parse_entities_json("not valid json")
        assert result.status == "parse_error"
        assert result.entities == []

    def test_parse_error_on_missing_entities_key(self):
        result = _parse_entities_json(json.dumps({"results": []}))
        assert result.status == "parse_error"

    def test_accepts_entities_without_spans(self):
        raw = _json_entities_payload({"type": "NAME", "text": "Alice"})
        result = _parse_entities_json(raw)
        assert result.status == "ok"
        assert result.entities[0] == PiiEntity("NAME", "Alice", start=None, end=None)


class TestClassifyPii:
    def test_returns_ok_result(self):
        payload = _json_entities_payload({"type": "NAME", "text": "John", "start": 6, "end": 10})
        client = _FakeBedrockClient([{"text": payload}])
        result = classify_pii("Hello John", client=client)
        assert result.status == "ok"
        assert result.entities == [PiiEntity("NAME", "John", start=6, end=10)]

    def test_concatenates_multiple_text_blocks(self):
        client = _FakeBedrockClient(
            [{"text": '{"entities":['}, {"text": '{"type":"NAME","text":"Ana","start":0,"end":3}]}'}, ],
        )
        result = classify_pii("Ana", client=client)
        assert result.status == "ok"
        assert result.entities[0] == PiiEntity("NAME", "Ana", start=0, end=3)

    def test_returns_truncated_on_max_tokens(self):
        payload = _json_entities_payload({"type": "NAME", "text": "John", "start": 0, "end": 4})
        client = _FakeBedrockClient([{"text": payload}], stop_reason="max_tokens")
        result = classify_pii("John", client=client)
        assert result.status == "truncated"

    def test_returns_empty_response_on_no_text_blocks(self):
        client = _FakeBedrockClient([{"reasoningContent": {"reasoningText": {"text": "thinking"}}}])
        result = classify_pii("test", client=client)
        assert result.status == "empty_response"

    def test_returns_api_error_on_non_retryable_error(self):
        client = _FakeErrorClient("ValidationException", "bad request")
        result = classify_pii("test", client=client)
        assert result.status == "api_error"
        assert "ValidationException" in (result.error_message or "")

    def test_returns_api_error_on_unexpected_stop_reason(self):
        payload = _json_entities_payload()
        client = _FakeBedrockClient([{"text": payload}], stop_reason="safety")
        result = classify_pii("test", client=client)
        assert result.status == "api_error"


class TestRedactWithGptOss:
    def test_span_only_redacts_with_stats(self):
        payload = _json_entities_payload(
            {"type": "NAME", "text": "Alice", "start": 0, "end": 5},
            {"type": "EMAIL", "text": "alice@example.com", "start": 9, "end": 26},
        )
        client = _FakeBedrockClient([{"text": payload}])
        redacted, stats = redact_with_gpt_oss(
            "Alice at alice@example.com",
            client=client,
            include_stats=True,
        )
        assert redacted == "[NAME] at [EMAIL]"
        assert stats == {
            "entities_returned": 2,
            "entities_valid": 2,
            "entities_dropped_invalid_span": 0,
        }

    def test_span_only_raises_when_all_spans_invalid(self):
        payload = _json_entities_payload(
            {"type": "NAME", "text": "Alice", "start": 7, "end": 12},
        )
        client = _FakeBedrockClient([{"text": payload}])
        with pytest.raises(RuntimeError, match="no valid spans"):
            redact_with_gpt_oss("Alice here", client=client, match_mode="span-only")

    def test_text_find_mode_preserves_compatibility(self):
        payload = _json_entities_payload({"type": "NAME", "text": "Alice"})
        client = _FakeBedrockClient([{"text": payload}])
        redacted = redact_with_gpt_oss(
            "Alice and Alice",
            client=client,
            match_mode="text-find",
        )
        assert redacted == "[NAME] and [NAME]"

    def test_raises_on_parse_error(self):
        client = _FakeBedrockClient([{"text": "not json"}])
        with pytest.raises(RuntimeError, match="Failed to parse GPT OSS response"):
            redact_with_gpt_oss("Hello world", client=client)

    def test_no_pii_returns_original(self):
        client = _FakeBedrockClient([{"text": _json_entities_payload()}])
        redacted, stats = redact_with_gpt_oss(
            "No PII here",
            client=client,
            include_stats=True,
        )
        assert redacted == "No PII here"
        assert stats == {
            "entities_returned": 0,
            "entities_valid": 0,
            "entities_dropped_invalid_span": 0,
        }
