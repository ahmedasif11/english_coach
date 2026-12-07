from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import TypeAdapter, ValidationError
from starlette.websockets import WebSocketState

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
    ModeFrame,
    PttFrame,
    TextFrame,
)
from backend.core.errors import CoachError, Conflict, ModelUnavailable, NotFound
from backend.jobs.runner import JobRunner
from backend.storage.models import Session as SessionRow
from backend.voice.events import AudioEvent, ErrorEvent, VoiceEvent
from backend.voice.loop import VoiceLoop

if TYPE_CHECKING:
    from fastapi import FastAPI

_LOG = logging.getLogger(__name__)

router = APIRouter(tags=["ws"])

_MAX_INCOMING_TEXT = 16 * 1024
_ANALYSIS_POLL_S = 0.5
_CLIENT_FRAME = TypeAdapter(ClientFrame)

VoiceLoopFactory = Callable[
    [int, Callable[[VoiceEvent], Awaitable[None]], Callable[[AudioEvent, bytes], Awaitable[None]]],
    VoiceLoop,
]


class WsSender:
    def __init__(self, websocket: WebSocket) -> None:
        self._websocket = websocket
        self._lock = asyncio.Lock()
        self._gone = False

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


@router.websocket("/ws/session/{session_id}")
async def ws_session(websocket: WebSocket, session_id: int) -> None:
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
        return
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
        return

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
            return
        ws_user_id = ticket_user
    else:
        subproto = negotiate_ws_subprotocol(offered, getattr(app.state, "api_token", ""))
        if subproto is None:
            await _reject_upgrade(websocket)
            return

    session_factory = app.state.db
    with session_factory() as db:
        owned = db.get(SessionRow, session_id)
        if owned is not None and int(owned.user_id) != ws_user_id:
            await _reject_upgrade(websocket)
            return

    await websocket.accept(subprotocol=subproto)

    if app.state.live_ws_session_id is not None:
        sender = WsSender(websocket)
        _LOG.info("ws session=%s rejected busy", session_id)
        await _send_error_and_close(
            sender,
            websocket,
            code="SESSION_BUSY",
            message="another live session is connected",
            close_code=4409,
        )
        return

    app.state.live_ws_session_id = session_id
    slot_held = True
    sender = WsSender(websocket)
    loop: VoiceLoop | None = None
    ended = False
    text_frames = 0

    async def emit(ev: VoiceEvent) -> None:
        await sender.send_json(ev.model_dump())

    async def emit_audio(ev: AudioEvent, data: bytes) -> None:
        await sender.send_tagged_bytes(ev.model_dump(), data)

    factory: VoiceLoopFactory = app.state.voice_loop_factory
    try:
        loop = factory(session_id, emit, emit_audio)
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

            if isinstance(frame, EndFrame):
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
            if slot_held and app.state.live_ws_session_id == session_id:
                app.state.live_ws_session_id = None
        _LOG.info(
            "ws session=%s closed text_frames=%s ended=%s",
            session_id,
            text_frames,
            ended,
        )
