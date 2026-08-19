# Модель безопасности

## Активы пользователя

Проект защищает:

- Workshop и server-cache GMA;
- существующие loose materials;
- настройки и рабочую установку GMod;
- возможность полностью откатить собственные overrides;
- целостность скачиваемого конвертера;
- произвольные файлы вне `garrysmod/materials`.

## Входы, которым нельзя доверять

- пути и размеры entries внутри стороннего GMA;
- VMT text и texture references;
- VTF headers;
- имена addon и Unicode;
- содержимое скачанного ZIP;
- ранее созданные loose files;
- изменяющийся во время работы Steam source;
- stale `install.json`;
- пользовательский TOML profile.

## Контрмеры

### GMA

- допустимы только версии 1–3;
- ограничены длина строк и число entries;
- entry path не может быть absolute, содержать `..` или drive separator;
- offsets проверяются относительно размера архива;
- extraction идёт через временный файл.

### VMT/VTF

- references нормализуются к `materials/...vtf`;
- внешние/relative traversal references игнорируются;
- специальные форматы и flags пропускаются;
- input size/header проверяются до конверсии;
- output повторно парсится и декодируется.

### Deployment

- target разрешается внутри canonical materials root;
- unmanaged target блокирует запись;
- existing managed target должен совпасть с recorded hash;
- запись выполняется через `.gvo-part` и atomic replace;
- ownership и output SHA-256 записываются в SQLite.

### Restore

- target снова constrained к materials root;
- удаление разрешено только при совпадении SHA-256;
- пустые родительские каталоги удаляются только вверх до materials root;
- modified files остаются на месте.

### Dependencies

- VTFEdit URL и SHA-256 закреплены в коде;
- ZIP extraction использует allowlist имён;
- partial download не становится установленным архивом;
- VTFCmd проходит запуск `-help`;
- MSVC DLL устанавливаются приватно, без системных изменений.

### Concurrency

- operation и monitor используют file locks;
- GMod проверяется перед проходом и перед каждой texture;
- изменившийся source откладывается;
- Steam download получает stable-age window.

## Осознанные ограничения

- EXE без Authenticode не имеет cryptographic publisher identity;
- SHA-256 sidecar полезен только при получении по доверенному каналу;
- VTFCmd/VTFLib являются сторонним native code;
- Windows user с доступом к LocalAppData может изменить SQLite и файлы;
- пользовательский агрессивный profile способен ухудшить качество;
- совместимость конфликтов доказывается по normalized path, полному content SHA-256 и одинаковому решению policy; runtime load-order не угадывается.

## Не-цели

- sandbox стороннего native converter;
- защита от локального администратора;
- DRM или проверка владения каждым Workshop addon;
- распространение чужого контента;
- автоматическое отключение Windows security controls.
