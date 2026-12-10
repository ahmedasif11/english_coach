from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta

import pytest

from backend.learner.mastery import (
    ConceptFoldInfo,
    FoldObservation,
    MasteryConfig,
    beta_ppf,
    fold_mastery,
    load_mastery_yaml,
    observation_counts,
)

_T0 = datetime(2025, 1, 1, 12, 0, tzinfo=UTC)
_CONCEPT = ConceptFoldInfo(level="B1", card_version=1, reviewed_by_owner=True)
_USER = "user-1"
_CID = "gram.verb.past_simple"


def _obs(
    day: float,
    *,
    kind: str = "correct_use",
    context: str = "conversation",
    scaffold: str = "S0",
    session_id: int = 1,
    detector: str | None = None,
    **detail: object,
) -> FoldObservation:
    return FoldObservation(
        ts=_T0 + timedelta(days=day, hours=session_id),
        kind=kind,
        context=context,
        scaffold=scaffold,
        session_id=session_id,
        detector=detector,
        detail=dict(detail),
    )


def _cfg(**threshold_overrides: float | int) -> MasteryConfig:
    base = load_mastery_yaml()
    if not threshold_overrides:
        return base
    th = base.thresholds.model_copy(update=threshold_overrides)
    return base.model_copy(update={"thresholds": th})


def _now_after_sequence() -> datetime:
    # Close to last observation so decay does not zero out n_eff in fixture tests.
    return _T0 + timedelta(days=22)


def _build_mastered_obs(*, include_delayed_probe: bool = True) -> list[FoldObservation]:
    """Independent S0/S1 successes spanning ≥7 days; exercise anchor for delayed probe."""
    obs: list[FoldObservation] = [
        _obs(0, scaffold="S0", session_id=1),
        _obs(1, scaffold="S1", session_id=1),
        _obs(3, scaffold="S0", session_id=2),
        _obs(5, scaffold="S1", session_id=2),
        _obs(7, scaffold="S0", session_id=3),
        _obs(9, scaffold="S0", session_id=3),
        _obs(10, context="exercise", scaffold="S2", session_id=4, card_version=1),
    ]
    if include_delayed_probe:
        obs.append(
            _obs(
                12,
                context="delayed_probe",
                scaffold="S0",
                session_id=5,
            ),
        )
    # reinforce posterior mean / low bound and last three indep as correct_use
    obs.extend(
        [
            _obs(11, scaffold="S0", session_id=5),
            _obs(12, scaffold="S0", session_id=5),
            _obs(13, scaffold="S0", session_id=6),
            _obs(14, scaffold="S1", session_id=6),
            _obs(15, scaffold="S0", session_id=7),
            _obs(16, scaffold="S0", session_id=7),
            _obs(17, scaffold="S0", session_id=8),
            _obs(18, scaffold="S0", session_id=8),
            _obs(19, scaffold="S0", session_id=9),
        ],
    )
    return obs


def _fold(obs: list[FoldObservation], **kwargs: object):
    defaults = {
        "concept": _CONCEPT,
        "concept_id": _CID,
        "user_id": _USER,
        "prev_state": None,
        "learner_level": "B1",
        "cfg": _cfg(),
        "now": _now_after_sequence(),
    }
    defaults.update(kwargs)
    return fold_mastery(obs, **defaults)  # type: ignore[arg-type]


def test_beta_ppf_known_uniform() -> None:
    assert abs(beta_ppf(0.10, 1.0, 1.0) - 0.10) < 1e-4
    locked = beta_ppf(0.10, 8.0, 2.0)
    assert abs(locked - 0.631_637_636_210_074_8) < 1e-9


def test_shipped_mastery_yaml_loads() -> None:
    cfg = load_mastery_yaml()
    assert cfg.config_version == "1"
    assert cfg.thresholds.mastered_mean == 0.90
    assert cfg.practice.raise_accuracy == 0.85
    assert cfg.practice.queue_cap == 12


