from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, model_validator

from backend.core.errors import ConfigError

_REPO_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_SCENARIOS_DIR = _REPO_ROOT / "content" / "scenarios"
_REQUIRED_SCENARIO_IDS = frozenset(
    {
        "scn.interview",
        "scn.meeting",
        "scn.small_talk",
        "scn.phone",
        "scn.presentation_qa",
    },
)
_SCENARIO_LINE_TOKEN_CAP = 40
_LEVELS = ("easier", "default", "harder")


class ScenarioGoal(BaseModel):
    id: str
    text: str = Field(min_length=1)


class LevelSteers(BaseModel):
    easier: str = Field(min_length=1)
    default: str = Field(min_length=1)
    harder: str = Field(min_length=1)


class ScenarioPack(BaseModel):
    id: str
    title: str = Field(min_length=1)
    reviewed_by_owner: bool
    steer: str = Field(min_length=1)
    goals: list[ScenarioGoal]
    level_steers: LevelSteers

    @model_validator(mode="after")
    def _steer_matches_default(self) -> ScenarioPack:
        if self.steer != self.level_steers.default:
            msg = f"scenario {self.id!r}: steer must equal level_steers.default"
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _unique_goal_ids(self) -> ScenarioPack:
        seen: set[str] = set()
        for goal in self.goals:
            if goal.id in seen:
                msg = f"scenario {self.id!r}: duplicate goal id {goal.id!r}"
                raise ValueError(msg)
            seen.add(goal.id)
        return self


def default_scenarios_dir() -> Path:
    return _DEFAULT_SCENARIOS_DIR


def _scenario_line_est_tokens(title: str, steer: str) -> int:
    line = f"SCENARIO: {title}. {steer}"
    return len(line) // 4


def _validate_line_token_caps(pack: ScenarioPack) -> None:
    for level in _LEVELS:
        steer = getattr(pack.level_steers, level)
        est = _scenario_line_est_tokens(pack.title, steer)
        if est > _SCENARIO_LINE_TOKEN_CAP:
            raise ConfigError(
                f"scenario {pack.id!r} level {level!r} SCENARIO line exceeds "
                f"{_SCENARIO_LINE_TOKEN_CAP} tokens (est={est})"
            )


def _load_one_file(path: Path) -> ScenarioPack:
    with path.open(encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    if not isinstance(raw, dict):
        raise ConfigError(f"scenario file must be a mapping: {path}")
    try:
        pack = ScenarioPack.model_validate(raw)
    except Exception as exc:
        raise ConfigError(f"invalid scenario {path.name}: {exc}") from exc
    if pack.id != path.stem:
        raise ConfigError(f"scenario id {pack.id!r} must match file name {path.stem!r}")
    if not isinstance(raw.get("reviewed_by_owner"), bool):
        raise ConfigError(f"scenario {pack.id!r}: reviewed_by_owner must be a boolean")
    _validate_line_token_caps(pack)
    return pack


def load_scenario_catalog(directory: Path | None = None) -> dict[str, ScenarioPack]:
    resolved = directory or default_scenarios_dir()
    if not resolved.is_dir():
        raise ConfigError(f"scenarios directory not found: {resolved}")
    paths = sorted(resolved.glob("*.yaml"))
    found_ids = {p.stem for p in paths}
    if found_ids != _REQUIRED_SCENARIO_IDS:
        missing = _REQUIRED_SCENARIO_IDS - found_ids
        extra = found_ids - _REQUIRED_SCENARIO_IDS
        raise ConfigError(
            f"scenario catalog must be exactly {_REQUIRED_SCENARIO_IDS!r}; "
            f"missing={missing!r} extra={extra!r}"
        )
    packs: dict[str, ScenarioPack] = {}
    for path in paths:
        pack = _load_one_file(path)
        packs[pack.id] = pack
    return packs


@lru_cache(maxsize=1)
def _catalog_by_id() -> dict[str, ScenarioPack]:
    return load_scenario_catalog()


def lookup_scenario(scenario_id: str) -> ScenarioPack | None:
    return _catalog_by_id().get(scenario_id)


def clear_scenario_catalog_cache() -> None:
    _catalog_by_id.cache_clear()


def scenario_steer_for_level(pack: ScenarioPack, level: str | None) -> str:
    if level == "easier":
        return pack.level_steers.easier
    if level == "harder":
        return pack.level_steers.harder
    return pack.level_steers.default


def scenario_brief_line(pack: ScenarioPack, level: str | None) -> str:
    steer = scenario_steer_for_level(pack, level)
    return f"SCENARIO: {pack.title}. {steer}"