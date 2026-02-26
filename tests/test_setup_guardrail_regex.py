"""Regression tests for custom country-specific regex patterns."""

from __future__ import annotations

import re

from setup_guardrail import CUSTOM_REGEXES


def _pattern(name: str) -> re.Pattern[str]:
    regex = next(item["pattern"] for item in CUSTOM_REGEXES if item["name"] == name)
    return re.compile(regex)


def test_dutch_bsn_requires_context():
    bsn = _pattern("DUTCH_BSN")
    assert bsn.search("BSN: 123456789")
    assert bsn.search("Burgerservicenummer 123456789")
    assert bsn.search("burgerservicenummer-123456789")
    assert not bsn.search("Order ID 123456789")


def test_spanish_identity_matches_dni_and_nie():
    dni = _pattern("SPANISH_DNI")
    assert dni.search("DNI 12345678Z")
    assert dni.search("NIE X1234567L")
    assert dni.search("NIE y1234567m")

