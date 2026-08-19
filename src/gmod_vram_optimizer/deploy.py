from __future__ import annotations

import os
import shutil
from pathlib import Path, PurePosixPath

from .errors import DeploymentError
from .state import StateStore
from .tools import sha256_file


def texture_target(materials_dir: Path, archive_path: str) -> tuple[str, Path]:
    posix = PurePosixPath(archive_path)
    if not posix.parts or posix.parts[0].casefold() != "materials" or ".." in posix.parts:
        raise DeploymentError(f"Некорректный material path: {archive_path}")
    relative = PurePosixPath(*posix.parts[1:]).as_posix()
    target = materials_dir.joinpath(*PurePosixPath(relative).parts).resolve()
    root = materials_dir.resolve()
    try:
        target.relative_to(root)
    except ValueError as exc:
        raise DeploymentError(f"Путь выходит за materials: {archive_path}") from exc
    return relative, target


def deploy_file(*, generated: Path, archive_path: str, materials_dir: Path, state: StateStore, source_id: str, source_sha256: str, metadata: dict[str, object]) -> Path:
    relative, target = texture_target(materials_dir, archive_path)
    record = state.managed_file(relative)
    if target.exists():
        current_hash = sha256_file(target)
        if record is None:
            raise DeploymentError(f"Есть неуправляемый loose-файл, не трогаю: {target}")
        if record["source_id"] != source_id:
            raise DeploymentError(f"Путь уже принадлежит другому источнику {record['source_id']}: {target}")
        if current_hash != record["output_sha256"]:
            raise DeploymentError(f"Управляемый файл изменён извне, не перезаписываю: {target}")
    elif record is not None:
        state.remove_file_record(relative)

    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + ".gvo-part")
    shutil.copy2(generated, temporary)
    with temporary.open("r+b") as handle:
        handle.flush()
        os.fsync(handle.fileno())
    output_hash = sha256_file(temporary)
    temporary.replace(target)
    state.record_file(
        relative_path=relative,
        source_id=source_id,
        source_sha256=source_sha256,
        output_sha256=output_hash,
        output_size=target.stat().st_size,
        metadata=metadata,
    )
    return target


def remove_managed_file(materials_dir: Path, state: StateStore, relative_path: str) -> bool:
    record = state.managed_file(relative_path)
    if record is None:
        return False
    target = materials_dir.joinpath(*PurePosixPath(relative_path).parts).resolve()
    root = materials_dir.resolve()
    try:
        target.relative_to(root)
    except ValueError as exc:
        raise DeploymentError(f"Запись БД выходит за materials: {relative_path}") from exc
    if target.is_file():
        if sha256_file(target) != record["output_sha256"]:
            raise DeploymentError(f"Файл изменён извне, оставлен на месте: {target}")
        target.unlink()
        parent = target.parent
        while parent != root:
            try:
                parent.rmdir()
            except OSError:
                break
            parent = parent.parent
    state.remove_file_record(relative_path)
    return True


def release_managed_file(materials_dir: Path, state: StateStore, relative_path: str, source_id: str) -> bool:
    if state.managed_file(relative_path) is None:
        return False
    if state.release_file_owner(relative_path, source_id) > 0:
        return False
    return remove_managed_file(materials_dir, state, relative_path)
