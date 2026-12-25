# Передача контекста: Round Cam Fix (Vivo) — кружки на Vivo X300

Документ для вставки в новый чат. Всё ниже — проверенные факты из репозитория
`Lm1111z/vivotgcamfixtry1` и из журналов выпусков 3.4–3.13, присланных с телефона. Дата: 2026-12-25.
Текущий релиз: **3.14** (main = `9c65acf`).

---

## 1. Задача

Результат работы — один файл: плагин `round_cam_vivo.plugin` для exteraGram / AyuGram (движок плагинов,
клиент ≥ 13.1.1), который правит съёмку **кружков** в режиме **Camera X** на **Vivo X300 (V2509A,
Android 17)**.

Цель по состоянию на сейчас:

1. Стабилизация на тылу — **сделано и подтверждено пользователем** (кадр не дрожит).
2. Кружок на 3× должен быть с настоящего перископа, а не с кропа основного сенсора — **не сделано**,
   борьба идёт здесь.
3. Не ломать: стабилизацию, кнопки 0,7 / 1 / 3, фронталку, стабильность приложения (без крашей и без
   ухода в безопасный режим).

### Критерии приёмки, которые обязательны для каждого выпуска

- Единственные действия пользователя: **обновить плагин, снять два кружка, прислать ролики и журнал**.
  **Никогда** не требовать захода в экран настроек плагина — он на этом телефоне не открывается уже
  пять выпусков подряд.
- Журнал не имеет права утверждать то, чего код не делал. Если механизм нельзя проверить на
  устройстве — так и пишется в строке журнала.
- Версия только растёт (в 3.7 был краш в safe mode — понижать/переиспользовать номера нельзя).
  Один и тот же файл нельзя публиковать под другим номером, если кто-то мог его установить.

---

## 2. Железо и окружение (факты из журналов)

| | |
| --- | --- |
| Телефон | Vivo X300, модель `V2509A`, Android 17 |
| Приложение | exteraGram `13.1.1 (72379)`, режим камеры **CAMERA_X** |
| Плагин | 14 хуков из 14 ставятся (`hooks 14 of 14`) |
| Камеры, доступные приложению | `camera ids: 0, 1 (2 total)` — 0 = тыл (логическая), 1 = фронт |

### Тыловая логическая камера (id 0)

```
camera 0: back, focal=6.25mm, aperture=f/1.68, zoom=0.67-10.0x, max_digital=10x, ois=on,
physical=2,3,4, phys_keys=0, caps=…,logical_multi_camera,…, logical=yes, concurrent=?,
streams=54, max=4096x3072@30fps, sizes=4096x3072, 4080x3072…
```

### Суб-модули (через `manager.getCameraCharacteristics(pid)`)

| Модуль | Что это | Фокусное | Эквивалент | Отн. угол | OIS | Потоки | Макс. размер |
| --- | --- | --- | --- | --- | --- | --- | --- |
| cam 2 | основной | 6.25 мм | ≈24 мм | 1.00× | on | 52 | 4080x3072@30 |
| cam 3 | **перископ** | 13.3 мм | ≈70 мм | 2.97× | on | 36 | **4096x3072@30** |
| cam 4 | ширик | 2.32 мм | ≈15 мм | 0.65× | – | 36 | 4080x3060@30 |

- `phys_keys=0` — HAL **не объявляет** ключей запроса для отдельных физических камер.
- Размеры, которые умеет **только** cam 3: **4096×3072** и **4096×2304**; остальные модули
  останавливаются на 4080×3072. Оба размера **есть в списке логической камеры** — то есть стороннее
  приложение их списокит.
- Фронталка (id 1): 3.09 мм, f/2, zoom 1.00–4.0×, OIS нет, `physical=none (count=0)`,
  streams=46, max=4096x3060@30fps.

---

## 3. Что доказано (и чем именно)

1. **Подъём кратности доходит до сессии** — трижды: 401 → 296 → 50 поднятых запросов на 3.33×
   (`the plugin lifted N requests to 3.33x`, `the session was told 0.75x to 10.00x`).
