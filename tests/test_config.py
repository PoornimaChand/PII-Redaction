"""Tests for pii_redactor.config module."""

import importlib

from pii_redactor.config import (
    GUARDRAILS_TAG_MAP,
    LANGUAGE_ALIASES,
    MODELS,
    PII_REDACTION_MAP,
    GUARDRAILS_SUPPORTED_LANGUAGES,
    SUPPORTED_LANGUAGE_CODES,
)


def test_models_have_default():
    assert "kimi-k2-thinking" in MODELS


def test_models_include_claude():
    assert "claude-sonnet" in MODELS
    assert "claude-haiku" in MODELS


def test_pii_redaction_map_has_core_types():
    tags = set(PII_REDACTION_MAP.values())
    for required in ["[NAME]", "[EMAIL]", "[PHONE]", "[SSN]", "[ADDRESS]"]:
        assert required in tags, f"Missing {required}"


def test_pii_redaction_map_has_country_specific():
    tags = set(PII_REDACTION_MAP.values())
    for required in ["[CHINESE_ID]", "[KOREAN_RRN]", "[CODICE_FISCALE]", "[BSN]", "[CPF]", "[DNI]"]:
        assert required in tags, f"Missing {required}"


def test_guardrails_tag_map_covers_common_types():
    assert "{NAME}" in GUARDRAILS_TAG_MAP
    assert "{EMAIL}" in GUARDRAILS_TAG_MAP
    assert "{PHONE}" in GUARDRAILS_TAG_MAP
    assert "{ADDRESS}" in GUARDRAILS_TAG_MAP


def test_guardrails_tag_map_covers_country_regex():
    assert "{CHINESE_ID}" in GUARDRAILS_TAG_MAP
    assert "{KOREAN_RRN}" in GUARDRAILS_TAG_MAP
    assert "{CODICE_FISCALE}" in GUARDRAILS_TAG_MAP
    assert "{DUTCH_BSN}" in GUARDRAILS_TAG_MAP
    assert "{BRAZILIAN_CPF}" in GUARDRAILS_TAG_MAP
    assert "{SPANISH_DNI}" in GUARDRAILS_TAG_MAP


def test_guardrails_tag_map_values_are_bracketed():
    for key, val in GUARDRAILS_TAG_MAP.items():
        assert val.startswith("[") and val.endswith("]"), f"{key} -> {val} not bracketed"


def test_supported_languages():
    assert "en" in GUARDRAILS_SUPPORTED_LANGUAGES
    assert "zh-hans" in GUARDRAILS_SUPPORTED_LANGUAGES
    assert "zh-hant" not in GUARDRAILS_SUPPORTED_LANGUAGES
    assert "pt-br" in GUARDRAILS_SUPPORTED_LANGUAGES
    assert len(GUARDRAILS_SUPPORTED_LANGUAGES) == 7


def test_supported_language_codes_include_all_targets():
    assert SUPPORTED_LANGUAGE_CODES == {
        "en",
        "zh-hans",
        "zh-hant",
        "nl",
        "it",
        "ko",
        "pt-br",
        "es",
    }


def test_language_aliases_cover_common_forms():
    assert LANGUAGE_ALIASES["zh-cn"] == "zh-hans"
    assert LANGUAGE_ALIASES["zh-tw"] == "zh-hant"
    assert LANGUAGE_ALIASES["pt"] == "pt-br"
    assert LANGUAGE_ALIASES["pt_br"] == "pt-br"


def test_guardrail_id_default():
    """Guardrail ID is intentionally unset unless provided by env/discovery."""
    import pii_redactor.config as cfg
    assert cfg.GUARDRAIL_ID is None


def test_guardrail_version_default():
    """Default guardrail version is set when no env var present."""
    import pii_redactor.config as cfg
    assert cfg.GUARDRAIL_VERSION is not None
    assert len(cfg.GUARDRAIL_VERSION) > 0


def test_guardrail_id_env_override(monkeypatch):
    """GUARDRAIL_ID reads from PII_GUARDRAIL_ID env var."""
    monkeypatch.setenv("PII_GUARDRAIL_ID", "custom-id-123")
    import pii_redactor.config as cfg
    importlib.reload(cfg)
    assert cfg.GUARDRAIL_ID == "custom-id-123"


def test_guardrail_version_env_override(monkeypatch):
    """GUARDRAIL_VERSION reads from PII_GUARDRAIL_VERSION env var."""
    monkeypatch.setenv("PII_GUARDRAIL_VERSION", "42")
    import pii_redactor.config as cfg
    importlib.reload(cfg)
    assert cfg.GUARDRAIL_VERSION == "42"


def test_guardrail_env_fallback_to_default(monkeypatch):
    """Without env vars, guardrail config falls back to defaults."""
    monkeypatch.delenv("PII_GUARDRAIL_ID", raising=False)
    monkeypatch.delenv("PII_GUARDRAIL_VERSION", raising=False)
    import pii_redactor.config as cfg
    importlib.reload(cfg)
    assert cfg.GUARDRAIL_ID is None
    assert cfg.GUARDRAIL_VERSION == "1"


def test_age_tag_mapping_is_semantic():
    assert GUARDRAILS_TAG_MAP["{AGE}"] == "[AGE]"
    assert "[AGE]" in set(PII_REDACTION_MAP.values())
