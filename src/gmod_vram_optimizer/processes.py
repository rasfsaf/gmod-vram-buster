from __future__ import annotations

import csv
import io
import os
import subprocess


def gmod_pids() -> list[int]:
    if os.name != "nt":
        return []
    process = subprocess.run(
        ["tasklist.exe", "/FI", "IMAGENAME eq gmod.exe", "/FO", "CSV", "/NH"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=subprocess.CREATE_NO_WINDOW,
        check=False,
    )
    pids: list[int] = []
    for row in csv.reader(io.StringIO(process.stdout)):
        if len(row) >= 2 and row[0].casefold() == "gmod.exe":
            try:
                pids.append(int(row[1]))
            except ValueError:
                continue
    return pids


def gmod_running() -> bool:
    return bool(gmod_pids())

