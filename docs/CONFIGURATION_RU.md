# Конфигурация и профили

Встроенный профиль находится в `src/gmod_vram_optimizer/profiles/balanced.toml` и упаковывается внутрь EXE.

## Полная структура

```toml
name = "balanced-v1"

[caps]
diffuse = 1024
important_diffuse = 2048
normal = 1024
mask = 512
unknown = 1024
min_source_dimension = 1024

[conversion]
preserve_no_mips = true

[protection]
first_person = true

[policy]
optimize_unknown = false

[runtime]
monitor_interval_seconds = 60
stable_age_seconds = 45
```

## `name`

Идентификатор версии политики. Он хранится у каждого source в SQLite. Изменение имени означает, что старые результаты нельзя считать актуальными, поэтому источники будут обработаны повторно.

Для собственного профиля используй уникальное стабильное имя, например `quality-1440p-v1`.

## Лимиты `[caps]`

Значения задают максимальную сторону текстуры. Вторая сторона масштабируется с сохранением пропорций.

- `diffuse` — обычные world diffuse/albedo;
- `important_diffuse` — персонажи, лица, волосы и другие близко рассматриваемые модели;
- `normal` — normal/bump maps;
- `mask` — exponent, specular, phong и другие классифицированные masks;
- `unknown` — применяется только при `optimize_unknown = true`;
- `min_source_dimension` — общий барьер против бессмысленной повторной компрессии.

`min_source_dimension` проверяется до role cap. При стандартном значении mask 1024² не уменьшается до 512²: исходник уже находится на безопасной границе. Mask 2048² будет уменьшен до 512².

## `[conversion]`

`preserve_no_mips = true` сохраняет отсутствие mipmaps у исходников, где их изначально не было. Для обычной 3D-текстуры с mip chain новый chain генерируется VTFCmd.

## `[protection]`

`first_person = true` защищает:

- `models/weapons/v_*`;
- `models/weapons/c_*`;
- `v_models` и `viewmodel`;
- arms, hands, `c_arms`, `v_arms`;
- общую VTF, на которую ссылается защищённый VMT.

Отключать защиту не рекомендуется: first-person assets находятся ближе всего к камере и сильнее всего показывают потерю детализации.

## `[policy]`

`optimize_unknown = false` означает fail-safe политику. Неизвестная VTF может оказаться LUT, shader lookup, lightmap или нестандартной маской. Уменьшать её без доказательства роли опаснее, чем отказаться от экономии.

## `[runtime]`

- `monitor_interval_seconds` — пауза между итерациями monitor, минимум 15 секунд;
- `stable_age_seconds` — сколько GMA должен оставаться неизменным перед обработкой, минимум 10 секунд.

Stable age защищает от чтения архива, который Steam ещё скачивает или заменяет.

## Безопасный пользовательский профиль

Пример для более высокого качества:

```toml
name = "quality-4gb-v1"

[caps]
diffuse = 2048
important_diffuse = 2048
normal = 2048
mask = 1024
unknown = 1024
min_source_dimension = 1024

[conversion]
preserve_no_mips = true

[protection]
first_person = true

[policy]
optimize_unknown = false

[runtime]
monitor_interval_seconds = 60
stable_age_seconds = 45
```

Сначала проверь профиль через `--profile ... scan`. Не публикуй агрессивный профиль как «без потери качества»: downscale и повторная DXT-компрессия остаются lossy.

