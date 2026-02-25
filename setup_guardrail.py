#!/usr/bin/env python3
"""Create or update the Bedrock Guardrail required by the PII Redaction Tool.

Run once per AWS account / region:

    python setup_guardrail.py
    python setup_guardrail.py --region us-west-2
    python setup_guardrail.py --update          # update existing guardrail config

The script is idempotent — if a guardrail named 'pii-redaction-multilingual'
already exists it will print the existing ID.  Pass ``--update`` to push
configuration changes (PII entities, regex patterns) to an existing guardrail
and publish a new version.
"""

from __future__ import annotations

import argparse
import json
import sys

import boto3
from botocore.exceptions import ClientError, NoCredentialsError

GUARDRAIL_NAME = "pii-redaction-multilingual"
GUARDRAIL_DESCRIPTION = (
    "Multilingual PII redaction guardrail — "
    "31 built-in PII types + 6 country-specific regex patterns."
)

# All 31 built-in PII entity types supported by Bedrock Guardrails.
PII_ENTITIES = [
    "NAME",
    "EMAIL",
    "PHONE",
    "ADDRESS",
    "IP_ADDRESS",
    "URL",
    "USERNAME",
    "PASSWORD",
    "PIN",
    "AGE",
    "US_SOCIAL_SECURITY_NUMBER",
    "US_PASSPORT_NUMBER",
    "US_BANK_ACCOUNT_NUMBER",
    "US_BANK_ROUTING_NUMBER",
    "US_INDIVIDUAL_TAX_IDENTIFICATION_NUMBER",
    "CREDIT_DEBIT_CARD_NUMBER",
    "CREDIT_DEBIT_CARD_CVV",
    "CREDIT_DEBIT_CARD_EXPIRY",
    "DRIVER_ID",
    "INTERNATIONAL_BANK_ACCOUNT_NUMBER",
    "SWIFT_CODE",
    "MAC_ADDRESS",
    "LICENSE_PLATE",
    "VEHICLE_IDENTIFICATION_NUMBER",
    "AWS_ACCESS_KEY",
    "AWS_SECRET_KEY",
    "UK_NATIONAL_INSURANCE_NUMBER",
    "UK_NATIONAL_HEALTH_SERVICE_NUMBER",
    "UK_UNIQUE_TAXPAYER_REFERENCE_NUMBER",
    "CA_SOCIAL_INSURANCE_NUMBER",
    "CA_HEALTH_NUMBER",
]

# Country-specific PII detected via custom regex patterns.
CUSTOM_REGEXES = [
    {
        "name": "CHINESE_ID",
        "description": "Chinese national ID number (18 digits, last may be X)",
        "pattern": r"\b[1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx]\b",
        "action": "ANONYMIZE",
    },
    {
        "name": "KOREAN_RRN",
        "description": "Korean Resident Registration Number (6-7 digit format)",
        "pattern": r"\b\d{6}-[1-4]\d{6}\b",
        "action": "ANONYMIZE",
    },
    {
        "name": "CODICE_FISCALE",
        "description": "Italian Codice Fiscale (tax code)",
        "pattern": r"\b[A-Z]{6}\d{2}[A-EHLMPR-T]\d{2}[A-Z]\d{3}[A-Z]\b",
        "action": "ANONYMIZE",
    },
    {
        "name": "DUTCH_BSN",
        "description": "Dutch Burgerservicenummer (citizen service number) with context guard",
        "pattern": r"(?i)\b(?:bsn|burgerservicenummer)\s*[:#-]?\s*[1-9]\d{8}\b",
        "action": "ANONYMIZE",
    },
    {
        "name": "BRAZILIAN_CPF",
        "description": "Brazilian CPF number",
        "pattern": r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b",
        "action": "ANONYMIZE",
    },
    {
        "name": "SPANISH_DNI",
        "description": "Spanish DNI or NIE number",
        "pattern": r"(?i)\b(?:\d{8}[A-HJ-NP-TV-Z]|[XYZ]\d{7}[A-HJ-NP-TV-Z])\b",
        "action": "ANONYMIZE",
    },
]


def _sensitive_info_policy() -> dict:
    """Return the sensitiveInformationPolicyConfig for create/update calls."""
    return {
        "piiEntitiesConfig": [
            {"type": t, "action": "ANONYMIZE"} for t in PII_ENTITIES
        ],
        "regexesConfig": CUSTOM_REGEXES,
    }


def find_existing_guardrail(client: boto3.client) -> dict | None:
    """Return the existing guardrail matching GUARDRAIL_NAME, or None."""
    paginator = client.get_paginator("list_guardrails")
    for page in paginator.paginate():
        for gr in page.get("guardrails", []):
            if gr["name"] == GUARDRAIL_NAME:
                return gr
    return None


