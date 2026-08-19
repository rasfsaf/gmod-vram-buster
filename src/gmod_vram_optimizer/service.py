from __future__ import annotations

import hashlib
import json
import logging
import shutil
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .config import AppPaths, Profile
from .converter import convert_texture
from .deploy import deploy_file, release_managed_file, remove_managed_file, texture_target
from .discovery import AddonSource, discover_sources
from .errors import DeploymentError, OptimizerError
from .locking import runtime_lock
from .processes import gmod_running
from .scanner import AddonPlan, scan_source
from .state import StateStore
from .tools import ensure_vtfcmd, sha256_file
from .product import PRODUCT_NAME, VERSION

LOGGER = logging.getLogger(__name__)
ProgressReporter = Callable[[float, str, str], None]
CONFLICT_COMPATIBILITY_VERSION = "1"


@dataclass(frozen=True)
class RunSummary:
    source_count: int
    changed_count: int
    optimized_textures: int
    failed_textures: int
    conflicted_textures: int
    shared_conflict_paths: int
    output_bytes: int
    estimated_saved_bytes: int


class GameStartedDuringOptimization(OptimizerError):
    pass


def _decision_signature(texture) -> tuple[object, ...]:
    decision = texture.decision
    return (
        decision.optimize,
        decision.target_width,
        decision.target_height,
        decision.preserve_no_mips,
        texture.header.high_format,
        texture.header.flags,
        texture.header.major,
        texture.header.minor,
    )


def _compatible_texture_owners(
    archive_path: str,
    owner_ids: set[str],
    plan_loader: Callable[[str], AddonPlan | None],
) -> tuple[set[str], str, tuple[object, ...]] | None:
    matches = []
    normalized = archive_path.casefold()
    for owner_id in sorted(owner_ids):
        plan = plan_loader(owner_id)
        if plan is None:
            return None
        texture = next((item for item in plan.textures if item.entry.path.casefold() == normalized), None)
        if texture is None or not texture.decision.optimize:
            return None
        matches.append((plan, texture))
    if len(matches) < 2:
        return None
    first_plan, first_texture = matches[0]
    signature = _decision_signature(first_texture)
    if any(
        texture.entry.size != first_texture.entry.size
        or texture.entry.crc != first_texture.entry.crc
        or _decision_signature(texture) != signature
        for _, texture in matches[1:]
    ):
        return None
    hashes = {
        hashlib.sha256(plan.archive.read_entry(texture.entry)).hexdigest()
        for plan, texture in matches
    }
    if len(hashes) != 1:
        return None
    return owner_ids, hashes.pop(), signature


def _reset_work_dir(path: Path, root: Path) -> None:
    resolved = path.resolve()
    resolved.relative_to(root.resolve())
    if resolved.is_dir():
        shutil.rmtree(resolved)
    resolved.mkdir(parents=True, exist_ok=True)


def scan_all(paths: AppPaths, profile: Profile, stable_age_seconds: int = 0, progress: ProgressReporter | None = None) -> list[AddonPlan]:
    plans: list[AddonPlan] = []
    sources = discover_sources(paths, stable_age_seconds)
    if progress:
        progress(2, "Поиск аддонов", f"найдено источников: {len(sources)}")
    for index, source in enumerate(sources, start=1):
        if progress:
            progress(2 + 96 * (index - 1) / max(1, len(sources)), "Анализ GMA", f"{index}/{len(sources)} · {source.source_id}")
        try:
            plans.append(scan_source(source, profile))
        except Exception:
            LOGGER.exception("Source scan failed: %s", source.path)
    if progress:
        progress(100, "Анализ завершён", f"источников: {len(plans)}")
    return plans


def write_report(paths: AppPaths, profile: Profile, plans: list[AddonPlan]) -> Path:
    paths.reports_dir.mkdir(parents=True, exist_ok=True)
    report_path = paths.reports_dir / "latest-scan.json"
    report = {
        "schema": 1,
        "product": PRODUCT_NAME,
        "version": VERSION,
        "profile": profile.name,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "totals": {
            "sources": len(plans),
            "textures": sum(len(plan.textures) for plan in plans),
            "selected": sum(len(plan.selected) for plan in plans),
            "estimated_saved_bytes": sum(plan.estimated_saving for plan in plans),
        },
        "addons": [
            {
                "source_id": plan.source.source_id,
                "kind": plan.source.kind,
                "path": str(plan.source.path),
                "name": plan.archive.name,
                "textures": len(plan.textures),
                "selected": len(plan.selected),
                "estimated_saved_bytes": plan.estimated_saving,
                "parse_errors": list(plan.parse_errors),
                "roles": dict(Counter(item.decision.role for item in plan.selected)),
                "decisions": dict(Counter(item.decision.reason for item in plan.textures)),
                "first_person_protected": sum(item.decision.role == "first-person" for item in plan.textures),
            }
            for plan in sorted(plans, key=lambda item: item.estimated_saving, reverse=True)
        ],
    }
    temporary = report_path.with_suffix(".json.part")
    temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(report_path)
    return report_path


