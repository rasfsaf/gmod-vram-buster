from __future__ import annotations

import os
import platform
import struct
import sys

from .errors import OptimizerError


def ensure_supported_platform() -> None:
    if os.name != "nt":
        raise OptimizerError("GMod VRAM Buster поддерживает только Windows 10/11 x64")
    if sys.getwindowsversion().major < 10:
        raise OptimizerError("Требуется Windows 10 или Windows 11")
    if struct.calcsize("P") != 8 or platform.machine().casefold() not in {"amd64", "x86_64"}:
        raise OptimizerError("Требуется 64-битная Windows на процессоре x64")

