"""Text chunking on paragraph boundaries."""

from __future__ import annotations


def chunk_text(text: str, max_chunk_chars: int = 3000) -> list[str]:
    """Split *text* into chunks on paragraph boundaries.

    Paragraphs are delimited by double newlines.  If a single paragraph
    exceeds *max_chunk_chars* it is included as its own chunk (never
    split mid-paragraph).
    """
    paragraphs = text.split("\n\n")
    chunks: list[str] = []
    current_chunk: list[str] = []
    current_len = 0

    for para in paragraphs:
        para_len = len(para)
        separator_len = 2 if current_chunk else 0

        if current_len + separator_len + para_len > max_chunk_chars and current_chunk:
            chunks.append("\n\n".join(current_chunk))
            current_chunk = [para]
            current_len = para_len
        else:
            current_chunk.append(para)
            current_len += separator_len + para_len

    if current_chunk:
        chunks.append("\n\n".join(current_chunk))

    return chunks
