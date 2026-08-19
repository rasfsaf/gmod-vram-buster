# Разработка и тестирование

## Требования

- Windows 10/11 x64;
- Python 3.13 x64 для официальной сборки;
- PowerShell;
- Steam/Garry's Mod только для real-GMA integration test;
- сеть для первой загрузки build dependencies и VTFCmd.

Library-код заявляет Python 3.11+, но release pipeline закреплён на Python 3.13 x64. Не меняй build Python без clean-machine проверки нового bootloader/runtime.

## Локальный запуск

```powershell
$env:PYTHONPATH = Join-Path $PWD 'src'
python -m gmod_vram_optimizer --version
python -m gmod_vram_optimizer scan
```

Для изоляции от реальной базы:

```powershell
python -m gmod_vram_optimizer `
  --gmod-root "C:\Program Files (x86)\Steam\steamapps\common\GarrysMod" `
  --data-dir ".\.dev-data" `
  scan
```

Не выполняй `optimize` на фиктивном `materials_dir`: deployment требует осмысленной end-to-end проверки.

## Модули

- `config.py` — discovery, remembered path и TOML profile;
- `discovery.py` — Workshop/cache/local GMA sources;
- `gma.py` — независимый read-only parser;
- `materials.py` — VMT references и first-person propagation;
- `vtf.py` — headers, formats и оценки mip footprint;
- `policy.py` — чистое решение skip/resize;
- `scanner.py` — GMA + VMT + VTF в `AddonPlan`;
- `converter.py` — VTFCmd pipeline;
- `quality.py` — decoded structural/alpha QA и metrics;
- `deploy.py` — constrained atomic loose-file deployment;
- `state.py` — SQLite ownership и conflict index;
- `service.py` — orchestration scan/optimize/restore;
- `monitor.py` — безопасный background loop;
- `startup.py` — install/update/autostart;
- `tools.py` — pinned dependency bootstrap;
- `telemetry.py` — optional GPU process counters.

## Ключевые invariants

Изменение считается неприемлемым, если нарушает хотя бы одно правило:

1. GMA никогда не открывается на запись.
2. Deployment не выходит за `garrysmod/materials`.
3. Unmanaged loose file не перезаписывается.
4. Restore не удаляет файл без совпавшего SHA-256.
5. Конфликтующий material path не получает override.
6. Конвертация не идёт при запущенном GMod.
7. First-person reference защищает shared VTF.
8. Unknown texture по production profile пропускается.
9. Failed decoded QA не доходит до deployment.
10. Source, изменившийся во время scan, откладывается.

## Unit tests

```powershell
$env:PYTHONPATH = Join-Path $PWD 'src'
python -m unittest discover -s tests -v
```

Текущая матрица покрывает:

- GMA parsing и traversal rejection;
- VMT parsing и нормализацию references;
- first-person path/reference propagation;
- role caps, safe floor, unknown/special/animated skip;
- VTF parsing, mip estimates и aspect ratio;
- TGA decoded alpha, dimensions, collapse и metrics;
- atomic deployment, ownership conflict и hash-safe restore;
- SQLite persistent path index;
- Steam discovery и remembered-path fallback;
- process locks;
- CLI brand, version и repeated source filter.

## Integration test на реальном addon

GMod должен быть закрыт:

```powershell
$env:PYTHONPATH = Join-Path $PWD 'src'
python -m gmod_vram_optimizer optimize --force --source-id workshop:2974028969
```

Затем проверь:

- `failed_textures = 0`;
- hashes в `latest-run.json` совпадают с loose VTF;
- decoded dimensions равны target;
- alpha metrics не показывают деградацию;
- модель визуально корректна в игре;
- `restore` возвращает исходное поведение.

Не включай тестовые autorun Lua в production flow и не меняй видеорежим пользователя ради screenshot automation.

## Сборка

```powershell
.\scripts\build.ps1
```

Скрипт:

1. создаёт `.venv`;
2. устанавливает строго закреплённый PyInstaller;
3. собирает no-console monitor;
4. встраивает monitor и MSVC runtime DLL в основной one-file EXE;
5. добавляет Windows version resource;
6. создаёт SHA-256 sidecar.

Результат:

```text
dist/GModVRAMBuster.exe
dist/GModVRAMBuster.exe.sha256
```

После проверки удаляй `.venv`, `build`, `__pycache__` и `.pyc`. `dist` является release artifact и игнорируется Git.

## Standalone smoke test

Используй пустую data-dir:

```powershell
$smoke = Join-Path $PWD '.release-smoke'
.\dist\GModVRAMBuster.exe `
  --gmod-root "C:\Program Files (x86)\Steam\steamapps\common\GarrysMod" `
  --data-dir $smoke `
  setup --no-startup

& "$smoke\bin\GModVRAMBuster.exe" --version
& "$smoke\tools\vtfedit-2.1.10\VTFCmd.exe" -help
```

Проверь наличие monitor, VTFCmd, VTFLib, DevIL, `msvcp140.dll`, `vcruntime140.dll` и `install.json`.

## CI

`.github/workflows/windows.yml` запускает unit tests, сборку, version-resource smoke test и публикует CI artifact. CI не заменяет тесты на чистых Windows 10/11 VM и реальную GMA-конвертацию.

## Добавление нового VTF-формата

Нужно одновременно:

1. добавить ID в `FORMATS`;
2. подтвердить поддержку export/import VTFCmd;
3. добавить формат в `SUPPORTED_OUTPUT_FORMATS`;
4. исправить byte estimation;
5. написать unit tests;
6. прогнать real round-trip;
7. проверить flags, alpha и mipmaps.

Просто разрешить неизвестный ID нельзя.

## Изменение политики

При изменении production selection/caps обнови имя профиля (`balanced-v2`), документацию качества, тесты и migration expectations. Иначе уже обработанные sources будут ошибочно считаться актуальными.

