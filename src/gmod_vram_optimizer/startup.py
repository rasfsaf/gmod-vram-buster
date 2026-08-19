from __future__ import annotations

import os
import filecmp
import shutil
import subprocess
import sys
from pathlib import Path

from .config import AppPaths
from .errors import OptimizerError
from .product import CONSOLE_EXE, LEGACY_RUN_VALUE, MONITOR_EXE, RUN_VALUE


def install_binaries(paths: AppPaths) -> tuple[Path, Path]:
    if not getattr(sys, "frozen", False):
        return Path(sys.executable), Path(sys.executable)
    source_console = Path(sys.executable).resolve()
    source_monitor = source_console.with_name(MONITOR_EXE)
    if not source_monitor.is_file() and hasattr(sys, "_MEIPASS"):
        source_monitor = Path(getattr(sys, "_MEIPASS")) / MONITOR_EXE
    if not source_monitor.is_file():
        raise OptimizerError(f"Рядом нет тихого monitor EXE: {source_monitor}")
    destination = paths.data_dir / "bin"
    destination.mkdir(parents=True, exist_ok=True)
    installed_console = destination / CONSOLE_EXE
    installed_monitor = destination / MONITOR_EXE
    for source, target in ((source_console, installed_console), (source_monitor, installed_monitor)):
        if target.is_file() and filecmp.cmp(source, target, shallow=False):
            continue
        shutil.copy2(source, target)
    return installed_console, installed_monitor


def monitor_command(paths: AppPaths, executable: Path | None = None) -> str:
    if executable is not None or getattr(sys, "frozen", False):
        parts = [str(executable or Path(sys.executable)), "--gmod-root", str(paths.gmod_root), "monitor"]
    else:
        parts = [sys.executable, "-m", "gmod_vram_optimizer", "--gmod-root", str(paths.gmod_root), "monitor"]
    return subprocess_list2cmdline(parts)


def subprocess_list2cmdline(parts: list[str]) -> str:
    import subprocess
    return subprocess.list2cmdline(parts)


def enable_startup(paths: AppPaths, executable: Path | None = None) -> str:
    if os.name != "nt":
        raise OptimizerError("Автозапуск сейчас поддерживается только на Windows")
    import winreg
    command = monitor_command(paths, executable)
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run") as key:
        winreg.SetValueEx(key, RUN_VALUE, 0, winreg.REG_SZ, command)
        try:
            winreg.DeleteValue(key, LEGACY_RUN_VALUE)
        except FileNotFoundError:
            pass
    return command


def start_monitor(paths: AppPaths, executable: Path) -> None:
    command = [str(executable), "--gmod-root", str(paths.gmod_root), "monitor"]
    creationflags = 0
    if os.name == "nt":
        creationflags = subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(
        command,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        close_fds=True,
        creationflags=creationflags,
    )


def stop_monitors() -> int:
    if os.name != "nt":
        return 0
    image_names = (MONITOR_EXE, "GModVRAMMonitor.exe")
    stopped = 0
    for image_name in image_names:
        result = subprocess.run(
            ["taskkill.exe", "/IM", image_name, "/T", "/F"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if result.returncode == 0:
            stopped += 1
    return stopped


def disable_startup() -> bool:
    if os.name != "nt":
        return False
    import winreg
    removed = False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE) as key:
            for value_name in (RUN_VALUE, LEGACY_RUN_VALUE):
                try:
                    winreg.DeleteValue(key, value_name)
                    removed = True
                except FileNotFoundError:
                    continue
    except FileNotFoundError:
        pass
    return removed


def startup_value() -> str | None:
    if os.name != "nt":
        return None
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run") as key:
            value, _ = winreg.QueryValueEx(key, RUN_VALUE)
            return str(value)
    except FileNotFoundError:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run") as key:
                value, _ = winreg.QueryValueEx(key, LEGACY_RUN_VALUE)
                return str(value)
        except FileNotFoundError:
            return None
