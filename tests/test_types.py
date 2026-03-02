"""Tests for pii_redactor.types module."""

from pii_redactor.types import (
    ClassificationResult,
    GPT_OSS_TAG_MAP,
    PiiEntity,
    get_redaction_tag,
)


class TestPiiEntity:
    def test_creation(self):
        e = PiiEntity(pii_type="NAME", matched_text="John Smith")
        assert e.pii_type == "NAME"
        assert e.matched_text == "John Smith"
        assert e.start is None
        assert e.end is None

    def test_creation_with_span(self):
        e = PiiEntity(pii_type="NAME", matched_text="John", start=6, end=10)
        assert e.start == 6
        assert e.end == 10

    def test_frozen(self):
        e = PiiEntity(pii_type="EMAIL", matched_text="a@b.com")
        import pytest
        with pytest.raises(AttributeError):
            e.pii_type = "PHONE"

    def test_equality(self):
        a = PiiEntity(pii_type="NAME", matched_text="Alice")
        b = PiiEntity(pii_type="NAME", matched_text="Alice")
        assert a == b


class TestGetRedactionTag:
    def test_name(self):
        assert get_redaction_tag("NAME") == "[NAME]"

    def test_person_alias(self):
        assert get_redaction_tag("PERSON") == "[NAME]"

    def test_email(self):
        assert get_redaction_tag("EMAIL") == "[EMAIL]"

    def test_email_address_alias(self):
        assert get_redaction_tag("EMAIL_ADDRESS") == "[EMAIL]"

    def test_phone(self):
        assert get_redaction_tag("PHONE") == "[PHONE]"

    def test_phone_number_alias(self):
        assert get_redaction_tag("PHONE_NUMBER") == "[PHONE]"

    def test_ssn(self):
        assert get_redaction_tag("SSN") == "[SSN]"

    def test_credit_card(self):
        assert get_redaction_tag("CREDIT_CARD") == "[CREDIT_CARD]"

    def test_address(self):
        assert get_redaction_tag("ADDRESS") == "[ADDRESS]"

    def test_dob(self):
        assert get_redaction_tag("DOB") == "[DOB]"

    def test_date_of_birth_alias(self):
        assert get_redaction_tag("DATE_OF_BIRTH") == "[DOB]"

    def test_age(self):
        assert get_redaction_tag("AGE") == "[AGE]"

    def test_passport(self):
        assert get_redaction_tag("PASSPORT") == "[PASSPORT]"

    def test_drivers_license(self):
        assert get_redaction_tag("DRIVERS_LICENSE") == "[DRIVERS_LICENSE]"

    def test_ip_address(self):
        assert get_redaction_tag("IP_ADDRESS") == "[IP_ADDRESS]"

    def test_url(self):
        assert get_redaction_tag("URL") == "[PERSONAL_URL]"

    def test_credential(self):
        assert get_redaction_tag("CREDENTIAL") == "[CREDENTIAL]"

    def test_chinese_id(self):
        assert get_redaction_tag("CHINESE_ID") == "[CHINESE_ID]"

    def test_korean_rrn(self):
        assert get_redaction_tag("KOREAN_RRN") == "[KOREAN_RRN]"

    def test_codice_fiscale(self):
        assert get_redaction_tag("CODICE_FISCALE") == "[CODICE_FISCALE]"

    def test_bsn(self):
        assert get_redaction_tag("BSN") == "[BSN]"

    def test_cpf(self):
        assert get_redaction_tag("CPF") == "[CPF]"

    def test_dni(self):
        assert get_redaction_tag("DNI") == "[DNI]"

    def test_unknown_type_fallback(self):
        assert get_redaction_tag("WEIRD_TYPE") == "[WEIRD_TYPE]"

    def test_case_insensitive(self):
        assert get_redaction_tag("name") == "[NAME]"
        assert get_redaction_tag("Email") == "[EMAIL]"


class TestGptOssTagMap:
    def test_all_values_are_bracketed(self):
        for key, val in GPT_OSS_TAG_MAP.items():
            assert val.startswith("[") and val.endswith("]"), f"{key} -> {val} not bracketed"

    def test_core_types_present(self):
        assert "NAME" in GPT_OSS_TAG_MAP
        assert "EMAIL" in GPT_OSS_TAG_MAP
        assert "PHONE" in GPT_OSS_TAG_MAP
        assert "ADDRESS" in GPT_OSS_TAG_MAP
        assert "SSN" in GPT_OSS_TAG_MAP


class TestClassificationResult:
    def test_ok_status(self):
        result = ClassificationResult(
            status="ok",
            entities=[PiiEntity("NAME", "Alice", start=0, end=5)],
            raw_text='{"entities":[...]}',
            stop_reason="end_turn",
        )
        assert result.status == "ok"
        assert len(result.entities) == 1
        assert result.error_message is None

    def test_error_status(self):
        result = ClassificationResult(
            status="parse_error",
            entities=[],
            raw_text="not-json",
            stop_reason="end_turn",
            error_message="parse failed",
        )
        assert result.status == "parse_error"
        assert result.error_message == "parse failed"
