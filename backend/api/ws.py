from __future__ import annotations

import asyncio
import json
import logging
import struct
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker
from starlette.websockets import WebSocketState

from backend.api.live_slot import acquire_live_slot_sync, release_live_slot_sync
from backend.api.rest import end_session_and_enqueue
from backend.api.security import (
    check_host_header,
    check_origin_header,
    negotiate_ws_subprotocol,
    negotiate_ws_subprotocol_ticket,
)
from backend.api.ws_schemas import (
    AnalysisEvent,
    ClientFrame,
    EndFrame,
    EndTurnFrame,
    ModeFrame,
    PttFrame,
    TextFrame,
)
from backend.core.errors import CoachError, Conflict, ModelUnavailable, NotFound
from backend.jobs.runner import JobRunner
from backend.storage.models import Session as SessionRow
from backend.storage.models import Turn
from backend.voice.events import AudioEvent, ErrorEvent, VoiceEvent
from backend.voice.loop import VoiceLoop

if TYPE_CHECKING:
    from fastapi import FastAPI

_LOG = logging.getLogger(__name__)

router = APIRouter(tags=["ws"])

_MAX_INCOMING_TEXT = 16 * 1024
_ANALYSIS_POLL_S = 0.5
_CLIENT_FRAME = TypeAdapter(ClientFrame)
_V1_CODEC_PCM16_24K = 1

VoiceLoopFactory = Callable[..., VoiceLoop]


class WsSender:
    def __init__(self, websocket: WebSocket, *, v1_audio: bool = False) -> None:
        self._websocket = websocket
        self._lock = asyncio.Lock()
        self._gone = False
        self._v1_audio = v1_audio
        self._audio_seq: dict[int, int] = {}

    @property
    def gone(self) -> bool:
        return self._gone

    def mark_gone(self) -> None:
        self._gone = True

    async def send_json(self, payload: dict[str, Any]) -> bool:
        if self._gone or self._websocket.client_state != WebSocketState.CONNECTED:
            self._gone = True
            return False
        async with self._lock:
            if self._gone:
                return False
            try:
                await self._websocket.send_json(payload)
                return True
            except Exception:
                _LOG.debug("ws send failed session transport closed")
                self._gone = True
                return False

    async def send_bytes(self, data: bytes) -> bool:
        if self._gone or self._websocket.client_state != WebSocketState.CONNECTED:
            self._gone = True
            return False
        async with self._lock:
            if self._gone:
                return False
            try:
                await self._websocket.send_bytes(data)
                return True
            except Exception:
                _LOG.debug("ws binary send failed session transport closed")
                self._gone = True
                return False

    async def send_tagged_bytes(self, payload: dict[str, Any], data: bytes) -> bool:
        if self._gone or self._websocket.client_state != WebSocketState.CONNECTED:
            self._gone = True
            return False
        if self._v1_audio:
            turn = int(payload["turn"])
            seq = self._audio_seq.get(turn, 0)
            self._audio_seq[turn] = seq + 1
            framed = (
                struct.pack(">BII", _V1_CODEC_PCM16_24K, turn, seq) + data
            )
            return await self.send_bytes(framed)
        async with self._lock:
            if self._gone:
                return False
            try:
                await self._websocket.send_json(payload)
                await self._websocket.send_bytes(data)
                return True
            except Exception:
                _LOG.debug("ws tagged binary send failed session transport closed")
                self._gone = True
                return False


def _coach_close_code(exc: CoachError) -> int:
    if isinstance(exc, NotFound):
        return 4404
    if isinstance(exc, Conflict):
        return 4409
    if isinstance(exc, ModelUnavailable):
        return 1013
    return 1011


async def _reject_upgrade(websocket: WebSocket) -> None:
    await websocket.close(code=1008)


async def _send_error_and_close(
    sender: WsSender,
    websocket: WebSocket,
    *,
    code: str,
    message: str,
    close_code: int,
) -> None:
    await sender.send_json(
        ErrorEvent(code=code, message=message).model_dump(),
    )
    await websocket.close(code=close_code)


