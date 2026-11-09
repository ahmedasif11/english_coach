"""RSS sampling and system memory snapshots."""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

import psutil
from pydantic import BaseModel, Field

RUNNER_NAME_MARKERS = ("llama-server", "llama_server", "ollama_llama", "runner")


class SystemMemorySnapshot(BaseModel):
    total_mb: float = Field(description="Total RAM, megabytes")
    available_mb: float = Field(description="Available RAM, megabytes")
    swap_used_mb: float = Field(description="Swap used, megabytes")
    measurement_label: str = "measured"


def vmstat_swap_pages() -> tuple[int, int]:
    """Cumulative swap in/out page counts from /proc/vmstat."""
    pswpin = 0
    pswpout = 0
    try:
        text = Path("/proc/vmstat").read_text(encoding="utf-8")
    except OSError:
        return 0, 0
    for line in text.splitlines():
        parts = line.split()
        if len(parts) != 2:
            continue
        key, val = parts
        if key == "pswpin":
            pswpin = int(val)
        elif key == "pswpout":
            pswpout = int(val)
    return pswpin, pswpout


def memory_pressure_max_avg10() -> dict[str, float]:
    """Peak some/full avg10 from /proc/pressure/memory (Linux PSI)."""
    out = {"some_avg10_max": 0.0, "full_avg10_max": 0.0}
    path = Path("/proc/pressure/memory")
    if not path.is_file():
        return out
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return out
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("some"):
            for token in line.split():
                if token.startswith("avg10="):
                    val = float(token.split("=", 1)[1])
                    out["some_avg10_max"] = max(out["some_avg10_max"], val)
        elif line.startswith("full"):
            for token in line.split():
                if token.startswith("avg10="):
                    val = float(token.split("=", 1)[1])
                    out["full_avg10_max"] = max(out["full_avg10_max"], val)
    return out


def load_average() -> tuple[float, float, float]:
    try:
        return os.getloadavg()  # type: ignore[attr-defined]
    except (AttributeError, OSError):
        return 0.0, 0.0, 0.0


def system_memory_snapshot() -> SystemMemorySnapshot:
    vm = psutil.virtual_memory()
    swap = psutil.swap_memory()
    return SystemMemorySnapshot(
        total_mb=vm.total / (1024 * 1024),
        available_mb=vm.available / (1024 * 1024),
        swap_used_mb=swap.used / (1024 * 1024),
    )


def find_ollama_runner_pids() -> list[int]:
    """
    PIDs of Ollama model runner processes (not the whole Ollama fleet).

    Matches process names containing llama-server / llama_server / runner markers.
    """
    pids: list[int] = []
    for proc in psutil.process_iter(["pid", "name"]):
        try:
            name = (proc.info.get("name") or "").lower()
            if any(marker in name for marker in RUNNER_NAME_MARKERS):
                pids.append(int(proc.info["pid"]))
        except (psutil.NoSuchProcess, psutil.AccessDenied, TypeError, ValueError):
            continue
    return sorted(set(pids))


@dataclass
class RssSample:
    timestamp: float
    rss_mb: float


@dataclass
class RssSampler:
    """
    Background thread samples combined RSS (bytes) for target processes.

    Targets: current process, explicit PIDs, and/or processes whose name contains
    a substring (including their children in the tree).
    """

    interval_s: float = 0.25
    extra_pids: Sequence[int] = field(default_factory=list)
    name_contains: str | None = None
    include_self: bool = True
    per_process: bool = False

    _samples: list[RssSample] = field(default_factory=list, init=False)
    _peak_by_name: dict[str, float] = field(default_factory=dict, init=False)
    _stop: threading.Event = field(default_factory=threading.Event, init=False)
    _thread: threading.Thread | None = field(default=None, init=False)
    _peak_mb: float = field(default=0.0, init=False)

    def _resolve_pids(self) -> set[int]:
        pids: set[int] = set(self.extra_pids)
        if self.include_self:
            pids.add(psutil.Process().pid)
        if self.name_contains:
            needle = self.name_contains.lower()
            for proc in psutil.process_iter(["pid", "name"]):
                try:
                    name = proc.info.get("name") or ""
                    if needle in name.lower():
                        pids.add(proc.info["pid"])
                        try:
                            for child in proc.children(recursive=True):
                                pids.add(child.pid)
                        except (psutil.NoSuchProcess, psutil.AccessDenied):
                            continue
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
        return pids

    def _sample_once(self) -> float:
        total_rss = 0
        for pid in self._resolve_pids():
            try:
                proc = psutil.Process(pid)
                rss = proc.memory_info().rss
                total_rss += rss
                if self.per_process:
                    name = proc.name()
                    mb = rss / (1024 * 1024)
                    prev = self._peak_by_name.get(name, 0.0)
                    if mb > prev:
                        self._peak_by_name[name] = mb
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        return total_rss / (1024 * 1024)

    def _run(self) -> None:
        while not self._stop.is_set():
            mb = self._sample_once()
            self._samples.append(RssSample(timestamp=time.monotonic(), rss_mb=mb))
            if mb > self._peak_mb:
                self._peak_mb = mb
            if self._stop.wait(self.interval_s):
                break

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="RssSampler", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=self.interval_s * 4)

    @property
    def peak_mb(self) -> float:
        return self._peak_mb

    @property
    def peak_rss_by_process(self) -> dict[str, float]:
        return dict(self._peak_by_name)

    @property
    def samples(self) -> list[RssSample]:
        return list(self._samples)

    def __enter__(self) -> RssSampler:
        self.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self.stop()
