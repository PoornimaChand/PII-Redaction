"""Tests for pii_redactor.language module."""

from pathlib import Path

from pii_redactor.language import detect_language, normalize_language, use_guardrails

SAMPLES_DIR = Path(__file__).resolve().parents[1] / "samples"


class TestDetectLanguage:
    def test_english(self):
        assert detect_language("Hello, my name is John Smith.") == "en"

    def test_chinese_simplified(self):
        lang = detect_language("客户信息：姓名：张伟，电话：+86 13812345678")
        assert lang == "zh-hans"

    def test_chinese_traditional_consistent(self):
        text = (SAMPLES_DIR / "sample_zh_tw.txt").read_text(encoding="utf-8")
        assert {detect_language(text) for _ in range(100)} == {"zh-hant"}

    def test_spanish(self):
        lang = detect_language(
            "Maria Isabel Garcia llamo para reportar un cargo no autorizado "
            "en su tarjeta de credito."
        )
        assert lang == "es"

    def test_korean(self):
        lang = detect_language("고객 서비스 티켓 입니다. 김민수 고객은 본인의 신용카드에서 문제가 발생했습니다.")
        assert lang == "ko"

    def test_italian(self):
        lang = detect_language(
            "Giuseppe Bianchi ha chiamato per segnalare un addebito non autorizzato."
        )
        assert lang == "it"

    def test_dutch(self):
        lang = detect_language(
            "Pieter van den Berg belde over een ongeautoriseerde afschrijving."
        )
        assert lang == "nl"

    def test_portuguese(self):
        lang = detect_language(
            "Carlos Eduardo Santos entrou em contato relatando uma cobranca "
            "nao autorizada em seu cartao de credito."
        )
        assert lang == "pt-br"

    def test_fallback_on_empty(self):
        assert detect_language("") == "en"

    def test_fallback_on_garbage(self):
        lang = detect_language("12345 !!!! $$$$")
        assert isinstance(lang, str)


class TestNormalizeLanguage:
    def test_lowercase(self):
        assert normalize_language("EN") == "en"

    def test_underscore_to_dash(self):
        assert normalize_language("zh_CN") == "zh-hans"

    def test_chinese_aliases(self):
        assert normalize_language("zh") == "zh-hans"
        assert normalize_language("zh-cn") == "zh-hans"
        assert normalize_language("zh-tw") == "zh-hant"
        assert normalize_language("zh-hans") == "zh-hans"
        assert normalize_language("zh-hant") == "zh-hant"

    def test_portuguese_aliases(self):
        assert normalize_language("pt") == "pt-br"
        assert normalize_language("pt_BR") == "pt-br"
        assert normalize_language("pt-br") == "pt-br"

    def test_passthrough(self):
        assert normalize_language("ko") == "ko"


class TestUseGuardrails:
    def test_english_uses_guardrails(self):
        assert use_guardrails("en") is True

    def test_chinese_simplified_uses_guardrails(self):
        assert use_guardrails("zh-hans") is True

    def test_chinese_traditional_uses_llm(self):
        assert use_guardrails("zh-hant") is False

    def test_spanish_uses_guardrails(self):
        assert use_guardrails("es") is True

    def test_korean_uses_guardrails(self):
        assert use_guardrails("ko") is True

    def test_dutch_uses_guardrails(self):
        assert use_guardrails("nl") is True

    def test_italian_uses_guardrails(self):
        assert use_guardrails("it") is True

    def test_portuguese_uses_guardrails(self):
        assert use_guardrails("pt-br") is True

    def test_unknown_uses_llm(self):
        assert use_guardrails("xx") is False
