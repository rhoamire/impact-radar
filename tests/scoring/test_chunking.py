"""Port of ChunkingServiceTest.java."""

from app.services.chunking import MAX_CHARS, chunk_text


def test_short_document_stays_one_chunk():
    chunks = chunk_text("# Title\nA short document about /payments.")
    assert len(chunks) == 1


def test_long_document_is_split_within_limit():
    text = "".join(
        f"Sentence number {i} describes behaviour of the settlement job in detail. "
        for i in range(40)
    )
    chunks = chunk_text(text)
    assert len(chunks) > 1
    assert all(len(c) <= MAX_CHARS for c in chunks)


def test_blank_input_yields_no_chunks():
    assert chunk_text("  \n ") == []
    assert chunk_text(None) == []


def test_no_content_is_lost_when_splitting():
    text = "# One\nalpha beta gamma.\n\n# Two\ndelta epsilon zeta."
    joined = " ".join(chunk_text(text))
    assert "alpha beta gamma" in joined
    assert "delta epsilon zeta" in joined
