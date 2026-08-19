from __future__ import annotations

import csv
import datetime as dt
import os
import subprocess
from pathlib import Path


def sample_process_gpu_bytes(pid: int) -> tuple[int, int] | None:
    if os.name != "nt":
        return None
    script = (
        f"$s=(Get-Counter -Counter '\\GPU Process Memory(pid_{pid}_*)\\Dedicated Usage',"
        f"'\\GPU Process Memory(pid_{pid}_*)\\Shared Usage' -ErrorAction Stop).CounterSamples;"
        "$d=($s|Where-Object Path -Like '*Dedicated Usage'|Measure-Object CookedValue -Sum).Sum;"
        "$h=($s|Where-Object Path -Like '*Shared Usage'|Measure-Object CookedValue -Sum).Sum;"
        "Write-Output ([string]$d+','+[string]$h)"
    )
    process = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    if process.returncode or "," not in process.stdout:
        return None
    try:
        dedicated, shared = process.stdout.strip().split(",", 1)
        return int(float(dedicated)), int(float(shared))
    except ValueError:
        return None


def append_sample(log_path: Path, pid: int, dedicated: int, shared: int) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    exists = log_path.exists()
    with log_path.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        if not exists:
            writer.writerow(("timestamp", "pid", "dedicated_bytes", "shared_bytes"))
        writer.writerow((dt.datetime.now(dt.timezone.utc).astimezone().isoformat(), pid, dedicated, shared))

