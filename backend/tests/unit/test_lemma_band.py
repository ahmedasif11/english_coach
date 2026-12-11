from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[3]
_SCRIPT_PATH = _REPO_ROOT / "scripts" / "build_lemma_band.py"


def _load_build_module():
    name = "build_lemma_band"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, _SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


blb = _load_build_module()


def _write_csv(path: Path, rows: list[tuple[str, str]]) -> None:
    path.write_text(
        "headword,pos,CEFR\n"
        + "\n".join(f"{hw},{pos},{band}" for hw, pos, band in rows)
        + "\n",
        encoding="utf-8",
    )


def test_slash_split_lowercase(tmp_path: Path) -> None:
    vocab = tmp_path / "vocab.csv"
    octanove = tmp_path / "oct.csv"
    _write_csv(vocab, [("Run/Runs", "verb", "A2")])
    _write_csv(octanove, [])
    bands = blb.lemma_bands_from_csv_paths(vocab, octanove)
    assert bands["run"] == "A2"
    assert bands["runs"] == "A2"


def test_whitespace_phrase_dropped(tmp_path: Path) -> None:
    vocab = tmp_path / "vocab.csv"
    octanove = tmp_path / "oct.csv"
    _write_csv(vocab, [("ice cream", "noun", "A1"), ("mint", "noun", "A1")])
    _write_csv(octanove, [])
    bands = blb.lemma_bands_from_csv_paths(vocab, octanove)
    assert "ice cream" not in bands
    assert "mint" in bands


def test_lowest_band_wins(tmp_path: Path) -> None:
    vocab = tmp_path / "vocab.csv"
    octanove = tmp_path / "oct.csv"
    _write_csv(vocab, [("light", "noun", "A2"), ("light", "adjective", "B2")])
    _write_csv(octanove, [("light", "noun", "C1")])
    bands = blb.lemma_bands_from_csv_paths(vocab, octanove)
    assert bands["light"] == "A2"


def test_unknown_band_skipped(tmp_path: Path) -> None:
    vocab = tmp_path / "vocab.csv"
    octanove = tmp_path / "oct.csv"
    vocab.write_text("headword,pos,CEFR\nfoo,verb,ZZ\nbar,noun,A1\n", encoding="utf-8")
    _write_csv(octanove, [])
    bands = blb.lemma_bands_from_csv_paths(vocab, octanove)
    assert "foo" not in bands
    assert bands["bar"] == "A1"


def test_render_sorted_header(tmp_path: Path) -> None:
    vocab = tmp_path / "vocab.csv"
    octanove = tmp_path / "oct.csv"
    _write_csv(vocab, [("zebra", "noun", "B1"), ("alpha", "noun", "A1")])
    _write_csv(octanove, [])
    out = tmp_path / "out"
    blb.write_lemma_band_tsv(vocab, octanove, out)
    text = (out / "lemma_band.tsv").read_text(encoding="utf-8")
    assert text.startswith("lemma\tband\n")
    lines = text.strip().splitlines()[1:]
    lemmas = [line.split("\t", 1)[0] for line in lines]
    assert lemmas == sorted(lemmas)


def test_second_build_noop_on_bytes(tmp_path: Path) -> None:
    vocab = tmp_path / "vocab.csv"
    octanove = tmp_path / "oct.csv"
    _write_csv(vocab, [("token", "noun", "A1")])
    _write_csv(octanove, [])
    out = tmp_path / "out"
    blb.write_lemma_band_tsv(vocab, octanove, out)
    first = (out / "lemma_band.tsv").read_bytes()
    blb.write_lemma_band_tsv(vocab, octanove, out)
    second = (out / "lemma_band.tsv").read_bytes()
    assert first == second


def test_refuse_destination_inside_repo(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        blb.build_cefrj_resources(_REPO_ROOT)


def test_checksum_skip_is_noop(tmp_path: Path) -> None:
    out_dir = tmp_path / "resources" / "cefrj"
    out_dir.mkdir(parents=True)
    vocab = out_dir / blb._VOCAB_CSV
    octanove = out_dir / blb._OCTANOVE_CSV
    _write_csv(vocab, [("w", "noun", "A1")])
    _write_csv(octanove, [])
    blb.write_lemma_band_tsv(vocab, octanove, out_dir)
    blb.write_sha256sums(out_dir)
    before = (out_dir / "lemma_band.tsv").read_bytes()
    blb.build_cefrj_resources(tmp_path)
    after = (out_dir / "lemma_band.tsv").read_bytes()
    assert before == after


def test_wordfreq_zipf_is_float() -> None:
    from wordfreq import zipf_frequency

    value = zipf_frequency("the", "en")
    assert isinstance(value, float)


def test_simplemma_lemmatises_english_token() -> None:
    from simplemma import lemmatize

    assert lemmatize("running", lang="en") == "run"


def test_backend_voice_conversation_api_practice_no_word_libs() -> None:
    roots = (
        _REPO_ROOT / "backend" / "voice",
        _REPO_ROOT / "backend" / "conversation",
        _REPO_ROOT / "backend" / "api",
        _REPO_ROOT / "backend" / "practice",
    )
    banned = ("simplemma", "wordfreq")
    for root in roots:
        if not root.is_dir():
            continue
        for path in root.rglob("*.py"):
            text = path.read_text(encoding="utf-8")
            for name in banned:
                assert name not in text, (path, name)


def test_backend_no_wordfreq_or_simplemma_imports() -> None:
    backend = _REPO_ROOT / "backend"
    this_file = Path(__file__).resolve()
    vocab_py = (_REPO_ROOT / "backend" / "analysis" / "vocab.py").resolve()
    allowed = {this_file, vocab_py}
    banned = ("simplemma", "wordfreq")
    for path in backend.rglob("*.py"):
        if path.resolve() in allowed:
            continue
        text = path.read_text(encoding="utf-8")
        for name in banned:
            assert name not in text, (path, name)