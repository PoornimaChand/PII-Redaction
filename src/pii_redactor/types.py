"""PII entity types and tag mapping for the GPT OSS Safeguard engine."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

# Maps GPT OSS entity type names → our [TAG] output format.
GPT_OSS_TAG_MAP: dict[str, str] = {
    # Universal PII
    "NAME": "[NAME]",
    "PERSON": "[NAME]",
    "FULL_NAME": "[NAME]",
    "EMAIL": "[EMAIL]",
    "EMAIL_ADDRESS": "[EMAIL]",
    "PHONE": "[PHONE]",
    "PHONE_NUMBER": "[PHONE]",
    "SSN": "[SSN]",
    "SOCIAL_SECURITY_NUMBER": "[SSN]",
    "US_SOCIAL_SECURITY_NUMBER": "[SSN]",
    "CREDIT_CARD": "[CREDIT_CARD]",
    "CREDIT_CARD_NUMBER": "[CREDIT_CARD]",
    "BANK_ACCOUNT": "[BANK_ACCOUNT]",
    "BANK_ACCOUNT_NUMBER": "[BANK_ACCOUNT]",
    "ADDRESS": "[ADDRESS]",
    "PHYSICAL_ADDRESS": "[ADDRESS]",
    "DATE_OF_BIRTH": "[DOB]",
    "DOB": "[DOB]",
    "AGE": "[AGE]",
    "PASSPORT": "[PASSPORT]",
    "PASSPORT_NUMBER": "[PASSPORT]",
    "DRIVERS_LICENSE": "[DRIVERS_LICENSE]",
    "DRIVER_LICENSE": "[DRIVERS_LICENSE]",
    "DRIVER_LICENSE_NUMBER": "[DRIVERS_LICENSE]",
    "IP_ADDRESS": "[IP_ADDRESS]",
    "URL": "[PERSONAL_URL]",
    "PERSONAL_URL": "[PERSONAL_URL]",
    "MEDICAL_RECORD": "[MEDICAL_RECORD]",
    "MEDICAL_RECORD_NUMBER": "[MEDICAL_RECORD]",
    "CREDENTIAL": "[CREDENTIAL]",
    "USERNAME": "[CREDENTIAL]",
    "PASSWORD": "[CREDENTIAL]",
    # Country-specific PII
    "CHINESE_ID": "[CHINESE_ID]",
    "NATIONAL_ID": "[CHINESE_ID]",
    "KOREAN_RRN": "[KOREAN_RRN]",
    "RESIDENT_REGISTRATION_NUMBER": "[KOREAN_RRN]",
    "CODICE_FISCALE": "[CODICE_FISCALE]",
    "BSN": "[BSN]",
    "DUTCH_BSN": "[BSN]",
    "CPF": "[CPF]",
    "BRAZILIAN_CPF": "[CPF]",
    "DNI": "[DNI]",
    "NIE": "[DNI]",
    "SPANISH_DNI": "[DNI]",
}


@dataclass(frozen=True, slots=True)
class PiiEntity:
    """A single PII entity detected by GPT OSS Safeguard."""

    pii_type: str
    matched_text: str
    start: int | None = None
    end: int | None = None


ClassificationStatus = Literal[
    "ok",
    "no_pii",
    "truncated",
    "parse_error",
    "api_error",
    "empty_response",
]


@dataclass(frozen=True, slots=True)
class ClassificationResult:
    """Normalized output from GPT OSS classification."""

    status: ClassificationStatus
    entities: list[PiiEntity]
    raw_text: str = ""
    stop_reason: str | None = None
    error_message: str | None = None


def get_redaction_tag(pii_type: str) -> str:
    """Map a GPT OSS entity type name to our ``[TAG]`` format.

    Falls back to ``[{pii_type.upper()}]`` for unknown types so that
    no PII is silently passed through.
    """
    return GPT_OSS_TAG_MAP.get(pii_type.upper(), f"[{pii_type.upper()}]")
