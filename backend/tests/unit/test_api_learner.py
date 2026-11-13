from __future__ import annotations

from fastapi.testclient import TestClient

from backend.app.core.config import load_settings
from backend.app.learner.schemas import NewObservation, ObservationDetail
from backend.app.main import create_app

_API_BASE = "http://127.0.0.1:8765"
_ORIGIN_OK = "http://127.0.0.1:8765"


def _test_settings(**updates: object):
    return load_settings().model_copy(update=updates)


def _client() -> tuple[TestClient, str]:
    app = create_app(_test_settings(offline_guard=False))
    token = app.state.api_token
    client = TestClient(app, base_url=_API_BASE)
    return client, token


def _headers(token: str) -> dict[str, str]:
    return {"X-Coach-Token": token, "Origin": _ORIGIN_OK}


def test_facts_routes_need_token() -> None:
    app = create_app(_test_settings(offline_guard=False))
    with TestClient(app, base_url=_API_BASE) as client:
        assert client.get("/api/profile/facts").status_code == 401


def test_facts_crud_via_api() -> None:
    client, token = _client()
    with client:
        h = _headers(token)
        empty = client.get("/api/profile/facts", headers=h)
        assert empty.status_code == 200
        assert empty.json()["facts"] == []

        created = client.post(
            "/api/profile/facts",
            headers=h,
            json={"key": "hobby", "value": "climbing", "pinned": True},
        )
        assert created.status_code == 201
        fact_id = created.json()["id"]

        listed = client.get("/api/profile/facts", headers=h)
        assert listed.json()["facts"][0]["id"] == fact_id
        assert listed.json()["facts"][0]["pinned"] is True

        patched = client.patch(
            f"/api/profile/facts/{fact_id}",
            headers=h,
            json={"value": "bouldering"},
        )
        assert patched.status_code == 200
        assert patched.json()["value"] == "bouldering"

        deleted = client.delete(f"/api/profile/facts/{fact_id}", headers=h)
        assert deleted.status_code == 204
        assert client.get("/api/profile/facts", headers=h).json()["facts"] == []

        missing = client.patch(f"/api/profile/facts/{fact_id}", headers=h, json={"value": "x"})
        assert missing.status_code == 404


def test_facts_validation_422() -> None:
    client, token = _client()
    with client:
        h = _headers(token)
        resp = client.post(
            "/api/profile/facts",
            headers=h,
            json={"key": "k" * 61, "value": "v"},
        )
        assert resp.status_code == 422
        assert resp.json()["error"]["code"] == "LEARNER_VALIDATION"


def test_facts_extra_field_forbidden() -> None:
    client, token = _client()
    with client:
        h = _headers(token)
        resp = client.post(
            "/api/profile/facts",
            headers=h,
            json={"key": "k", "value": "v", "extra": 1},
        )
        assert resp.status_code == 422


def test_dispute_via_api() -> None:
    client, token = _client()
    with client:
        h = _headers(token)
        learner = client.app.state.learner
        obs_id = learner.add_observations(
            [
                NewObservation.model_validate(
                    {
                        "concept_id": "gram.verb.past_simple",
                        "kind": "error",
                        "context": "conversation",
                        "scaffold": "S2",
                        "status": "suspected",
                    },
                ),
            ],
        )[0]
        resp = client.post(
            f"/api/observations/{obs_id}/dispute",
            headers=h,
            json={"reason": "asr_wrong", "note": "test"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["observation_id"] == obs_id
        assert body["status"] == "disputed"
        assert "dispute_id" in body

        again = client.post(
            f"/api/observations/{obs_id}/dispute",
            headers=h,
            json={"reason": "other"},
        )
        assert again.status_code == 409
        assert again.json()["error"]["code"] == "CONFLICT"


def test_dispute_not_found() -> None:
    client, token = _client()
    with client:
        h = _headers(token)
        resp = client.post(
            "/api/observations/99999/dispute",
            headers=h,
            json={"reason": "other"},
        )
        assert resp.status_code == 404


def test_lifespan_loads_concepts() -> None:
    client, token = _client()
    with client:
        h = _headers(token)
        health = client.get("/api/health", headers=h)
        assert health.status_code == 200
        learner = client.app.state.learner
        ids = learner.add_observations(
            [
                NewObservation.model_validate(
                    {
                        "concept_id": "flu.chunking",
                        "kind": "correct_use",
                        "context": "conversation",
                        "scaffold": "S0",
                        "status": "confirmed",
                        "detail": ObservationDetail(confirmed_by=["samples_2of3"]),
                    },
                ),
            ],
        )
        assert len(ids) == 1
