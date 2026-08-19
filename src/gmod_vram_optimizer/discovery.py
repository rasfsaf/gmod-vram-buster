from __future__ import annotations

import os
import time
from dataclasses import dataclass
from pathlib import Path

from .config import AppPaths


@dataclass(frozen=True)
class AddonSource:
    source_id: str
    kind: str
    path: Path
    size: int
    mtime_ns: int

    @property
    def fingerprint(self) -> str:
        return f"{self.size}:{self.mtime_ns}"


def _source(path: Path, kind: str, source_id: str) -> AddonSource:
    stat = path.stat()
    return AddonSource(source_id, kind, path.resolve(), stat.st_size, stat.st_mtime_ns)


def discover_sources(paths: AppPaths, stable_age_seconds: int = 0) -> list[AddonSource]:
    now = time.time()
    sources: list[AddonSource] = []
    if paths.workshop_dir.is_dir():
        for addon_dir in paths.workshop_dir.iterdir():
            if not addon_dir.is_dir():
                continue
            for archive in addon_dir.glob("*.gma"):
                if now - archive.stat().st_mtime >= stable_age_seconds:
                    sources.append(_source(archive, "workshop", f"workshop:{addon_dir.name}"))
    if paths.cache_dir.is_dir():
        for archive in paths.cache_dir.glob("*.gma"):
            if now - archive.stat().st_mtime >= stable_age_seconds:
                sources.append(_source(archive, "server-cache", f"server-cache:{archive.stem}"))
    if paths.local_addons_dir.is_dir():
        for archive in paths.local_addons_dir.glob("*.gma"):
            if now - archive.stat().st_mtime >= stable_age_seconds:
                sources.append(_source(archive, "local-gma", f"local-gma:{archive.name.casefold()}"))
    sources.sort(key=lambda source: (source.kind, source.source_id, os.fspath(source.path)))
    return sources

