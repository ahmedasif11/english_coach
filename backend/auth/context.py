from __future__ import annotations

from starlette.requests import Request

from backend.api.security import Unauthorized
from backend.learner.service import LearnerService


def request_user_id(request: Request) -> int:
    settings = request.app.state.settings
    if settings.profile == "hosted":
        uid = getattr(request.state, "user_id", None)
        if uid is None:
            raise Unauthorized("missing or invalid token")
        return int(uid)
    return int(request.app.state.user_id)


def learner_for_request(request: Request) -> LearnerService:
    return LearnerService(
        request.app.state.db,
        request.app.state.clock,
        user_id=request_user_id(request),
    )