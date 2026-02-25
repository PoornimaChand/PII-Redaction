#!/usr/bin/env python3
"""
PII Redaction Tool using AWS Bedrock Kimi K2 model.

Reads a text file, identifies PII content via Kimi K2, and outputs a redacted version.
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

import boto3
from botocore.config import Config as BotoConfig
from botocore.exceptions import (
    ClientError,
    ConnectionError as BotoConnectionError,
    NoCredentialsError,
    ReadTimeoutError,
)

logger = logging.getLogger("pii_redactor")


# Available Kimi K2 models on AWS Bedrock
KIMI_MODELS = {
    "kimi-k2-thinking": "moonshot.kimi-k2-thinking",
    "kimi-k2.5": "moonshotai.kimi-k2.5",
}

DEFAULT_MODEL = "kimi-k2-thinking"

# Single source of truth: maps PII category description to its redaction tag.
PII_REDACTION_MAP: dict[str, str] = {
    "full names": "[NAME]",
    "email addresses": "[EMAIL]",
    "phone numbers": "[PHONE]",
    "social security numbers (SSN)": "[SSN]",
    "credit card numbers": "[CREDIT_CARD]",
    "bank account numbers": "[BANK_ACCOUNT]",
    "physical addresses (street, city, state, zip)": "[ADDRESS]",
    "dates of birth": "[DOB]",
    "passport numbers": "[PASSPORT]",
    "driver's license numbers": "[DRIVERS_LICENSE]",
    "IP addresses": "[IP_ADDRESS]",
    "URLs containing personal info": "[PERSONAL_URL]",
    "medical record numbers": "[MEDICAL_RECORD]",
    "usernames and passwords": "[CREDENTIAL]",
}


def _build_system_prompt() -> str:
    """Generate the system prompt from PII_REDACTION_MAP."""
    mapping_lines = "\n".join(
        f"   - {category} \u2192 {tag}"
        for category, tag in PII_REDACTION_MAP.items()
    )
    return (
        "You are a PII (Personally Identifiable Information) redaction expert.\n"
        "Your job is to identify and redact sensitive personal information from text.\n"
        "\n"
        "Rules:\n"
        "1. Replace each PII instance with a descriptive placeholder in square brackets, e.g.:\n"
        f"{mapping_lines}\n"
        "2. Preserve all non-PII text exactly as-is, including formatting, punctuation, and spacing.\n"
        "3. Return ONLY the redacted text \u2014 no explanations, no preamble, no JSON wrapper.\n"
        "4. If no PII is found, return the original text unchanged."
    )


SYSTEM_PROMPT = _build_system_prompt()

# Retry configuration for transient API errors
_RETRYABLE_ERROR_CODES = frozenset({
    "ThrottlingException",
    "TooManyRequestsException",
    "ServiceUnavailableException",
    "InternalServerException",
    "ModelTimeoutException",
})
_MAX_RETRIES = 3
_RETRY_DELAYS = (1, 2, 4)  # seconds — exponential backoff


def chunk_text(text: str, max_chunk_chars: int = 3000) -> list[str]:
    """Split text into chunks on paragraph boundaries.

    Paragraphs are delimited by double newlines. If a single paragraph exceeds
    max_chunk_chars it is included as its own chunk (never split mid-paragraph).
    """
    paragraphs = text.split("\n\n")
    chunks: list[str] = []
    current_chunk: list[str] = []
    current_len = 0

    for para in paragraphs:
        para_len = len(para)
        separator_len = 2 if current_chunk else 0

        if current_len + separator_len + para_len > max_chunk_chars and current_chunk:
            chunks.append("\n\n".join(current_chunk))
            current_chunk = [para]
            current_len = para_len
        else:
            current_chunk.append(para)
            current_len += separator_len + para_len

    if current_chunk:
        chunks.append("\n\n".join(current_chunk))

    return chunks


def build_redaction_prompt(text: str) -> str:
    categories = "\n".join(f"  - {c}" for c in PII_REDACTION_MAP)
    return (
        f"Redact all PII from the following text. "
        f"PII categories to redact include:\n{categories}\n\n"
        f"Text to redact:\n\n{text}"
    )


def redact_with_bedrock(
    text: str,
    model_key: str = DEFAULT_MODEL,
    region: str = "us-east-1",
    max_tokens: int = 16384,
) -> str:
    model_id = KIMI_MODELS.get(model_key)
    if not model_id:
        raise ValueError(
            f"Unknown model '{model_key}'. Choose from: {list(KIMI_MODELS.keys())}"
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

    # Retry loop with exponential backoff for transient errors
    last_exception: Exception | None = None
    for attempt in range(_MAX_RETRIES + 1):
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
            break  # success
        except ClientError as e:
            code = e.response["Error"]["Code"]
            if code in _RETRYABLE_ERROR_CODES and attempt < _MAX_RETRIES:
                delay = _RETRY_DELAYS[attempt]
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
            if attempt < _MAX_RETRIES:
                delay = _RETRY_DELAYS[attempt]
                logger.warning(
                    "Connection error on attempt %d, retrying in %ds: %s",
                    attempt + 1, delay, e,
                )
                time.sleep(delay)
                last_exception = e
                continue
            raise RuntimeError(
                f"Connection failed after {_MAX_RETRIES} retries: {e}"
            ) from e
    else:
        # All retries exhausted without success
        raise RuntimeError(
            f"Bedrock API call failed after {_MAX_RETRIES} retries: {last_exception}"
        ) from last_exception

    # Check whether the model output was truncated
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


def process_file(
    input_path: Path,
    output_path: Path | None,
    model_key: str,
    region: str,
    encoding: str = "utf-8",
    max_tokens: int = 16384,
    chunk_size: int = 3000,
) -> None:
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

    logger.debug("Model    : %s", KIMI_MODELS[model_key])
    logger.debug("Region   : %s", region)
    logger.debug("Input    : %s (%d chars)", input_path, len(text))

    if chunk_size > 0:
        chunks = chunk_text(text, max_chunk_chars=chunk_size)
    else:
        chunks = [text]
    logger.debug("Split input into %d chunk(s)", len(chunks))

    logger.info("Redacting PII...")
    redacted_chunks: list[str] = []
    for i, chunk in enumerate(chunks, 1):
        if len(chunks) > 1:
            logger.info("Processing chunk %d/%d (%d chars)...", i, len(chunks), len(chunk))
        redacted_chunks.append(
            redact_with_bedrock(chunk, model_key=model_key, region=region, max_tokens=max_tokens)
        )

    redacted = "\n\n".join(redacted_chunks)
    logger.info("Redaction complete.")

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


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Redact PII from a text file using AWS Bedrock Kimi K2.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python pii_redactor.py sample_input.txt
  python pii_redactor.py sample_input.txt -o redacted.txt
  python pii_redactor.py sample_input.txt --model kimi-k2.5 --region us-west-2
  python pii_redactor.py sample_input.txt -o redacted.txt --verbose
        """,
    )
    parser.add_argument("input_file", help="Path to the input file containing PII")
    parser.add_argument(
        "-o", "--output",
        help="Path to save the redacted output (default: print to stdout)",
    )
    parser.add_argument(
        "--model",
        choices=list(KIMI_MODELS.keys()),
        default=DEFAULT_MODEL,
        help=f"Kimi K2 model to use (default: {DEFAULT_MODEL})",
    )
    parser.add_argument(
        "--region",
        default="us-east-1",
        help="AWS region for Bedrock (default: us-east-1)",
    )
    parser.add_argument(
        "--max-tokens",
        type=int,
        default=16384,
        help="Maximum output tokens per API call (default: 16384)",
    )
    parser.add_argument(
        "--chunk-size",
        type=int,
        default=3000,
        help="Maximum characters per chunk for large files (default: 3000). "
             "Set to 0 to disable chunking.",
    )
    parser.add_argument(
        "--encoding",
        default="utf-8",
        help="Character encoding of the input file (default: utf-8)",
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Print additional processing details",
    )

    args = parser.parse_args()

    logging.basicConfig(
        format="%(levelname)s: %(message)s",
        level=logging.DEBUG if args.verbose else logging.INFO,
    )

    input_path = Path(args.input_file)
    output_path = Path(args.output) if args.output else None

    try:
        process_file(
            input_path=input_path,
            output_path=output_path,
            model_key=args.model,
            region=args.region,
            encoding=args.encoding,
            max_tokens=args.max_tokens,
            chunk_size=args.chunk_size,
        )
    except RuntimeError as e:
        logger.error("%s", e)
        sys.exit(1)
    except KeyboardInterrupt:
        logger.info("Aborted.")
        sys.exit(130)


if __name__ == "__main__":
    main()
