"""Integration-style tests for processor orchestration and fallback behavior."""

from __future__ import annotations

from pathlib import Path

import pytest

from pii_redactor.processor import process_file


def _write_input(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "input.txt"
    path.write_text(text, encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# Guardrails engine tests (engine="guardrails")
# ---------------------------------------------------------------------------


def test_routes_pt_br_to_guardrails(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    input_path = _write_input(
        tmp_path, "Cliente: Ana Silva, CPF: 123.456.789-09, Email: ana@example.com"
    )
    output_path = tmp_path / "output.txt"
    calls = {"guardrails": 0, "llm": 0}

    monkeypatch.setattr(
        "pii_redactor.processor.resolve_guardrail_config",
        lambda **kwargs: ("gr-id", "1"),
    )

    def fake_guardrails(texts, **kwargs):
        calls["guardrails"] += 1
        return [t.replace("Ana Silva", "[NAME]") for t in texts]

    def fake_llm(*args, **kwargs):
        calls["llm"] += 1
        return "[LLM]"

    monkeypatch.setattr("pii_redactor.processor.redact_batch_with_guardrails", fake_guardrails)
    monkeypatch.setattr("pii_redactor.processor.redact_with_bedrock", fake_llm)
    monkeypatch.setattr(
        "pii_redactor.processor.boto3.client",
        lambda *args, **kwargs: object(),
    )

    process_file(
        input_path=input_path,
        output_path=output_path,
        language="pt-br",
        guardrail_id="gr-id",
        guardrails_error_mode="fallback-llm",
        engine="guardrails",
    )

    assert calls == {"guardrails": 1, "llm": 0}
    assert "[NAME]" in output_path.read_text(encoding="utf-8")


def test_guardrail_resolution_failure_falls_back_to_llm(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    input_path = _write_input(tmp_path, "Cliente: Maria Garcia")
    output_path = tmp_path / "output.txt"

    monkeypatch.setattr(
        "pii_redactor.processor.resolve_guardrail_config",
        lambda **kwargs: (_ for _ in ()).throw(RuntimeError("missing guardrail")),
    )
    monkeypatch.setattr(
        "pii_redactor.processor.redact_with_bedrock",
        lambda text, **kwargs: text.replace("Maria Garcia", "[NAME]"),
    )
    monkeypatch.setattr(
        "pii_redactor.processor.boto3.client",
        lambda *args, **kwargs: object(),
    )

    process_file(
        input_path=input_path,
        output_path=output_path,
        language="es",
        guardrail_id=None,
        guardrails_error_mode="fallback-llm",
        engine="guardrails",
    )

    assert output_path.read_text(encoding="utf-8") == "Cliente: [NAME]"


def test_guardrail_resolution_failure_in_fail_mode_raises(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    input_path = _write_input(tmp_path, "Cliente: Maria Garcia")

    monkeypatch.setattr(
        "pii_redactor.processor.resolve_guardrail_config",
        lambda **kwargs: (_ for _ in ()).throw(RuntimeError("missing guardrail")),
    )
    monkeypatch.setattr(
        "pii_redactor.processor.boto3.client",
        lambda *args, **kwargs: object(),
    )

    with pytest.raises(RuntimeError, match="missing guardrail"):
        process_file(
            input_path=input_path,
            output_path=None,
            language="es",
            guardrail_id=None,
            guardrails_error_mode="fail",
            engine="guardrails",
        )


def test_guardrail_batch_failure_falls_back_to_llm(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    input_path = _write_input(tmp_path, "Cliente: Juan Perez")
    output_path = tmp_path / "output.txt"

    monkeypatch.setattr(
        "pii_redactor.processor.resolve_guardrail_config",
        lambda **kwargs: ("gr-id", "1"),
    )
    monkeypatch.setattr(
        "pii_redactor.processor.redact_batch_with_guardrails",
        lambda texts, **kwargs: (_ for _ in ()).throw(RuntimeError("apply failed")),
    )
    monkeypatch.setattr(
        "pii_redactor.processor.redact_with_bedrock",
        lambda text, **kwargs: text.replace("Juan Perez", "[NAME]"),
    )
    monkeypatch.setattr(
        "pii_redactor.processor.redact_with_guardrails",
        lambda text, **kwargs: (_ for _ in ()).throw(RuntimeError("chunk apply failed")),
    )
    monkeypatch.setattr(
        "pii_redactor.processor.boto3.client",
        lambda *args, **kwargs: object(),
    )

    process_file(
        input_path=input_path,
        output_path=output_path,
        language="es",
        guardrail_id="gr-id",
        guardrails_error_mode="fallback-llm",
        engine="guardrails",
    )

    assert output_path.read_text(encoding="utf-8") == "Cliente: [NAME]"


def test_guardrail_batch_failure_falls_back_only_failed_chunks(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    input_path = _write_input(tmp_path, "Juan Perez\n\nMaria Diaz")
    output_path = tmp_path / "output.txt"
    calls = {"llm": 0, "guardrails_chunk": 0}

    monkeypatch.setattr(
        "pii_redactor.processor.resolve_guardrail_config",
        lambda **kwargs: ("gr-id", "1"),
    )
    monkeypatch.setattr(
        "pii_redactor.processor.redact_batch_with_guardrails",
        lambda texts, **kwargs: (_ for _ in ()).throw(RuntimeError("apply failed")),
    )

    def fake_guardrails_chunk(text, **kwargs):
        calls["guardrails_chunk"] += 1
        if "Maria" in text:
            raise RuntimeError("chunk failed")
        return text.replace("Juan Perez", "[NAME]")

    def fake_llm(text, **kwargs):
        calls["llm"] += 1
        return text.replace("Maria Diaz", "[NAME]")

    monkeypatch.setattr("pii_redactor.processor.redact_with_guardrails", fake_guardrails_chunk)
    monkeypatch.setattr("pii_redactor.processor.redact_with_bedrock", fake_llm)
    monkeypatch.setattr(
        "pii_redactor.processor.boto3.client",
        lambda *args, **kwargs: object(),
    )

    process_file(
        input_path=input_path,
        output_path=output_path,
        language="es",
        guardrail_id="gr-id",
        guardrails_error_mode="fallback-llm",
        engine="guardrails",
        chunk_size=20,
    )

    assert output_path.read_text(encoding="utf-8") == "[NAME]\n\n[NAME]"
    assert calls["guardrails_chunk"] == 2
    assert calls["llm"] == 1


# ---------------------------------------------------------------------------
# GPT OSS engine tests (engine="gpt-oss")
# ---------------------------------------------------------------------------


def test_gpt_oss_engine_routes_correctly(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    input_path = _write_input(tmp_path, "Hello John Smith")
    output_path = tmp_path / "output.txt"
    calls = {"gpt_oss": 0}

    def fake_gpt_oss(text, **kwargs):
        calls["gpt_oss"] += 1
        return text.replace("John Smith", "[NAME]"), {
            "entities_returned": 1,
            "entities_valid": 1,
            "entities_dropped_invalid_span": 0,
        }

    monkeypatch.setattr("pii_redactor.processor.redact_with_gpt_oss", fake_gpt_oss)
    monkeypatch.setattr(
        "pii_redactor.processor.boto3.client",
        lambda *args, **kwargs: object(),
    )

    process_file(
        input_path=input_path,
        output_path=output_path,
        engine="gpt-oss",
    )

    assert calls["gpt_oss"] == 1
    assert output_path.read_text(encoding="utf-8") == "Hello [NAME]"


def test_gpt_oss_engine_no_language_routing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    """GPT OSS engine should NOT call language detection or guardrails."""
    input_path = _write_input(tmp_path, "客户信息：姓名：张伟")
    output_path = tmp_path / "output.txt"
    calls = {"gpt_oss": 0, "guardrails": 0, "detect_lang": 0}

    def fake_gpt_oss(text, **kwargs):
        calls["gpt_oss"] += 1
        return text.replace("张伟", "[NAME]"), {
            "entities_returned": 1,
            "entities_valid": 1,
            "entities_dropped_invalid_span": 0,
        }

    def fake_detect(*args, **kwargs):
        calls["detect_lang"] += 1
        return "zh-hans"

    monkeypatch.setattr("pii_redactor.processor.redact_with_gpt_oss", fake_gpt_oss)
    monkeypatch.setattr("pii_redactor.processor.detect_language", fake_detect)
    monkeypatch.setattr(
        "pii_redactor.processor.boto3.client",
        lambda *args, **kwargs: object(),
    )

    process_file(
        input_path=input_path,
        output_path=output_path,
        engine="gpt-oss",
    )

    assert calls["gpt_oss"] == 1
    assert calls["detect_lang"] == 0
    assert calls["guardrails"] == 0


def test_gpt_oss_engine_chunks_correctly(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    """GPT OSS engine should process each chunk separately."""
    text = "A" * 50 + "\n\n" + "B" * 50
    input_path = _write_input(tmp_path, text)
    output_path = tmp_path / "output.txt"
    chunk_texts: list[str] = []

    def fake_gpt_oss(text, **kwargs):
        chunk_texts.append(text)
        return text, {
            "entities_returned": 0,
            "entities_valid": 0,
            "entities_dropped_invalid_span": 0,
        }

    monkeypatch.setattr("pii_redactor.processor.redact_with_gpt_oss", fake_gpt_oss)
    monkeypatch.setattr(
        "pii_redactor.processor.boto3.client",
        lambda *args, **kwargs: object(),
    )

    process_file(
        input_path=input_path,
        output_path=output_path,
        engine="gpt-oss",
        chunk_size=60,
    )

    assert len(chunk_texts) == 2


def test_gpt_oss_error_fail_mode_raises(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    input_path = _write_input(tmp_path, "Alice")
    output_path = tmp_path / "output.txt"
    monkeypatch.setattr(
        "pii_redactor.processor.redact_with_gpt_oss",
        lambda text, **kwargs: (_ for _ in ()).throw(RuntimeError("parse error")),
    )
    monkeypatch.setattr(
        "pii_redactor.processor.boto3.client",
        lambda *args, **kwargs: object(),
    )

    with pytest.raises(RuntimeError, match="parse error"):
        process_file(
            input_path=input_path,
            output_path=output_path,
            engine="gpt-oss",
            gpt_oss_error_mode="fail",
        )


def test_gpt_oss_error_fallback_mode_uses_llm(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    input_path = _write_input(tmp_path, "Alice")
    output_path = tmp_path / "output.txt"
    calls = {"llm": 0}

    monkeypatch.setattr(
        "pii_redactor.processor.redact_with_gpt_oss",
        lambda text, **kwargs: (_ for _ in ()).throw(RuntimeError("parse error")),
    )

    def fake_llm(text, **kwargs):
        calls["llm"] += 1
        return text.replace("Alice", "[NAME]")

    monkeypatch.setattr("pii_redactor.processor.redact_with_bedrock", fake_llm)
    monkeypatch.setattr(
        "pii_redactor.processor.boto3.client",
        lambda *args, **kwargs: object(),
    )

    process_file(
        input_path=input_path,
        output_path=output_path,
        engine="gpt-oss",
        gpt_oss_error_mode="fallback-llm",
    )

    assert output_path.read_text(encoding="utf-8") == "[NAME]"
    assert calls["llm"] == 1


def test_invalid_engine_raises(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    input_path = _write_input(tmp_path, "test")
    monkeypatch.setattr(
        "pii_redactor.processor.boto3.client",
        lambda *args, **kwargs: object(),
    )
    with pytest.raises(RuntimeError, match="Invalid engine"):
        process_file(
            input_path=input_path,
            output_path=None,
            engine="invalid",
        )


def test_invalid_gpt_oss_mode_raises(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    input_path = _write_input(tmp_path, "test")
    monkeypatch.setattr(
        "pii_redactor.processor.boto3.client",
        lambda *args, **kwargs: object(),
    )
    with pytest.raises(RuntimeError, match="Invalid gpt_oss_error_mode"):
        process_file(
            input_path=input_path,
            output_path=None,
            engine="gpt-oss",
            gpt_oss_error_mode="invalid",
        )
