"""Configuration constants for the PII Redaction Tool."""

from __future__ import annotations

import os

# ---------------------------------------------------------------------------
# Model registry
# ---------------------------------------------------------------------------
MODELS: dict[str, str] = {
    "kimi-k2-thinking": "moonshot.kimi-k2-thinking",
    "kimi-k2.5": "moonshotai.kimi-k2.5",
    "claude-sonnet": "us.anthropic.claude-sonnet-4-6-v1",
    "claude-haiku": "us.anthropic.claude-haiku-4-5-20251001-v1:0",
}

DEFAULT_MODEL = "kimi-k2-thinking"

# ---------------------------------------------------------------------------
# Engine selection
# ---------------------------------------------------------------------------
ENGINES = ("gpt-oss", "guardrails")
DEFAULT_ENGINE = "gpt-oss"

GPT_OSS_MODEL_ID = "openai.gpt-oss-safeguard-20b"
DEFAULT_GPT_OSS_MAX_TOKENS = 4096
GPT_OSS_ERROR_MODES = ("fail", "fallback-llm")
DEFAULT_GPT_OSS_ERROR_MODE = "fail"
GPT_OSS_MATCH_MODES = ("span-only", "text-find")
DEFAULT_GPT_OSS_MATCH_MODE = "span-only"

# ---------------------------------------------------------------------------
# Guardrails configuration
# ---------------------------------------------------------------------------
DEFAULT_GUARDRAIL_NAME = "pii-redaction-multilingual"
GUARDRAIL_NAME = os.environ.get("PII_GUARDRAIL_NAME", DEFAULT_GUARDRAIL_NAME)
GUARDRAIL_ID = os.environ.get("PII_GUARDRAIL_ID")
GUARDRAIL_VERSION = os.environ.get("PII_GUARDRAIL_VERSION")

# Public language codes accepted by CLI/API.
SUPPORTED_LANGUAGE_CODES = frozenset({
    "en",
    "zh-hans",
    "zh-hant",
    "nl",
    "it",
    "ko",
    "pt-br",
    "es",
})

# Alias map for normalization to canonical codes.
LANGUAGE_ALIASES: dict[str, str] = {
    "en": "en",
    "en-us": "en",
    "en-gb": "en",
    "es": "es",
    "es-es": "es",
    "es-mx": "es",
    "it": "it",
    "it-it": "it",
    "nl": "nl",
    "nl-nl": "nl",
    "ko": "ko",
    "ko-kr": "ko",
    "pt": "pt-br",
    "pt-br": "pt-br",
    "pt-pt": "pt-br",
    "pt_br": "pt-br",
    "pt_pt": "pt-br",
    "zh": "zh-hans",
    "zh-cn": "zh-hans",
    "zh-sg": "zh-hans",
    "zh-hans": "zh-hans",
    "zh-tw": "zh-hant",
    "zh-hk": "zh-hant",
    "zh-mo": "zh-hant",
    "zh-hant": "zh-hant",
}

# Canonical languages that should use Bedrock Guardrails.
# Chinese (Traditional) is routed to LLM fallback.
GUARDRAILS_SUPPORTED_LANGUAGES = frozenset({
    "en",
    "zh-hans",
    "nl",
    "it",
    "ko",
    "pt-br",
    "es",
})

GUARDRAILS_ERROR_MODES = frozenset({
    "fail",
    "fallback-llm",
})

# ---------------------------------------------------------------------------
# PII redaction map — single source of truth
# ---------------------------------------------------------------------------
# Maps a human-readable PII category to the placeholder tag used in output.
PII_REDACTION_MAP: dict[str, str] = {
    "full names": "[NAME]",
    "email addresses": "[EMAIL]",
    "phone numbers": "[PHONE]",
    "social security numbers (SSN)": "[SSN]",
    "credit card numbers": "[CREDIT_CARD]",
    "bank account numbers": "[BANK_ACCOUNT]",
    "physical addresses (street, city, state, zip)": "[ADDRESS]",
    "dates of birth": "[DOB]",
    "ages": "[AGE]",
    "passport numbers": "[PASSPORT]",
    "driver's license numbers": "[DRIVERS_LICENSE]",
    "IP addresses": "[IP_ADDRESS]",
    "URLs containing personal info": "[PERSONAL_URL]",
    "medical record numbers": "[MEDICAL_RECORD]",
    "usernames and passwords": "[CREDENTIAL]",
    # Country-specific PII
    "Chinese national ID numbers (身份证号)": "[CHINESE_ID]",
    "Korean Resident Registration Numbers (주민등록번호)": "[KOREAN_RRN]",
    "Italian Codice Fiscale": "[CODICE_FISCALE]",
    "Dutch BSN (Burgerservicenummer)": "[BSN]",
    "Brazilian CPF numbers": "[CPF]",
    "Spanish DNI/NIE numbers": "[DNI]",
}

