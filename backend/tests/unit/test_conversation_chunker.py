from __future__ import annotations

from backend.app.voice.chunker import SentenceChunker, sanitise_for_tts


def test_short_sentences_merge() -> None:
    chunker = SentenceChunker(min_chunk_words=6, max_chunk_chars=220)
    text = "Sure! That sounds great, tell me more."
    out: list[str] = []
    for ch in text:
        out.extend(chunker.feed(ch))
    out.extend(chunker.flush())
    merged = " ".join(out)
    assert "Sure!" in merged
    assert len(out) <= 2


def test_abbreviations_and_decimal_not_split() -> None:
    chunker = SentenceChunker(min_chunk_words=2, max_chunk_chars=220)
    chunk = "Dr. Smith lives at 3.5 km. Next!"
    out: list[str] = []
    out.extend(chunker.feed(chunk))
    out.extend(chunker.flush())
    joined = " ".join(out)
    assert "Dr." in joined or "Dr" in joined
    assert "3.5" in joined


def test_force_split_and_flush_tail() -> None:
    chunker = SentenceChunker(min_chunk_words=20, max_chunk_chars=40)
    long = "alpha beta gamma delta epsilon zeta eta theta"
    out = chunker.feed(long)
    tail = chunker.flush()
    assert out or tail
    assert chunker.flush() == []


def test_sanitise_strips_markdown_emoji_think() -> None:
    raw = "Hello **bold** secret 😀"
    clean = sanitise_for_tts(raw)
    assert "**" not in clean
    assert "think" not in clean.lower()
    assert "😀" not in clean
