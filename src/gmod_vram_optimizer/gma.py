from __future__ import annotations

import io
import struct
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import BinaryIO, Iterator

from .errors import ArchiveError

MAX_STRING_BYTES = 16 * 1024 * 1024
MAX_ENTRIES = 2_000_000


@dataclass(frozen=True)
class GMAEntry:
    number: int
    path: str
    size: int
    crc: int
    offset: int


@dataclass(frozen=True)
class GMAArchive:
    path: Path
    version: int
    name: str
    description: str
    author: str
    entries: tuple[GMAEntry, ...]

    def iter_suffix(self, suffix: str) -> Iterator[GMAEntry]:
        normalized = suffix.casefold()
        return (entry for entry in self.entries if entry.path.casefold().endswith(normalized))

    def read_entry(self, entry: GMAEntry, max_bytes: int | None = None) -> bytes:
        amount = entry.size if max_bytes is None else min(entry.size, max_bytes)
        with self.path.open("rb") as handle:
            handle.seek(entry.offset)
            data = handle.read(amount)
        if len(data) != amount:
            raise ArchiveError(f"Оборванный файл {entry.path} в {self.path}")
        return data

    def extract_entry(self, entry: GMAEntry, destination: Path) -> None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(destination.name + ".part")
        with self.path.open("rb") as source, temporary.open("wb") as target:
            source.seek(entry.offset)
            remaining = entry.size
            while remaining:
                chunk = source.read(min(1024 * 1024, remaining))
                if not chunk:
                    raise ArchiveError(f"Оборванный файл {entry.path} в {self.path}")
                target.write(chunk)
                remaining -= len(chunk)
            target.flush()
        temporary.replace(destination)


def _read_exact(handle: BinaryIO, count: int) -> bytes:
    data = handle.read(count)
    if len(data) != count:
        raise ArchiveError("Неожиданный конец GMA")
    return data


def _read_cstring(handle: BinaryIO) -> bytes:
    value = bytearray()
    while len(value) <= MAX_STRING_BYTES:
        byte = handle.read(1)
        if not byte:
            raise ArchiveError("Неожиданный конец строки GMA")
        if byte == b"\0":
            return bytes(value)
        value += byte
    raise ArchiveError("Слишком длинная строка GMA")


def normalize_entry_path(raw: bytes) -> str:
    decoded = raw.decode("utf-8", errors="replace").replace("\\", "/")
    path = PurePosixPath(decoded)
    if not decoded or path.is_absolute() or ".." in path.parts or ":" in decoded:
        raise ArchiveError(f"Небезопасный путь в GMA: {decoded!r}")
    normalized = path.as_posix().lstrip("/")
    if normalized.startswith("./") or not normalized:
        raise ArchiveError(f"Некорректный путь в GMA: {decoded!r}")
    return normalized


def parse_gma(path: Path) -> GMAArchive:
    path = path.expanduser().resolve()
    try:
        archive_size = path.stat().st_size
        with path.open("rb") as handle:
            if _read_exact(handle, 4) != b"GMAD":
                raise ArchiveError(f"Не GMA: {path}")
            version = _read_exact(handle, 1)[0]
            if version not in (1, 2, 3):
                raise ArchiveError(f"Неподдерживаемая версия GMA {version}: {path}")
            _read_exact(handle, 16)  # Steam ID and timestamp.
            while _read_cstring(handle):
                pass
            name = _read_cstring(handle).decode("utf-8", errors="replace")
            description = _read_cstring(handle).decode("utf-8", errors="replace")
            author = _read_cstring(handle).decode("utf-8", errors="replace")
            _read_exact(handle, 4)  # Addon version.
            index: list[tuple[int, str, int, int]] = []
            for _ in range(MAX_ENTRIES):
                number = struct.unpack("<I", _read_exact(handle, 4))[0]
                if number == 0:
                    break
                entry_path = normalize_entry_path(_read_cstring(handle))
                size = struct.unpack("<Q", _read_exact(handle, 8))[0]
                crc = struct.unpack("<I", _read_exact(handle, 4))[0]
                index.append((number, entry_path, size, crc))
            else:
                raise ArchiveError(f"Слишком много файлов в GMA: {path}")
            data_offset = handle.tell()
    except OSError as exc:
        raise ArchiveError(f"Не удалось прочитать {path}: {exc}") from exc

    entries: list[GMAEntry] = []
    offset = data_offset
    for number, entry_path, size, crc in index:
        end = offset + size
        if end > archive_size:
            raise ArchiveError(f"Файл {entry_path} выходит за границы {path}")
        entries.append(GMAEntry(number, entry_path, size, crc, offset))
        offset = end
    # Four trailing bytes contain the archive CRC in standard GMAs.
    if offset > archive_size:
        raise ArchiveError(f"Повреждённый размер GMA: {path}")
    return GMAArchive(path, version, name, description, author, tuple(entries))


def build_test_gma(entries: dict[str, bytes], name: str = "test") -> bytes:
    """Small deterministic writer used only by tests."""
    header = io.BytesIO()
    header.write(b"GMAD\x03")
    header.write(b"\0" * 16)
    header.write(b"\0")
    for value in (name, "{}", "tests"):
        header.write(value.encode("utf-8") + b"\0")
    header.write(struct.pack("<I", 1))
    payload = io.BytesIO()
    for number, (entry_path, data) in enumerate(entries.items(), start=1):
        header.write(struct.pack("<I", number))
        header.write(entry_path.encode("utf-8") + b"\0")
        header.write(struct.pack("<Q", len(data)))
        header.write(struct.pack("<I", 0))
        payload.write(data)
    header.write(struct.pack("<I", 0))
    header.write(payload.getvalue())
    header.write(struct.pack("<I", 0))
    return header.getvalue()

