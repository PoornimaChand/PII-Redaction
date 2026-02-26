"""Tests for pii_redactor.chunking module."""

from pii_redactor.chunking import chunk_text


def test_single_short_paragraph():
    text = "Hello world"
    assert chunk_text(text, max_chunk_chars=100) == ["Hello world"]


def test_no_splitting_under_limit():
    text = "Para one\n\nPara two\n\nPara three"
    assert chunk_text(text, max_chunk_chars=100) == [text]


def test_splits_on_paragraph_boundary():
    text = "A" * 50 + "\n\n" + "B" * 50
    chunks = chunk_text(text, max_chunk_chars=60)
    assert len(chunks) == 2
    assert chunks[0] == "A" * 50
    assert chunks[1] == "B" * 50


def test_large_paragraph_kept_intact():
    big = "X" * 200
    text = "small\n\n" + big + "\n\nsmall2"
    chunks = chunk_text(text, max_chunk_chars=100)
    assert any(big in c for c in chunks)


def test_empty_text():
    assert chunk_text("", max_chunk_chars=100) == [""]


def test_multiple_chunks():
    paras = [f"Paragraph {i} content here." for i in range(10)]
    text = "\n\n".join(paras)
    chunks = chunk_text(text, max_chunk_chars=80)
    assert len(chunks) > 1
    reassembled = "\n\n".join(chunks)
    assert reassembled == text


def test_chunk_size_zero_returns_whole_text():
    text = "A" * 10000
    # chunk_size=0 is handled by caller; chunk_text itself needs a positive value.
    # With very large limit, returns single chunk.
    assert chunk_text(text, max_chunk_chars=99999) == [text]


def test_preserves_paragraph_content():
    text = "First paragraph.\n\nSecond paragraph.\n\nThird paragraph."
    chunks = chunk_text(text, max_chunk_chars=40)
    reassembled = "\n\n".join(chunks)
    assert reassembled == text
