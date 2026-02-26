"""LLM-based PII redaction engine — fallback for unsupported Guardrails languages."""

from __future__ import annotations

import logging
import time

import boto3
from botocore.config import Config as BotoConfig
from botocore.exceptions import (
    ClientError,
    ConnectionError as BotoConnectionError,
    NoCredentialsError,
    ReadTimeoutError,
)

from .config import (
    DEFAULT_MODEL,
    MAX_RETRIES,
    MODELS,
    PII_REDACTION_MAP,
    RETRY_DELAYS,
    RETRYABLE_ERROR_CODES,
)

logger = logging.getLogger("pii_redactor")


def _build_system_prompt() -> str:
    """Generate the system prompt from PII_REDACTION_MAP."""
    mapping_lines = "\n".join(
        f"   - {category} \u2192 {tag}"
        for category, tag in PII_REDACTION_MAP.items()
    )
    return (
        "You are a PII (Personally Identifiable Information) redaction expert.\n"
        "Your job is to identify and redact sensitive personal information from text\n"
        "in ANY language, including but not limited to: English, Chinese (Simplified),\n"
        "Chinese (Traditional), Dutch, Italian, Korean, Portuguese (Brazil), and Spanish.\n"
        "\n"
        "Rules:\n"
        "1. Replace each PII instance with a descriptive placeholder in square brackets, e.g.:\n"
        f"{mapping_lines}\n"
        "2. Preserve all non-PII text exactly as-is, including formatting, punctuation, and spacing.\n"
        "3. Return ONLY the redacted text \u2014 no explanations, no preamble, no JSON wrapper.\n"
        "4. If no PII is found, return the original text unchanged.\n"
        "5. For names that appear multiple times (including partial matches like first name only),\n"
        "   redact EVERY occurrence, whether in structured fields or narrative text."
    )


SYSTEM_PROMPT = _build_system_prompt()


def build_redaction_prompt(text: str) -> str:
    categories = "\n".join(f"  - {c}" for c in PII_REDACTION_MAP)
    return (
        f"Redact all PII from the following text. "
        f"The text may be in any language.\n"
        f"PII categories to redact include:\n{categories}\n\n"
        f"Text to redact:\n\n{text}"
    )


def redact_with_bedrock(
    text: str,
    model_key: str = DEFAULT_MODEL,
    region: str = "us-east-1",
    max_tokens: int = 16384,
) -> str:
    """Redact PII from *text* using an LLM on Amazon Bedrock."""
    model_id = MODELS.get(model_key)
    if not model_id:
        raise ValueError(
            f"Unknown model '{model_key}'. Choose from: {list(MODELS.keys())}"
        )

    client = boto3.client(
        "bedrock-runtime",
        region_name=region,
        config=BotoConfig(read_timeout=300, retries={"max_attempts": 0}),
    )

    messages = [
        {
            "role": "user",
            "content": [{"text": build_redaction_prompt(text)}],
        }
    ]

    last_exception: Exception | None = None
    for attempt in range(MAX_RETRIES + 1):
        try:
            response = client.converse(
                modelId=model_id,
                system=[{"text": SYSTEM_PROMPT}],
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
                    "Transient error [%s] on attempt %d, retrying in %ds...",
                    code, attempt + 1, delay,
                )
                time.sleep(delay)
                last_exception = e
                continue
            msg = e.response["Error"]["Message"]
            raise RuntimeError(f"Bedrock API error [{code}]: {msg}") from e
        except NoCredentialsError:
            raise RuntimeError(
                "AWS credentials not found. Configure via environment variables, "
                "~/.aws/credentials, or an IAM role."
            )
        except (ReadTimeoutError, BotoConnectionError) as e:
            if attempt < MAX_RETRIES:
                delay = RETRY_DELAYS[attempt]
                logger.warning(
                    "Connection error on attempt %d, retrying in %ds: %s",
                    attempt + 1, delay, e,
                )
                time.sleep(delay)
                last_exception = e
                continue
            raise RuntimeError(
                f"Connection failed after {MAX_RETRIES} retries: {e}"
            ) from e
    else:
        raise RuntimeError(
            f"Bedrock API call failed after {MAX_RETRIES} retries: {last_exception}"
        ) from last_exception

    stop_reason = response.get("stopReason", "unknown")
    if stop_reason == "max_tokens":
        raise RuntimeError(
            "Model output was truncated (stopReason='max_tokens'). "
            "The input text may be too long for a single API call. "
            "Consider using a smaller --chunk-size or increasing --max-tokens."
        )
    if stop_reason not in ("end_turn", "stop_sequence"):
        logger.warning("Unexpected stopReason from model: %s", stop_reason)

    output = response["output"]["message"]["content"]
    return "".join(block["text"] for block in output if "text" in block)
