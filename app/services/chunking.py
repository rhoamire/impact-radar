"""Paragraph-sized chunking for embedding.

Port of ChunkingService.java.
"""

import re

MAX_CHARS = 700

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+", re.ASCII)
_LINE_SPLIT = re.compile(r"\r\n|\n|\r|\u0085|\u2028|\u2029")


def chunk_text(text: str | None) -> list[str]:
    """Split a document into paragraph-sized chunks up to MAX_CHARS."""
    if not text or not text.strip():
        return []

    chunks: list[str] = []
    current: list[str] = []
    current_len = 0

    for paragraph in _split_paragraphs(text):
        for piece in _split_oversized(paragraph):
            if current and current_len + len(piece) + 2 > MAX_CHARS:
                chunks.append("".join(current).strip())
                current.clear()
                current_len = 0
            if current:
                current.append("\n\n")
                current_len += 2
            current.append(piece)
            current_len += len(piece)

    if current:
        chunks.append("".join(current).strip())
    return chunks


def _split_paragraphs(text: str) -> list[str]:
    paragraphs: list[str] = []
    paragraph: list[str] = []

    for line in _LINE_SPLIT.split(text):
        is_blank = not line.strip()
        is_heading = line.lstrip().startswith("#")
        if is_blank or is_heading:
            if paragraph:
                paragraphs.append("\n".join(paragraph))
                paragraph.clear()
        if not is_blank:
            paragraph.append(line.strip())

    if paragraph:
        paragraphs.append("\n".join(paragraph))
    return paragraphs


def _split_oversized(paragraph: str) -> list[str]:
    if len(paragraph) <= MAX_CHARS:
        return [paragraph]

    pieces: list[str] = []
    piece: list[str] = []
    piece_len = 0

    for sentence in _SENTENCE_SPLIT.split(paragraph):
        if piece and piece_len + len(sentence) + 1 > MAX_CHARS:
            pieces.append("".join(piece))
            piece.clear()
            piece_len = 0
        if len(sentence) > MAX_CHARS:
            for i in range(0, len(sentence), MAX_CHARS):
                pieces.append(sentence[i : min(len(sentence), i + MAX_CHARS)])
            continue
        if piece:
            piece.append(" ")
            piece_len += 1
        piece.append(sentence)
        piece_len += len(sentence)

    if piece:
        pieces.append("".join(piece))
    return pieces
