"""Lightweight CPU and RAM metrics collector."""
from __future__ import annotations

import os

from shared.schemas import SystemMetrics

try:
    import psutil  # type: ignore
except ImportError:
    psutil = None


def collect_system_metrics() -> SystemMetrics:
    if psutil is None:
        return SystemMetrics()
    vm = psutil.virtual_memory()
    proc = psutil.Process(os.getpid())
    return SystemMetrics(
        cpu_percent=round(float(psutil.cpu_percent(interval=None)), 2),
        ram_used_mb=round((vm.total - vm.available) / (1024 * 1024), 2),
        ram_total_mb=round(vm.total / (1024 * 1024), 2),
        process_rss_mb=round(proc.memory_info().rss / (1024 * 1024), 2),
    )
