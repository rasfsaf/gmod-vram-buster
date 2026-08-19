from __future__ import annotations

import os
import json
import re
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

from .errors import DiscoveryError

APP_DIR_NAME = "GModVRAMBuster"
LEGACY_APP_DIR_NAME = "GModVRAMOptimizer"
APP_ID = "4000"
INSTALL_CACHE_NAME = "install.json"


@dataclass(frozen=True)
class AppPaths:
    steam_root: Path
    gmod_root: Path
    workshop_dir: Path
    cache_dir: Path
    local_addons_dir: Path
    materials_dir: Path
    data_dir: Path
    tools_dir: Path
    staging_dir: Path
    reports_dir: Path
    logs_dir: Path
    database: Path

    def ensure_runtime_dirs(self) -> None:
        for path in (
            self.data_dir,
            self.tools_dir,
            self.staging_dir,
            self.reports_dir,
            self.logs_dir,
        ):
            path.mkdir(parents=True, exist_ok=True)


@dataclass(frozen=True)
class Profile:
    name: str
    diffuse_cap: int
    important_diffuse_cap: int
    normal_cap: int
    mask_cap: int
    unknown_cap: int
    min_source_dimension: int
    preserve_no_mips: bool
    monitor_interval_seconds: int
    stable_age_seconds: int
    protect_first_person: bool = True
    optimize_unknown: bool = False


