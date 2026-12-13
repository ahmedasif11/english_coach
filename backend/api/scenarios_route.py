"""Scenario catalog HTTP route (doc 10 §12.3, §12.6)."""

from __future__ import annotations

from fastapi import APIRouter, Request

from backend.api import schemas
from backend.conversation.scenarios import load_scenario_catalog
from backend.core.errors import NotFound

router = APIRouter(tags=["scenarios"])


@router.get("/scenarios", response_model=list[schemas.ScenarioCatalogEntry])
async def list_scenarios(request: Request) -> list[schemas.ScenarioCatalogEntry]:
    if not request.url.path.startswith("/api/v1/"):
        raise NotFound("not found")
    catalog = load_scenario_catalog()
    rows: list[schemas.ScenarioCatalogEntry] = []
    for sid in sorted(catalog):
        pack = catalog[sid]
        rows.append(
            schemas.ScenarioCatalogEntry(
                id=pack.id,
                title=pack.title,
                reviewed_by_owner=pack.reviewed_by_owner,
                goals=[schemas.ScenarioGoalResponse(id=g.id, text=g.text) for g in pack.goals],
                steer=pack.steer,
                level_steers=schemas.ScenarioLevelSteersResponse(
                    easier=pack.level_steers.easier,
                    default=pack.level_steers.default,
                    harder=pack.level_steers.harder,
                ),
            ),
        )
    return rows