2. **Крат НЕ выбирает перископ на этой сборке.** Журнал 3.12 и 3.13:
   `lens map: module 2: 0.71-10.00x, module 4: 0.67-1.00x — module 3 (the periscope) never streamed,
   although the camera was told up to 10.00x`. ширик и основной переключаются кратом, перископ — нет.
3. **id модуля приходит в результатах съёмки** — читать можно, механизм работает:
   `lens: the HAL streams module 2 at 1.00x`, `module 4 at 0.69x`, `module 2 at 2.08x`;
   `lens: the first result naming module 2 carries 196 tags; of interest: zoomRatio, focalLength,
   activePhysicalId, activePhysicalSensorCropRegion, cropRegion, focalLengthIn35mm`.
   С фронталки приходит 193 тега и **без** `activePhysicalId` (логической камеры там нет) — поэтому
   перечень тегов снимается дважды.
4. **Кроп читается** и подтверждает кроп-природу 3×: `lens: the frame at 1.00x is cropped to
   4080x3072 — the widest crop of this session, so the sensor area is used whole`.
5. **Стабилизация сделана правильно**: плагин пишет в захват-запрос
   `LENS_OPTICAL_STABILIZATION_MODE=ON` и `CONTROL_VIDEO_STABILIZATION_MODE=OFF` (как Camera2-путь
   самого приложения). В журнале: `stabilization: the keys went into 153 capture requests while the
   camera was open`. Пользователь подтвердил: перестало дрожать.
6. **Размер потока — единственный живой рычаг выбора cam 3** (см. пункт 2 таблицы выше). Подтверждён
   журналом 3.13 строкой `size lever: …`.
7. **API прикрепления потока к модулю в этой сборке нет**:
   `physical-camera APIs: CameraSelector.Builder: no physical-camera method; …; OutputConfiguration:
   getPhysicalCameraId, isForPhysicalCamera, setPhysicalCameraId; CaptureRequest.Builder:
   getPhysicalCameraKey, setPhysicalCameraKey`. CameraSelector-путь CameraX (появился в 1.4) тут
   недоступен, плюс по отзывам разработчиков он при привязке одной камеры всё равно не работал.
8. **Приложение ничего не знает про линзы**: в установленной сборке 13.1.1 нет ни `CameraActiveLens`,
   ни `CameraLensSwitcher` (в исходниках 13.2.2 они есть). Спросить у приложения, каким модулем оно
   стримит, негде — только читать `CaptureResult` самому.
9. **Плагин не падает**: 3.11 → 3.14 без крашей, журнал доживает до `camera closed`.

---

## 4. Мёртвые пути — туда не ходить

| Попытка | Итог |
| --- | --- |
| Хук на `android.hardware.camera2.CaptureRequest$Builder` | **Категорически нет**: в 3.7 это роняло exteraGram в безопасный режим (требовался перезапуск). Правки зума живёт на методе приложения `CameraXSession.setZoomRatio` |
| Экран настроек плагина | Не открывается на этом телефоне; всё важное включено кодом, страховки — программные (`probe_live`, автозакрытие `tele_stream`) |
| `getActivePhysicalId()` | Нет в публичном `CameraCharacteristics` |
| `Camera2Interop` | В сборке отсутствует (`the Camera2Interop option route is unavailable`) |
| Прикрепление потока к модулю (`phys_keys`, `OutputConfiguration`, `CameraSelector.setPhysicalCameraId`) | Недоступно приложению (см. п. 7 выше); по AOSP физические потоки — только bayer/monochrome, а кружок пишется YUV |
| Открыть cam 3 напрямую (`openCamera("3")`) | id нет в `getCameraIdList()`; даже если откроется — плагин не может отдать этот поток записи приложения |
| Подъём кратности как способ включить телевик | Опровергнуто двумя журналами; с 3.13 `tele_lift` **выключен по умолчанию** (он кропал тот же сенсор сильнее и молча менял кадр 3×) |
| `requests` к raw.githubusercontent из песочницы | `ssl.SSLZeroReturnError` — проверять опубликованное через `gh api …/contents/<path>?ref=main` |