async def _stream_analysis_progress(
    *,
    sender: WsSender,
    websocket: WebSocket,
    runner: JobRunner,
    job_id: int,
) -> None:
    last_progress: float | None = None
    while not sender.gone:
        view = await asyncio.to_thread(runner.get, job_id)
        progress = float(view.payload.get("progress", 0.0))
        if last_progress is None or progress != last_progress:
            if not await sender.send_json(
                AnalysisEvent(job=job_id, progress=progress).model_dump()
            ):
                return
            last_progress = progress
        if view.status == "done":
            if last_progress != 1.0 and not await sender.send_json(
                AnalysisEvent(job=job_id, progress=1.0).model_dump()
            ):
                return
            await websocket.close(code=1000)
            return
        if view.status in ("failed", "cancelled"):
            await _send_error_and_close(
                sender,
                websocket,
                code="ANALYSIS_FAILED",
                message="session analysis failed",
                close_code=1011,
            )
            return
        await asyncio.sleep(_ANALYSIS_POLL_S)


def _coach_turns_after(
    session_factory: sessionmaker[Session],
    session_id: int,
    resume_after: int,
) -> list[Turn]:
    with session_factory() as db:
        return list(
            db.scalars(
                select(Turn)
                .where(
                    Turn.session_id == session_id,
                    Turn.speaker == "coach",
                    Turn.idx > resume_after,
                )
                .order_by(Turn.idx.asc())
            ).all()
        )


async def _replay_coach_text(
    sender: WsSender,
    turns: list[Turn],
) -> None:
    for row in turns:
        text = row.text_display or ""
        if not await sender.send_json(
            {"t": "coach", "delta": text, "turn": int(row.idx)},
        ):
            return
        if not await sender.send_json({"t": "coach_done", "turn": int(row.idx)}):
            return


def _audio_out_offers_pcm16_24k(value: object) -> bool:
    if isinstance(value, str):
        return value == "pcm16_24k"
    if isinstance(value, list):
        return any(item == "pcm16_24k" for item in value)
    return False


async def _await_v1_hello(
    websocket: WebSocket,
    sender: WsSender,
    *,
    session_factory: sessionmaker[Session],
    session_id: int,
) -> bool:
    """Read frames until a valid hello; return False if the socket closed."""
    while True:
        try:
            message = await websocket.receive()
        except WebSocketDisconnect:
            return False

        if message.get("type") == "websocket.disconnect":
            return False

        if message.get("bytes"):
            await sender.send_json(
                ErrorEvent(code="BAD_MESSAGE", message="expected hello").model_dump()
            )
            continue

        raw = message.get("text")
        if raw is None:
            continue

        if len(raw.encode("utf-8")) > _MAX_INCOMING_TEXT:
            await sender.send_json(
                ErrorEvent(code="BAD_MESSAGE", message="message too large").model_dump()
            )
            continue

        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            await sender.send_json(
                ErrorEvent(code="BAD_MESSAGE", message="invalid message").model_dump()
            )
            continue

        if not isinstance(data, dict) or data.get("t") != "hello":
            await sender.send_json(
                ErrorEvent(code="BAD_MESSAGE", message="expected hello").model_dump()
            )
            continue

        if data.get("v") != 1:
            await _send_error_and_close(
                sender,
                websocket,
                code="UNSUPPORTED_VERSION",
                message="unsupported protocol version",
                close_code=1003,
            )
            return False

        if data.get("audio_in") != "pcm16_16k":
            await _send_error_and_close(
                sender,
                websocket,
                code="UNSUPPORTED_CODEC",
                message="unsupported audio_in codec",
                close_code=1003,
            )
            return False

        if not _audio_out_offers_pcm16_24k(data.get("audio_out")):
            await _send_error_and_close(
                sender,
                websocket,
                code="UNSUPPORTED_CODEC",
                message="unsupported audio_out codec",
                close_code=1003,
            )
            return False

        resume_after = data.get("resume_after")
        if resume_after is not None:
            if not isinstance(resume_after, int):
                await sender.send_json(
                    ErrorEvent(code="BAD_MESSAGE", message="invalid resume_after").model_dump()
                )
                continue
            turns = _coach_turns_after(session_factory, session_id, resume_after)
            await _replay_coach_text(sender, turns)

        with session_factory() as db:
            row = db.get(SessionRow, session_id)
            status = row.status if row is not None else "active"

        return await sender.send_json(
            {
                "t": "hello_ok",
                "audio_out": "pcm16_24k",
                "session_state": {"status": status},
            }
        )


