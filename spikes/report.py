"""JSON spike report schema and atomic writer."""

from __future__ import annotations

import json
import os
import platform
import socket
import sys
from pathlib import Path
from typing import Any

import psutil
from pydantic import BaseModel, Field

DEFAULT_REPORT_DIR = Path("spikes/reports")


class HostInfo(BaseModel):
    hostname: str
    cpu_model: str
    cpu_cores_logical: int
    total_ram_mb: float
    python_version: str


class MetricGroup(BaseModel):
    measurement_label: str = "measured"
    metrics: dict[str, Any]


class SpikeReport(BaseModel):
    spike_id: str
    created_at: str = Field(description="ISO-8601 UTC timestamp")
    host: HostInfo
    results: list[dict[str, Any]]
    notes: str | None = None
    system_memory: dict[str, Any] | None = None


def _cpu_model() -> str:
    try:
        with Path("/proc/cpuinfo").open(encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.lower().startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or "unknown"


def host_info() -> HostInfo:
    vm = psutil.virtual_memory()
    return HostInfo(
        hostname=socket.gethostname(),
        cpu_model=_cpu_model(),
        cpu_cores_logical=psutil.cpu_count(logical=True) or 0,
        total_ram_mb=vm.total / (1024 * 1024),
        python_version=sys.version.split()[0],
    )


def write_report(report: SpikeReport, dir: Path | str | None = None) -> Path:
    """Write report as JSON atomically: <dir>/<spike_id>-<UTC timestamp>.json."""
    out_dir = Path(dir) if dir is not None else DEFAULT_REPORT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = report.created_at.replace(":", "-").replace("+00:00", "Z")
    safe_id = report.spike_id.replace("/", "-")
    path = out_dir / f"{safe_id}-{ts}.json"
    tmp = path.with_suffix(".json.tmp")
    payload = report.model_dump(mode="json")
    data = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    tmp.write_text(data, encoding="utf-8")
    os.replace(tmp, path)
    return path