# Mapping from Guardrails placeholder names → our output tags.
# Guardrails uses {TYPE_NAME} format; we convert to [TAG] format.
GUARDRAILS_TAG_MAP: dict[str, str] = {
    # Built-in PII entities
    "{NAME}": "[NAME]",
    "{EMAIL}": "[EMAIL]",
    "{PHONE}": "[PHONE]",
    "{ADDRESS}": "[ADDRESS]",
    "{IP_ADDRESS}": "[IP_ADDRESS]",
    "{URL}": "[PERSONAL_URL]",
    "{USERNAME}": "[CREDENTIAL]",
    "{PASSWORD}": "[CREDENTIAL]",
    "{PIN}": "[CREDENTIAL]",
    "{AGE}": "[AGE]",
    "{US_SOCIAL_SECURITY_NUMBER}": "[SSN]",
    "{US_PASSPORT_NUMBER}": "[PASSPORT]",
    "{US_BANK_ACCOUNT_NUMBER}": "[BANK_ACCOUNT]",
    "{US_BANK_ROUTING_NUMBER}": "[BANK_ACCOUNT]",
    "{CREDIT_DEBIT_CARD_NUMBER}": "[CREDIT_CARD]",
    "{CREDIT_DEBIT_CARD_CVV}": "[CREDIT_CARD]",
    "{CREDIT_DEBIT_CARD_EXPIRY}": "[CREDIT_CARD]",
    "{DRIVER_ID}": "[DRIVERS_LICENSE]",
    "{INTERNATIONAL_BANK_ACCOUNT_NUMBER}": "[BANK_ACCOUNT]",
    "{SWIFT_CODE}": "[BANK_ACCOUNT]",
    "{MAC_ADDRESS}": "[IP_ADDRESS]",
    "{LICENSE_PLATE}": "[DRIVERS_LICENSE]",
    "{VEHICLE_IDENTIFICATION_NUMBER}": "[DRIVERS_LICENSE]",
    "{AWS_ACCESS_KEY}": "[CREDENTIAL]",
    "{AWS_SECRET_KEY}": "[CREDENTIAL]",
    "{US_INDIVIDUAL_TAX_IDENTIFICATION_NUMBER}": "[SSN]",
    "{UK_NATIONAL_INSURANCE_NUMBER}": "[SSN]",
    "{UK_NATIONAL_HEALTH_SERVICE_NUMBER}": "[MEDICAL_RECORD]",
    "{UK_UNIQUE_TAXPAYER_REFERENCE_NUMBER}": "[SSN]",
    "{CA_SOCIAL_INSURANCE_NUMBER}": "[SSN]",
    "{CA_HEALTH_NUMBER}": "[MEDICAL_RECORD]",
    # Custom regex entities
    "{CHINESE_ID}": "[CHINESE_ID]",
    "{KOREAN_RRN}": "[KOREAN_RRN]",
    "{CODICE_FISCALE}": "[CODICE_FISCALE]",
    "{DUTCH_BSN}": "[BSN]",
    "{BRAZILIAN_CPF}": "[CPF]",
    "{SPANISH_DNI}": "[DNI]",
}

# ---------------------------------------------------------------------------
# Retry configuration
# ---------------------------------------------------------------------------
RETRYABLE_ERROR_CODES = frozenset({
    "ThrottlingException",
    "TooManyRequestsException",
    "ServiceUnavailableException",
    "InternalServerException",
    "ModelTimeoutException",
})
MAX_RETRIES = 3
RETRY_DELAYS = (1, 2, 4)  # seconds — exponential backoff