---

## 5. Текущее состояние: что делает 3.14

Новая ставка — **направить поток на перископ размером кадра** (ветка 4.1).

- **`tele_stream` (включён по умолчанию).** Метод `tele_preview_size()` ставит первым в списке,
  который возвращает `CameraXSession.sortRoundPreviewSizes(sizes, aspect, sixtyFpsSizes)`, тот размер,
  который **уже есть в списке приложения** и который умеет только cam 3. Тот же путь, которым работает
  хак 1280×720 для Pixel 11 Pro — новых хуков не добавлялось.
- **Ворота:** только тыловая камера, не бесшовная сессия, и только когда приложение уже в коридоре
  телевика (`zoom_last_ask ≥ tele_ratio * TELE_BAND`, то есть ≥ 2.73×). На 1× и на фронталке список не
  трогается.
- **Самозакрытие:** `TELE_STREAM_TRIES = 3` сессии, где перископный размер был поставлен, а
  `lens map` так и не назвал cam 3 → `set_setting("tele_stream", False)` и строка
  `frame size: the size lever is closed`.
- **Новые замеры в журнале:** `vendor keys (camera 0): request | result | static` — всё, что HAL
  отдаёт вне пространства имён `android.` (там производитель держит приватные переключатели линз);
  `lens: N of them are outside the android namespace: …` по тегам результата;
  `preview rebuild: the app rebuilt the round preview use case (#N) while the zoom was at X.XXx`
  (до трёх раз) — по этим строкам видно, существует ли вообще момент, когда размер можно поменять.
- **Исправлены врающие строки:** `module none` больше не считается модулем в `lens map`
  (+ отдельная строка-пояснение), а `zoom summary` больше не утверждает «модуль переключился, просто
  поток мал».

### Что должен показать следующий журнал (три вопроса)

1. Появилась ли строка `frame size: the app's preview list starts with … — the plugin moves
   4096x2304 to the front …`? Если нет, а `preview rebuild` есть только с `1.00x` — приложение не
   пересобирает превью на теле, и рычаг размера надо ставить в другом месте (например,
   `Preview.Builder.setResolutionSelector` — его наличие плагин теперь печатает).
2. Если строка есть — появился ли `lens map`-модуль 3? Если нет, `size lever` закрыт, и остаётся
   смотреть приватные ключи (`vendor keys`).
3. Есть ли вообще `vendor keys … private: com.vivo.…`. Пусто → четвёртая ветка закрыта без попытки.

### Что просить у пользователя (ровно это, три шага)

1. Обновить плагин: Настройки exteraGram → Плагины → **Round Cam Fix (Vivo)** → обновить, должно
   стать **3.14**.
2. Снять кружок **3× на далёкий объект** (3–5 м и дальше, при дневном свете) и кружок **3× вблизи**
   (предмет с 30–50 см). Это не формальность: у перископа МДФ около метра, и HAL вправе сознательно
   остаться на основном сенсоре на близком или тёмном сюжете. Если на дальнем объекте появится
   `the HAL streams module 3` — значит телевик «не включался» из-за сюжета, а не из-за плагина.
3. Прислать оба ролика и журнал: меню (три полоски) → **«Round Cam Fix: журнал и камеры»**.

---

## 6. Устройство плагина (чтобы не искать заново)

### Константы (`round_cam_vivo.plugin`)

```
SESSION   = com.exteragram.messenger.camera.CameraXSession
ROUND_VIEW= org.telegram.ui.Components.InstantCameraView
CONFIG    = com.exteragram.messenger.ExteraConfig
LENS_STOPS= com.exteragram.messenger.camera.CameraLensStops
PYOBJECT  = com.chaquo.python.PyObject
PREVIEW_BUILDER = androidx.camera.core.Preview$Builder
CAMERA_DEVICE   = android.hardware.camera2.CameraDevice
CAPTURE_SESSION = android.hardware.camera2.CameraCaptureSession
STAB_RECHECK = 0.5 сек · ZOOM_LOG_MAX = 26 строк · PROBE_CRASH_WINDOW = 180 сек
LIFT_LADDER = (1.12, 1.25, 1.45, 1.70, 2.00) · LIFT_PATIENCE = 60 кадров
TELE_BAND = 0.92 · TELE_STREAM_TRIES = 3 · UW_PREVIEW = (1280, 720)
```

