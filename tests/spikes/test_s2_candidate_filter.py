from spikes.s2_metrics import (
    DivergenceCandidate,
    classify_divergence_candidate,
    english_vocab,
    filter_divergence_candidates,
)


def _cand(a: str, b: str) -> DivergenceCandidate:
    aw = tuple(a.split()) if a else ()
    bw = tuple(b.split()) if b else ()
    return DivergenceCandidate(ref_start=0, ref_end=1, a_words=aw, b_words=bw)


def test_drop_compound_split_today() -> None:
    fc = classify_divergence_candidate(_cand("today", "to day"))
    assert not fc.kept and "compound" in fc.reason


def test_drop_software_soft_war() -> None:
    fc = classify_divergence_candidate(_cand("software", "soft war"))
    assert not fc.kept


def test_drop_b_nonword_karachi_garble() -> None:
    vocab = english_vocab() | frozenset({"karachi"})
    fc = classify_divergence_candidate(_cand("karachi", "curarci"), vocab=vocab)
    assert not fc.kept and fc.reason == "drop:b_nonword"


def test_keep_this_the_substitution() -> None:
    vocab = frozenset({"this", "the", "day", "to", "soft", "war", "software", "today"})
    fc = classify_divergence_candidate(_cand("this", "the"), vocab=vocab)
    assert fc.kept and "function" in fc.reason


def test_keep_irregular_went_go() -> None:
    vocab = frozenset({"went", "go", "gone"})
    fc = classify_divergence_candidate(_cand("go", "went"), vocab=vocab)
    assert fc.kept


def test_keep_information_informations() -> None:
    vocab = english_vocab() | frozenset({"information"})
    fc = classify_divergence_candidate(_cand("information", "informations"), vocab=vocab)
    assert fc.kept and fc.reason == "keep:inflection"


def test_keep_advice_advices() -> None:
    vocab = english_vocab() | frozenset({"advice"})
    fc = classify_divergence_candidate(_cand("advice", "advices"), vocab=vocab)
    assert fc.kept and fc.reason == "keep:inflection"


def test_keep_go_goes_and_goes_go() -> None:
    vocab = english_vocab() | frozenset({"go"})
    assert classify_divergence_candidate(_cand("go", "goes"), vocab=vocab).kept
    assert classify_divergence_candidate(_cand("goes", "go"), vocab=vocab).kept


def test_keep_was_were() -> None:
    vocab = frozenset({"was", "were", "be"})
    fc = classify_divergence_candidate(_cand("was", "were"), vocab=vocab)
    assert fc.kept


def test_keep_the_deleted() -> None:
    vocab = frozenset({"the"})
    fc = classify_divergence_candidate(_cand("the", ""), vocab=vocab)
    assert fc.kept and "delete" in fc.reason


def test_keep_to_inserted() -> None:
    vocab = frozenset({"to"})
    fc = classify_divergence_candidate(_cand("", "to"), vocab=vocab)
    assert fc.kept and "insert" in fc.reason


def test_drop_laptop_lap_top() -> None:
    vocab = frozenset({"laptop", "lap", "top"})
    fc = classify_divergence_candidate(_cand("laptop", "lap top"), vocab=vocab)
    assert not fc.kept


def test_filter_inflection_before_compound_distance() -> None:
    cands = [
        _cand("laptop", "lap top"),
        _cand("advice", "advices"),
    ]
    vocab = english_vocab() | frozenset({"advice", "laptop", "lap", "top"})
    out = filter_divergence_candidates(cands, vocab=vocab)
    assert sum(1 for x in out if x.kept) == 1
    assert out[1].kept
