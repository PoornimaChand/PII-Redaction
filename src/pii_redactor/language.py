"""Language detection for routing text to the appropriate PII engine."""

from __future__ import annotations

import logging
import re

from langdetect import DetectorFactory, LangDetectException, detect_langs

from .config import GUARDRAILS_SUPPORTED_LANGUAGES, LANGUAGE_ALIASES

logger = logging.getLogger("pii_redactor")

# Keep language detection deterministic across runs.
DetectorFactory.seed = 0

_HANGUL_RE = re.compile(r"[\u1100-\u11FF\u3130-\u318F\uAC00-\uD7AF]")
_CJK_RE = re.compile(r"[\u3400-\u4DBF\u4E00-\u9FFF]")

_SIMPLIFIED_ONLY = frozenset(
    "们这为发后开关户国电车书画云见气学写时专体东业龙门听"
)
_TRADITIONAL_ONLY = frozenset(
    "們這為發後開關戶國電車書畫雲見氣學寫時專體東業龍門聽"
)


def _detect_chinese_variant(text: str) -> str:
    """Best-effort distinction between Simplified and Traditional Chinese."""
    simplified_hits = sum(ch in _SIMPLIFIED_ONLY for ch in text)
    traditional_hits = sum(ch in _TRADITIONAL_ONLY for ch in text)
    if traditional_hits > simplified_hits:
        return "zh-hant"
    return "zh-hans"


def detect_language(text: str) -> str:
    """Detect the dominant language of *text*.

    Returns a lowercase canonical language code such as ``"en"``, ``"zh-hans"``,
    ``"zh-hant"``, ``"ko"``, ``"es"``, ``"nl"``, ``"it"``, or ``"pt-br"``.
    Falls back to ``"en"`` when detection fails.
    """
    if not text.strip():
        logger.warning("Language detection failed; defaulting to English.")
        return "en"

    cjk_count = len(_CJK_RE.findall(text))
    hangul_count = len(_HANGUL_RE.findall(text))

    # Script-based fast path to avoid langdetect confusing Traditional Chinese as Korean.
    if cjk_count >= 8 and hangul_count <= 1:
        lang = _detect_chinese_variant(text)
        logger.debug(
            "Detected language via CJK heuristic: %s (cjk=%d, hangul=%d)",
            lang, cjk_count, hangul_count,
        )
        return lang
    if hangul_count >= 6 and hangul_count > cjk_count:
        logger.debug(
            "Detected language via Hangul heuristic: ko (cjk=%d, hangul=%d)",
            cjk_count, hangul_count,
        )
        return "ko"

    try:
        candidates = detect_langs(text)
    except LangDetectException:
        logger.warning("Language detection failed; defaulting to English.")
        return "en"

    if not candidates:
        logger.warning("Language detection returned no candidates; defaulting to English.")
        return "en"

    lang = normalize_language(candidates[0].lang)

    # Guard against a common false positive: Chinese text tagged as Korean.
    if lang == "ko" and cjk_count >= 8 and hangul_count <= 1:
        lang = _detect_chinese_variant(text)

    logger.debug("Detected language: %s", lang)
    return lang


def normalize_language(lang: str) -> str:
    """Normalize a user-provided language code to our canonical form."""
    lang = lang.lower().strip()
    lang = re.sub(r"[_\s]", "-", lang)
    return LANGUAGE_ALIASES.get(lang, lang)


def use_guardrails(lang: str) -> bool:
    """Return True if *lang* should be routed to Bedrock Guardrails."""
    return normalize_language(lang) in GUARDRAILS_SUPPORTED_LANGUAGES
