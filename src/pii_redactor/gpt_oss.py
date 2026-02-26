"""GPT OSS Safeguard 20B PII classification engine."""

from __future__ import annotations

import json
import logging
import re
import time

from botocore.exceptions import (
    ClientError,
    ConnectionError as BotoConnectionError,
    NoCredentialsError,
    ReadTimeoutError,
)

from .config import (
    DEFAULT_GPT_OSS_MATCH_MODE,
    DEFAULT_GPT_OSS_MAX_TOKENS,
    GPT_OSS_MATCH_MODES,
    GPT_OSS_MODEL_ID,
    MAX_RETRIES,
    RETRY_DELAYS,
    RETRYABLE_ERROR_CODES,
)
from .replacer import replace_entities, replace_entities_by_span
from .types import ClassificationResult, PiiEntity

logger = logging.getLogger("pii_redactor")

_SYSTEM_PROMPT = (
    "You are a PII detection engine. Identify ALL personally identifiable information "
    "in the text below. Return ONLY a JSON object with this exact structure:\n"
    '{"entities": [{"type": "TYPE", "text": "matched_text", "start": 0, "end": 1}]}\n\n'
    "Supported PII types: NAME, EMAIL, PHONE, SSN, CREDIT_CARD, BANK_ACCOUNT, "
    "ADDRESS, DOB, AGE, PASSPORT, DRIVERS_LICENSE, IP_ADDRESS, URL, "
    "MEDICAL_RECORD, CREDENTIAL, CHINESE_ID, KOREAN_RRN, CODICE_FISCALE, "
    "BSN, CPF, DNI.\n\n"
    "Rules:\n"
    "- Return the EXACT text as it appears in the input for each entity.\n"
    "- Include start/end character offsets where start is inclusive and end is exclusive.\n"
    "- If no PII is found, return {\"entities\": []}.\n"
    "- Detect PII in ANY language.\n"
    "- For names, include ALL name occurrences (full name, first name, last name)."
)

_SUCCESS_STOP_REASONS = frozenset({"end_turn", "stop_sequence"})
_CODE_BLOCK_RE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL | re.IGNORECASE)


def _extract_first_json_object(raw: str) -> str | None:
    """Return the first valid JSON object substring if present."""
    decoder = json.JSONDecoder()
    for idx, ch in enumerate(raw):
        if ch != "{":
            continue
        try:
            obj, end_idx = decoder.raw_decode(raw[idx:])
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            return raw[idx:idx + end_idx]
    return None


def _parse_entity(item: object) -> PiiEntity | None:
    """Parse one entity object from model JSON."""
    if not isinstance(item, dict):
        return None

    pii_type = item.get("type", "")
    matched_text = item.get("text", "")
    if not pii_type or not matched_text:
        return None

    start: int | None = None
    end: int | None = None
    if "start" in item and "end" in item:
        try:
            start = int(item["start"])
            end = int(item["end"])
        except (TypeError, ValueError):
            start = None
            end = None

    return PiiEntity(
        pii_type=str(pii_type),
        matched_text=str(matched_text),
        start=start,
        end=end,
    )


def _parse_entities_candidate(raw: str) -> tuple[bool, list[PiiEntity]]:
    """Try parsing one candidate payload as entities JSON."""
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return False, []

    if not isinstance(data, dict):
        return False, []

    raw_entities = data.get("entities")
    if not isinstance(raw_entities, list):
        return False, []

    entities: list[PiiEntity] = []
    for item in raw_entities:
        parsed = _parse_entity(item)
        if parsed:
            entities.append(parsed)
    return True, entities


def _parse_entities_json(raw: str) -> ClassificationResult:
    """Parse model output using fallback sequence."""
    candidates: list[str] = []
    stripped = raw.strip()
    if stripped:
        candidates.append(stripped)

    match = _CODE_BLOCK_RE.search(raw)
    if match and match.group(1).strip():
        candidates.append(match.group(1).strip())

    first_object = _extract_first_json_object(raw)
    if first_object and first_object.strip():
        candidates.append(first_object.strip())

    seen: set[str] = set()
    for candidate in candidates:
        if candidate in seen:
            continue
        seen.add(candidate)
        ok, entities = _parse_entities_candidate(candidate)
        if not ok:
            continue
        status = "ok" if entities else "no_pii"
        return ClassificationResult(
            status=status,
            entities=entities,
            raw_text=raw,
        )

    return ClassificationResult(
        status="parse_error",
        entities=[],
        raw_text=raw,
        error_message="Failed to parse GPT OSS response as expected entities JSON.",
    )