def test_ac6_exercise_only_never_mastered() -> None:
    cfg = _cfg()
    kinds = ("correct_use", "error", "avoidance")
    scaffolds = ("S1", "S2", "S3")
    for seed in range(40):
        rng = random.Random(seed)
        obs: list[FoldObservation] = []
        for i in range(rng.randint(5, 25)):
            obs.append(
                _obs(
                    float(i),
                    kind=rng.choice(kinds),
                    context="exercise",
                    scaffold=rng.choice(scaffolds),
                    session_id=rng.randint(1, 5),
                    ladder_rung=rng.choice((1, 2, 3)),
                    card_version=1,
                ),
            )
        result = _fold(obs, cfg=cfg)
        assert result.state != "mastered", seed


def test_criterion_a_alone_blocks_mastered() -> None:
    obs = _build_mastered_obs()
    cfg = _cfg(mastered_mean=0.99)
    assert _fold(obs, cfg=cfg).state != "mastered"


def test_criterion_b_alone_blocks_mastered() -> None:
    obs = _build_mastered_obs()
    cfg = _cfg(indep_min=20)
    assert _fold(obs, cfg=cfg).state != "mastered"


def test_criterion_c_alone_blocks_mastered() -> None:
    obs = _build_mastered_obs()
    # collapse successes to one day
    obs = [
        _obs(0, scaffold="S0", session_id=1),
        _obs(0.1, scaffold="S1", session_id=2),
        _obs(0.2, scaffold="S0", session_id=3),
        _obs(0.3, scaffold="S1", session_id=4),
        _obs(0.4, scaffold="S0", session_id=5),
        _obs(0.5, scaffold="S0", session_id=6),
        _obs(1, context="exercise", scaffold="S2", card_version=1),
        _obs(3, context="delayed_probe", scaffold="S0", session_id=7),
        _obs(4, scaffold="S0", session_id=8),
        _obs(5, scaffold="S0", session_id=9),
        _obs(6, scaffold="S0", session_id=10),
    ]
    r = _fold(obs)
    assert r.criteria["c"]["met"] is False
    assert r.state != "mastered"


def test_criterion_d_alone_blocks_mastered() -> None:
    obs = _build_mastered_obs(include_delayed_probe=False)
    r = _fold(obs)
    assert r.criteria["d"]["met"] is False
    assert r.state != "mastered"


def test_criterion_e_alone_blocks_mastered() -> None:
    obs = _build_mastered_obs()
    obs[-1] = _obs(18, scaffold="S0", session_id=8, kind="error")
    r = _fold(obs)
    assert r.criteria["e"]["met"] is False
    assert r.state != "mastered"


def test_mastered_when_all_criteria_met() -> None:
    obs = _build_mastered_obs()
    r = _fold(obs)
    assert r.state == "mastered"
    assert all(r.criteria[k]["met"] for k in ("a", "b", "c", "d", "e"))


def test_regression_from_mastered() -> None:
    obs = _build_mastered_obs()
    obs.extend(
        [
            _obs(20, scaffold="S0", session_id=9, kind="error"),
            _obs(21, scaffold="S1", session_id=9, kind="error"),
        ],
    )
    r = _fold(obs, prev_state="mastered")
    assert r.state == "improving"
    assert r.regressed is True


def test_decay_reduces_effective_evidence() -> None:
    obs = [_obs(0), _obs(1), _obs(2)]
    near = _fold(obs, now=_T0 + timedelta(days=3))
    far = _fold(obs, now=_T0 + timedelta(days=365))
    assert far.n_eff < near.n_eff
    assert far.p_mean <= near.p_mean


def test_unreviewed_card_excluded() -> None:
    o = _obs(0, context="exercise", scaffold="S2", card_version=1)
    concept = ConceptFoldInfo(level="B1", card_version=1, reviewed_by_owner=False)
    assert observation_counts(o, concept) is False
    r = _fold([o], concept=concept)
    assert r.n_eff < 1