def _update_guardrail(client: boto3.client, guardrail_id: str) -> str:
    """Update an existing guardrail's configuration and publish a new version.

    Returns the new published version string.
    """
    print(f"Updating guardrail '{GUARDRAIL_NAME}' ({guardrail_id})...")
    try:
        client.update_guardrail(
            guardrailIdentifier=guardrail_id,
            name=GUARDRAIL_NAME,
            description=GUARDRAIL_DESCRIPTION,
            blockedInputMessaging="PII detected and redacted.",
            blockedOutputsMessaging="PII detected and redacted.",
            sensitiveInformationPolicyConfig=_sensitive_info_policy(),
        )
    except ClientError as e:
        code = e.response["Error"]["Code"]
        msg = e.response["Error"]["Message"]
        print(f"ERROR: Failed to update guardrail [{code}]: {msg}", file=sys.stderr)
        sys.exit(1)

    print("Update applied to DRAFT. Publishing new version...")
    try:
        pub = client.create_guardrail_version(
            guardrailIdentifier=guardrail_id,
            description=f"Updated: 31 PII types + 6 country-specific regex patterns (hardened)",
        )
        ver = pub["version"]
    except ClientError as e:
        code = e.response["Error"]["Code"]
        msg = e.response["Error"]["Message"]
        print(f"ERROR: Failed to publish guardrail [{code}]: {msg}", file=sys.stderr)
        sys.exit(1)

    print(f"Published version: {ver}")
    return ver


def create_or_update_guardrail(region: str, update: bool = False) -> tuple[str, str]:
    """Create, update, or return existing PII redaction guardrail.

    Returns (guardrail_id, version).
    """
    try:
        client = boto3.client("bedrock", region_name=region)
    except NoCredentialsError:
        print(
            "ERROR: AWS credentials not found.\n"
            "Configure via environment variables, ~/.aws/credentials, or an IAM role.",
            file=sys.stderr,
        )
        sys.exit(1)

    # --- Check for existing guardrail ---
    existing = find_existing_guardrail(client)
    if existing:
        gid = existing["id"]
        ver = existing["version"]

        if update:
            ver = _update_guardrail(client, gid)
            return gid, ver

        print(
            f"Guardrail '{GUARDRAIL_NAME}' already exists (id={gid}, version={ver}).\n"
            f"Pass --update to push configuration changes and publish a new version."
        )
        return gid, ver

    # --- Create ---
    print(f"Creating guardrail '{GUARDRAIL_NAME}' in {region}...")
    try:
        response = client.create_guardrail(
            name=GUARDRAIL_NAME,
            description=GUARDRAIL_DESCRIPTION,
            blockedInputMessaging="PII detected and redacted.",
            blockedOutputsMessaging="PII detected and redacted.",
            sensitiveInformationPolicyConfig=_sensitive_info_policy(),
        )
    except ClientError as e:
        code = e.response["Error"]["Code"]
        msg = e.response["Error"]["Message"]
        print(f"ERROR: Failed to create guardrail [{code}]: {msg}", file=sys.stderr)
        sys.exit(1)

    gid = response["guardrailId"]
    print(f"Created guardrail: {gid}")

    # --- Publish ---
    print("Publishing version 1...")
    try:
        pub = client.create_guardrail_version(
            guardrailIdentifier=gid,
            description="v1: All 31 PII types + 6 country-specific regex patterns",
        )
        ver = pub["version"]
    except ClientError as e:
        code = e.response["Error"]["Code"]
        msg = e.response["Error"]["Message"]
        print(f"ERROR: Failed to publish guardrail [{code}]: {msg}", file=sys.stderr)
        sys.exit(1)

    print(f"Published version: {ver}")
    return gid, ver


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Create or update the Bedrock Guardrail for the PII Redaction Tool.",
    )
    parser.add_argument(
        "--region",
        default="us-east-1",
        help="AWS region for Bedrock (default: us-east-1)",
    )
    parser.add_argument(
        "--update",
        action="store_true",
        help="Update an existing guardrail's PII entities and regex patterns, "
             "then publish a new version.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output guardrail details as JSON (for scripting)",
    )
    args = parser.parse_args()

    gid, ver = create_or_update_guardrail(args.region, update=args.update)

    if args.json:
        print(json.dumps({"guardrailId": gid, "version": ver, "region": args.region}))
    else:
        print()
        print("=" * 60)
        print("  Guardrail ready!")
        print(f"  ID:      {gid}")
        print(f"  Version: {ver}")
        print(f"  Region:  {args.region}")
        print("=" * 60)
        print()
        print("Add to your environment:")
        print(f'  export PII_GUARDRAIL_ID="{gid}"')
        print(f'  export PII_GUARDRAIL_VERSION="{ver}"')
        print()
        print("Then run the tool:")
        print("  python pii_redactor.py sample_input.txt -o redacted.txt")


if __name__ == "__main__":
    main()
