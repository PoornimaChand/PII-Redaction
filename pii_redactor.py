#!/usr/bin/env python3
"""
PII Redaction Tool using AWS Bedrock Kimi K2 model.

Reads a text file, identifies PII content via Kimi K2, and outputs a redacted version.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import boto3
from botocore.exceptions import ClientError, NoCredentialsError


# Available Kimi K2 models on AWS Bedrock
KIMI_MODELS = {
    "kimi-k2-thinking": "moonshot.kimi-k2-thinking",
    "kimi-k2.5": "moonshotai.kimi-k2.5",
}

DEFAULT_MODEL = "kimi-k2-thinking"

# PII categories to detect and redact
PII_CATEGORIES = [
    "full names",
    "email addresses",
    "phone numbers",
    "social security numbers (SSN)",
    "credit card numbers",
    "bank account numbers",
    "physical addresses (street, city, state, zip)",
    "dates of birth",
    "passport numbers",
    "driver's license numbers",
    "IP addresses",
    "URLs containing personal info",
    "medical record numbers",
    "usernames and passwords",
]

SYSTEM_PROMPT = """You are a PII (Personally Identifiable Information) redaction expert.
Your job is to identify and redact sensitive personal information from text.

Rules:
1. Replace each PII instance with a descriptive placeholder in square brackets, e.g.:
   - Full names → [NAME]
   - Email addresses → [EMAIL]
   - Phone numbers → [PHONE]
   - Social Security Numbers → [SSN]
   - Credit card numbers → [CREDIT_CARD]
   - Bank account numbers → [BANK_ACCOUNT]
   - Physical addresses → [ADDRESS]
   - Dates of birth → [DOB]
   - Passport numbers → [PASSPORT]
   - Driver's license numbers → [DRIVERS_LICENSE]
   - IP addresses → [IP_ADDRESS]
   - Medical record numbers → [MEDICAL_RECORD]
   - Passwords/credentials → [CREDENTIAL]
2. Preserve all non-PII text exactly as-is, including formatting, punctuation, and spacing.
3. Return ONLY the redacted text — no explanations, no preamble, no JSON wrapper.
4. If no PII is found, return the original text unchanged."""


def build_redaction_prompt(text: str) -> str:
    categories = "\n".join(f"  - {c}" for c in PII_CATEGORIES)
    return (
        f"Redact all PII from the following text. "
        f"PII categories to redact include:\n{categories}\n\n"
        f"Text to redact:\n\n{text}"
    )


def redact_with_bedrock(
    text: str,
    model_key: str = DEFAULT_MODEL,
    region: str = "us-east-1",
) -> str:
    model_id = KIMI_MODELS.get(model_key)
    if not model_id:
        raise ValueError(
            f"Unknown model '{model_key}'. Choose from: {list(KIMI_MODELS.keys())}"
        )

    client = boto3.client("bedrock-runtime", region_name=region)

    messages = [
        {
            "role": "user",
            "content": [{"text": build_redaction_prompt(text)}],
        }
    ]

    try:
        response = client.converse(
            modelId=model_id,
            system=[{"text": SYSTEM_PROMPT}],
            messages=messages,
            inferenceConfig={
                "maxTokens": 8192,
                "temperature": 0.0,  # Deterministic for consistent redaction
            },
        )
    except ClientError as e:
        code = e.response["Error"]["Code"]
        msg = e.response["Error"]["Message"]
        raise RuntimeError(f"Bedrock API error [{code}]: {msg}") from e
    except NoCredentialsError:
        raise RuntimeError(
            "AWS credentials not found. Configure via environment variables, "
            "~/.aws/credentials, or an IAM role."
        )

    output = response["output"]["message"]["content"]
    return "".join(block["text"] for block in output if "text" in block)


def process_file(
    input_path: Path,
    output_path: Path | None,
    model_key: str,
    region: str,
    verbose: bool,
) -> None:
    if not input_path.exists():
        print(f"Error: File not found: {input_path}", file=sys.stderr)
        sys.exit(1)

    text = input_path.read_text(encoding="utf-8")

    if not text.strip():
        print("Warning: Input file is empty.", file=sys.stderr)
        return

    if verbose:
        print(f"Model    : {KIMI_MODELS[model_key]}")
        print(f"Region   : {region}")
        print(f"Input    : {input_path} ({len(text)} chars)")

    print("Redacting PII...", end=" ", flush=True)
    redacted = redact_with_bedrock(text, model_key=model_key, region=region)
    print("done.")

    if output_path:
        output_path.write_text(redacted, encoding="utf-8")
        print(f"Redacted text saved to: {output_path}")
    else:
        print("\n--- Redacted Output ---\n")
        print(redacted)
        print("\n--- End of Output ---")

    if verbose:
        original_words = len(text.split())
        redacted_words = len(redacted.split())
        print(f"\nStats: {original_words} words in → {redacted_words} words out")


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
        "--verbose", "-v",
        action="store_true",
        help="Print additional processing details",
    )

    args = parser.parse_args()

    input_path = Path(args.input_file)
    output_path = Path(args.output) if args.output else None

    try:
        process_file(
            input_path=input_path,
            output_path=output_path,
            model_key=args.model,
            region=args.region,
            verbose=args.verbose,
        )
    except RuntimeError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nAborted.", file=sys.stderr)
        sys.exit(130)


if __name__ == "__main__":
    main()
