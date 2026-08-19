# Contributing

Спасибо за интерес к GMod VRAM Buster. Изменения должны сохранять fail-safe модель проекта: лучше пропустить сомнительную текстуру, чем автоматически сломать пользовательский материал.

## Перед pull request

1. Создай отдельную ветку.
2. Сохраняй UTF-8 и существующий стиль Python.
3. Исправляй корень проблемы, не добавляй addon-specific blacklist без доказанной невозможности общей классификации.
4. Добавь тест на regression.
5. Запусти `python -m unittest discover -s tests -v`.
6. Выполни `git diff --check`.
7. Для converter/policy/deploy изменений приложи real-GMA evidence и соответствующий фрагмент `latest-run.json`.
8. Не коммить `.venv`, build, dist, reports, downloaded tools, user databases или чужие VTF.

## Области изменений

Особенно тщательно проверяются:

- archive/path parsing;
- deployment и restore;
- dependency download/hash;
- first-person protection;
- alpha и format preservation;
- Windows startup/update;
- policy defaults.

## Bug report

Укажи:

- версию Windows и VRAM;
- версию VRAM Buster;
- GMod x64 branch/build;
- Workshop ID или тип source;
- точные команды;
- ожидаемый и фактический результат;
- relevant `status --all` и `monitor.log`;
- sanitized `latest-scan.json`/`latest-run.json`;
- воспроизводится ли после `restore`.

Не загружай copyrighted addon archives или textures без разрешения.

## Security

Traversal, arbitrary overwrite/delete, dependency integrity bypass и unsafe restore не публикуй как обычный issue. Следуй [SECURITY.md](SECURITY.md).