### 14 хуков

| Класс | Метод | Зачем |
| --- | --- | --- |
| CameraXSession | `rebindCamera` | привязка/номер открытия, `bind_start` / `bind_end` |
| ExteraConfig | `getExtendedFramesPerSecond` | подпись «60 FPS off / 30 FPS» |
| ExteraConfig | `getCameraStabilization` | что выбрано в настройках приложения |
| CameraXSession | `isRoundDualAvailable` | бесшовное переключение |
| CameraXSession | `buildPreview` | запомнить CameraSelector + **`preview rebuild:`** |
| Preview$Builder | `build` | запись ключей стабилизации в запрос |
| Preview$Builder | `setPreviewStabilizationEnabled` | не мешать CameraX |
| InstantCameraView | `resolveEncoderFrameRate` | частота энкодера кружка |
| CameraXSession | `sortRoundPreviewSizes` | **`frame size:` (3.14) и хак 1280×720** |
| CameraLensStops | `opticalZoomRatios` | подписи кнопок 0,7 / 1 / 3 |
| CameraDevice | `createCaptureRequest` | горячий путь (бюджетный) |
| CameraCaptureSession | `setRepeatingRequest` | что реально ушло в сессию |
| CameraXSession | `setZoomRatio` | измерение зума и подъём (`tele_lift`) |
| PyObject | `sweepNative` | отложенная чистка нативных ссылок |

### Тумблеры (15) и дефолты

`front_no_60` T · `front_no_stab` F · `force_stab` T · `ois` T · `front_stab_keys` F ·
`tele_stop` F · **`tele_lift` F (с 3.13)** · **`tele_stream` T (с 3.14)** · `result_probe` T (с 3.11) ·
`rear_no_60` F · `stab_over_dual` T · `uw_720p` F · `dual_force` F · `watchdog` T · `defer_sweep` T.
Плюс служебный `probe_live` (метка времени: прошлый запуск оставил камеру открытой → в этом запуске
подписка на результаты не ставится).

### Ключевые методы

`camera_report()` — всё, что пишется в журнал при старте (подпись зум-стопов, `cam 2/3/4:`,
`zoom verdict:`, `module readout:`, `physical-camera APIs:`, `size lever:`, `note: since 3.14 …`,
`vendor keys (camera 0): …`);
`probe_physical_support()` / `probe_vendor_keys()` / `size_lever_note()` — только рефлекция, ничего не
вызывается в камере;
`observe_capture_result(result, request)` — крат из **запроса**, модуль и кроп из **результата**,
расхождение печатается строкой `lens: the request says …x but the result reports …x`;
`tele_preview_size()` — постановка перископного размера; `lens_map_summary()` — карта модулей и
подсчёт отказов рычага; `refresh_reach()` — состояние `tele_lift` и его объяснение;
`zoom_summary()`, `arm_lens_probe()`, `inject_stabilization()`, `new_instance()`, `find_method()`,
`static_field()`, `java_items()`, `jnum()`, `one_line()`, `log_once()`.

---

## 7. Глоссарий строк журнала (как читать новый лог)

