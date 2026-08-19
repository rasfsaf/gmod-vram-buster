from __future__ import annotations

import os
import shutil
import struct
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .errors import ConversionError
from .gma import GMAArchive
from .quality import validate_tga_roundtrip
from .scanner import TexturePlan
from .vtf import parse_vtf_header

SUPPORTED_OUTPUT_FORMATS = {
    "RGBA8888", "ABGR8888", "RGB888", "BGR888", "RGB565", "I8", "IA88", "A8",
    "RGB888_BLUESCREEN", "BGR888_BLUESCREEN", "ARGB8888", "BGRA8888", "DXT1",
    "DXT3", "DXT5", "BGRX8888", "BGR565", "BGRX5551", "BGRA4444",
    "DXT1_ONEBITALPHA", "BGRA5551", "UV88", "UVWQ8888", "RGBA16161616F",
    "RGBA16161616", "UVLX8888",
}


@dataclass(frozen=True)
class ConversionResult:
    output_path: Path
    source_size: int
    output_size: int
    quality: dict[str, object]


def _run(command: list[str], cwd: Path) -> None:
    try:
        process = subprocess.run(
            command,
            cwd=os.fspath(cwd),
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            check=False,
            timeout=180,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
    except subprocess.TimeoutExpired as exc:
        raise ConversionError(f"VTFCmd не завершился за 180 секунд: {command[0]}") from exc
    if process.returncode:
        detail = (process.stderr or process.stdout).strip()
        raise ConversionError(f"VTFCmd завершился с кодом {process.returncode}: {detail}")


def convert_texture(plan: TexturePlan, archive: GMAArchive, vtfcmd: Path, work_dir: Path) -> ConversionResult:
    if not plan.decision.optimize:
        raise ConversionError(f"Текстура не выбрана для оптимизации: {plan.entry.path}")
    if plan.header.high_format not in SUPPORTED_OUTPUT_FORMATS:
        raise ConversionError(f"VTFCmd не поддерживает формат {plan.header.high_format}")

    source_dir = work_dir / "source"
    export_dir = work_dir / "export"
    output_dir = work_dir / "output"
    for directory in (source_dir, export_dir, output_dir):
        directory.mkdir(parents=True, exist_ok=True)
    source_vtf = source_dir / "texture.vtf"
    matching = next((entry for entry in archive.entries if entry.path == plan.entry.path), None)
    if matching is None:
        raise ConversionError(f"Файл исчез из изменённого GMA: {plan.entry.path}")
    archive.extract_entry(matching, source_vtf)

    _run([os.fspath(vtfcmd), "-file", os.fspath(source_vtf), "-output", os.fspath(export_dir), "-exportformat", "tga", "-silent"], work_dir)
    exported = export_dir / "texture.tga"
    if not exported.is_file():
        raise ConversionError(f"VTFCmd не экспортировал {plan.entry.path}")

    command = [
        os.fspath(vtfcmd), "-file", os.fspath(exported), "-output", os.fspath(output_dir),
        "-resize", "-rwidth", str(plan.decision.target_width), "-rheight", str(plan.decision.target_height),
        "-rfilter", "MITCHELL", "-mfilter", "BOX",
        "-version", f"{plan.header.major}.{plan.header.minor}",
        "-format", plan.header.high_format, "-alphaformat", plan.header.high_format,
        "-silent",
    ]
    if plan.decision.preserve_no_mips:
        command.append("-nomipmaps")
    _run(command, work_dir)
    generated = output_dir / "texture.vtf"
    if not generated.is_file():
        raise ConversionError(f"VTFCmd не создал VTF для {plan.entry.path}")

    # VTFCmd recreates the flag field. Because the storage format is preserved,
    # restoring the original flags is both safe and necessary for normal maps,
    # clamping, sRGB, sampling and LOD semantics.
    with generated.open("r+b") as handle:
        handle.seek(20)
        handle.write(struct.pack("<I", plan.header.flags))
        handle.flush()
        os.fsync(handle.fileno())

    converted = parse_vtf_header(generated.read_bytes()[:80])
    expected = (plan.decision.target_width, plan.decision.target_height)
    if (converted.width, converted.height) != expected:
        raise ConversionError(f"Неверный размер после VTFCmd: {converted.width}x{converted.height}, ожидался {expected[0]}x{expected[1]}")
    if converted.high_format != plan.header.high_format or converted.flags != plan.header.flags:
        raise ConversionError(f"VTFCmd изменил формат или флаги {plan.entry.path}")
    if (converted.major, converted.minor) != (plan.header.major, plan.header.minor):
        raise ConversionError(f"VTFCmd изменил версию VTF {plan.entry.path}")
    if converted.frames != 1 or converted.mip_count < 1:
        raise ConversionError(f"Некорректные frames/mipmaps после VTFCmd: {plan.entry.path}")

    verify_dir = work_dir / "verify"
    verify_dir.mkdir(parents=True, exist_ok=True)
    _run([os.fspath(vtfcmd), "-file", os.fspath(generated), "-output", os.fspath(verify_dir), "-exportformat", "tga", "-silent"], work_dir)
    verified_tga = verify_dir / "texture.tga"
    if not verified_tga.is_file():
        raise ConversionError(f"VTFCmd не смог декодировать результат {plan.entry.path}")
    quality = validate_tga_roundtrip(exported, verified_tga, expected)

    final = work_dir / "result.vtf"
    shutil.copy2(generated, final)
    return ConversionResult(final, plan.entry.size, final.stat().st_size, quality)