async def _authenticate_ws(
    websocket: WebSocket,
    session_id: int,
) -> tuple[int, str] | None:
    app: FastAPI = websocket.scope["app"]
    settings = app.state.settings
    headers = websocket.headers

    if (
        check_host_header(
            headers.get("host"),
            settings.host,
            settings.port,
            profile=settings.profile,
            extra_hosts=settings.allowed_hosts,
        )
        is not None
    ):
        await _reject_upgrade(websocket)
        return None
    if (
        check_origin_header(
            headers.get("origin"),
            settings.port,
            profile=settings.profile,
            cors_origins=settings.cors_origins,
        )
        is not None
    ):
        await _reject_upgrade(websocket)
        return None

    offered = websocket.scope.get("subprotocols") or []
    ws_user_id = int(app.state.user_id)
    if settings.profile == "hosted":
        token_service = app.state.token_service
        subproto, ticket_user = negotiate_ws_subprotocol_ticket(
            offered,
            token_service.verify_ws_ticket,
        )
        if subproto is None or ticket_user is None:
            await _reject_upgrade(websocket)
            return None
        ws_user_id = ticket_user
    else:
        token_service = app.state.token_service
        subproto, ticket_user = negotiate_ws_subprotocol_ticket(
            offered,
            token_service.verify_ws_ticket,
        )
        if subproto is not None and ticket_user is not None:
            ws_user_id = ticket_user
        else:
            subproto = negotiate_ws_subprotocol(offered, getattr(app.state, "api_token", ""))
            if subproto is None:
                await _reject_upgrade(websocket)
                return None

    session_factory = app.state.db
    with session_factory() as db:
        owned = db.get(SessionRow, session_id)
        if owned is not None and int(owned.user_id) != ws_user_id:
            await _reject_upgrade(websocket)
            return None

    return ws_user_id, subproto