| Строка | Смысл |
| --- | --- |
| `hooks 14 of 14` | все перехваты встали |
| `settings: … telephoto lift off, periscope size lever on` | состояние двух главных тумблеров видно в журнале |
| `cam 3: via=manager, focal=13.3mm, equiv≈70mm, ratio=2.97x, ois=on, streams=36, max=4096x3072@30fps` | перископ виден приложению |
| `zoom verdict: sub-cameras are visible (0→2/3/4); telephoto candidate: cam 3` | кандидат найден |
| `physical-camera APIs: …` | есть ли API прикрепления потока |
| `size lever: module 3 is the only sub-camera offering 4096x3072, 4096x2304 …` | размер как рычаг (главная находка 3.13) |
| `vendor keys (camera 0): request: N keys, private: com.vivo.…` | приватные ключи HAL — потенциальный переключатель линз |
| `lens: the plugin now watches the capture results … (callback class …, module key result, zoom key in the result result, zoom key in the request request, crop key result)` | подписка на результаты стоит, ключи правильного семейства |
| `lens: the HAL streams module N at X.XXx` | каким модулем отвечают |
| `lens: the frame at X.XXx is cropped to WxH …` | независимый от id признак (кроп) |
| `lens: the request says 3.33x but the result reports 2.08x` | HAL применил другой крат, чем сообщали сессии |
| `frame size: the app's preview list starts with … — the plugin moves 4096x2304 to the front` | рычаг размера сработал |
| `frame size: no size that only the periscope can serve survived the app's own filter` | приложение само отфильтровало перископные размеры |
| `frame size: the preview was bound at 4096x2304 and the HAL still answered module 2 (1 of 3 …)` | отказ рычага размера |
| `frame size: the size lever is closed` | ветка закрыта программно, `tele_stream` выключен сам |
| `preview rebuild: the app rebuilt the round preview use case (#2) while the zoom was at 2.96x` | момент, когда размер вообще можно менять |
| `lens map: … module 3 (the periscope) never streamed, although the camera was told up to 10.00x` | ответ 4.0 по крату |
| `lens: no capture result reached the plugin while the camera was open …` | журнал слепой (подписка не работала) |
| `zoom summary: the app asked for N different values …, the plugin lifted M requests to X.XXx` | объём вмешательства |
| `stabilization: the keys went into N capture requests while the camera was open` | стабилизация реально писала ключи |
| `previous run left an open camera behind` | сработала страховка `probe_live` |

---

## 8. Хроника выпусков (кратко)

| Версия | Что дала | Что из неё следует |
| --- | --- | --- |
| 2.0–2.5 | Стабилизация, watchdog, частота энкодера | стабилизация ключами запроса работает (стабильно с 3.0) |
| 3.0 | Проверено на устройстве: не дрожит | база готова |
| 3.1–3.3 | подпись зум-стопов, `camera_shape` | **вывод 3.3 «перископ недоступен» отозван** — был ошибкой чтения коллекции |
| 3.4–3.5 | характеристики суб-модулей, `equiv≈`, `ratio=` | телевик = cam 3, 70 мм, 2.97× |
| 3.6 | измерен зум по кнопке 3× | приложение просит **2.96×** при пороге 2.97× |
| 3.7 | хук на `CaptureRequest$Builder` | **краш в safe mode** — путь запрещён навсегда |
| 3.8 | перенос правки зума на методы приложения | подъём живой, 401 запрос |
| 3.9–3.10 | подъём включён по умолчанию, коридор 2.73…3.12×, пункт меню вместо тумблера | запрос доходит, модуль не меняется |
| 3.11 | диагностика включена кодом, `LIFT_LADDER`, страховка `probe_live` | четыре журнала были слепыми из-за недоступных настроек |
| 3.12 | ключи разобраны по семействам, `probe_key_names`, кроп, `lens_blind_note` | readout заработал; HAL отвечал module 2 / module 4, перископа нет |
| 3.13 | `tele_lift` выключен по умолчанию, крат из запроса, теги и на тылу, `probe_physical_support`, `size_lever_note`, честная `lens map` | закрыт вопрос 4.0 по крату; найден рычаг размера |
| **3.14** | **`tele_stream`**: перископный размер в список превью (только в коридоре телевика, самозакрытие после 3 отказов), `vendor keys`, `preview rebuild`, исправлены врающие строки | идёт проверка ветки 4.1 |

---

## 9. Инфраструктура и регламент

### Файлы