def _read_registry_steam_roots() -> list[Path]:
    if os.name != "nt":
        return []
    import winreg

    candidates: list[Path] = []
    keys = (
        (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam"),
    )
    for hive, key_name in keys:
        try:
            with winreg.OpenKey(hive, key_name) as key:
                for value_name in ("SteamPath", "InstallPath"):
                    try:
                        value, _ = winreg.QueryValueEx(key, value_name)
                    except FileNotFoundError:
                        continue
                    candidates.append(Path(str(value).replace("/", "\\")))
        except OSError:
            continue
    return candidates


def _windows_drive_roots() -> list[Path]:
    if os.name != "nt":
        return []
    try:
        import ctypes
        mask = ctypes.windll.kernel32.GetLogicalDrives()
    except (AttributeError, OSError):
        return []
    return [Path(f"{chr(ord('A') + index)}:\\") for index in range(26) if mask & (1 << index)]


def _candidate_steam_roots() -> list[Path]:
    candidates = [
        Path(r"C:\Program Files (x86)\Steam"),
        Path(r"C:\Program Files\Steam"),
        Path(r"C:\Steam"),
        *_read_registry_steam_roots(),
    ]
    for drive in _windows_drive_roots():
        candidates.extend((
            drive / "Steam",
            drive / "SteamLibrary",
            drive / "Games" / "Steam",
            drive / "Games" / "SteamLibrary",
            drive / "Program Files (x86)" / "Steam",
            drive / "Program Files" / "Steam",
        ))
    unique: list[Path] = []
    seen: set[str] = set()
    for candidate in candidates:
        key = os.path.normcase(os.fspath(candidate.expanduser()))
        if key not in seen:
            seen.add(key)
            unique.append(candidate)
    return unique


def _default_data_dir() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA")
    base = Path(local_app_data) if local_app_data else Path.home() / ".local" / "share"
    current = base / APP_DIR_NAME
    legacy = base / LEGACY_APP_DIR_NAME
    # Existing installations keep their database so every deployed override
    # remains reversible after the product rename.
    return legacy if legacy.is_dir() and not current.exists() else current


def _cached_gmod_root(data_dir: Path) -> Path | None:
    cache = data_dir / INSTALL_CACHE_NAME
    try:
        raw = json.loads(cache.read_text(encoding="utf-8"))
        candidate = Path(str(raw["gmod_root"])).expanduser().resolve()
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
        return None
    return candidate if (candidate / "garrysmod").is_dir() else None


def _remember_gmod_root(data_dir: Path, gmod_root: Path) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    cache = data_dir / INSTALL_CACHE_NAME
    temporary = cache.with_suffix(".json.part")
    temporary.write_text(
        json.dumps({"schema": 1, "app_id": APP_ID, "gmod_root": os.fspath(gmod_root)}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    temporary.replace(cache)


def _library_roots(steam_root: Path) -> list[Path]:
    roots = [steam_root]
    library_file = steam_root / "steamapps" / "libraryfolders.vdf"
    try:
        text = library_file.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return roots
    for value in re.findall(r'"path"\s+"([^"]+)"', text, flags=re.IGNORECASE):
        path = Path(value.replace("\\\\", "\\"))
        if path not in roots:
            roots.append(path)
    return roots


def _manifest_install_dir(manifest: Path) -> str:
    text = manifest.read_text(encoding="utf-8", errors="replace")
    match = re.search(r'"installdir"\s+"([^"]+)"', text, flags=re.IGNORECASE)
    if not match:
        raise DiscoveryError(f"В манифесте нет installdir: {manifest}")
    return match.group(1)


def discover_paths(gmod_root: Path | None = None, data_dir: Path | None = None) -> AppPaths:
    data_dir = (data_dir or _default_data_dir()).expanduser().resolve()
    explicit = gmod_root or (Path(os.environ["GMOD_OPTIMIZER_GMOD_ROOT"]) if os.environ.get("GMOD_OPTIMIZER_GMOD_ROOT") else None)
    steam_root: Path | None = None
    if explicit:
        resolved_gmod = explicit.expanduser().resolve()
        marker = resolved_gmod / "garrysmod"
        if not marker.is_dir():
            raise DiscoveryError(f"Это не папка Garry's Mod: {resolved_gmod}")
        parents = list(resolved_gmod.parents)
        steam_root = parents[2] if len(parents) > 2 and parents[1].name.lower() == "steamapps" else resolved_gmod
    else:
        cached = _cached_gmod_root(data_dir)
        if cached is not None:
            resolved_gmod = cached
            steam_root = cached.parent.parent.parent
        else:
            resolved_gmod = None
        roots = _candidate_steam_roots() if resolved_gmod is None else []
        seen: set[Path] = set()
        for root in roots:
            root = root.expanduser()
            if root in seen or not root.is_dir():
                continue
            seen.add(root)
            for library in _library_roots(root):
                manifest = library / "steamapps" / f"appmanifest_{APP_ID}.acf"
                if not manifest.is_file():
                    continue
                install_dir = _manifest_install_dir(manifest)
                candidate = library / "steamapps" / "common" / install_dir
                if (candidate / "garrysmod").is_dir():
                    steam_root = root
                    resolved_gmod = candidate.resolve()
                    break
            if resolved_gmod:
                break
        if resolved_gmod is None or steam_root is None:
            raise DiscoveryError("Garry's Mod (Steam AppID 4000) не найден")

    _remember_gmod_root(data_dir, resolved_gmod)

    steamapps = resolved_gmod.parent.parent
    return AppPaths(
        steam_root=steam_root.resolve(),
        gmod_root=resolved_gmod,
        workshop_dir=steamapps / "workshop" / "content" / APP_ID,
        cache_dir=resolved_gmod / "garrysmod" / "cache" / "workshop",
        local_addons_dir=resolved_gmod / "garrysmod" / "addons",
        materials_dir=resolved_gmod / "garrysmod" / "materials",
        data_dir=data_dir,
        tools_dir=data_dir / "tools",
        staging_dir=data_dir / "staging",
        reports_dir=data_dir / "reports",
        logs_dir=data_dir / "logs",
        database=data_dir / "state.sqlite3",
    )


def bundled_profile_path(name: str = "balanced") -> Path:
    if getattr(sys, "frozen", False):
        root = Path(getattr(sys, "_MEIPASS"))
        return root / "gmod_vram_optimizer" / "profiles" / f"{name}.toml"
    return Path(__file__).with_name("profiles") / f"{name}.toml"


def load_profile(path: Path | None = None) -> Profile:
    profile_path = path or bundled_profile_path()
    with profile_path.open("rb") as handle:
        raw = tomllib.load(handle)
    caps = raw["caps"]
    runtime = raw["runtime"]
    return Profile(
        name=str(raw.get("name", profile_path.stem)),
        diffuse_cap=int(caps["diffuse"]),
        important_diffuse_cap=int(caps["important_diffuse"]),
        normal_cap=int(caps["normal"]),
        mask_cap=int(caps["mask"]),
        unknown_cap=int(caps["unknown"]),
        min_source_dimension=int(caps["min_source_dimension"]),
        preserve_no_mips=bool(raw["conversion"]["preserve_no_mips"]),
        monitor_interval_seconds=max(15, int(runtime["monitor_interval_seconds"])),
        stable_age_seconds=max(10, int(runtime["stable_age_seconds"])),
        protect_first_person=bool(raw.get("protection", {}).get("first_person", True)),
        optimize_unknown=bool(raw.get("policy", {}).get("optimize_unknown", False)),
    )
