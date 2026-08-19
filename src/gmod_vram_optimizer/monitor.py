from __future__ import annotations

import logging
import time
from logging.handlers import RotatingFileHandler

from .config import AppPaths, Profile
from .locking import runtime_lock
from .processes import gmod_pids
from .service import GameStartedDuringOptimization, optimize_all
from .telemetry import append_sample, sample_process_gpu_bytes

LOGGER = logging.getLogger(__name__)


def configure_monitor_logging(paths: AppPaths) -> None:
    paths.logs_dir.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(paths.logs_dir / "monitor.log", maxBytes=2 * 1024 * 1024, backupCount=3, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)


def run_monitor(paths: AppPaths, profile: Profile, *, once: bool = False) -> None:
    configure_monitor_logging(paths)
    paths.ensure_runtime_dirs()
    with runtime_lock(paths.data_dir, "monitor.lock"):
        _run_monitor_loop(paths, profile, once=once)


def _run_monitor_loop(paths: AppPaths, profile: Profile, *, once: bool) -> None:
    LOGGER.info("Monitor started for %s", paths.gmod_root)
    last_telemetry = 0.0
    while True:
        if (paths.data_dir / "monitor.disabled").exists():
            if once:
                return
            time.sleep(profile.monitor_interval_seconds)
            continue
        pids = gmod_pids()
        if pids:
            now = time.monotonic()
            if now - last_telemetry >= 15:
                for pid in pids:
                    sample = sample_process_gpu_bytes(pid)
                    if sample:
                        append_sample(paths.logs_dir / "gpu-telemetry.csv", pid, *sample)
                last_telemetry = now
        else:
            try:
                summary = optimize_all(paths, profile)
                if summary.changed_count:
                    LOGGER.info("Processed %d source(s), optimized %d texture(s), failures: %d", summary.changed_count, summary.optimized_textures, summary.failed_textures)
            except GameStartedDuringOptimization as exc:
                LOGGER.info("Optimization paused: %s", exc)
            except Exception:
                LOGGER.exception("Automatic optimization pass failed")
        if once:
            return
        time.sleep(profile.monitor_interval_seconds)
