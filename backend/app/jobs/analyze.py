from __future__ import annotations

from backend.app.jobs.runner import JobContext

# Doc 08 §4 stages 1–8, 10, 11; stage 9 (pronunciation) omitted per D-13.
ANALYZE_STAGE_ORDER: tuple[str, ...] = (
    "1",
    "2",
    "3",
    "4",
    "5",
    "6",
    "7",
    "8",
    "10",
    "11",
)


async def analyze_session_handler(ctx: JobContext) -> None:
    total = len(ANALYZE_STAGE_ORDER)
    for index, stage in enumerate(ANALYZE_STAGE_ORDER):
        if ctx.is_cancelled() or ctx.is_stopping():
            return
        stages = ctx.payload.get("stages", {})
        entry = stages.get(stage)
        if isinstance(entry, dict) and entry.get("done"):
            continue
        result: dict[str, object] = {}
        await ctx.checkpoint(stage, result)
        await ctx.progress((index + 1) / total)
        if ctx.is_cancelled() or ctx.is_stopping():
            return
