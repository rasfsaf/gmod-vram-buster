from __future__ import annotations

import hashlib
import shutil
import urllib.request
import zipfile
import subprocess
import os
import sys
from pathlib import Path
from typing import Callable

from .config import AppPaths
from .errors import OptimizerError

VTFEDIT_VERSION = "2.1.10"
VTFEDIT_URL = "https://github.com/Sky-rym/VTFEdit-Reloaded/releases/download/2.1.10/VTFEdit_Reloaded_v2.1.10.zip"
VTFEDIT_SHA256 = "9b221a3f3e00502275f5eda79305ec4bcb0032dc7905620cd02d4f74992ba4d7"
MSVC_RUNTIME_FILES = ("msvcp140.dll", "vcruntime140.dll")
DownloadProgress = Callable[[float, str], None]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def ensure_vtfcmd(paths: AppPaths, progress: DownloadProgress | None = None) -> Path:
    target_dir = paths.tools_dir / f"vtfedit-{VTFEDIT_VERSION}"
    executable = target_dir / "VTFCmd.exe"
    library = target_dir / "VTFLib.dll"
    _install_bundled_msvc_runtime(target_dir)
    if executable.is_file() and library.is_file() and _vtfcmd_works(executable):
        if progress:
            progress(100, "VTFCmd уже установлен и проверен")
        return executable

    target_dir.mkdir(parents=True, exist_ok=True)
    archive = target_dir / f"VTFEdit_Reloaded_v{VTFEDIT_VERSION}.zip"
    partial = archive.with_suffix(".zip.part")
    try:
        if progress:
            progress(0, "подключение к серверу VTFEdit Reloaded")
        request = urllib.request.Request(VTFEDIT_URL, headers={"User-Agent": "GMod-VRAM-Buster/1.0"})
        with urllib.request.urlopen(request, timeout=60) as response, partial.open("wb") as output:
            total = int(response.headers.get("Content-Length", "0") or 0)
            downloaded = 0
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                output.write(chunk)
                downloaded += len(chunk)
                if progress:
                    percent = 75 * downloaded / total if total > 0 else 25
                    detail = f"загружено {downloaded / (1024 * 1024):.1f} MiB"
                    if total > 0:
                        detail += f" из {total / (1024 * 1024):.1f} MiB"
                    progress(min(75, percent), detail)
        if progress:
            progress(80, "проверка SHA-256")
        if sha256_file(partial) != VTFEDIT_SHA256:
            partial.unlink(missing_ok=True)
            raise OptimizerError("SHA-256 VTFEdit Reloaded не совпал; установка остановлена")
        partial.replace(archive)
        if progress:
            progress(88, "распаковка VTFCmd")
        with zipfile.ZipFile(archive) as package:
            allowed = {"VTFCmd.exe", "VTFLib.dll", "DevIL.dll"}
            for member in package.infolist():
                if member.filename not in allowed:
                    continue
                destination = target_dir / member.filename
                with package.open(member) as source, destination.with_suffix(destination.suffix + ".part").open("wb") as output:
                    shutil.copyfileobj(source, output)
                destination.with_suffix(destination.suffix + ".part").replace(destination)
    except (OSError, urllib.error.URLError, zipfile.BadZipFile) as exc:
        raise OptimizerError(f"Не удалось установить VTFCmd: {exc}") from exc
    if not executable.is_file() or not library.is_file():
        raise OptimizerError("В архиве VTFEdit Reloaded нет VTFCmd.exe/VTFLib.dll")
    if not _vtfcmd_works(executable):
        raise OptimizerError("VTFCmd установлен, но не запускается. Установи актуальные обновления Windows 10/11 x64")
    if progress:
        progress(100, "VTFCmd установлен и проверен")
    return executable


def _install_bundled_msvc_runtime(target_dir: Path) -> None:
    if not getattr(sys, "frozen", False):
        return
    bundle_root = Path(getattr(sys, "_MEIPASS"))
    target_dir.mkdir(parents=True, exist_ok=True)
    for name in MSVC_RUNTIME_FILES:
        source = bundle_root / name
        destination = target_dir / name
        if destination.is_file():
            continue
        if not source.is_file():
            raise OptimizerError(f"В setup отсутствует системная библиотека {name}")
        temporary = destination.with_suffix(destination.suffix + ".part")
        shutil.copy2(source, temporary)
        temporary.replace(destination)


def _vtfcmd_works(executable: Path) -> bool:
    try:
        result = subprocess.run(
            [os.fspath(executable), "-help"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=15,
            check=False,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0
