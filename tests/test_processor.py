"""Integration-style tests for processor orchestration and fallback behavior."""

from __future__ import annotations

from pathlib import Path

import pytest

from pii_redactor.processor import process_file


def _write_input(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "input.txt"
    path.write_text(text, encoding="utf-8")
    return path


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

    def fake_guardrails(text: str, **kwargs) -> str:
        calls["guardrails"] += 1
        return text.replace("Ana Silva", "[NAME]")

    def fake_llm(*args, **kwargs) -> str:
        calls["llm"] += 1
        return "[LLM]"

    monkeypatch.setattr("pii_redactor.processor.redact_with_guardrails", fake_guardrails)
    monkeypatch.setattr("pii_redactor.processor.redact_with_bedrock", fake_llm)

    process_file(
        input_path=input_path,
        output_path=output_path,
        language="pt-br",
        guardrail_id="gr-id",
        guardrails_error_mode="fallback-llm",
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

    process_file(
        input_path=input_path,
        output_path=output_path,
        language="es",
        guardrail_id=None,
        guardrails_error_mode="fallback-llm",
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

    with pytest.raises(RuntimeError, match="missing guardrail"):
        process_file(
            input_path=input_path,
            output_path=None,
            language="es",
            guardrail_id=None,
            guardrails_error_mode="fail",
        )


def test_guardrail_chunk_failure_falls_back_to_llm(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    input_path = _write_input(tmp_path, "Cliente: Juan Perez")
    output_path = tmp_path / "output.txt"

    monkeypatch.setattr(
        "pii_redactor.processor.resolve_guardrail_config",
        lambda **kwargs: ("gr-id", "1"),
    )
    monkeypatch.setattr(
        "pii_redactor.processor.redact_with_guardrails",
        lambda text, **kwargs: (_ for _ in ()).throw(RuntimeError("apply failed")),
    )
    monkeypatch.setattr(
        "pii_redactor.processor.redact_with_bedrock",
        lambda text, **kwargs: text.replace("Juan Perez", "[NAME]"),
    )

    process_file(
        input_path=input_path,
        output_path=output_path,
        language="es",
        guardrail_id="gr-id",
        guardrails_error_mode="fallback-llm",
    )

    assert output_path.read_text(encoding="utf-8") == "Cliente: [NAME]"

