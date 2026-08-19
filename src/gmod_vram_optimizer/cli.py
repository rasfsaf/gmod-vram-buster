from __future__ import annotations

import argparse
import json
import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .config import AppPaths, discover_paths, load_profile
from .console_ui import ConsoleUI
from .errors import OptimizerError
from .monitor import run_monitor
from .platform_check import ensure_supported_platform
from .product import PRODUCT_NAME, VERSION
from .scanner import human_size
from .service import optimize_all, restore_all, scan_all, write_report
from .startup import disable_startup, enable_startup, install_binaries, start_monitor, startup_value, stop_monitors
from .state import StateStore
from .tools import ensure_vtfcmd


def configure_cli_logging(paths: AppPaths) -> Path:
    paths.logs_dir.mkdir(parents=True, exist_ok=True)
    log_path = paths.logs_dir / "cli.log"
    root_logger = logging.getLogger()
    for existing_handler in root_logger.handlers:
        existing_handler.setLevel(logging.CRITICAL)
    handler = RotatingFileHandler(log_path, maxBytes=4 * 1024 * 1024, backupCount=3, encoding="utf-8")
    handler.setLevel(logging.INFO)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root_logger.addHandler(handler)
    root_logger.setLevel(logging.INFO)
    return log_path


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="gmod-vram-buster", description=f"{PRODUCT_NAME}: безопасная оптимизация VTF для Garry's Mod")
    root.add_argument("--version", action="version", version=f"%(prog)s {VERSION}")
    root.add_argument("--gmod-root", type=Path, help="Папка GarrysMod; обычно определяется автоматически")
    root.add_argument("--data-dir", type=Path, help="Рабочая папка оптимизатора")
    root.add_argument("--profile", type=Path, help="Путь к TOML-профилю")
    commands = root.add_subparsers(dest="command", required=True)
    commands.add_parser("run", help="Полный автоматический цикл: setup, optimize и запуск monitor")
    commands.add_parser("scan", help="Только анализ и JSON-отчёт")
    optimize = commands.add_parser("optimize", help="Оптимизировать новые/изменённые аддоны и применить overrides")
    optimize.add_argument("--force", action="store_true", help="Повторно обработать неизменённые источники")
    optimize.add_argument("--source-id", action="append", help="Обработать только source ID; можно повторять")
    commands.add_parser("restore", help="Удалить только неизменённые managed overrides")
    status = commands.add_parser("status", help="Показать состояние и ошибки")
    status.add_argument("--all", action="store_true", help="Показать все обработанные источники")
    setup = commands.add_parser("setup", help="Установить VTFCmd и включить автозапуск monitor")
    setup.add_argument("--no-startup", action="store_true", help="Не добавлять монитор в автозапуск")
    commands.add_parser("uninstall-monitor", help="Убрать монитор из автозапуска")
    monitor = commands.add_parser("monitor", help=argparse.SUPPRESS)
    monitor.add_argument("--once", action="store_true", help=argparse.SUPPRESS)
    return root