| Файл | Роль |
| --- | --- |
| `round_cam_vivo.plugin` | deliverable (3.14: 196123 B, sha256 `954067def73765da0443…`) |
| `README.md` | что нового по версиям + «что делать на телефоне (3.14) — три шага» + таблица строк журнала |
| `CHANGELOG.md` | секции `## 3.14 …`, `## 3.13 …`, … |
| `docs.md` | разбор механизмов и выводов по каждому выпуску |
| `extera-plugins.json` | индекс, генерируется `tools/build_index.py` (у плагина нет поля `url`) |
| `tests/smoke_test.py` | ~1500 строк, стабит SDK и прогоняет все чистые пути (включая `tele_preview_size`, `probe_vendor_keys`, `lens_map_summary`) |
| `tools/sharpness.py` | офлайн-оценка резкости роликов — **ещё ни разу не запускался на реальном клипе** |

### Гейты перед каждым выпуском

```bash
export PATH="/usr/local/bin:$PATH"            # ruff ставится: pip install --break-system-packages -q ruff
python3 -m py_compile round_cam_vivo.plugin
ruff check --select E,F,W --line-length 130 --target-version py311 \
    round_cam_vivo.plugin tests/smoke_test.py tools/
python3 tests/smoke_test.py                   # → "smoke test: OK"
python3 -c "…re.findall CJK…"                 # иероглифы запрещены (были просачивания в текст)
rm -f .tools_*.py                             # скрипты правок не коммитить
python3 tools/build_index.py                  # пересобрать extera-plugins.json
git add -A && git commit && git push origin <текущая ветка arena/…>
gh pr create --base main --head <ветка> … && gh pr merge --merge
gh pr view <N> --json number,state,mergedAt   # gh pr merge молча ничего не печатает
# проверить опубликованное:
gh api "repos/Lm1111z/vivotgcamfixtry1/contents/round_cam_vivo.plugin?ref=main" --jq '.sha'
git hash-object round_cam_vivo.plugin         # должны совпасть
```

### Правила правки этого файла

- Редактировать кириллический текст **только** скриптом с `assert s.count(old) == 1` (обычный
  edit_file уже подводил на многострочных якорях). Якоряcopy-paste'ить из файла: переносы строк
  в длинных `tr("RU", "EN")` не совпадают с тем, что кажется по памяти.
- Docstring, вставляемый через конкатенацию, требует явного отступа в 8 пробелов — иначе
  `IndentationError`/`invalid character '—'`.
- Ветку не переименовывать и не создавать другие; работа только на текущей ветке сессии.

---

## 10. Открытые вопросы

1. **Пересобирает ли приложение превью, когда зум уже на 3×?** Без этого рычаг размера в текущем
   пути мёртв (ответ даст `preview rebuild:`).
2. **Даёт ли перископный поток cam 3?** Главный вопрос 4.1.
3. **Есть ли приватные ключи/теги Vivo вне `android.`?** Ответит `vendor keys`.
4. **Не включается ли телевик просто из-за близкого/тёмного сюжета** (МДФ перископа, политика HAL по
   освещённости)? Ответит пара роликов «вдалеке / вблизи».
5. **Обновление exteraGram до 13.2.2** — там есть `CameraLensSwitcher`/`CameraActiveLens` и собственная
   защита линз, которая сама подталкивает зум. Не проверялось: у пользователя стоит 13.1.1.
6. **`tools/sharpness.py` ни разу не запускался** — как придут ролики, посчитать резкость 3× vs 1×
   числами, а не на глаз.

---

## 11. Как отвечать пользователю

- По-русски, коротко и по делу: что показал журнал, что изменено, три шага.
- Не предлагать ничего, кроме обновления плагина и записи двух кружков. Никаких «зайди в настройки».
- Не обещать телевик, пока `lens map` не назовёт модуль 3. Если механизм невозможно проверить на
  устройстве — прямо это писать.
- Пользователь присылает сырые журналы и короткие фразы («телевика всё нет»); реагировать на факты
  из журнала, а не на предположения.
