"""Command-line interface for the PII Redaction Tool."""

from __future__ import annotations

import argparse
import logging
import os
from pathlib import Path

from .config import (
    DEFAULT_ENGINE,
    DEFAULT_GPT_OSS_ERROR_MODE,
    DEFAULT_GPT_OSS_MATCH_MODE,
    DEFAULT_GPT_OSS_MAX_TOKENS,
    DEFAULT_MODEL,
    ENGINES,
    GPT_OSS_ERROR_MODES,
    GPT_OSS_MATCH_MODES,
    GUARDRAIL_NAME,
    GUARDRAILS_ERROR_MODES,
    MODELS,
    SUPPORTED_LANGUAGE_CODES,
)
from .language import normalize_language
from .processor import process_file

logger = logging.getLogger("pii_redactor")


def _parse_language(value: str) -> str:
    normalized = normalize_language(value)
    if normalized not in SUPPORTED_LANGUAGE_CODES:
        raise argparse.ArgumentTypeError(
            f"Unsupported language '{value}'. Choose from: {sorted(SUPPORTED_LANGUAGE_CODES)}."
        )
    return normalized


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Redact PII from a text file using GPT OSS Safeguard (default) or AWS Bedrock Guardrails.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Engines:
  gpt-oss      GPT OSS Safeguard 20B — classify + local replace (default).
               Works for all 8 languages. Requires only AWS credentials.
  guardrails   AWS Bedrock Guardrails — fast, deterministic, cheapest per-char.
               Requires guardrail provisioning (setup_guardrail.py).

Examples:
  pii-redactor sample_input.txt
  pii-redactor sample_input.txt --engine gpt-oss -o redacted.txt --verbose
  pii-redactor sample_input.txt --engine guardrails --discover-guardrail-by-name
  pii-redactor samples/sample_zh_tw.txt --language zh-hant
  pii-redactor samples/sample_es.txt -o redacted_es.txt
        """,
    )
    parser.add_argument("input_file", help="Path to the input file containing PII")
    parser.add_argument(
        "-o", "--output",
        help="Path to save the redacted output (default: print to stdout)",
    )
    parser.add_argument(
        "--engine",
        choices=list(ENGINES),
        default=os.environ.get("PII_ENGINE", DEFAULT_ENGINE),
        help=f"PII redaction engine (default: {DEFAULT_ENGINE}). "
             "Also configurable via PII_ENGINE env var.",
    )
    parser.add_argument(
        "--model",
        choices=list(MODELS.keys()),
        default=DEFAULT_MODEL,
        help=f"Model for LLM fallback in guardrails engine (default: {DEFAULT_MODEL})",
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
        help="Maximum output tokens per LLM API call (guardrails fallback only, default: 16384)",
    )
    parser.add_argument(
        "--gpt-oss-max-tokens",
        type=int,
        default=DEFAULT_GPT_OSS_MAX_TOKENS,
        help=f"Maximum output tokens for GPT OSS responses (default: {DEFAULT_GPT_OSS_MAX_TOKENS})",
    )
    parser.add_argument(
        "--gpt-oss-error-mode",
        choices=list(GPT_OSS_ERROR_MODES),
        default=DEFAULT_GPT_OSS_ERROR_MODE,
        help=f"Behavior when GPT OSS fails (default: {DEFAULT_GPT_OSS_ERROR_MODE}). "
             "Use 'fail' for strict fail-closed mode or 'fallback-llm' for continuity.",
    )
    parser.add_argument(
        "--gpt-oss-match-mode",
        choices=list(GPT_OSS_MATCH_MODES),
        default=DEFAULT_GPT_OSS_MATCH_MODE,
        help=f"GPT OSS replacement strategy (default: {DEFAULT_GPT_OSS_MATCH_MODE}). "
             "'span-only' enforces validated offsets; 'text-find' is compatibility mode.",
    )
    parser.add_argument(
        "--chunk-size",
        type=int,
        default=3000,
        help="Maximum characters per chunk (default: 3000). Set to 0 to disable chunking.",
    )
    parser.add_argument(
        "--encoding",
        default="utf-8",
        help="Character encoding of the input file (default: utf-8)",
    )
    parser.add_argument(
        "--language",
        default=None,
        type=_parse_language,
        choices=sorted(SUPPORTED_LANGUAGE_CODES),
        help="Input language code (canonical: en, zh-hans, zh-hant, ko, es, nl, it, pt-br). "
             "Common aliases (zh-cn, zh-tw, pt) are normalized automatically.",
    )
    parser.add_argument(
        "--guardrails-error-mode",
        choices=sorted(GUARDRAILS_ERROR_MODES),
        default="fallback-llm",
        help="Behavior when Guardrails fails (default: fallback-llm). "
             "Only applies to the guardrails engine.",
    )
    parser.add_argument(
        "--discover-guardrail-by-name",
        action="store_true",
        help="Discover guardrail ID at runtime using guardrail name. "
             "Only applies to the guardrails engine.",
    )
    parser.add_argument(
        "--guardrail-name",
        default=GUARDRAIL_NAME,
        help=f"Guardrail name for discovery (default: {GUARDRAIL_NAME}). "
             "Only applies to the guardrails engine.",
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
            language=args.language,
            guardrails_error_mode=args.guardrails_error_mode,
            gpt_oss_error_mode=args.gpt_oss_error_mode,
            gpt_oss_max_tokens=args.gpt_oss_max_tokens,
            gpt_oss_match_mode=args.gpt_oss_match_mode,
            discover_guardrail_by_name=args.discover_guardrail_by_name,
            guardrail_name=args.guardrail_name,
            engine=args.engine,
        )
    except RuntimeError as e:
        logger.error("%s", e)
        import sys
        sys.exit(1)
    except KeyboardInterrupt:
        logger.info("Aborted.")
        import sys
        sys.exit(130)
