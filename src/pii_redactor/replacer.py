"""Local find-and-replace engine for GPT OSS entity redaction."""

from __future__ import annotations

import logging

from .types import PiiEntity, get_redaction_tag

logger = logging.getLogger("pii_redactor")


def _merge_overlapping_spans(
    spans: list[tuple[int, int, str]],
) -> list[tuple[int, int, str]]:
    """Merge overlapping spans by keeping the longest span at each overlap."""
    if not spans:
        return []

    spans.sort(key=lambda s: (s[0], -(s[1] - s[0])))
    merged: list[tuple[int, int, str]] = []
    for span in spans:
        if merged and span[0] < merged[-1][1]:
            prev = merged[-1]
            if (span[1] - span[0]) > (prev[1] - prev[0]):
                merged[-1] = span
        else:
            merged.append(span)
    return merged


def replace_entities_by_span(
    text: str,
    entities: list[PiiEntity],
) -> tuple[str, int, int]:
    """Redact entities using model-provided character spans.

    Returns ``(redacted_text, valid_span_count, dropped_invalid_span_count)``.
    """
    if not entities or not text:
        return text, 0, 0

    spans: list[tuple[int, int, str]] = []
    valid_spans = 0
    dropped_invalid_spans = 0

    for entity in entities:
        if not entity.matched_text:
            dropped_invalid_spans += 1
            continue
        if entity.start is None or entity.end is None:
            dropped_invalid_spans += 1
            continue

        start = entity.start
        end = entity.end
        if not isinstance(start, int) or not isinstance(end, int):
            dropped_invalid_spans += 1
            continue
        if start < 0 or end <= start or end > len(text):
            dropped_invalid_spans += 1
            continue
        if text[start:end] != entity.matched_text:
            dropped_invalid_spans += 1
            continue

        valid_spans += 1
        spans.append((start, end, get_redaction_tag(entity.pii_type)))

    if not spans:
        return text, valid_spans, dropped_invalid_spans

    for start, end, tag in reversed(_merge_overlapping_spans(spans)):
        text = text[:start] + tag + text[end:]

    return text, valid_spans, dropped_invalid_spans


def replace_entities(text: str, entities: list[PiiEntity]) -> str:
    """Replace all occurrences of each entity in *text* with its redaction tag.

    Algorithm:
    1. For each entity, find ALL occurrences via ``str.find()`` loop.
    2. Collect ``(start, end, tag)`` spans.
    3. Deduplicate overlapping spans — keep the longest.
    4. Sort reverse by start position and replace from right to left.
    """
    if not entities or not text:
        return text

    # Collect all (start, end, tag) spans.
    spans: list[tuple[int, int, str]] = []
    for entity in entities:
        if not entity.matched_text:
            continue
        tag = get_redaction_tag(entity.pii_type)
        needle = entity.matched_text
        start = 0
        found = False
        while True:
            idx = text.find(needle, start)
            if idx == -1:
                break
            found = True
            spans.append((idx, idx + len(needle), tag))
            start = idx + 1

        if not found:
            logger.warning(
                "Entity not found in text: type=%s, text=%r",
                entity.pii_type,
                entity.matched_text,
            )

    if not spans:
        return text

    # Replace from right to left so indices stay valid.
    for start, end, tag in reversed(_merge_overlapping_spans(spans)):
        text = text[:start] + tag + text[end:]

    return text
