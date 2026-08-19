# Roadmap

Roadmap не является обещанием сроков. Safety и обратимость важнее количества функций.

## 1.0 release qualification

- чистая Windows 10 x64 VM;
- чистая Windows 11 x64 VM;
- Steam на C: и secondary library;
- offline повторный setup;
- upgrade поверх старого monitor;
- Authenticode signing;
- финальный VirusTotal/SmartScreen reputation check без отключения защитных механизмов.

## 1.x

- machine-readable JSON Schema для scan/run reports;
- команда `doctor` для dependency/path/database diagnostics;
- dry-run diff между текущим и новым profile;
- human-readable HTML report без web backend;
- profile presets с честными quality labels;
- больше fixture tests для VTF formats/flags;
- экспорт anonymized diagnostic bundle;
- retention/cleanup policy для staging.

## Исследование

- более точная material-role propagation через VMT `include`/patch semantics;
- visual regression corpus из контента с разрешением авторов;
- per-role perceptual metrics для normal maps и alpha-tested foliage/hair;
- оценка actual resident mip footprint вместо только file/mip estimate;
- безопасная GUI-оболочка над существующим CLI.

## Вне текущего scope

- NPC AI throttling;
- corpse/ragdoll cleanup;
- draw-call batching или mesh merging;
- изменение Source renderer;
- автоматическая публикация оптимизированных third-party assets;
- Linux/Proton support без отдельного platform design.

NPC runtime optimization потенциально способен улучшить CPU-bound массовые сцены, но он должен быть отдельным opt-in server-side проектом. Смешивание gameplay-changing Lua с texture optimizer ухудшит доверие и усложнит диагностику.

