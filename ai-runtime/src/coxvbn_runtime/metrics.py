"""Low-overhead process and inference metrics."""
from __future__ import annotations
import os
import platform
import sys
import time
from datetime import datetime, timezone


class RuntimeMetrics:
    def __init__(self) -> None:
        self.started_monotonic = time.monotonic()
        self.started_at = datetime.now(timezone.utc).isoformat()
        self.active_requests = 0
        self.completed_requests = 0
        self.failed_requests = 0
        self.total_latency_seconds = 0.0
        self.last_latency_seconds: float | None = None
        self.last_tokens_per_second: float | None = None
        self.last_model: str | None = None
        self.last_request_at: str | None = None

    def begin(self) -> float:
        self.active_requests += 1
        return time.perf_counter()

    def finish(self, started: float, model: str, *, failed: bool = False,
               tokens_per_second: float | None = None) -> None:
        elapsed = max(0.0, time.perf_counter() - started)
        self.active_requests = max(0, self.active_requests - 1)
        self.completed_requests += 1
        self.failed_requests += int(failed)
        self.total_latency_seconds += elapsed
        self.last_latency_seconds = elapsed
        self.last_tokens_per_second = tokens_per_second
        self.last_model = model
        self.last_request_at = datetime.now(timezone.utc).isoformat()

    def snapshot(self) -> dict:
        rss_bytes = None
        # Linux exposes current resident pages through procfs; use that before
        # falling back to the platform's peak-RSS counter.
        try:
            with open("/proc/self/statm", encoding="ascii") as statm:
                resident_pages = int(statm.read().split()[1])
            rss_bytes = resident_pages * os.sysconf("SC_PAGE_SIZE")
        except (OSError, ValueError, IndexError, AttributeError):
            try:
                import resource
                rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
                rss_bytes = int(rss * (1 if sys.platform == "darwin" else 1024))
            except (ImportError, OSError, AttributeError):
                pass
        return {
            "uptime_seconds": round(time.monotonic() - self.started_monotonic, 2),
            "started_at": self.started_at,
            "process": {
                "pid": os.getpid(), "platform": platform.platform(),
                "python": platform.python_version(), "memory_rss_bytes": rss_bytes,
            },
            "metrics": {
                "active_requests": self.active_requests,
                "completed_requests": self.completed_requests,
                "failed_requests": self.failed_requests,
                "average_latency_seconds": (
                    round(self.total_latency_seconds / self.completed_requests, 4)
                    if self.completed_requests else None
                ),
                "last_latency_seconds": self.last_latency_seconds,
                "last_tokens_per_second": self.last_tokens_per_second,
                "last_model": self.last_model,
                "last_request_at": self.last_request_at,
            },
        }
