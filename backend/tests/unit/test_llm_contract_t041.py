from __future__ import annotations

import asyncio
import re
from dataclasses import replace
from pathlib import Path

import pytest
from sqlalchemy.orm import Session, sessionmaker

from backend.analysis.grammar import load_grammar_runtime
from backend.core.config import load_settings
from backend.jobs.analyze import AnalyzeDeps, build_analyze_handler
from backend.jobs.runner import JobRunner
from backend.providers.base import ProviderCapabilities
from backend.storage.db import create_engine_for_settings, run_migrations
from backend.tests.unit.test_divergence_gate import _default_grammar_deps
from backend.tests.unit.test_grammar_stages import (
    GecScriptedLLM,
    _add_turn,
    _enqueue_analyze,
    _manager_with_gec_llm,
    _wait_until,
)

_FORBIDDEN_ENGINE_NAMES = re.compile(
    r"\b(ollama|num_ctx|keep_alive|num_predict|last_stream_stats)\b"
)
_ENGINE_MODULES = (
    Path("backend/conversation/engine.py"),
    Path("backend/analysis/grammar.py"),
    Path("backend/analysis/review.py"),
)


def test_llm_engines_avoid_vendor_specific_names() -> None:
    repo = Path(__file__).resolve().parents[3]
    for rel in _ENGINE_MODULES:
        text = (repo / rel).read_text(encoding="utf-8")
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("import ") or stripped.startswith("from "):
                assert _FORBIDDEN_ENGINE_NAMES.search(line) is None, f"{rel}: {line}"
            if "ollama" in line.lower() and stripped.startswith("#"):
                continue


def test_analyze_pipeline_records_llm_capability_fallbacks(
    session_factory: sessionmaker[Session],
) -> None:
    settings = load_settings()
    session_id, _ = _add_turn(session_factory, text="Yesterday I go home.")
    llm = GecScriptedLLM()
    runtime = load_grammar_runtime(grammar_seeds=settings.grammar.seeds)
    runtime = replace(
        runtime,
        capabilities=ProviderCapabilities(
            streaming=True,
            structured_output=True,
            seed=False,
            prewarm=False,
        ),
    )
    deps = AnalyzeDeps(
        session_factory=session_factory,
        model_manager=_manager_with_gec_llm(llm),
        data_dir=settings.data_dir,
        **_default_grammar_deps(
            settings,
            session_factory=session_factory,
            grammar_runtime=runtime,
        ),
    )

    async def _run() -> None:
        runner = JobRunner(session_factory)
        runner.register("analyze_session", build_analyze_handler(deps))
        await runner.start()
        job_id = _enqueue_analyze(runner, session_id)
        await _wait_until(lambda: runner.get(job_id).status == "done")
        await runner.stop()
        stages = runner.get(job_id).payload["stages"]
        stage4 = stages["4"]["result"]
        fallbacks = stage4.get("provider_fallbacks") or []
        assert "seed" in fallbacks
        assert "prewarm" in fallbacks
        findings = stages["6"]["result"].get("findings") or []
        assert findings
        assert findings[0].get("seedless") is True

    asyncio.run(_run())


@pytest.fixture
def session_factory() -> sessionmaker[Session]:
    settings = load_settings()
    run_migrations(settings)
    engine = create_engine_for_settings(settings)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    yield factory
    engine.dispose()