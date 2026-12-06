from __future__ import annotations

import re

_ABBREV = frozenset(
    {
        "mr",
        "mrs",
        "ms",
        "dr",
        "st",
        "e.g",
        "i.e",
        "etc",
        "vs",
    }
)
_THINK_BLOCK = re.compile(
    r"<think(?:ing)?>\s*.*?\s*</think(?:ing)?>",
    re.DOTALL | re.IGNORECASE,
)
_MD_CHARS = re.compile(r"[*_#`]")
_LINK = re.compile(r"\[[^\]]+\]\([^)]+\)")
_NON_BMP = re.compile(r"[^\u0000-\uFFFF]")


class SentenceChunker:
    def __init__(self, *, min_chunk_words: int = 6, max_chunk_chars: int = 220) -> None:
        self._min_words = min_chunk_words
        self._max_chars = max_chunk_chars
        self._buf = ""

    def feed(self, delta: str) -> list[str]:
        if not delta:
            return []
        self._buf += delta
        return self._drain(complete_only=True)

    def flush(self) -> list[str]:
        out = self._drain(complete_only=False)
        if self._buf.strip():
            chunk = self._buf.strip()
            self._buf = ""
            if chunk:
                out.append(chunk)
        return out

    def _drain(self, *, complete_only: bool) -> list[str]:
        out: list[str] = []
        while True:
            boundary = self._find_boundary(self._buf)
            if boundary is None:
                if not complete_only and len(self._buf) > self._max_chars:
                    forced = self._force_split(self._buf)
                    if forced:
                        out.append(forced[0].strip())
                        self._buf = forced[1]
                        continue
                break
            candidate = self._buf[: boundary + 1]
            if self._word_count(candidate) < self._min_words:
                break
            out.append(candidate.strip())
            self._buf = self._buf[boundary + 1 :].lstrip()
        while len(self._buf) > self._max_chars:
            forced = self._force_split(self._buf)
            if not forced:
                break
            out.append(forced[0].strip())
            self._buf = forced[1]
        return [c for c in out if c]

    def _find_boundary(self, text: str) -> int | None:
        for match in re.finditer(r'[.!?][\)\]"\'»]*(?:\s+|$)', text):
            end = match.end()
            punct_idx = match.start()
            if self._is_abbreviation_boundary(text, punct_idx):
                continue
            if self._is_single_cap_letter_boundary(text, punct_idx):
                continue
            if end <= len(text.rstrip()):
                return punct_idx
        return None

    def _is_abbreviation_boundary(self, text: str, punct_idx: int) -> bool:
        prefix = text[:punct_idx]
        token = prefix.rsplit(None, 1)[-1] if prefix.strip() else ""
        token = token.rstrip(".)\"']")
        token_l = token.lower().rstrip(".")
        if token_l in _ABBREV:
            return True
        return bool(re.fullmatch(r"\d+\.\d*", token))

    def _is_single_cap_letter_boundary(self, text: str, punct_idx: int) -> bool:
        prefix = text[:punct_idx].rstrip()
        if not prefix:
            return False
        token = prefix.rsplit(None, 1)[-1]
        return len(token) == 1 and token.isupper()

    @staticmethod
    def _word_count(text: str) -> int:
        return len(text.split())

    @staticmethod
    def _force_split(text: str) -> tuple[str, str] | None:
        if len(text) <= 220:
            return None
        window = text[:220]
        cut = window.rfind(", ")
        if cut < 40:
            cut = window.rfind(" ")
        if cut < 20:
            cut = 220
        return text[:cut].rstrip(), text[cut:].lstrip()


def sanitise_for_tts(text: str) -> str:
    cleaned = _THINK_BLOCK.sub("", text)
    cleaned = _MD_CHARS.sub("", cleaned)
    cleaned = _LINK.sub("", cleaned)
    cleaned = _NON_BMP.sub("", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned
