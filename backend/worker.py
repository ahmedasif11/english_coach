from __future__ import annotations

import asyncio
import logging
import os
import signal
import sys

from backend.core.clock import SystemClock
from backend.core.config import Settings, load_settings
from backend.core.logging import setup_logging
from backend.core.offline import (
    install_offline_guard,
    resolve_egress_extra_hosts,
    uninstall_offline_guard,
)
from backend.jobs.runner import JobRunner
from backend.jobs.wiring import register_analyze_handler
from backend.providers.models_config import PROVIDER_ROLE_NAMES, load_models_yaml
from backend.storage.db import open_database, schema_at_head
from backend.storage.retention import sweep_audio

_LOG = logging.getLogger(__name__)
_STOP = asyncio.Event()


def _build_analyze_deps(
    settings: Settings,
    session_factory: object,
    clock: object,
    model_manager: object,
):
    from pathlib import Path

    import yaml

    from backend.analysis.grammar import (
        load_gec_prompts,
        load_grammar_map,
        load_grammar_runtime,
    )
    from backend.analysis.review import load_review_categories, load_review_prompts
    from backend.jobs.analyze import AnalyzeDeps
    from backend.learner.concepts import default_concepts_path, load_concepts
    from backend.learner.service import LearnerService
    from backend.planner.planner import PlannerService
    from backend.storage.local_user import ensure_local_user_and_profile

    with session_factory() as db:
        user_id, _profile = ensure_local_user_and_profile(db, clock)
        db.commit()
    learner = LearnerService(session_factory, clock, user_id=user_id)
    planner = PlannerService(session_factory, clock, learner, settings=settings)
    concept_entries = load_concepts(default_concepts_path())
    concept_ids = frozenset(e.id for e in concept_entries)
    repo = Path(__file__).resolve().parents[1]
    gmap_path = repo / "content" / "concepts" / "grammar_map.yaml"
    gmap_raw = yaml.safe_load(gmap_path.read_text(encoding="utf-8")) or {}
    gmap_version = str(gmap_raw.get("version", "gmap.v1"))
    return AnalyzeDeps(
        session_factory=session_factory,
        model_manager=model_manager,
        data_dir=settings.data_dir,
        asr_conf_floor=settings.asr_conf_floor,
        gec_prompts=load_gec_prompts(),
        grammar_map=load_grammar_map(concept_ids=concept_ids),
        grammar=settings.grammar,
        grammar_runtime=load_grammar_runtime(grammar_seeds=settings.grammar.seeds),
        learner=learner,
        settings=settings,
        review_categories=load_review_categories(),
        review_prompts=load_review_prompts(),
        gmap_version=gmap_version,
        clock=clock,
        planner=planner,
    )


async def _run_worker(settings: Settings) -> int:
    setup_logging(settings.log_level)
    if not schema_at_head(settings):
        print("migrations", file=sys.stderr)
        return 1

    if settings.offline_guard:
        models_doc = load_models_yaml()
        endpoints = tuple(
            models_doc.provider_role(role).endpoint for role in PROVIDER_ROLE_NAMES
        )
        extra_hosts = resolve_egress_extra_hosts(
            profile=settings.profile,
            endpoints=endpoints,
            environ=os.environ,
            blob_endpoint=settings.blob_endpoint,
            google_client_id=settings.google_client_id,
        )
        install_offline_guard(extra_hosts=extra_hosts)

    engine, session_factory = open_database(settings, migrate=False)
    clock = SystemClock()
    from backend.models_mgr import ModelManager

    model_manager = ModelManager()
    analyze_deps = _build_analyze_deps(settings, session_factory, clock, model_manager)
    runner = JobRunner(session_factory, clock=clock)
    from backend.storage.blobs import open_blob_store

    blobs = open_blob_store(settings)
    register_analyze_handler(
        runner,
        analyze_deps=analyze_deps,
        session_factory=session_factory,
        data_dir=settings.data_dir,
        settings=settings,
        clock=clock,
        blobs=blobs,
    )
    await runner.start(
        retention_interval_s=settings.retention_interval_s,
        data_dir=settings.data_dir,
        temp_audio_ttl_s=settings.temp_audio_ttl_s,
    )
    try:
        await asyncio.to_thread(
            sweep_audio,
            session_factory,
            settings.data_dir,
            settings.temp_audio_ttl_s,
            clock.now(),
            user_id=None,
            blobs=blobs,
        )
    except Exception:
        _LOG.exception("temp audio sweep failed at worker startup")

    try:
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, _STOP.set)
    except (NotImplementedError, RuntimeError):
        pass
    await _STOP.wait()
    await runner.stop()
    await model_manager.shutdown()
    engine.dispose()
    if settings.offline_guard:
        uninstall_offline_guard()
    return 0


def main() -> None:
    settings = load_settings()
    try:
        raise SystemExit(asyncio.run(_run_worker(settings)))
    except KeyboardInterrupt:
        raise SystemExit(0) from None


if __name__ == "__main__":
    main()