def classify_pii(
    text: str,
    client: object,
    region: str = "us-east-1",
    max_tokens: int = DEFAULT_GPT_OSS_MAX_TOKENS,
) -> ClassificationResult:
    """Classify PII in *text* using GPT OSS Safeguard 20B via Converse API."""
    _ = region
    messages = [
        {
            "role": "user",
            "content": [{"text": text}],
        }
    ]

    last_exception: Exception | None = None
    for attempt in range(MAX_RETRIES + 1):
        try:
            response = client.converse(
                modelId=GPT_OSS_MODEL_ID,
                system=[{"text": _SYSTEM_PROMPT}],
                messages=messages,
                inferenceConfig={
                    "maxTokens": max_tokens,
                    "temperature": 0.0,
                },
            )
            break
        except ClientError as e:
            code = e.response["Error"]["Code"]
            if code in RETRYABLE_ERROR_CODES and attempt < MAX_RETRIES:
                delay = RETRY_DELAYS[attempt]
                logger.warning(
                    "GPT OSS transient error [%s] on attempt %d, retrying in %ds...",
                    code, attempt + 1, delay,
                )
                time.sleep(delay)
                last_exception = e
                continue
            msg = e.response["Error"]["Message"]
            return ClassificationResult(
                status="api_error",
                entities=[],
                error_message=f"GPT OSS API error [{code}]: {msg}",
            )
        except NoCredentialsError:
            return ClassificationResult(
                status="api_error",
                entities=[],
                error_message=(
                    "AWS credentials not found. Configure via environment variables, "
                    "~/.aws/credentials, or an IAM role."
                ),
            )
        except (ReadTimeoutError, BotoConnectionError) as e:
            if attempt < MAX_RETRIES:
                delay = RETRY_DELAYS[attempt]
                logger.warning(
                    "GPT OSS connection error on attempt %d, retrying in %ds: %s",
                    attempt + 1, delay, e,
                )
                time.sleep(delay)
                last_exception = e
                continue
            return ClassificationResult(
                status="api_error",
                entities=[],
                error_message=f"GPT OSS connection failed after {MAX_RETRIES} retries: {e}",
            )
    else:
        return ClassificationResult(
            status="api_error",
            entities=[],
            error_message=(
                f"GPT OSS API call failed after {MAX_RETRIES} retries: {last_exception}"
            ),
        )

    stop_reason = response.get("stopReason")
    if stop_reason == "max_tokens":
        return ClassificationResult(
            status="truncated",
            entities=[],
            stop_reason=stop_reason,
            error_message=(
                "GPT OSS output truncated (stopReason='max_tokens'). "
                "Use a smaller chunk size or increase --gpt-oss-max-tokens."
            ),
        )
    if stop_reason not in _SUCCESS_STOP_REASONS:
        return ClassificationResult(
            status="api_error",
            entities=[],
            stop_reason=stop_reason,
            error_message=f"Unexpected GPT OSS stopReason: {stop_reason}",
        )

    output_content = response.get("output", {}).get("message", {}).get("content", [])
    text_blocks = [
        block["text"]
        for block in output_content
        if isinstance(block, dict) and isinstance(block.get("text"), str)
    ]
    if not text_blocks:
        return ClassificationResult(
            status="empty_response",
            entities=[],
            stop_reason=stop_reason,
            error_message="GPT OSS returned no text blocks in output content.",
        )

    raw_text = "".join(text_blocks).strip()
    if not raw_text:
        return ClassificationResult(
            status="empty_response",
            entities=[],
            stop_reason=stop_reason,
            error_message="GPT OSS returned empty text content.",
        )

    parsed = _parse_entities_json(raw_text)
    if parsed.status == "parse_error":
        return ClassificationResult(
            status="parse_error",
            entities=[],
            raw_text=raw_text,
            stop_reason=stop_reason,
            error_message=parsed.error_message,
        )
    return ClassificationResult(
        status=parsed.status,
        entities=parsed.entities,
        raw_text=raw_text,
        stop_reason=stop_reason,
    )


def redact_with_gpt_oss(
    text: str,
    client: object,
    region: str = "us-east-1",
    max_tokens: int = DEFAULT_GPT_OSS_MAX_TOKENS,
    match_mode: str = DEFAULT_GPT_OSS_MATCH_MODE,
    include_stats: bool = False,
) -> str | tuple[str, dict[str, int]]:
    """Classify and redact PII using GPT OSS.

    Raises RuntimeError on API/parse/truncation/empty-response failures.
    """
    if match_mode not in GPT_OSS_MATCH_MODES:
        raise RuntimeError(
            f"Invalid gpt_oss match mode '{match_mode}'. "
            f"Choose from {sorted(GPT_OSS_MATCH_MODES)}."
        )

    result = classify_pii(
        text,
        client=client,
        region=region,
        max_tokens=max_tokens,
    )
    if result.status in {"api_error", "parse_error", "truncated", "empty_response"}:
        detail = result.error_message or f"GPT OSS classification failed: {result.status}"
        raise RuntimeError(detail)

    entities_returned = len(result.entities)
    entities_valid = 0
    entities_dropped_invalid_span = 0

    if result.status == "no_pii":
        redacted = text
    elif match_mode == "span-only":
        redacted, entities_valid, entities_dropped_invalid_span = replace_entities_by_span(
            text,
            result.entities,
        )
        if entities_returned > 0 and entities_valid == 0:
            raise RuntimeError(
                "GPT OSS returned entities but no valid spans in span-only mode."
            )
    else:
        redacted = replace_entities(text, result.entities)
        entities_valid = entities_returned

    stats = {
        "entities_returned": entities_returned,
        "entities_valid": entities_valid,
        "entities_dropped_invalid_span": entities_dropped_invalid_span,
    }
    if include_stats:
        return redacted, stats
    return redacted
