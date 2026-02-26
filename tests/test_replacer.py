"""Tests for pii_redactor.replacer module."""

from pii_redactor.replacer import replace_entities, replace_entities_by_span
from pii_redactor.types import PiiEntity


class TestReplaceEntities:
    def test_single_entity(self):
        entities = [PiiEntity("NAME", "John Smith")]
        result = replace_entities("Hello John Smith, welcome!", entities)
        assert result == "Hello [NAME], welcome!"

    def test_multiple_entities(self):
        entities = [
            PiiEntity("NAME", "Alice"),
            PiiEntity("EMAIL", "alice@example.com"),
        ]
        result = replace_entities("Alice at alice@example.com", entities)
        assert result == "[NAME] at [EMAIL]"

    def test_duplicate_occurrences(self):
        entities = [PiiEntity("NAME", "John")]
        result = replace_entities("John called John back.", entities)
        assert result == "[NAME] called [NAME] back."

    def test_overlapping_entities_keeps_longest(self):
        entities = [
            PiiEntity("NAME", "John"),
            PiiEntity("NAME", "John Smith"),
        ]
        result = replace_entities("Contact John Smith please.", entities)
        assert result == "Contact [NAME] please."

    def test_entity_not_found(self):
        entities = [PiiEntity("NAME", "NonExistent")]
        result = replace_entities("Hello world", entities)
        assert result == "Hello world"

    def test_empty_text(self):
        entities = [PiiEntity("NAME", "Alice")]
        result = replace_entities("", entities)
        assert result == ""

    def test_no_entities(self):
        result = replace_entities("Hello world", [])
        assert result == "Hello world"

    def test_empty_matched_text_skipped(self):
        entities = [PiiEntity("NAME", "")]
        result = replace_entities("Hello world", entities)
        assert result == "Hello world"

    def test_preserves_surrounding_text(self):
        entities = [PiiEntity("EMAIL", "test@test.com")]
        result = replace_entities(
            "Contact: test@test.com (primary) or test@test.com (backup)",
            entities,
        )
        assert result == "Contact: [EMAIL] (primary) or [EMAIL] (backup)"

    def test_adjacent_entities(self):
        entities = [
            PiiEntity("NAME", "Alice"),
            PiiEntity("NAME", "Bob"),
        ]
        result = replace_entities("AliceBob", entities)
        assert result == "[NAME][NAME]"

    def test_entity_at_start(self):
        entities = [PiiEntity("NAME", "Alice")]
        result = replace_entities("Alice is here", entities)
        assert result == "[NAME] is here"

    def test_entity_at_end(self):
        entities = [PiiEntity("NAME", "Alice")]
        result = replace_entities("Hello Alice", entities)
        assert result == "Hello [NAME]"

    def test_multiline_text(self):
        entities = [PiiEntity("NAME", "John")]
        text = "Line 1: John\nLine 2: John"
        result = replace_entities(text, entities)
        assert result == "Line 1: [NAME]\nLine 2: [NAME]"

    def test_different_pii_types(self):
        entities = [
            PiiEntity("NAME", "Ana"),
            PiiEntity("PHONE", "+55 11 9999-0000"),
            PiiEntity("CPF", "123.456.789-09"),
        ]
        result = replace_entities(
            "Ana, tel: +55 11 9999-0000, CPF: 123.456.789-09",
            entities,
        )
        assert result == "[NAME], tel: [PHONE], CPF: [CPF]"


class TestReplaceEntitiesBySpan:
    def test_valid_spans_redact_exact_occurrence(self):
        text = "John booked for Johnny"
        entities = [PiiEntity("NAME", "John", start=0, end=4)]
        redacted, valid, dropped = replace_entities_by_span(text, entities)
        assert redacted == "[NAME] booked for Johnny"
        assert valid == 1
        assert dropped == 0

    def test_invalid_span_is_dropped(self):
        text = "Contact Alice"
        entities = [PiiEntity("NAME", "Alice", start=0, end=5)]
        redacted, valid, dropped = replace_entities_by_span(text, entities)
        assert redacted == text
        assert valid == 0
        assert dropped == 1

    def test_missing_span_is_dropped(self):
        text = "Email: alice@example.com"
        entities = [PiiEntity("EMAIL", "alice@example.com")]
        redacted, valid, dropped = replace_entities_by_span(text, entities)
        assert redacted == text
        assert valid == 0
        assert dropped == 1

    def test_overlapping_spans_keep_longest(self):
        text = "Contact John Smith now"
        entities = [
            PiiEntity("NAME", "John", start=8, end=12),
            PiiEntity("NAME", "John Smith", start=8, end=18),
        ]
        redacted, valid, dropped = replace_entities_by_span(text, entities)
        assert redacted == "Contact [NAME] now"
        assert valid == 2
        assert dropped == 0
