# GMod VRAM Buster — полное руководство

GMod VRAM Buster — локальный оптимизатор текстур Garry's Mod для видеокарт с ограниченным объёмом VRAM. Программа читает уже установленные аддоны, находит чрезмерно большие VTF-текстуры, создаёт уменьшенные копии и подключает их через штатный приоритет loose-файлов Source Engine.

Исходные GMA, подписки Steam Workshop и кэш серверов не изменяются.

## Кому это нужно

VRAM Buster полезен, если одновременно выполняются несколько условий:

- в игре установлено много тяжёлых моделей или оружия;
- видеокарта имеет 4–6 ГБ VRAM;
- при появлении новых моделей dedicated GPU memory подходит к пределу;
- возникают резкие задержки, фризы или выгрузка ресурсов при спокойных CPU и RAM;
- снижение обычных настроек графики помогает слабее, чем удаление тяжёлых аддонов.

Программа не является универсальным FPS booster. Она не ускоряет Lua, AI, физику, сетевую синхронизацию, draw calls или анимационный код.

## Быстрый старт

1. Скачай `GModVRAMBuster.exe` со страницы релиза.
2. Проверь SHA-256 по приложенному `.sha256`.
3. Закрой Garry's Mod.
4. Запусти EXE обычным двойным кликом.
5. Дождись установки VTFCmd и полного прохода оптимизации в этом же окне.
6. Когда шкала достигнет 100% и появится сообщение о готовности, нажми `Enter`.
7. Запусти игру и повтори свой VRAM-нагрузочный сценарий.

При запуске двойным кликом release EXE выполняет полный цикл `run`: setup, foreground-оптимизацию и только затем включает фоновый monitor. Пользователю не нужно открывать PowerShell или вводить команды. Права администратора и установленный Python не требуются.

Это одно CLI-приложение без графического интерфейса и отдельного лаунчера. В том же окне командной строки показываются брендированная шапка, подпись `Сделано 20IQ силами The One-Person Tech Studio`, текущий этап, точный процент и зелёная шкала реального прогресса. Фоновый monitor остаётся невидимым и не открывает консоль.

## Что происходит при установке

Setup:

1. проверяет Windows 10/11 x64;
2. ищет Steam и лицензионную установку Garry's Mod по AppID 4000;
3. записывает проверенный путь в `install.json`;
4. скачивает VTFEdit Reloaded 2.1.10;
5. проверяет закреплённый SHA-256 архива;
6. извлекает только VTFCmd, VTFLib и DevIL;
7. устанавливает приватные MSVC runtime DLL рядом с VTFCmd;
8. копирует основной EXE и monitor в LocalAppData;
9. при остановленном monitor выполняет первый полный проход оптимизации с видимым прогрессом;
10. после успешного прохода добавляет monitor в `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`;
11. запускает monitor без видимого окна.

## Где лежат файлы

Для новой установки используется:

```text
%LOCALAPPDATA%\GModVRAMBuster
```

Если до переименования уже существовала папка `%LOCALAPPDATA%\GModVRAMOptimizer`, программа продолжает использовать её. Это намеренно: SQLite-база содержит ownership и SHA-256 каждого override, без которых безопасный restore невозможен.

Типичная структура:

```text
GModVRAMBuster или GModVRAMOptimizer/
├── bin/
│   ├── GModVRAMBuster.exe
│   └── GModVRAMBusterMonitor.exe
├── tools/vtfedit-2.1.10/
├── staging/
├── reports/
│   ├── latest-scan.json
│   └── latest-run.json
├── logs/
│   ├── monitor.log
│   └── gpu-telemetry.csv
├── install.json
├── state.sqlite3
└── monitor.lock
```

Оптимизированные loose-файлы размещаются в:

```text
<GarrysMod>\garrysmod\materials\...
```

Создаются только VTF, принадлежащие программе. VMT, модели, Lua и исходные архивы не копируются.

## Рекомендуемый рабочий процесс

Перед применением можно выполнить read-only анализ:

```powershell
GModVRAMBuster.exe scan
```

Затем закрыть игру и применить план:

```powershell
GModVRAMBuster.exe optimize
```

Проверить состояние:

```powershell
GModVRAMBuster.exe status --all
```

Если визуальный результат не устраивает:

```powershell
GModVRAMBuster.exe restore
```

Restore отключает monitor и удаляет только неизменённые managed overrides. Для повторного включения автоматики выполни `setup`.

## Как проверить эффект

Сравни одинаковый воспроизводимый сценарий до и после:

- одна карта;
- одинаковое разрешение и настройки;
- одинаковый набор аддонов;
- одинаковые NPC, оружие и дистанция камеры;
- несколько минут после загрузки для стабилизации ресурсов.

Смотри не только на FPS, но и на dedicated GPU memory, shared GPU memory, frametime и момент появления фризов. Лог monitor находится в `logs/gpu-telemetry.csv`.

Если dedicated VRAM далека от лимита, GPU загружен слабо, а frametime высокий, причина вероятнее находится в Lua, NPC simulation или draw calls.

## Безопасное удаление

Сначала выполни:

```powershell
GModVRAMBuster.exe restore
GModVRAMBuster.exe uninstall-monitor
```

После успешного restore можно удалить рабочую папку из LocalAppData и скачанный release EXE. Не удаляй SQLite-базу до restore: программа потеряет доказательство ownership и специально откажется массово удалять loose-файлы вслепую.

## Дальнейшее чтение

- [Команды CLI](CLI_RU.md)
- [Конфигурация и профили](CONFIGURATION_RU.md)
- [Качество и алгоритм](QUALITY.md)
- [Пошаговый алгоритм](ALGORITHM_RU.md)
- [Архитектура](ARCHITECTURE.md)
- [Отчёты и форматы данных](REPORTS_RU.md)
- [Диагностика](TROUBLESHOOTING_RU.md)
- [FAQ](FAQ_RU.md)
- [Разработка и тесты](DEVELOPMENT_RU.md)
- [Релиз](RELEASING.md)
- [Roadmap](ROADMAP_RU.md)
- [Changelog](../CHANGELOG.md)
