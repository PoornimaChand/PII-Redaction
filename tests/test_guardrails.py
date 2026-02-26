"""Tests for pii_redactor.guardrails module."""

from pii_redactor.guardrails import _remap_tags


class TestRemapTags:
    def test_name_tag(self):
        assert _remap_tags("Hello {NAME}") == "Hello [NAME]"

    def test_email_tag(self):
        assert _remap_tags("Contact: {EMAIL}") == "Contact: [EMAIL]"

    def test_ssn_tag(self):
        assert _remap_tags("SSN: {US_SOCIAL_SECURITY_NUMBER}") == "SSN: [SSN]"

    def test_multiple_tags(self):
        text = "{NAME} at {EMAIL}, SSN {US_SOCIAL_SECURITY_NUMBER}"
        expected = "[NAME] at [EMAIL], SSN [SSN]"
        assert _remap_tags(text) == expected

    def test_credit_card_tag(self):
        assert _remap_tags("Card: {CREDIT_DEBIT_CARD_NUMBER}") == "Card: [CREDIT_CARD]"

    def test_country_specific_regex_tags(self):
        assert _remap_tags("ID: {CHINESE_ID}") == "ID: [CHINESE_ID]"
        assert _remap_tags("RRN: {KOREAN_RRN}") == "RRN: [KOREAN_RRN]"
        assert _remap_tags("CF: {CODICE_FISCALE}") == "CF: [CODICE_FISCALE]"
        assert _remap_tags("BSN: {DUTCH_BSN}") == "BSN: [BSN]"
        assert _remap_tags("CPF: {BRAZILIAN_CPF}") == "CPF: [CPF]"
        assert _remap_tags("DNI: {SPANISH_DNI}") == "DNI: [DNI]"

    def test_unknown_tag_fallback(self):
        assert _remap_tags("Unknown: {SOME_NEW_TYPE}") == "Unknown: [SOME_NEW_TYPE]"

    def test_no_tags(self):
        text = "No PII here, just plain text."
        assert _remap_tags(text) == text

    def test_password_and_username(self):
        text = "User: {USERNAME}, Pass: {PASSWORD}"
        assert _remap_tags(text) == "User: [CREDENTIAL], Pass: [CREDENTIAL]"

    def test_address_tag(self):
        assert _remap_tags("Lives at {ADDRESS}") == "Lives at [ADDRESS]"

    def test_preserves_surrounding_text(self):
        text = "Customer {NAME} (email: {EMAIL}) called about order #12345."
        expected = "Customer [NAME] (email: [EMAIL]) called about order #12345."
        assert _remap_tags(text) == expected