def write_run_report(paths: AppPaths, state: StateStore, summary: RunSummary) -> Path:
    paths.reports_dir.mkdir(parents=True, exist_ok=True)
    report_path = paths.reports_dir / "latest-run.json"
    files = []
    for row in state.all_files():
        metadata = json.loads(row["metadata_json"])
        files.append({
            "relative_path": row["relative_path"],
            "source_id": row["source_id"],
            "output_sha256": row["output_sha256"],
            "output_size": row["output_size"],
            **metadata,
        })
    document = {
        "schema": 1,
        "product": PRODUCT_NAME,
        "version": VERSION,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "summary": {
            "sources": summary.source_count,
            "changed_sources": summary.changed_count,
            "optimized_textures": summary.optimized_textures,
            "failed_textures": summary.failed_textures,
            "conflicted_textures": summary.conflicted_textures,
            "shared_conflict_paths": summary.shared_conflict_paths,
            "output_bytes": summary.output_bytes,
            "saved_bytes": summary.estimated_saved_bytes,
        },
        "managed_files": files,
    }
    temporary = report_path.with_suffix(".json.part")
    temporary.write_text(json.dumps(document, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(report_path)
    return report_path


def optimize_all(paths: AppPaths, profile: Profile, *, force: bool = False, source_ids: set[str] | None = None, progress: ProgressReporter | None = None) -> RunSummary:
    with runtime_lock(paths.data_dir):
        return _optimize_all_unlocked(paths, profile, force=force, source_ids=source_ids, progress=progress)


def _optimize_all_unlocked(paths: AppPaths, profile: Profile, *, force: bool, source_ids: set[str] | None, progress: ProgressReporter | None) -> RunSummary:
    if gmod_running():
        raise OptimizerError("Garry's Mod запущен. Закрой игру; файлы не изменены")
    paths.ensure_runtime_dirs()
    if progress:
        progress(1, "Подготовка", "проверка зависимостей и источников")
    state = StateStore(paths.database)
    vtfcmd = ensure_vtfcmd(paths)
    if progress:
        progress(2, "Поиск контента", "Workshop, server cache и локальные GMA")
    sources = discover_sources(paths, 0)
    if progress:
        progress(3, "Проверка очереди", f"найдено источников: {len(sources)}")
    live_source_ids = {source.source_id for source in sources}
    stable_source_ids = {source.source_id for source in discover_sources(paths, profile.stable_age_seconds)}

    # Databases created by versions before the persistent conflict index are
    # upgraded by a read-only full scan exactly once.
    if state.source_rows() and state.path_index_count() == 0:
        LOGGER.info("Building persistent VTF path index")
        if progress:
            progress(4, "Индексация путей", "первичная проверка конфликтов; это может занять несколько минут")
        for source in sources:
            if source.source_id not in stable_source_ids:
                continue
            try:
                indexed_plan = scan_source(source, profile)
                state.replace_source_paths(source.source_id, {texture.entry.path for texture in indexed_plan.textures})
            except Exception:
                LOGGER.exception("Source path indexing failed: %s", source.path)

    candidates: list[AddonSource] = []
    conflict_upgrade_sources = (
        state.sources_with_conflicting_paths()
        if state.metadata("conflict_compatibility_version") != CONFLICT_COMPATIBILITY_VERSION
        else set()
    )
    conflict_upgrade_paths = state.conflicting_paths() if conflict_upgrade_sources else set()
    conflict_upgrade_only_sources: set[str] = set()
    for source in sources:
        if source.source_id not in stable_source_ids:
            continue
        if source_ids is not None and source.source_id not in source_ids:
            continue
        record = state.source(source.source_id)
        unchanged = record and record.stat_fingerprint == source.fingerprint and record.profile == profile.name and record.status == "complete"
        if source.source_id in conflict_upgrade_sources and unchanged and not force:
            conflict_upgrade_only_sources.add(source.source_id)
        if force or not unchanged or source.source_id in conflict_upgrade_sources:
            candidates.append(source)
    plans: list[AddonPlan] = []
    for index, source in enumerate(candidates, start=1):
        if progress:
            progress(5 + 25 * (index - 1) / max(1, len(candidates)), "Планирование", f"{index}/{len(candidates)} · {source.source_id}")
        try:
            plans.append(scan_source(source, profile))
        except Exception:
            LOGGER.exception("Optimization planning scan failed: %s", source.path)
    previous_source_rows = {row["source_id"]: row for row in state.source_rows()}
    if plans:
        write_report(paths, profile, plans)
        source_hashes: dict[str, str] = {}
        for plan in plans:
            # Upsert the source first to satisfy the foreign key for new addons.
            existing = state.source(plan.source.source_id)
            source_hash = (
                existing.sha256
                if existing and existing.stat_fingerprint == plan.source.fingerprint and existing.sha256 != "pending"
                else sha256_file(plan.source.path)
            )
            source_hashes[plan.source.source_id] = source_hash
            state.upsert_source(
                source_id=plan.source.source_id,
                kind=plan.source.kind,
                source_path=str(plan.source.path),
                stat_fingerprint=plan.source.fingerprint,
                sha256=source_hash,
                profile=profile.name,
                status="pending",
                addon_name=plan.archive.name,
                optimized_count=(
                    int(previous_source_rows[plan.source.source_id]["optimized_count"])
                    if plan.source.source_id in conflict_upgrade_only_sources and plan.source.source_id in previous_source_rows else 0
                ),
                saved_bytes=(
                    int(previous_source_rows[plan.source.source_id]["saved_bytes"])
                    if plan.source.source_id in conflict_upgrade_only_sources and plan.source.source_id in previous_source_rows else 0
                ),
            )
            state.replace_source_paths(plan.source.source_id, {texture.entry.path for texture in plan.textures})
    else:
        source_hashes = {}

    path_counts = Counter(texture.entry.path.casefold() for plan in plans for texture in plan.textures)
    path_plan_owners: dict[str, set[str]] = {}
    for plan in plans:
        for texture in plan.textures:
            path_plan_owners.setdefault(texture.entry.path.casefold(), set()).add(plan.source.source_id)
    source_by_id = {source.source_id: source for source in sources}
    plan_cache = {plan.source.source_id: plan for plan in plans}

    def load_owner_plan(source_id: str) -> AddonPlan | None:
        if source_id in plan_cache:
            return plan_cache[source_id]
        source = source_by_id.get(source_id)
        if source is None:
            return None
        try:
            plan_cache[source_id] = scan_source(source, profile)
        except Exception:
            LOGGER.exception("Compatible conflict scan failed: source=%s", source_id)
            return None
        return plan_cache[source_id]

    compatibility_cache: dict[str, tuple[set[str], str, tuple[object, ...]] | None] = {}
    shared_ready: set[str] = set()
    shared_compatible_paths: set[str] = set()
    optimized = failed = conflicted = output_bytes = saved = changed = 0
    def selected_for_plan(plan: AddonPlan):
        if plan.source.source_id not in conflict_upgrade_only_sources:
            return plan.selected
        return tuple(
            texture for texture in plan.selected
            if texture.entry.path.casefold() in conflict_upgrade_paths
        )

    selected_total = sum(len(selected_for_plan(plan)) for plan in plans)
    selected_done = 0

    if progress:
        progress(30, "Конвертация", f"выбрано VTF: {selected_total}")

    for plan in plans:
        if gmod_running():
            raise GameStartedDuringOptimization(
                "Garry's Mod запущен во время обработки. Проход безопасно остановлен и продолжится после закрытия игры"
            )
        source = plan.source
        changed += 1
        source_hash = source_hashes[source.source_id]
        refreshed = source.path.stat()
        if f"{refreshed.st_size}:{refreshed.st_mtime_ns}" != source.fingerprint:
            LOGGER.warning("Источник изменился во время сканирования, отложен: %s", source.path)
            continue
        existing_row = previous_source_rows.get(source.source_id)
        upgrade_only = source.source_id in conflict_upgrade_only_sources
        state.upsert_source(
            source_id=source.source_id, kind=source.kind, source_path=str(source.path),
            stat_fingerprint=source.fingerprint, sha256=source_hash, profile=profile.name,
            status="processing", addon_name=plan.archive.name,
            optimized_count=(int(existing_row["optimized_count"]) if upgrade_only and existing_row else 0),
            saved_bytes=(int(existing_row["saved_bytes"]) if upgrade_only and existing_row else 0),
        )
        desired_paths: set[str] = (
            {row["relative_path"] for row in state.files_for_source(source.source_id)}
            if upgrade_only else set()
        )
        source_saved = int(existing_row["saved_bytes"]) if upgrade_only and existing_row else 0
        source_optimized = int(existing_row["optimized_count"]) if upgrade_only and existing_row else 0
        source_failures: list[str] = []
        for index, texture in enumerate(selected_for_plan(plan)):
            if gmod_running():
                raise GameStartedDuringOptimization(
                    "Garry's Mod запущен во время обработки. Проход безопасно остановлен и продолжится после закрытия игры"
                )
            normalized_path = texture.entry.path.casefold()
            other_owners = state.path_owners(texture.entry.path) - {source.source_id}
            compatible = None
            if path_counts[normalized_path] > 1 or other_owners:
                if normalized_path not in compatibility_cache:
                    live_owners = (
                        state.path_owners(texture.entry.path)
                        | path_plan_owners.get(normalized_path, set())
                    ) & live_source_ids
                    compatibility_cache[normalized_path] = _compatible_texture_owners(
                        texture.entry.path, live_owners, load_owner_plan,
                    )
                compatible = compatibility_cache[normalized_path]
                if compatible is None:
                    conflicted += 1
                    LOGGER.warning(
                        "Incompatible VTF path conflict skipped: path=%s source=%s duplicate_in_current_run=%s other_owners=%s",
                        texture.entry.path,
                        source.source_id,
                        path_counts[normalized_path],
                        ",".join(sorted(other_owners)) or "none",
                    )
                    selected_done += 1
                    if progress:
                        progress(
                            30 + 68 * selected_done / max(1, selected_total),
                            "Конвертация VTF",
                            f"{selected_done}/{selected_total} · проверка общего пути",
                        )
                    continue
                compatible_owners, content_hash, signature = compatible
                shared_compatible_paths.add(normalized_path)
                relative_key, shared_target = texture_target(paths.materials_dir, texture.entry.path)
                record = state.managed_file(relative_key)
                record_metadata = json.loads(record["metadata_json"]) if record is not None else {}
                recorded_owner = state.source(record["source_id"]) if record is not None else None
                target_is_intact = bool(
                    record is not None
                    and shared_target.is_file()
                    and sha256_file(shared_target) == record["output_sha256"]
                )
                legacy_metadata_matches = bool(
                    record is not None
                    and record["source_id"] in compatible_owners
                    and recorded_owner is not None
                    and record["source_sha256"] == recorded_owner.sha256
                    and record_metadata.get("target_dimensions") == [texture.decision.target_width, texture.decision.target_height]
                    and record_metadata.get("source_format") == texture.header.high_format
                    and record_metadata.get("source_flags") == texture.header.flags
                )
                reusable = (
                    normalized_path in shared_ready
                    or (
                        target_is_intact
                        and (
                            (
                                record_metadata.get("shared_content_sha256") == content_hash
                                and record_metadata.get("shared_decision_signature") == list(signature)
                            )
                            or legacy_metadata_matches
                        )
                    )
                )
                if reusable:
                    state.add_file_owners(relative_key, compatible_owners)
                    desired_paths.add(relative_key.casefold())
                    source_optimized += 1
                    selected_done += 1
                    if progress:
                        progress(
                            30 + 68 * selected_done / max(1, selected_total),
                            "Конвертация VTF",
                            f"{selected_done}/{selected_total} · общий файл обработан",
                        )
                    continue
                if record is not None:
                    conflicted += 1
                    LOGGER.warning(
                        "Compatible conflict has a non-reusable existing override; skipped: path=%s owner=%s",
                        texture.entry.path,
                        record["source_id"],
                    )
                    selected_done += 1
                    if progress:
                        progress(
                            30 + 68 * selected_done / max(1, selected_total),
                            "Конвертация VTF",
                            f"{selected_done}/{selected_total} · проверка существующего файла",
                        )
                    continue
            work_dir = paths.staging_dir / source.source_id.replace(":", "_") / f"{index:06d}"
            try:
                _reset_work_dir(work_dir, paths.staging_dir)
                result = convert_texture(texture, plan.archive, vtfcmd, work_dir)
                target = deploy_file(
                    generated=result.output_path, archive_path=texture.entry.path,
                    materials_dir=paths.materials_dir, state=state, source_id=source.source_id,
                    source_sha256=source_hash,
                    metadata={
                        "archive_path": texture.entry.path,
                        "role": texture.decision.role,
                        "source_dimensions": [texture.header.width, texture.header.height],
                        "target_dimensions": [texture.decision.target_width, texture.decision.target_height],
                        "source_format": texture.header.high_format,
                        "source_flags": texture.header.flags,
                        "quality_validation": result.quality,
                        **({
                            "shared_content_sha256": compatible[1],
                            "shared_decision_signature": list(compatible[2]),
                            "compatible_source_ids": sorted(compatible[0]),
                        } if compatible else {}),
                    },
                )
                relative_key = texture.entry.path.split("/", 1)[1].casefold()
                if compatible:
                    state.add_file_owners(relative_key, compatible[0])
                    shared_ready.add(normalized_path)
                desired_paths.add(relative_key)
                source_optimized += 1
                optimized += 1
                output_bytes += target.stat().st_size
                actual_saved = max(0, texture.entry.size - target.stat().st_size)
                source_saved += actual_saved
                saved += actual_saved
            except Exception as exc:
                failed += 1
                source_failures.append(f"{texture.entry.path}: {exc}")
                LOGGER.exception("VTF conversion failed: source=%s path=%s", source.source_id, texture.entry.path)
            selected_done += 1
            if progress:
                progress(
                    30 + 68 * selected_done / max(1, selected_total),
                    "Конвертация VTF",
                    f"{selected_done}/{selected_total} · {texture.entry.path.rsplit('/', 1)[-1]}",
                )

        for old in state.files_for_source(source.source_id):
            if old["relative_path"] not in desired_paths:
                try:
                    release_managed_file(paths.materials_dir, state, old["relative_path"], source.source_id)
                except DeploymentError as exc:
                    source_failures.append(str(exc))
        status = "partial" if source_failures else "complete"
        state.upsert_source(
            source_id=source.source_id, kind=source.kind, source_path=str(source.path),
            stat_fingerprint=source.fingerprint, sha256=source_hash, profile=profile.name,
            status=status, addon_name=plan.archive.name, optimized_count=source_optimized,
            saved_bytes=source_saved, error="\n".join(source_failures) if source_failures else None,
        )

    if source_ids is None:
        for row in state.source_rows():
            if row["source_id"] in live_source_ids:
                continue
            for managed in state.files_for_source(row["source_id"]):
                try:
                    release_managed_file(paths.materials_dir, state, managed["relative_path"], row["source_id"])
                except DeploymentError as exc:
                    LOGGER.error("Не удалось убрать устаревший override: %s", exc)
                    break
            else:
                state.remove_source(row["source_id"])
        planned_source_ids = {plan.source.source_id for plan in plans}
        if conflict_upgrade_sources <= planned_source_ids:
            state.set_metadata("conflict_compatibility_version", CONFLICT_COMPATIBILITY_VERSION)
    summary = RunSummary(
        len(sources), changed, optimized, failed, conflicted,
        len(shared_compatible_paths), output_bytes, saved,
    )
    if plans:
        write_run_report(paths, state, summary)
    if progress:
        progress(
            100,
            "Готово",
            f"VTF: {optimized}, ошибок: {failed}, пропусков: {conflicted}, общих: {len(shared_compatible_paths)}",
        )
    return summary


def restore_all(paths: AppPaths, progress: ProgressReporter | None = None) -> tuple[int, list[str]]:
    with runtime_lock(paths.data_dir):
        return _restore_all_unlocked(paths, progress)


def _restore_all_unlocked(paths: AppPaths, progress: ProgressReporter | None) -> tuple[int, list[str]]:
    if gmod_running():
        raise OptimizerError("Garry's Mod запущен. Закрой игру; файлы не изменены")
    state = StateStore(paths.database)
    removed = 0
    errors: list[str] = []
    files = state.all_files()
    for index, row in enumerate(files, start=1):
        if progress:
            progress(100 * (index - 1) / max(1, len(files)), "Восстановление", f"{index}/{len(files)}")
        try:
            if remove_managed_file(paths.materials_dir, state, row["relative_path"]):
                removed += 1
        except DeploymentError as exc:
            errors.append(str(exc))
    if not errors:
        for row in state.source_rows():
            state.remove_source(row["source_id"])
    if progress:
        progress(100, "Восстановление завершено", f"удалено: {removed}, оставлено: {len(errors)}")
    return removed, errors