def test_card_version_mismatch_excluded() -> None:
    o = _obs(0, context="exercise", scaffold="S2", card_version=2)
    assert observation_counts(o, _CONCEPT) is False


def test_conversation_error_counts_even_if_unreviewed() -> None:
    concept = ConceptFoldInfo(level="B1", card_version=1, reviewed_by_owner=False)
    o = _obs(0, kind="error")
    assert observation_counts(o, concept) is True


def test_rung_two_factor() -> None:
    o1 = _obs(0, context="exercise", scaffold="S2", ladder_rung=1, card_version=1)
    o2 = _obs(0, context="exercise", scaffold="S2", ladder_rung=2, card_version=1)
    r1 = _fold([o1])
    r2 = _fold([o2])
    assert r2.alpha < r1.alpha


def test_self_repair_and_gap_ignored() -> None:
    obs = [
        _obs(0, kind="self_repair"),
        _obs(1, kind="gap"),
        _obs(2),
    ]
    r_all = _fold(obs)
    r_clean = _fold([_obs(2)])
    assert r_all.alpha == r_clean.alpha
    assert r_all.beta == r_clean.beta


def test_delayed_probe_anchor_first_s0_success_without_exercise() -> None:
    obs = [
        _obs(0, scaffold="S0", session_id=1),
        _obs(1, scaffold="S1", session_id=1),
        _obs(3, scaffold="S0", session_id=2),
        _obs(5, scaffold="S1", session_id=2),
        _obs(7, scaffold="S0", session_id=3),
        _obs(9, scaffold="S0", session_id=3),
        _obs(10, context="delayed_probe", scaffold="S0", session_id=4),
        _obs(14, scaffold="S1", session_id=5),
        _obs(16, scaffold="S0", session_id=6),
        _obs(18, scaffold="S0", session_id=7),
    ]
    r = _fold(obs)
    assert r.criteria["d"]["met"] is True
    anchor = datetime.fromisoformat(r.criteria["d"]["anchor_ts"])
    probe = datetime.fromisoformat(r.criteria["d"]["probe_ts"])
    assert probe >= anchor + timedelta(hours=48)


def test_config_threshold_change_moves_state() -> None:
    obs = [
        _obs(0),
        _obs(1),
        _obs(2),
        _obs(3),
        _obs(4, kind="error"),
    ]
    now = _T0 + timedelta(days=6)
    loose = _cfg(needs_practice_mean=0.40)
    strict = _cfg(needs_practice_mean=0.99)
    assert _fold(obs, cfg=loose, now=now).state == "improving"
    assert _fold(obs, cfg=strict, now=now).state == "needs_practice"


def test_detector_card_prefix_requires_review() -> None:
    o = _obs(
        0,
        context="conversation",
        detector="card.correct_use",
        card_version=1,
    )
    assert observation_counts(o, _CONCEPT) is True
    bad = _obs(
        0,
        context="conversation",
        detector="card.correct_use",
        card_version=99,
    )
    assert observation_counts(bad, _CONCEPT) is False


def test_prior_mean_level_gap() -> None:
    from backend.learner.mastery import prior_mean_for_levels

    cfg = _cfg()
    assert prior_mean_for_levels("A1", "B1", cfg) == 0.85
    assert prior_mean_for_levels("A2", "B1", cfg) == 0.6
    assert prior_mean_for_levels("B1", "B1", cfg) == 0.3


def test_next_probe_due_before_delayed_probe_met() -> None:
    exercise = _obs(2, context="exercise", scaffold="S2", card_version=1)
    obs = [_obs(0, scaffold="S0"), exercise]
    r = _fold(obs, now=_T0 + timedelta(days=5))
    assert r.next_probe_due is not None
    assert r.next_probe_due == exercise.ts + timedelta(hours=48)


def test_fold_requires_tz_aware_now() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        fold_mastery(
            [],
            concept=_CONCEPT,
            concept_id=_CID,
            user_id=_USER,
            prev_state=None,
            learner_level="B1",
            cfg=_cfg(),
            now=datetime(2025, 1, 1),
        )