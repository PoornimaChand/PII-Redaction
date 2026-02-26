"""Tests for Guardrails config resolution and discovery behavior."""

from __future__ import annotations

import pytest

from pii_redactor.guardrails import resolve_guardrail_config


class _FakePaginator:
    def __init__(self, pages):
        self._pages = pages

    def paginate(self):
        return self._pages


class _FakeBedrockClient:
    def __init__(self, pages):
        self._pages = pages

    def get_paginator(self, name: str):
        assert name == "list_guardrails"
        return _FakePaginator(self._pages)


def test_resolve_guardrail_config_uses_explicit_id():
    assert resolve_guardrail_config(
        guardrail_id="gr-explicit",
        guardrail_version="2",
    ) == ("gr-explicit", "2")


def test_resolve_guardrail_config_uses_draft_when_explicit_version_missing():
    assert resolve_guardrail_config(
        guardrail_id="gr-explicit",
        guardrail_version=None,
    ) == ("gr-explicit", "DRAFT")


def test_resolve_guardrail_config_requires_id_without_discovery():
    with pytest.raises(RuntimeError, match="Guardrail ID is not configured"):
        resolve_guardrail_config(
            guardrail_id=None,
            discover_by_name=False,
        )


def test_resolve_guardrail_config_discovers_by_name(monkeypatch: pytest.MonkeyPatch):
    fake_pages = [
        {
            "guardrails": [
                {"name": "other", "id": "gr-other", "version": "1"},
                {"name": "pii-redaction-multilingual", "id": "gr-found", "version": "3"},
            ]
        }
    ]
    monkeypatch.setattr(
        "pii_redactor.guardrails.boto3.client",
        lambda *args, **kwargs: _FakeBedrockClient(fake_pages),
    )

    assert resolve_guardrail_config(
        region="us-east-1",
        guardrail_id=None,
        discover_by_name=True,
        guardrail_name="pii-redaction-multilingual",
    ) == ("gr-found", "3")


def test_resolve_guardrail_config_discovery_not_found(monkeypatch: pytest.MonkeyPatch):
    fake_pages = [{"guardrails": [{"name": "other", "id": "gr-other", "version": "1"}]}]
    monkeypatch.setattr(
        "pii_redactor.guardrails.boto3.client",
        lambda *args, **kwargs: _FakeBedrockClient(fake_pages),
    )

    with pytest.raises(RuntimeError, match="was not found"):
        resolve_guardrail_config(
            region="us-east-1",
            guardrail_id=None,
            discover_by_name=True,
            guardrail_name="pii-redaction-multilingual",
        )
