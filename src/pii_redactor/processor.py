"""Orchestration: language detection, routing, chunking, and output assembly."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from .chunking import chunk_text
from .config import (
    DEFAULT_MODEL,
    GUARDRAIL_ID,
    GUARDRAIL_NAME,
    GUARDRAIL_VERSION,
    GUARDRAILS_ERROR_MODES,
    MODELS,
)
from .guardrails import redact_with_guardrails, resolve_guardrail_config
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
    discover_guardrail_by_name: bool = False,
    guardrail_name: str = GUARDRAIL_NAME,
    guardrail_id: str | None = GUARDRAIL_ID,
    guardrail_version: str = GUARDRAIL_VERSION,
) -> None:
    """Read *input_path*, redact PII, and write to *output_path* (or stdout)."""
    if guardrails_error_mode not in GUARDRAILS_ERROR_MODES:
        raise RuntimeError(
            f"Invalid guardrails_error_mode '{guardrails_error_mode}'. "
            f"Choose from {sorted(GUARDRAILS_ERROR_MODES)}."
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

    # --- Language detection / override ---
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

    engine = "Guardrails" if use_gr else "LLM"
    logger.info("Engine   : %s (language=%s)", engine, lang)
    logger.debug("Model    : %s", MODELS.get(model_key, model_key))
    logger.debug("Region   : %s", region)
    if use_gr:
        logger.debug(
            "Guardrail: %s (version=%s)",
            resolved_guardrail_id,
            resolved_guardrail_version,
        )
    logger.debug("Input    : %s (%d chars)", input_path, len(text))

    # --- Chunking ---
    if chunk_size > 0:
        chunks = chunk_text(text, max_chunk_chars=chunk_size)
    else:
        chunks = [text]
    logger.debug("Split input into %d chunk(s)", len(chunks))

    # --- Redaction ---
    logger.info("Redacting PII...")
    redacted_chunks: list[str] = []
    for i, chunk in enumerate(chunks, 1):
        if len(chunks) > 1:
            logger.info("Processing chunk %d/%d (%d chars)...", i, len(chunks), len(chunk))

        if use_gr:
            try:
                redacted_chunks.append(
                    redact_with_guardrails(
                        chunk,
                        region=region,
                        guardrail_id=resolved_guardrail_id,
                        guardrail_version=resolved_guardrail_version,
                    )
                )
            except RuntimeError as e:
                if guardrails_error_mode == "fallback-llm":
                    logger.warning(
                        "Guardrails failed for chunk %d/%d (%s). Falling back to LLM.",
                        i, len(chunks), e,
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
            redacted_chunks.append(
                redact_with_bedrock(
                    chunk, model_key=model_key, region=region, max_tokens=max_tokens,
                )
            )

    redacted = "\n\n".join(redacted_chunks)
    logger.info("Redaction complete.")

    # --- Output ---
    if output_path:
        output_path.write_text(redacted, encoding=encoding)
        logger.info("Redacted text saved to: %s", output_path)
    else:
        print("\n--- Redacted Output ---\n")
        print(redacted)
        print("\n--- End of Output ---")

    original_words = len(text.split())
    redacted_words = len(redacted.split())
    logger.debug("Stats: %d words in -> %d words out", original_words, redacted_words)