def main(argv: list[str] | None = None) -> int:
    if sys.stdout and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if sys.stderr and hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    if argv is None and getattr(sys, "frozen", False) and len(sys.argv) == 1:
        argv = ["run"]
    args = parser().parse_args(argv)
    logging.basicConfig(level=logging.ERROR, format="%(levelname)s: %(message)s")
    ui = None if args.command == "monitor" else ConsoleUI()
    cli_log: Path | None = None
    if ui:
        ui.banner()
    try:
        ensure_supported_platform()
        if ui and args.command in {"run", "setup"}:
            ui.progress(2, "Поиск игры", "Steam-библиотеки и диски")
        paths = discover_paths(args.gmod_root, args.data_dir)
        if args.command != "monitor":
            cli_log = configure_cli_logging(paths)
        profile = load_profile(args.profile)
        if args.command == "run":
            paths.ensure_runtime_dirs()
            disabled_marker = paths.data_dir / "monitor.disabled"
            disabled_marker.write_text("foreground optimization in progress\n", encoding="utf-8")
            disable_startup()
            if getattr(sys, "frozen", False):
                ui.progress(4, "Подготовка", "остановка фонового монитора")
                stop_monitors()

            tool = ensure_vtfcmd(
                paths,
                progress=lambda percent, detail: ui.progress(5 + 15 * percent / 100, "Зависимости", detail),
            )
            ui.message(f"VTFCmd: {tool}")
            ui.progress(22, "Установка", "обновление исполняемых файлов")
            installed_console, installed_monitor = install_binaries(paths)
            if getattr(sys, "frozen", False):
                ui.message(f"Установлено: {installed_console}")

            ui.progress(30, "Оптимизация", "построение плана обработки")
            summary = optimize_all(
                paths,
                profile,
                progress=lambda percent, stage, detail: ui.progress(30 + 65 * percent / 100, stage, detail),
            )
            ui.message(f"Изменённых источников: {summary.changed_count}/{summary.source_count}")
            ui.message(f"Оптимизировано VTF: {summary.optimized_textures}; ошибок: {summary.failed_textures}")
            ui.message(f"Фактическая экономия файлов: {human_size(summary.estimated_saved_bytes)}")
            ui.message(f"Полный лог: {cli_log}")

            ui.progress(97, "Автоматика", "включение фонового контроля новых аддонов")
            disabled_marker.unlink(missing_ok=True)
            monitor_executable = installed_monitor if getattr(sys, "frozen", False) else None
            ui.message(f"Автозапуск: {enable_startup(paths, monitor_executable)}")
            if getattr(sys, "frozen", False):
                start_monitor(paths, installed_monitor)
            ui.progress(100, "Готово", "можно запускать Garry's Mod")
            ui.message("Оптимизация завершена. Заходи в игру и проверяй VRAM под своей обычной нагрузкой.")
        elif args.command == "scan":
            paths.ensure_runtime_dirs()
            plans = scan_all(paths, profile, progress=ui.progress if ui else None)
            report = write_report(paths, profile, plans)
            ui.message(f"Источников: {len(plans)}")
            ui.message(f"VTF: {sum(len(plan.textures) for plan in plans)}")
            ui.message(f"Выбрано: {sum(len(plan.selected) for plan in plans)}")
            ui.message(f"Оценка экономии VRAM: {human_size(sum(plan.estimated_saving for plan in plans))}")
            ui.message(f"Отчёт: {report}")
        elif args.command == "optimize":
            summary = optimize_all(
                paths,
                profile,
                force=args.force,
                source_ids=set(args.source_id) if args.source_id else None,
                progress=ui.progress if ui else None,
            )
            ui.message(f"Изменённых источников: {summary.changed_count}/{summary.source_count}")
            ui.message(f"Оптимизировано VTF: {summary.optimized_textures}; ошибок: {summary.failed_textures}")
            ui.message(f"Фактическая экономия файлов: {human_size(summary.estimated_saved_bytes)}")
            ui.message(f"Полный лог: {cli_log}")
        elif args.command == "restore":
            (paths.data_dir / "monitor.disabled").parent.mkdir(parents=True, exist_ok=True)
            (paths.data_dir / "monitor.disabled").write_text("restore requested\n", encoding="utf-8")
            disable_startup()
            removed, errors = restore_all(paths, progress=ui.progress if ui else None)
            ui.message(f"Удалено managed overrides: {removed}")
            for error in errors:
                ui.finish_line()
                print(f"ОСТАВЛЕН: {error}", file=sys.stderr)
            return 1 if errors else 0
        elif args.command == "status":
            state = StateStore(paths.database)
            rows = state.source_rows()
            ui.message(f"GMod: {paths.gmod_root}")
            ui.message(f"Автозапуск: {startup_value() or 'выключен'}")
            ui.message(f"Источников в БД: {len(rows)}; managed files: {len(state.all_files())}")
            incomplete = [row for row in rows if row["status"] != "complete"]
            shown = rows if args.all else (incomplete or sorted(rows, key=lambda row: row["saved_bytes"], reverse=True)[:10])
            if not args.all and not incomplete and rows:
                ui.message("Крупнейшие обработанные источники (для полного списка: status --all):")
            for row in shown:
                error = f" | {row['error'].splitlines()[0]}" if row["error"] else ""
                ui.message(f"{row['status']:10} {row['source_id']:28} {row['optimized_count']:5} VTF  {human_size(row['saved_bytes']):>10}{error}")
        elif args.command == "setup":
            ui.progress(10, "Подготовка каталогов", str(paths.data_dir))
            paths.ensure_runtime_dirs()
            (paths.data_dir / "monitor.disabled").unlink(missing_ok=True)
            tool = ensure_vtfcmd(paths, progress=lambda percent, detail: ui.progress(15 + 55 * percent / 100, "Зависимости", detail))
            ui.message(f"VTFCmd: {tool}")
            if getattr(sys, "frozen", False):
                ui.progress(75, "Обновление", "остановка старого фонового монитора")
                stop_monitors()
            ui.progress(84, "Установка", "копирование исполняемых файлов")
            installed_console, installed_monitor = install_binaries(paths)
            if getattr(sys, "frozen", False):
                ui.message(f"Установлено: {installed_console}")
            if not args.no_startup:
                ui.progress(92, "Автозапуск", "регистрация фонового монитора")
                ui.message(f"Автозапуск: {enable_startup(paths, installed_monitor)}")
                if getattr(sys, "frozen", False):
                    start_monitor(paths, installed_monitor)
                    ui.message("Фоновый монитор запущен")
            ui.progress(100, "Готово", "настройка завершена")
            ui.message("Запусти optimize один раз или оставь монитор — он обработает очередь автоматически.")
        elif args.command == "uninstall-monitor":
            ui.progress(10, "Отключение монитора", "запись защитного маркера")
            paths.ensure_runtime_dirs()
            (paths.data_dir / "monitor.disabled").write_text("monitor disabled\n", encoding="utf-8")
            ui.progress(55, "Отключение монитора", "удаление автозапуска")
            removed = disable_startup()
            stop_monitors()
            ui.progress(100, "Готово", "монитор отключён")
            ui.message("Автозапуск удалён" if removed else "Автозапуск уже отсутствует")
        elif args.command == "monitor":
            run_monitor(paths, profile, once=args.once)
        return 0
    except (OptimizerError, OSError, ValueError) as exc:
        logging.getLogger(__name__).exception("CLI command failed")
        message = f"ОШИБКА: {exc}"
        if cli_log:
            message += f"\nПолная диагностика: {cli_log}"
        if ui:
            ui.error(message)
        else:
            print(message, file=sys.stderr)
        return 2
    finally:
        if ui:
            ui.wait_for_close()
