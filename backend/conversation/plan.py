from __future__ import annotations


def plan_stub(scenario: str | None, interests: list[str]) -> dict[str, str | None]:
    if scenario:
        steer: str | None = scenario
    elif interests:
        steer = interests[0]
    else:
        steer = None
    return {"steer": steer}