async def _run_live_session(
    websocket: WebSocket,
    session_id: int,
    *,
    require_hello: bool,
) -> None:
    app: FastAPI = websocket.scope["app"]
    auth = await _authenticate_ws(websocket, session_id)
    if auth is None:
        return
    ws_user_id, subproto = auth

    session_factory = app.state.db
    with session_factory() as db:
        session_row = db.get(SessionRow, session_id)
    if session_row is None:
        await websocket.accept(subprotocol=subproto)
        sender = WsSender(websocket)
        await _send_error_and_close(
            sender,
            websocket,
            code="NOT_FOUND",
            message=f"session not found: {session_id}",
            close_code=4404,
        )
        return

    await websocket.accept(subprotocol=subproto)

    engine = app.state.db_engine
    clock = app.state.clock
    acquired_at = clock.now().isoformat().replace("+00:00", "Z")
    slot_held = False
    slot_conn = await asyncio.to_thread(
        acquire_live_slot_sync,
        engine,
        user_id=ws_user_id,
        session_id=session_id,
        acquired_at=acquired_at,
    )
    if slot_conn is None:
        sender = WsSender(websocket)
        _LOG.info("ws session=%s rejected busy user_id=%s", session_id, ws_user_id)
        await _send_error_and_close(
            sender,
            websocket,
            code="SESSION_BUSY",
            message="another live session is connected",
            close_code=4409,
        )
        return

    slot_held = True
    sender = WsSender(websocket, v1_audio=require_hello)
    loop: VoiceLoop | None = None
    ended = False
    text_frames = 0
    is_timed_talk = session_row.mode == "timed_talk"
    analysis_job_id: int | None = None

    async def emit(ev: VoiceEvent) -> None:
        await sender.send_json(ev.model_dump())

    async def emit_audio(ev: AudioEvent, data: bytes) -> None:
        await sender.send_tagged_bytes(ev.model_dump(), data)

    async def _finish_session_after_talk() -> None:
        nonlocal ended, analysis_job_id
        if ended:
            return
        ended = True
        if loop is not None:
            await loop.close()
        runner: JobRunner = app.state.job_runner
        try:
            analysis_job_id = await end_session_and_enqueue(
                app.state.db,
                app.state.clock,
                runner,
                ws_user_id,
                session_id,
            )
        except CoachError as exc:
            await _send_error_and_close(
                sender,
                websocket,
                code=exc.code,
                message=exc.message,
                close_code=_coach_close_code(exc),
            )
            raise
        except Exception:
            await _send_error_and_close(
                sender,
                websocket,
                code="INTERNAL",
                message="internal error",
                close_code=1011,
            )
            raise
        await _stream_analysis_progress(
            sender=sender,
            websocket=websocket,
            runner=runner,
            job_id=analysis_job_id,
        )

    async def _on_talk_finished(_reason: str) -> None:
        await _finish_session_after_talk()

    factory: VoiceLoopFactory = app.state.voice_loop_factory
    try:
        if require_hello:
            hello_ok = await _await_v1_hello(
                websocket,
                sender,
                session_factory=session_factory,
                session_id=session_id,
            )
            if not hello_ok:
                return

        loop = factory(
            session_id,
            emit,
            emit_audio,
            on_talk_finished=_on_talk_finished,
        )
        try:
            await loop.start()
        except CoachError as exc:
            _LOG.info(
                "ws session=%s start failed code=%s close=%s",
                session_id,
                exc.code,
                _coach_close_code(exc),
            )
            await _send_error_and_close(
                sender,
                websocket,
                code=exc.code,
                message=exc.message,
                close_code=_coach_close_code(exc),
            )
            return
        except Exception:
            _LOG.warning("ws session=%s start failed code=INTERNAL", session_id)
            await _send_error_and_close(
                sender,
                websocket,
                code="INTERNAL",
                message="internal error",
                close_code=1011,
            )
            return

        while True:
            try:
                message = await websocket.receive()
            except WebSocketDisconnect:
                break

            if ended:
                continue

            if message.get("type") == "websocket.disconnect":
                break

            if "bytes" in message and message["bytes"] is not None:
                await loop.on_audio(message["bytes"])
                continue

            raw = message.get("text")
            if raw is None:
                continue

            text_frames += 1
            if len(raw.encode("utf-8")) > _MAX_INCOMING_TEXT:
                await sender.send_json(
                    ErrorEvent(code="BAD_MESSAGE", message="message too large").model_dump()
                )
                continue

            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                await sender.send_json(
                    ErrorEvent(code="BAD_MESSAGE", message="invalid message").model_dump()
                )
                continue

            try:
                frame = _CLIENT_FRAME.validate_python(data)
            except ValidationError:
                await sender.send_json(
                    ErrorEvent(code="BAD_MESSAGE", message="invalid message").model_dump()
                )
                continue

            if isinstance(frame, EndTurnFrame):
                await loop.on_end_turn()
                if ended:
                    return
                continue
            if isinstance(frame, EndFrame):
                if is_timed_talk:
                    await loop.on_end_turn()
                    if ended:
                        return
                    continue
                ended = True
                await loop.close()
                runner: JobRunner = app.state.job_runner
                try:
                    job_id = await end_session_and_enqueue(
                        app.state.db,
                        app.state.clock,
                        runner,
                        ws_user_id,
                        session_id,
                    )
                except CoachError as exc:
                    await _send_error_and_close(
                        sender,
                        websocket,
                        code=exc.code,
                        message=exc.message,
                        close_code=_coach_close_code(exc),
                    )
                    return
                except Exception:
                    await _send_error_and_close(
                        sender,
                        websocket,
                        code="INTERNAL",
                        message="internal error",
                        close_code=1011,
                    )
                    return
                await _stream_analysis_progress(
                    sender=sender,
                    websocket=websocket,
                    runner=runner,
                    job_id=job_id,
                )
                return
            if isinstance(frame, PttFrame):
                await loop.on_ptt(frame.on)
            elif isinstance(frame, ModeFrame):
                await loop.on_mode(frame.handsfree)
            elif isinstance(frame, TextFrame):
                await loop.on_text(frame.text)
    finally:
        try:
            if loop is not None:
                await loop.close()
        finally:
            if slot_held:
                await asyncio.to_thread(release_live_slot_sync, slot_conn, user_id=ws_user_id)
        _LOG.info(
            "ws session=%s closed text_frames=%s ended=%s",
            session_id,
            text_frames,
            ended,
        )


@router.websocket("/ws/session/{session_id}")
async def ws_session(websocket: WebSocket, session_id: int) -> None:
    await _run_live_session(websocket, session_id, require_hello=False)


@router.websocket("/ws/v1/session/{session_id}")
async def ws_session_v1(websocket: WebSocket, session_id: int) -> None:
    await _run_live_session(websocket, session_id, require_hello=True)