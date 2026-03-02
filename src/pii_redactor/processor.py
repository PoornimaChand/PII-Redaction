"""Orchestration: language detection, routing, chunking, and output assembly."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import boto3
from botocore.config import Config as BotoConfig

from .chunking import chunk_text
from .config import (
    DEFAULT_ENGINE,
    DEFAULT_GPT_OSS_ERROR_MODE,
    DEFAULT_GPT_OSS_MATCH_MODE,
    DEFAULT_GPT_OSS_MAX_TOKENS,
    DEFAULT_MODEL,
    ENGINES,
    GPT_OSS_ERROR_MODES,
    GPT_OSS_MATCH_MODES,
    GUARDRAIL_ID,
    GUARDRAIL_NAME,
    GUARDRAIL_VERSION,
    GUARDRAILS_ERROR_MODES,
    MODELS,
)
from .gpt_oss import redact_with_gpt_oss
from .guardrails import (
    redact_batch_with_guardrails,
    redact_with_guardrails,
    resolve_guardrail_config,
)
from .language import detect_language, normalize_language, use_guardrails
from .llm import redact_with_bedrock

logger = logging.getLogger("pii_redactor")


def process_file(
    input_path: Path,
    output_path: Path | None,
    model_key: str = DEFAULT_MODEL,
    region: str = "us-east-1",
    encoding: str = "utf-8",
    max_tokens: int = 16384,
    chunk_size: int = 3000,
    language: str | None = None,
    guardrails_error_mode: str = "fallback-llm",
    gpt_oss_error_mode: str = DEFAULT_GPT_OSS_ERROR_MODE,
    gpt_oss_max_tokens: int = DEFAULT_GPT_OSS_MAX_TOKENS,
    gpt_oss_match_mode: str = DEFAULT_GPT_OSS_MATCH_MODE,
    discover_guardrail_by_name: bool = False,
    guardrail_name: str = GUARDRAIL_NAME,
    guardrail_id: str | None = GUARDRAIL_ID,
    guardrail_version: str | None = GUARDRAIL_VERSION,
    engine: str = DEFAULT_ENGINE,
) -> None:
    """Read *input_path*, redact PII, and write to *output_path* (or stdout)."""
    if engine not in ENGINES:
        raise RuntimeError(
            f"Invalid engine '{engine}'. Choose from {list(ENGINES)}."
        )
    if gpt_oss_error_mode not in GPT_OSS_ERROR_MODES:
        raise RuntimeError(
            f"Invalid gpt_oss_error_mode '{gpt_oss_error_mode}'. "
            f"Choose from {sorted(GPT_OSS_ERROR_MODES)}."
        )
    if gpt_oss_match_mode not in GPT_OSS_MATCH_MODES:
        raise RuntimeError(
            f"Invalid gpt_oss_match_mode '{gpt_oss_match_mode}'. "
            f"Choose from {sorted(GPT_OSS_MATCH_MODES)}."
        )

    if not input_path.exists():
        logger.error("File not found: %s", input_path)
        sys.exit(1)

    try:
        text = input_path.read_text(encoding=encoding)
    except UnicodeDecodeError as e:
        logger.error(
            "Failed to read %s with encoding '%s': %s. "
            "Try specifying a different encoding with --encoding.",
            input_path, encoding, e,
        )
        sys.exit(1)

    if not text.strip():
        logger.warning("Input file is empty.")
        return

    # --- Create shared boto3 client ---
    bedrock_client = boto3.client(
        "bedrock-runtime",
        region_name=region,
        config=BotoConfig(read_timeout=300, retries={"max_attempts": 0}),
    )

    # --- GPT OSS engine path ---
    if engine == "gpt-oss":
        logger.info("Engine   : GPT OSS Safeguard")
        logger.debug("Region   : %s", region)
        logger.debug("GPT OSS max tokens: %d", gpt_oss_max_tokens)
        logger.debug("GPT OSS error mode: %s", gpt_oss_error_mode)
        logger.debug("GPT OSS match mode: %s", gpt_oss_match_mode)
        logger.debug("Input    : %s (%d chars)", input_path, len(text))

        if chunk_size > 0:
            chunks = chunk_text(text, max_chunk_chars=chunk_size)
        else:
            chunks = [text]
        logger.debug("Split input into %d chunk(s)", len(chunks))

        logger.info("Redacting PII...")
        redacted_chunks: list[str] = []
        gpt_oss_audit = {
            "entities_returned": 0,
            "entities_valid": 0,
            "entities_dropped_invalid_span": 0,
            "chunks_fallback_llm": 0,
        }
        for i, chunk in enumerate(chunks, 1):
            if len(chunks) > 1:
                logger.info("Processing chunk %d/%d (%d chars)...", i, len(chunks), len(chunk))
            try:
                redacted_chunk, chunk_stats = redact_with_gpt_oss(
                    chunk,
                    client=bedrock_client,
                    region=region,
                    max_tokens=gpt_oss_max_tokens,
                    match_mode=gpt_oss_match_mode,
                    include_stats=True,
                )
                gpt_oss_audit["entities_returned"] += chunk_stats["entities_returned"]
                gpt_oss_audit["entities_valid"] += chunk_stats["entities_valid"]
                gpt_oss_audit["entities_dropped_invalid_span"] += chunk_stats[
                    "entities_dropped_invalid_span"
                ]
            except RuntimeError as e:
                if gpt_oss_error_mode == "fallback-llm":
                    logger.warning(
                        "GPT OSS failed for chunk %d/%d (%s). Falling back to LLM.",
                        i, len(chunks), e,
                    )
                    gpt_oss_audit["chunks_fallback_llm"] += 1
                    redacted_chunk = redact_with_bedrock(
                        chunk,
                        model_key=model_key,
                        region=region,
                        max_tokens=max_tokens,
                    )
                else:
                    raise
            redacted_chunks.append(redacted_chunk)

        redacted = "\n\n".join(redacted_chunks)
        logger.debug(
            "GPT OSS audit: entities_returned=%d entities_valid=%d "
            "entities_dropped_invalid_span=%d chunks_fallback_llm=%d",
            gpt_oss_audit["entities_returned"],
            gpt_oss_audit["entities_valid"],
            gpt_oss_audit["entities_dropped_invalid_span"],
            gpt_oss_audit["chunks_fallback_llm"],
        )
        logger.info("Redaction complete.")

        _write_output(output_path, redacted, encoding, text)
        return

    # --- Guardrails engine path ---
    if guardrails_error_mode not in GUARDRAILS_ERROR_MODES:
        raise RuntimeError(
            f"Invalid guardrails_error_mode '{guardrails_error_mode}'. "
            f"Choose from {sorted(GUARDRAILS_ERROR_MODES)}."
        )

    # Language detection / override
    if language:
        lang = normalize_language(language)
        logger.debug("Language (override): %s", lang)
    else:
        lang = detect_language(text)
        logger.debug("Language (detected): %s", lang)

    use_gr = use_guardrails(lang)
    resolved_guardrail_id: str | None = None
    resolved_guardrail_version = guardrail_version
    if use_gr:
        try:
            resolved_guardrail_id, resolved_guardrail_version = resolve_guardrail_config(
                region=region,
                guardrail_id=guardrail_id,
                guardrail_version=guardrail_version,
                discover_by_name=discover_guardrail_by_name,
                guardrail_name=guardrail_name,
            )
        except RuntimeError as e:
            if guardrails_error_mode == "fallback-llm":
                logger.warning(
                    "Guardrails is unavailable (%s). Falling back to LLM for all chunks.",
                    e,
                )
                use_gr = False
            else:
                raise

    engine_label = "Guardrails" if use_gr else "LLM"
    logger.info("Engine   : %s (language=%s)", engine_label, lang)
    logger.debug("Model    : %s", MODELS.get(model_key, model_key))
    logger.debug("Region   : %s", region)
    if use_gr:
        logger.debug(
            "Guardrail: %s (version=%s)",
            resolved_guardrail_id,
            resolved_guardrail_version,
        )
    logger.debug("Input    : %s (%d chars)", input_path, len(text))

    # Chunking
    if chunk_size > 0:
        chunks = chunk_text(text, max_chunk_chars=chunk_size)
    else:
        chunks = [text]
    logger.debug("Split input into %d chunk(s)", len(chunks))

    # Redaction
    logger.info("Redacting PII...")
    if use_gr:
        try:
            redacted_chunks = redact_batch_with_guardrails(
                chunks,
                region=region,
                guardrail_id=resolved_guardrail_id,
                guardrail_version=resolved_guardrail_version,
                client=bedrock_client,
            )
            if len(redacted_chunks) != len(chunks):
                raise RuntimeError(
                    "Guardrails batch response did not preserve chunk count."
                )
        except RuntimeError as e:
            if guardrails_error_mode == "fallback-llm":
                logger.warning(
                    "Guardrails batch failed (%s). Retrying per chunk.",
                    e,
                )
                redacted_chunks = []
                for i, chunk in enumerate(chunks, 1):
                    try:
                        redacted_chunks.append(
                            redact_with_guardrails(
                                chunk,
                                region=region,
                                guardrail_id=resolved_guardrail_id,
                                guardrail_version=resolved_guardrail_version,
                                client=bedrock_client,
                            )
                        )
                    except RuntimeError as chunk_error:
                        logger.warning(
                            "Guardrails failed for chunk %d/%d (%s). Falling back to LLM.",
                            i, len(chunks), chunk_error,
                        )
                        redacted_chunks.append(
                            redact_with_bedrock(
                                chunk,
                                model_key=model_key,
                                region=region,
                                max_tokens=max_tokens,
                            )
                        )
            else:
                raise
    else:
        redacted_chunks = [
            redact_with_bedrock(
                chunk, model_key=model_key, region=region, max_tokens=max_tokens,
            )
            for chunk in chunks
        ]

    redacted = "\n\n".join(redacted_chunks)
    logger.info("Redaction complete.")

    _write_output(output_path, redacted, encoding, text)


def _write_output(
    output_path: Path | None,
    redacted: str,
    encoding: str,
    original_text: str,
) -> None:
    """Write redacted text to file or stdout and log stats."""
    if output_path:
        output_path.write_text(redacted, encoding=encoding)
        logger.info("Redacted text saved to: %s", output_path)
    else:
        print("\n--- Redacted Output ---\n")
        print(redacted)
        print("\n--- End of Output ---")

    original_words = len(original_text.split())
    redacted_words = len(redacted.split())
    logger.debug("Stats: %d words in -> %d words out", original_words, redacted_words)
