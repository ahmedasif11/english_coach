from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from backend.app.core.clock import FixedClock
from backend.app.core.config import load_settings
from backend.app.core.errors import Conflict, NotFound
from backend.app.learner.concepts import load_concepts, sync_concepts
from backend.app.learner.schemas import (
    AddFactInput,
    LearnerValidationError,
    NewObservation,
    ObservationDetail,
    UpdateFactInput,
    default_observation_weight,
)
from backend.app.learner.service import LearnerService
from backend.app.storage.db import create_engine_for_path, database_path, run_migrations
from backend.app.storage.models import Dispute, Observation, ProfileFact


@pytest.fixture
def learner_stack(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setenv("ENGLISH_COACH_DATA_DIR", str(data))
    settings = load_settings()
    run_migrations(settings)
    engine = create_engine_for_path(database_path(settings))
    factory = sessionmaker(bind=engine, autoflush=False)
    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    with factory() as db:
        sync_concepts(db, load_concepts())
    service = LearnerService(factory, clock)
    yield service, factory, clock
    engine.dispose()


def _obs(**kwargs: object) -> NewObservation:
    base = {
        "concept_id": "gram.verb.past_simple",
        "kind": "error",
        "context": "conversation",
        "scaffold": "S2",
        "status": "suspected",
    }
    base.update(kwargs)
    return NewObservation.model_validate(base)


def test_default_weights() -> None:
    assert default_observation_weight("conversation", "S0") == 1.0
    assert default_observation_weight("delayed_probe", "S0") == 1.5
    assert default_observation_weight("conversation", "S1") == 0.8
    assert default_observation_weight("exercise", "S3") == 0.25


def test_add_observations_ok_and_weights(learner_stack) -> None:
    service, factory, _clock = learner_stack
    ids = service.add_observations(
        [
            _obs(scaffold="S0", context="conversation", weight=None),
            _obs(scaffold="S0", context="delayed_probe", weight=None),
            _obs(scaffold="S1"),
        ],
    )
    assert len(ids) == 3
    with factory() as db:
        rows = db.scalars(select(Observation).where(Observation.id.in_(ids))).all()
    by_id = {r.id: r for r in rows}
    assert by_id[ids[0]].weight == 1.0
    assert by_id[ids[1]].weight == 1.5
    assert by_id[ids[2]].weight == 0.8


def test_add_observations_confirmed_requires_confirmed_by(learner_stack) -> None:
    service, factory, _ = learner_stack
    with pytest.raises(LearnerValidationError):
        service.add_observations([_obs(status="confirmed")])
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(Observation)) == 0


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("concept_id", "missing.id"),
        ("kind", "bogus"),
        ("context", "bogus"),
        ("scaffold", "S9"),
        ("status", "disputed"),
        ("confidence", 1.5),
    ],
)
def test_add_observations_rejections_no_partial_write(
    learner_stack,
    field: str,
    value: object,
) -> None:
    service, factory, _ = learner_stack
    good = _obs()
    bad = _obs(**{field: value})
    with pytest.raises(LearnerValidationError):
        service.add_observations([good, bad])
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(Observation)) == 0


def test_add_observations_confirmed_ok(learner_stack) -> None:
    service, factory, _ = learner_stack
    obs = _obs(
        status="confirmed",
        detail=ObservationDetail(confirmed_by=["samples_2of3", "classifier_valid"]),
    )
    ids = service.add_observations([obs])
    with factory() as db:
        row = db.get(Observation, ids[0])
    assert row is not None
    assert row.status == "confirmed"
    detail = json.loads(row.detail_json or "{}")
    assert detail["confirmed_by"] == ["samples_2of3", "classifier_valid"]


def test_dispute_creates_row_and_history(learner_stack) -> None:
    service, factory, clock = learner_stack
    obs_id = service.add_observations([_obs(status="suspected")])[0]
    result = service.dispute(obs_id, "not_an_error", "note ignored in logs")
    assert result.status == "disputed"
    with factory() as db:
        obs = db.get(Observation, obs_id)
        dispute = db.get(Dispute, result.dispute_id)
        assert obs is not None and dispute is not None
        assert obs.status == "disputed"
        assert dispute.reason == "not_an_error"
        detail = json.loads(obs.detail_json or "{}")
        assert len(detail["history"]) == 1
        entry = detail["history"][0]
        assert entry["to"] == "disputed"
        assert entry["by"] == "owner"
        assert entry["from"] == "suspected"
        assert entry["ts"] == clock.now().isoformat().replace("+00:00", "Z")


def test_dispute_not_found(learner_stack) -> None:
    service, _, _ = learner_stack
    with pytest.raises(NotFound):
        service.dispute(9999, "other", None)


def test_dispute_conflict_second_time(learner_stack) -> None:
    service, _, _ = learner_stack
    obs_id = service.add_observations([_obs()])[0]
    service.dispute(obs_id, "other", None)
    with pytest.raises(Conflict):
        service.dispute(obs_id, "other", None)


def test_dispute_rejected_observation_conflict(learner_stack) -> None:
    service, _, _ = learner_stack
    obs_id = service.add_observations([_obs(status="rejected")])[0]
    with pytest.raises(Conflict):
        service.dispute(obs_id, "not_an_error", None)


def test_facts_crud_order_and_tombstone(learner_stack) -> None:
    service, factory, _clock = learner_stack
    a = service.add_fact(AddFactInput(key="city", value="Berlin", pinned=False))
    with factory() as db:
        row = db.get(ProfileFact, a.id)
        row.updated_at = "2026-01-01T00:00:00Z"
        db.commit()
    b = service.add_fact(AddFactInput(key="role", value="Engineer", pinned=True))
    listed = service.list_facts()
    assert [f.id for f in listed] == [b.id, a.id]
    patched = service.update_fact(a.id, UpdateFactInput(value="Munich", pinned=True))
    assert patched.value == "Munich"
    assert patched.pinned is True
    service.delete_fact(a.id)
    with factory() as db:
        tomb = db.get(ProfileFact, a.id)
        assert tomb is not None
        assert tomb.deleted == 1
        assert tomb.value is None
        assert tomb.key == "city"
    assert all(f.id != a.id for f in service.list_facts())
    with pytest.raises(NotFound):
        service.update_fact(a.id, UpdateFactInput(value="X"))
    with pytest.raises(NotFound):
        service.delete_fact(a.id)


def test_fact_length_limits(learner_stack) -> None:
    service, _, _ = learner_stack
    with pytest.raises(LearnerValidationError):
        service.add_fact(AddFactInput(key="k" * 61, value="v"))
    with pytest.raises(LearnerValidationError):
        service.add_fact(AddFactInput(key="k", value="v" * 301))
