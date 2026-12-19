from __future__ import annotations

import json

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from backend.main import create_app
from backend.storage.models import Job, Observation, PracticeRun, Review, User
from backend.storage.models import Session as SessionRow
from backend.tests.unit.test_api_rest import (
    _API_BASE,
    _auth_headers,
    _client,
    _test_settings,
)

_CONCEPT = "gram.verb.past_simple"


def _v1_headers(token: str, **extra: str) -> dict[str, str]:
    return {**_auth_headers(token), **extra}


def _create_run(client: TestClient, token: str, *, idem: str | None = None) -> dict:
    headers = _v1_headers(token)
    if idem:
        headers["Idempotency-Key"] = idem
    resp = client.post(
        "/api/v1/practice/runs",
        headers=headers,
        json={"concept_id": _CONCEPT},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_create_run_session_mode_practice_no_analysis_job() -> None:
    with _client(_test_settings(offline_guard=False))[0] as client, client as c:
        token = c.app.state.api_token
        factory: sessionmaker[Session] = c.app.state.db
        before_jobs = 0
        with factory() as db:
            before_jobs = int(db.scalar(select(func.count()).select_from(Job)) or 0)

        body = _create_run(c, token)
        assert body["stage"] == "diagnose"
        with factory() as db:
            sess = db.get(SessionRow, body["session_id"])
            assert sess is not None
            assert sess.mode == "practice"
            assert sess.status == "active"
            run = db.get(PracticeRun, body["run_id"])
            assert run is not None
            assert run.session_id == body["session_id"]
            after_jobs = int(db.scalar(select(func.count()).select_from(Job)) or 0)
        assert after_jobs == before_jobs


def test_idempotent_replay_post_practice_runs() -> None:
    with _client(_test_settings(offline_guard=False))[0] as client, client as c:
        token = c.app.state.api_token
        headers = {**_v1_headers(token), "Idempotency-Key": "practice-run-once"}
        payload = {"concept_id": _CONCEPT}
        first = c.post("/api/v1/practice/runs", headers=headers, json=payload)
        second = c.post("/api/v1/practice/runs", headers=headers, json=payload)
        assert first.status_code == 201
        assert second.status_code == 201
        assert first.json() == second.json()


def test_second_active_session_session_active() -> None:
    with _client(_test_settings(offline_guard=False))[0] as client, client as c:
        token = c.app.state.api_token
        conv = c.post(
            "/api/v1/sessions",
            headers=_v1_headers(token),
            json={"mode": "conversation"},
        )
        assert conv.status_code == 201
        blocked = c.post(
            "/api/v1/practice/runs",
            headers=_v1_headers(token),
            json={"concept_id": _CONCEPT},
        )
        assert blocked.status_code == 409
        body = blocked.json()
        assert body["error"]["code"] == "SESSION_ACTIVE"
        assert body["session_id"] == conv.json()["id"]
        assert body["mode"] == "conversation"


def test_active_practice_session_includes_run_id() -> None:
    with _client(_test_settings(offline_guard=False))[0] as client, client as c:
        token = c.app.state.api_token
        created = _create_run(c, token)
        blocked = c.post(
            "/api/v1/practice/runs",
            headers=_v1_headers(token),
            json={"concept_id": _CONCEPT},
        )
        assert blocked.status_code == 409
        body = blocked.json()
        assert body["error"]["code"] == "SESSION_ACTIVE"
        assert body["run_id"] == created["run_id"]
        assert body["session_id"] == created["session_id"]
        assert body["mode"] == "practice"
        assert body["concept_id"] == _CONCEPT


def test_advance_back_before_attempts() -> None:
    with _client(_test_settings(offline_guard=False))[0] as client, client as c:
        token = c.app.state.api_token
        created = _create_run(c, token)
        run_id = created["run_id"]
        headers = _v1_headers(token)
        c.post(
            f"/api/v1/practice/runs/{run_id}/advance",
            headers=headers,
            json={"action": "start"},
        )
        c.post(
            f"/api/v1/practice/runs/{run_id}/advance",
            headers=headers,
            json={"action": "continue"},
        )
        back = c.post(
            f"/api/v1/practice/runs/{run_id}/advance",
            headers=headers,
            json={"action": "back"},
        )
        assert back.status_code == 200
        assert back.json()["kind"] in ("noticing", "teach")

        status = c.get(f"/api/v1/practice/runs/{run_id}", headers=headers)
        assert status.json().get("can_go_back") is True


def test_unknown_concept_no_card() -> None:
    with _client(_test_settings(offline_guard=False))[0] as client, client as c:
        token = c.app.state.api_token
        resp = c.post(
            "/api/v1/practice/runs",
            headers=_v1_headers(token),
            json={"concept_id": "gram.other.unknown_concept"},
        )
        assert resp.status_code == 404
        assert resp.json()["error"]["code"] == "NO_CARD"


def test_another_users_run_not_found() -> None:
    app = create_app(_test_settings(offline_guard=False))
    with TestClient(app, base_url=_API_BASE) as client:
        token = client.app.state.api_token
        factory: sessionmaker[Session] = client.app.state.db
        with factory() as db:
            other = User(created_at="2026-06-01T12:00:00Z")
            db.add(other)
            db.flush()
            other_id = int(other.id)
            sess = SessionRow(
                user_id=other_id,
                mode="practice",
                status="active",
                started_at="2026-06-01T12:00:00Z",
                concept_id=_CONCEPT,
            )
            db.add(sess)
            db.flush()
            run = PracticeRun(
                user_id=other_id,
                session_id=sess.id,
                concept_id=_CONCEPT,
                card_version="1",
                stage="diagnose",
                started_at="2026-06-01T12:00:00Z",
            )
            db.add(run)
            db.commit()
            run_id = int(run.id)

        resp = client.get(f"/api/v1/practice/runs/{run_id}", headers=_v1_headers(token))
    assert resp.status_code == 404


def test_transform_next_item_json_includes_incorrect_sentence_only() -> None:
    from backend.api.practice import _step_to_api
    from backend.practice.engine import ItemStep

    step = ItemStep(
        item_id=100,
        item_type="transform",
        scaffold="S2",
        spoken=False,
        prompt="Fix the verb in this line.",
        instructions="Rewrite the sentence.",
        incorrect_sentence="He go to school yesterday.",
        stage="guided",
    )
    body = _step_to_api(step)
    assert body["incorrect_sentence"] == "He go to school yesterday."
    assert body["instructions"] == "Rewrite the sentence."
    raw = json.dumps(body)
    assert "went to school" not in raw
    assert "hint" not in body
    assert "correct_sentence" not in body
    assert "accepted_answers" not in body


def test_error_spot_next_item_json_includes_incorrect_sentence_only() -> None:
    from backend.api.practice import _step_to_api
    from backend.practice.engine import ItemStep

    step = ItemStep(
        item_id=99,
        item_type="error_spot",
        scaffold="S3",
        spoken=False,
        prompt="Find the agreement mistake.",
        instructions="Type the full corrected sentence.",
        incorrect_sentence="He don't like spicy food.",
        stage="controlled",
    )
    body = _step_to_api(step)
    assert body["incorrect_sentence"] == "He don't like spicy food."
    assert body["instructions"] == "Type the full corrected sentence."
    raw = json.dumps(body)
    assert "does not like" not in raw
    assert "hint" not in body
    assert "correct_sentence" not in body
    assert "accepted_answers" not in body


def test_card_response_has_no_answer_keys() -> None:
    with _client(_test_settings(offline_guard=False))[0] as client, client as c:
        token = c.app.state.api_token
        resp = c.get(
            f"/api/v1/practice/concepts/{_CONCEPT}/card",
            headers=_v1_headers(token),
        )
        assert resp.status_code == 200
        raw = json.dumps(resp.json())
        assert "keyed" not in raw
        assert "exercises" not in resp.json()
        assert "detector" not in resp.json()
        assert "answer_key" not in raw.lower()


def test_json_attempt_advances() -> None:
    with _client(_test_settings(offline_guard=False))[0] as client, client as c:
        token = c.app.state.api_token
        created = _create_run(c, token)
        run_id = created["run_id"]
        c.post(
            f"/api/v1/practice/runs/{run_id}/advance",
            headers=_v1_headers(token),
            json={"action": "start"},
        )
        c.post(
            f"/api/v1/practice/runs/{run_id}/advance",
            headers=_v1_headers(token),
            json={"action": "continue"},
        )
        step = c.get(f"/api/v1/practice/runs/{run_id}/next", headers=_v1_headers(token))
        assert step.status_code == 200
        item = step.json()
        if item.get("kind") == "item" and not item.get("spoken"):
            attempt = c.post(
                f"/api/v1/practice/runs/{run_id}/attempts",
                headers={**_v1_headers(token), "Content-Type": "application/json"},
                json={"item_id": item["item_id"], "answer": "placeholder wrong"},
            )
            assert attempt.status_code == 200
            body = attempt.json()
            assert "outcome" in body
            assert body["next"] in ("retry", "advance")
            assert "feedback" in body or body["outcome"] == "correct"


def test_multipart_attempt_invalid_wav_415() -> None:
    with _client(_test_settings(offline_guard=False))[0] as client, client as c:
        token = c.app.state.api_token
        created = _create_run(c, token)
        run_id = created["run_id"]
        resp = c.post(
            f"/api/v1/practice/runs/{run_id}/attempts",
            headers=_v1_headers(token),
            data={"item_id": "1"},
            files={"audio": ("clip.wav", b"RIFF", "audio/wav")},
        )
        assert resp.status_code == 415


def test_end_run_abandoned_no_analysis_job() -> None:
    with _client(_test_settings(offline_guard=False))[0] as client, client as c:
        token = c.app.state.api_token
        factory: sessionmaker[Session] = c.app.state.db
        created = _create_run(c, token)
        run_id = created["run_id"]
        session_id = created["session_id"]
        with factory() as db:
            before_jobs = int(db.scalar(select(func.count()).select_from(Job)) or 0)

        ended = c.post(
            f"/api/v1/practice/runs/{run_id}/end",
            headers=_v1_headers(token),
        )
        assert ended.status_code == 200
        assert ended.json()["stage"] == "abandoned"

        with factory() as db:
            sess = db.get(SessionRow, session_id)
            assert sess is not None
            assert sess.status == "ended"
            run = db.get(PracticeRun, run_id)
            assert run is not None
            assert run.stage == "abandoned"
            after_jobs = int(db.scalar(select(func.count()).select_from(Job)) or 0)
        assert after_jobs == before_jobs


def test_replace_active_abandon_creates_new_practice_run() -> None:
    with _client(_test_settings(offline_guard=False))[0] as client, client as c:
        token = c.app.state.api_token
        conv = c.post(
            "/api/v1/sessions",
            headers=_v1_headers(token),
            json={"mode": "conversation"},
        )
        assert conv.status_code == 201
        created = c.post(
            "/api/v1/practice/runs",
            headers=_v1_headers(token),
            json={"concept_id": _CONCEPT, "replace_active": "abandon"},
        )
        assert created.status_code == 201
        factory: sessionmaker[Session] = c.app.state.db
        with factory() as db:
            old = db.get(SessionRow, conv.json()["id"])
            assert old is not None
            assert old.status == "ended"


def test_v1_practice_requires_launch_token() -> None:
    with _client(_test_settings(offline_guard=False))[0] as client, client as c:
        resp = c.post(
            "/api/v1/practice/runs",
            headers={"Origin": "http://127.0.0.1:8765"},
            json={"concept_id": _CONCEPT},
        )
        assert resp.status_code == 401
        assert resp.json()["error"]["code"] == "UNAUTHORIZED"


def test_session_practice_mode_accepted_no_analysis_on_end() -> None:
    with _client(_test_settings(offline_guard=False))[0] as client, client as c:
        token = c.app.state.api_token
        factory: sessionmaker[Session] = c.app.state.db
        created = c.post(
            "/api/sessions",
            headers=_auth_headers(token),
            json={"mode": "practice", "concept_id": _CONCEPT},
        )
        assert created.status_code == 201
        sid = created.json()["id"]
        with factory() as db:
            before_jobs = int(db.scalar(select(func.count()).select_from(Job)) or 0)
        ended = c.post(f"/api/sessions/{sid}/end", headers=_auth_headers(token))
        assert ended.status_code == 202
        body = ended.json()
        assert body["status"] == "ended"
        assert body.get("job_id") is None
        with factory() as db:
            sess = db.get(SessionRow, sid)
            assert sess is not None
            assert sess.status == "ended"
            after_jobs = int(db.scalar(select(func.count()).select_from(Job)) or 0)
        assert after_jobs == before_jobs


def _me_user_id(c: TestClient, token: str) -> int:
    me = c.get("/api/me", headers=_auth_headers(token))
    assert me.status_code == 200, me.text
    factory: sessionmaker[Session] = c.app.state.db
    with factory() as db:
        uid = db.scalar(select(User.id).order_by(User.id.asc()).limit(1))
    assert uid is not None
    return int(uid)


def test_create_run_with_source_observation_personal_error_first() -> None:
    with _client(_test_settings(offline_guard=False))[0] as client, client as c:
        token = c.app.state.api_token
        factory: sessionmaker[Session] = c.app.state.db
        user_id = _me_user_id(c, token)
        quote = "She walk home last night."
        with factory() as db:
            conv = SessionRow(
                user_id=user_id,
                mode="conversation",
                status="analyzed",
                started_at="2026-06-01T11:00:00Z",
                ended_at="2026-06-01T11:10:00Z",
            )
            db.add(conv)
            db.flush()
            obs = Observation(
                user_id=user_id,
                concept_id=_CONCEPT,
                kind="error",
                status="confirmed",
                context="conversation",
                scaffold="S0",
                session_id=conv.id,
                ts="2026-06-01T11:05:00Z",
                original_text=quote,
                corrected_text="She walked home last night.",
                detail_json=json.dumps({"category_id": "R:VERB:TENSE"}),
            )
            db.add(obs)
            db.flush()
            obs_id = int(obs.id)
            db.add(
                Review(
                    user_id=user_id,
                    session_id=conv.id,
                    content_json=json.dumps(
                        {
                            "focus": [
                                {
                                    "personal_item": True,
                                    "practise": {
                                        "concept_id": _CONCEPT,
                                        "observation_id": obs_id,
                                    },
                                },
                            ],
                        },
                    ),
                    generated_at="2026-06-01T11:15:00Z",
                ),
            )
            db.commit()

        resp = c.post(
            "/api/v1/practice/runs",
            headers={**_v1_headers(token), "Idempotency-Key": "personal-source-obs"},
            json={"concept_id": _CONCEPT, "source_observation_id": obs_id},
        )
        assert resp.status_code == 201, resp.text
        run_id = resp.json()["run_id"]
        with factory() as db:
            run = db.get(PracticeRun, run_id)
            assert run is not None
            runtime = json.loads(run.item_queue_json or "{}")
        first = runtime["controlled_queue"][0]
        assert first["source"] == "personal_error"
        assert first["payload"]["incorrect_sentence"] == quote


def test_create_run_other_users_source_observation_returns_404() -> None:
    with _client(_test_settings(offline_guard=False))[0] as client, client as c:
        token = c.app.state.api_token
        factory: sessionmaker[Session] = c.app.state.db
        _me_user_id(c, token)
        with factory() as db:
            other = User(created_at="2026-06-01T12:00:00Z")
            db.add(other)
            db.flush()
            other_id = int(other.id)
            conv = SessionRow(
                user_id=other_id,
                mode="conversation",
                status="analyzed",
                started_at="2026-06-01T11:00:00Z",
                ended_at="2026-06-01T11:10:00Z",
            )
            db.add(conv)
            db.flush()
            obs = Observation(
                user_id=other_id,
                concept_id=_CONCEPT,
                kind="error",
                status="confirmed",
                context="conversation",
                scaffold="S0",
                session_id=conv.id,
                original_text="They go yesterday.",
                corrected_text="They went yesterday.",
                detail_json=json.dumps({"category_id": "R:VERB:TENSE"}),
            )
            db.add(obs)
            db.flush()
            obs_id = int(obs.id)
            db.commit()

        resp = c.post(
            "/api/v1/practice/runs",
            headers={**_v1_headers(token), "Idempotency-Key": "foreign-obs"},
            json={"concept_id": _CONCEPT, "source_observation_id": obs_id},
        )
        assert resp.status_code == 404
        assert resp.json()["error"]["code"] == "NOT_FOUND"