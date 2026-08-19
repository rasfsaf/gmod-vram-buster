# Алгоритм обработки

Этот документ описывает фактический pipeline версии 1.0.0.

## 1. Discovery установки

Порядок выбора GMod root:

1. `--gmod-root`;
2. `GMOD_OPTIMIZER_GMOD_ROOT`;
3. валидный `install.json`;
4. Steam registry;
5. стандартные Steam paths;
6. типичные Steam/SteamLibrary paths на всех mounted drives;
7. `libraryfolders.vdf` каждого найденного Steam root;
8. `appmanifest_4000.acf` и его `installdir`.

Кандидат принимается, только если существует `<candidate>/garrysmod`.

## 2. Discovery источников

Сканируются:

```text
<steamapps>/workshop/content/4000/<id>/*.gma
<GMod>/garrysmod/cache/workshop/*.gma
<GMod>/garrysmod/addons/*.gma
```

Папочные legacy addons не обрабатываются: pipeline построен вокруг неизменяемого GMA source, его fingerprint и SHA-256.

Fingerprint равен:

```text
<file size>:<mtime_ns>
```

Полный SHA-256 вычисляется для ownership и только когда fingerprint требует обновления.

## 3. GMA parsing

Parser проверяет magic `GMAD`, версию, строки, index entries, размеры и offsets. Для VMT читается полный entry с лимитом 2 MiB. Для первичного анализа VTF достаточно первых 80 байт.

Никакой Lua или иной файл из архива не исполняется.

## 4. VMT index

Из VMT извлекаются классифицирующие параметры:

| VMT parameter | Role |
| --- | --- |
| `$basetexture`, `$basetexture2` | diffuse |
| `$bumpmap`, `$normalmap`, `$bumpmap2` | normal |
| `$envmapmask`, `$selfillummask` | mask |
| `$phongexponenttexture`, `$phongwarptexture` | mask |
| `$blendmodulatetexture` | mask |
| `$detail` | detail |

Texture references нормализуются к case-folded `materials/...vtf`.

Если VMT path соответствует first-person convention, все его VTF references попадают в protected set. Таким образом защищается даже VTF с нейтральным именем `models/shared/body.vtf`.

## 5. VTF header

Из header читаются:

- версия;
- header size;
- width/height;
- flags;
- frame count;
- high-resolution format;
- mip count.

Нулевые размеры/frames и неизвестные signatures считаются parse error.

## 6. Жёсткие причины skip

Проверяются до выбора role cap:

1. path вне `materials/`;
2. `materials/vgui`, `gui` или `hud`;
3. protected first-person path/reference;
4. procedural/render target/depth target/vertex texture flag;
5. больше одного frame;
6. unknown, HDR или неподдерживаемый high format;
7. unknown role при `optimize_unknown = false`;
8. maximum dimension не больше `min_source_dimension`;
9. dimensions уже не превышают role cap.

Skip означает отсутствие export/import: исходник не проходит повторную компрессию.

## 7. Классификация role

Приоритет:

1. `normal` из VMT;
2. `mask` из VMT, если та же VTF не является diffuse;
3. `diffuse` из VMT;
4. filename patterns normal;
5. filename patterns mask;
6. filename patterns diffuse;
7. unknown.

Если VTF одновременно служит mask и diffuse, diffuse имеет приоритет: слишком агрессивный mask cap для base colour опаснее.

Important diffuse определяется по пути: character/player/NPC/face/head/hair/eye/mouth и viewmodel-related markers. Viewmodel к этому моменту уже protected и не доходит до resize.

## 8. Масштабирование

Для исходных `width`, `height` и cap:

```text
scale = cap / max(width, height)
target_width  = round(width  * scale)
target_height = round(height * scale)
```

Минимальная сторона ограничена единицей. Aspect ratio сохраняется с точностью округления.

Примеры:

```text
4096×4096, cap 2048 -> 2048×2048
4096×2048, cap 1024 -> 1024×512
2048×4096, cap 1024 -> 512×1024
```

## 9. Оценка footprint

Top-level block-compressed texture:

```text
DXT1/ATI1N: ceil(w/4) × ceil(h/4) × 8 bytes
DXT3/DXT5/ATI2N: ceil(w/4) × ceil(h/4) × 16 bytes
```

Для uncompressed format используется `width × height × bytes_per_pixel`.

Mip-chain estimate складывает уровни до `mip_count` либо до 1×1. Для multi-frame результат умножается на frames, хотя production policy обрабатывает только single-frame VTF.

Это оценка texture data, а не точный GPU driver allocation.

## 10. Конвертация

Pipeline одной VTF:

```text
GMA entry
  -> source/texture.vtf
  -> VTFCmd export TGA
  -> Mitchell resize + BOX mip filter
  -> same-format VTF encode
  -> restore original flags
  -> parse output header
  -> decode output VTF back to TGA
  -> quality gate
  -> result.vtf
```

VTFCmd ограничен timeout 180 секунд на subprocess. Ошибка одной texture переводит source в `partial`, но не повреждает исходник.

## 11. Quality gate

Проверяются:

- target dimensions;
- VTF major/minor version;
- high format;
- полный flags field;
- single frame и существующий mip level;
- успешный VTFLib decode;
- сохранение alpha bits;
- наличие transparency, если она была;
- alpha coverage drift не больше 0.20;
- отсутствие collapse контрастного input в почти сплошной output.

После этого считаются диагностические sampled PSNR, global SSIM и alpha MAE.

## 12. Conflict resolution

Перед deployment проверяются:

- дубликаты пути среди sources текущего плана;
- другие owners в постоянном `source_paths` index.

Конфликт не пропускается автоматически. Для каждого owner проверяются:

- размер entry и GMA CRC;
- полный SHA-256 содержимого VTF;
- решение policy, target dimensions, mipmap policy, формат, flags и версия VTF.

Если всё совпадает, создаётся один общий override с несколькими owners. Если содержимое или решение различается, VTF безопасно пропускается. Load-order guessing не используется.

При обновлении со старой схемы SQLite выполняется одноразовая точечная миграция только sources с повторяющимися material paths. Версия миграции хранится в `app_metadata`, поэтому неизменённые конфликтные sources не переобрабатываются на каждом запуске.

## 13. Atomic deployment

Archive path преобразуется в relative path внутри materials root. Перед записью:

- unmanaged existing target блокирует операцию;
- managed target должен принадлежать тому же source либо доказанной группе совместимых owners;
- его текущий hash должен совпасть с предыдущим recorded output hash.

Новый файл сначала копируется в `<target>.gvo-part`, flush/fsync выполняется до atomic replace. После этого SQLite получает source hash, output hash, размер и metadata.

## 14. Удаление устаревших результатов

После обработки source строится `desired_paths`. Ранее managed файл, которого больше нет в плане, освобождает ownership этого source. Общий override удаляется через hash-safe `remove_managed_file` только после ухода последнего owner.

Если addon исчез полностью, unfiltered optimize pass аналогично убирает его verified overrides и только затем source record.

## 15. Incremental automation

Source считается неизменённым, когда совпадают:

- fingerprint;
- profile name;
- status `complete`.

Только в этом случае он не reparsed/reconverted. Новый GMA должен пройти stable-age window. Во время игры monitor выполняет только GPU telemetry; после закрытия вызывает incremental optimize.
