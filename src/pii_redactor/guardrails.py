"""Bedrock Guardrails PII redaction engine — primary path for supported languages."""

from __future__ import annotations

import logging
import re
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
    GUARDRAIL_ID,
    GUARDRAIL_NAME,
    GUARDRAIL_VERSION,
    GUARDRAILS_TAG_MAP,
    MAX_RETRIES,
    RETRY_DELAYS,
    RETRYABLE_ERROR_CODES,
)

logger = logging.getLogger("pii_redactor")


def _remap_tags(text: str) -> str:
    """Replace Guardrails ``{TYPE}`` placeholders with our ``[TAG]`` format."""
    for guardrail_tag, our_tag in GUARDRAILS_TAG_MAP.items():
        text = text.replace(guardrail_tag, our_tag)
    # Catch any unmapped {TAGS} and convert to [UNKNOWN_PII]
    text = re.sub(r"\{([A-Z_]+)\}", r"[\1]", text)
    return text


def _format_guardrails_client_error(
    code: str,
    message: str,
    guardrail_id: str,
    guardrail_version: str,
) -> str:
    """Build a user-actionable error message for Guardrails failures."""
    if code in {"ValidationException", "ResourceNotFoundException"}:
        return (
            "Guardrails configuration error. Ensure the Guardrail exists in this region "
            "and the version is published "
            f"(guardrail_id={guardrail_id}, guardrail_version={guardrail_version}). "
            f"AWS message: {message}"
        )
    if code == "AccessDeniedException":
        return (
            "Access denied for Bedrock Guardrails API. Verify IAM permissions for "
            "`bedrock:ApplyGuardrail` and guardrail visibility in this account/region. "
            f"AWS message: {message}"
        )
    return f"Guardrails API error [{code}]: {message}"


def resolve_guardrail_config(
    region: str = "us-east-1",
    guardrail_id: str | None = GUARDRAIL_ID,
    guardrail_version: str = GUARDRAIL_VERSION,
    discover_by_name: bool = False,
    guardrail_name: str = GUARDRAIL_NAME,
) -> tuple[str, str]:
    """Resolve Guardrail ID/version from explicit config or discovery-by-name."""
    if guardrail_id:
        return guardrail_id, guardrail_version

    if not discover_by_name:
        raise RuntimeError(
            "Guardrail ID is not configured. Set `PII_GUARDRAIL_ID` (and optional "
            "`PII_GUARDRAIL_VERSION`) or pass `--discover-guardrail-by-name`."
        )

    try:
        client = boto3.client(
            "bedrock",
            region_name=region,
            config=BotoConfig(read_timeout=60, retries={"max_attempts": 0}),
        )
        paginator = client.get_paginator("list_guardrails")
        for page in paginator.paginate():
            for guardrail in page.get("guardrails", []):
                if guardrail.get("name") == guardrail_name:
                    discovered_id = guardrail.get("id")
                    if not discovered_id:
                        break
                    discovered_version = str(
                        guardrail_version or guardrail.get("version") or "DRAFT"
                    )
                    return discovered_id, discovered_version
    except NoCredentialsError:
        raise RuntimeError(
            "AWS credentials not found. Configure via environment variables, "
            "~/.aws/credentials, or an IAM role."
        )
    except ClientError as e:
        code = e.response["Error"]["Code"]
        msg = e.response["Error"]["Message"]
        raise RuntimeError(f"Failed to discover Guardrail [{code}]: {msg}") from e

    raise RuntimeError(
        f"Guardrail '{guardrail_name}' was not found in region '{region}'. "
        "Run setup_guardrail.py or set `PII_GUARDRAIL_ID` explicitly."
    )


def redact_with_guardrails(
    text: str,
    region: str = "us-east-1",
    guardrail_id: str | None = GUARDRAIL_ID,
    guardrail_version: str = GUARDRAIL_VERSION,
) -> str:
    """Redact PII from *text* using Amazon Bedrock Guardrails.

    Calls the ``ApplyGuardrail`` API with ``source='OUTPUT'`` to get
    anonymised text back.  Retries transient errors with exponential
    backoff (same pattern as the LLM path).
    """
    if not guardrail_id:
        raise RuntimeError(
            "Guardrail ID is missing. Set `PII_GUARDRAIL_ID` or enable "
            "`--discover-guardrail-by-name`."
        )

    client = boto3.client(
        "bedrock-runtime",
        region_name=region,
        config=BotoConfig(read_timeout=60, retries={"max_attempts": 0}),
    )

    last_exception: Exception | None = None
    for attempt in range(MAX_RETRIES + 1):
        try:
            response = client.apply_guardrail(
                guardrailIdentifier=guardrail_id,
                guardrailVersion=guardrail_version,
                source="OUTPUT",
                content=[{"text": {"text": text}}],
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
            raise RuntimeError(
                _format_guardrails_client_error(
                    code=code,
                    message=msg,
                    guardrail_id=guardrail_id,
                    guardrail_version=guardrail_version,
                )
            ) from e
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
            f"Guardrails API call failed after {MAX_RETRIES} retries: {last_exception}"
        ) from last_exception

    action = response.get("action", "NONE")
    if action == "GUARDRAIL_INTERVENED":
        outputs = response.get("outputs", [])
        if outputs:
            redacted = outputs[0].get("text", text)
            return _remap_tags(redacted)

    # No intervention means no PII detected — return original text.
    return text
