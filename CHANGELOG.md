# Изменения

## 3.14 — размер кадра вместо кратности: первая попытка направить поток на перископ

Журнал 3.13 закрыл вопрос «чем бы ещё выбрать линзу» — и ответил утвердительно:

```
size lever: module 3 is the only sub-camera offering 4096x3072, 4096x2304; the other modules top out
            at 4080x3072 — and the logical camera does list 4096x3072 / 4096x2304, so that stream
            size is the one lever left after the zoom ratio failed
physical-camera APIs: CameraSelector.Builder: no physical-camera method; …; OutputConfiguration:
            getPhysicalCameraId, isForPhysicalCamera, setPhysicalCameraId
lens map: module 2: 0.71-10.00x, module 4: 0.67-1.00x — module 3 (the periscope) never streamed,
            although the camera was told up to 10.00x
```

Крат линзу не выбирает — это факт из журнала 3.12. Но **размер потока выбирает**: 4096×3072 и
4096×2304 из всех модулей умеет только перископ, и логическая камера отдаёт эти размеры приложениям.
Значит четвёртый заход — не «попросить 3,33×», а **попросить кадр, который основной сенсор физически не
может выдать**.

- **`tele_stream` (включён по умолчанию).** Как только приложение оказывается в коридоре телевика
  (потянули на 3× и выше), плагин ставит перископный размер **первым в том самом списке размеров
  превью, который строит само приложение** (`CameraXSession.sortRoundPreviewSizes` — тот же путь, чем
  уже работает хак 1280×720 для Pixel). Берётся только размер, который в списке уже есть: CameraX не
  примет то, чего в нём нет, и вместо резкости мы получили бы неоткрывающуюся камеру.
- **На 1× и на фронталке список не трогается вообще.** Иначе кружок на 1× превратился бы в кадр с
  70 мм — то есть плагин сломал бы то, что работает.
- **Рычаг закрывается сам.** Если после трёх записей с перископным размером телефон всё равно отвечает
  основным модулем, плагин выключает `tele_stream` и пишет `frame size: the size lever is closed`.
  Никаких тумблеров для этого не нужно.
- **Приватные ключи HAL.** Новый замер `vendor keys (camera 0): request / result / static` печатает
  всё, что лежит вне пространства имён `android.` — именно там производитель прячет собственные
  переключатели линз (и ровно таким же путём плагин уже пишет стабилизацию: ключ + значение в
  захват-запрос). Если приватных ключей нет, ветка закрывается без попытки. Теги результата
  проверяются так же: `lens: N of them are outside the android namespace: …`.
- **`preview rebuild:`** — три строки о том, в какой момент приложение вообще пересобирает превью и
  какой крат в этот момент. Без них невозможно понять, сработает ли рычаг размера в этом пути или
  нужен другой момент вмешательства.
- Карта модулей больше не считает «module none» отдельным модулем (это фронталка, у неё нет
  логической камеры), а строка `zoom summary` перестала утверждать «модуль переключился, просто поток
  мал» — на ваших данных это противоречило строке ниже в том же журнале.

### Что делать на телефоне

Обновить, снять два кружка по 5–10 секунд, прислать ролики и журнал. Но в этот раз важно, **на что** снимать:

1. **Первый кружок — 3× на далёкий объект**: в окно, на улицу, на дом через дорогу (3–5 метров и
   дальше), лучше днём. Перископ — это 70 мм с минимальной дистанцией фокусировки около метра, и
   HAL вправе сознательно остаться на основном сенсоре, если объект близко или света мало: вблизи
   телевик просто не наводится. Если на дальнем объекте в журнале появится `the HAL streams module 3`,
   значит всё это время телевик не включался из-за сюжета, а не из-за плагина.
2. **Второй кружок — 3× вблизи** (предмет с 30–50 см), тем же вечером: он покажет ту же запись журнала
   на близком сюжете и отделит «HAL не даёт перископ» от «перископ не успевает сфокусироваться».
3. **Журнал** — меню (три полоски) → **«Round Cam Fix: журнал и камеры»**.


## 3.13 — журнал закрыл вопрос 4.0: крат на этой сборке линзу не выбирает

Журнал 3.12 наконец ответил на вопрос, ради которого всё затевалось. Все четыре механизма чтения
сработали: ключи разобраны, теги перечислены, id модулей приходят.

```
lens: the first result carries 193 tags; of interest: zoomRatio, focalLength, cropRegion, …
lens: the HAL streams module 2 at 1.00x / module 4 at 0.69x / module 2 at 2.08x
lens map: module 2: 0.76-10.00x, module 4: 0.67-1.68x
```

**Перископа (cam 3) в этой карте нет ни при одном крате** — хотя сессии сообщали вплоть до 10×, а
плагин поднял 50 запросов до 3,33×. Значит на этой сборке запрашиваемый крат **не выбирает линзу**:
HAL сам решает, где ширик (до 1,68×), а где основной сенсор, который дотягивает до 10× просто
кропом. Вопрос 4.0 закрыт отрицательно.

- **Подъём кратности выключен по умолчанию.** Он не включал телевик, но режет тот же сенсор сильнее и
  молча меняет кадр по кнопке 3× (коридор 2,73…3,12× подменяется на 3,33×). Тумблер остался — им
  можно проверить другую сборку Vivo или другой телефон; на этом телефоне он только вредит.
- **Лестница считалась не тем числом.** В 3.12 она шагалa по крату из *результата* — а там HAL писал
  своё (2,08× там, где в сессию ушло 3,33×), поэтому счётчик «ступень не взята» никогда не доходил до
  60. Теперь крат берётся из **запроса**, а расхождение двух значений печатается отдельной строкой:
  `lens: the request says 3.33x but the result reports 2.08x`.
- **Теги результата перечисляются дважды**: на первом ответе камеры и на первом ответе, где HAL назвал
  модуль. Прошлый перечень снимался с фронталки, а она не логическая — по ней нельзя было отличить
  «тега нет» от «мы смотрели не ту камеру».
- **Две новые строки в журнале закрывают ветку 4.1 до попытки на телефоне:**
  `physical-camera APIs:` — есть ли в этой сборке вообще метод, направляющий поток на физическую
  камеру (только рефлексия по готовым классам, ничего не вызывается и не хукается), и
  `size lever:` — есть ли у перископа размер, которого нет у соседей, и списокит ли его логическая
  камера. Если «нет» — рычага нет, и тему можно закрывать честно.
- Строка о включённом подъёме наконец говорит настоящий коридор: раньше она обещала «от 2,73× до
  3,33×», хотя выше 3,12× плагин не вмешивается.

### Что делать на телефоне

Как всегда: обновить, снять кружок на **3×**, потом на **1×**, прислать два ролика и журнал. Ничего
включать не нужно. Теперь эти два ролика — честный эталон родного поведения (подъём выключен), и по
ним я в первый раз посчитаю резкость сам, без глаз.


## 3.12 — журнал 3.11 поймал нашу собственную ошибку: ключи CaptureRequest и CaptureResult не взаимозаменяемы

Впервые за четыре релиза readout запустился — и через 228 мс сам себя выключил:

```
lens: the plugin now watches the capture results … (callback class
      androidx.camera.camera2.pipe.creation.Camera2CaptureSequence)
lens: the results do not carry the sub-camera id (Cannot convert CaptureRequest$Key object to
      android.hardware.camera2.CaptureResult$Key) - the readout is off
```

Причина — в 3.11: `self.key_ratio = static_field(CAPTURE_REQUEST, "CONTROL_ZOOM_RATIO")` уходил в
`result.get()`. Два чтения стояли в одном `try`, поэтому отказ крата убил и чтение id модуля —
ровно тот ответ, ради которого всё затевалось. Лестница (`lift_step_up`) за 10-секундную запись не
шагнула ни разу: 12 поднятых запросов, все на 3,33×.

- **`key_family(key)`** — `"request"` / `"result"` / `"unknown"` по фактическому классу ключа.
- **`result_key(field, tag, value_class)`** — сначала константа `CaptureResult`, если её нет или она
  чужого семейства — сборка `CaptureResult$Key(tag, type)` самим (`Key(String, Class)` публичный).
- **Крат читается из `CaptureRequest`** (`param.args[1]` в том же `onCaptureCompleted`), модуль — из
  `CaptureResult`. Каждое чтение в своём `try/except`: нечитаемый крат больше не глушает readout,
  а нечитаемый кроп не влияет ни на что.
- **`probe_key_names()`** — один раз на подпись печатает число тегов результата и все интересующие
  (`activePhysicalId`, `zoomRatio`, `cropRegion`, `focalLength`). Разделяет «виноват ключ» и
  «HAL не отчитывается».
- **`observe_crop()`** — второй независимый признак: `the frame at 3.33x is cropped to 1365x1024,
  11% of the widest crop in this session`. Полный кроп = сенсор используется целиком.
- **`lens_blind_note()`** — в конце записки одна из двух честных строк: результатов не было вовсе,
  или они были, но модуль не назван (тогда лестницу кратом не двигать, и остаётся поток).
- Счётчики `lens_seen` / `lens_named`, ключ `key_ask`, состояние `key_crop`/`crop_*` сбрасываются в
  `clear_state()`. Версия 3.12; хуков по-прежнему 14, Camera2 и фронталка не тронуты.

## 3.11 — диагностика включена по умолчанию, подъём стал лесенкой

Журнал 3.10: `the plugin lifted 296 requests to 3.33x`, `the camera is told 3.33x`, ключи
стабилизации в 1646 запросах, `camera closed`, падений нет — и **ноль строк `lens:`**. Механизм
подъёма подтверждён во второй раз, ответа «переключился ли HAL» нет снова, и нет его по одной
причине: он висел на тумблере, до которого с телефона не добраться.

- **`result_probe` теперь `default=True`.** Требование «не больше двух тапов» перевешивает
  осторожность: четыре журнала без данных — это четыре потерянных релиза.
- **Страховка перенесена с тумблера на состояние.** Метка `probe_live` пишется при постановке
  подписки и снимается, когда камера закрылась сама. Если прошлый запуск оставил её открытой
  (`PROBE_CRASH_WINDOW = 180с`), `on_plugin_load` ставит `probe_blocked` и подписку не ставит
  совсем; тап по меню разблокирует.
- **`LIFT_LADDER = (1.12, 1.25, 1.45, 1.70, 2.00)`** вместо константы `TELE_LIFT`: цель подъёма —
  ступень, а не число. `lift_target()` = `tele_ratio × ступень` = 3,33 / 3,71 / 4,31 / 5,05 / 5,94×
  при `tele_ratio = 2,97`.
- **`lift_step_up()`**: после `LIFT_PATIENCE = 60` результатов съёмки подряд на чужом модуле (при
  том что в сессию ушёл именно наш крат) ступень поднимается. `lens: the HAL streams module 3 …`
  замораживает лесенку (`lift_locked`), конец лесенки пишет `the requested ratio is not what picks
  the lens here, the remaining lever is the stream size` (`lift_maxed`).
- **Коридор подъёма больше не растёт вместе со ступенью.** Верх — `tele_ratio × 1,05` (3,12×), а не
  сама цель: иначе на ступени 5,94× плагин затягивал бы в неё и осознанный щипок пользователя в 4×.
- **Атрибуция по посланному значению (`lift_sent`), итог по всему пути (`lift_sent_min/max`).**
  Строка `the plugin lifted N requests to 3.33x, then up to 5.05x` вместо цифры, которая к концу
  записи уже неактуальна.
- Пункт меню переименован в переключатель: «Round Cam Fix: чтение модулей (вкл / выкл)»;
  `lens_probe_forced` → `lens_probe_state` (три состояния: `None` — как настройка).
- Строка `zoom verdict` / `lens:` теперь сообщает имя класса колбэка (`callback class …`), чтобы по
  одному журналу было видно, на что именно мы подписались.

## 3.10 — подъём доказан, осталось одно тап: чтение модулей из меню, коридор уже, журнал честнее

Журнал 3.9 впервые показал всю цепочку: `telephoto: the zoom is lifted to 3.33x instead of 2.54x` →
`zoom: the camera is told 3.33x, although the app asked 2.96x` → `the plugin lifted 401 requests to
3.33x`, при 1693 запросах со ключами стабилизации и без падения. Механизм 4.0 работает на уровне
запроса. Не хватает одного факта: перешёл ли HAL на cam 3 — и именно его три журнала подряд не мог
дать выключенный `result_probe`.

- **Второй пункт меню: «Round Cam Fix: включить чтение модулей»** (`round_cam_vivo_probe`). Тап —
  подписка на `onCaptureCompleted` ставится на следующей записи, в журнале появляется `lens map:`.
  Повторный тап снимает подписку. Настройки плагина для этого не нужны: экран настроек человек с
  телефона не нашёл ни разу, а требование «включи тумблер в настройках» — это перекладывание своей
  работы на пользователя. Флаг живёт и в памяти (`lens_probe_forced`), и в настройке `result_probe`.
- **`TELE_BAND` 0,80 → 0,92** (коридор 2,73…3,33× вместо 2,38…3,33×). В 3.9 за 30 секунд щипка
  поднято 401 запрос: полоса захватывала 2,4×, где пользователь в телевик не целился, и каждый такой
  подъём — это скачок угла обзора. Кнопка 3× (2,96×) остаётся внутри коридора.
- **Журнал перестал врать про авторство.** Строка вида `the camera is told 2.36x, although the app
  asked 2.45x: the plugin lifted it` печаталась на любое расхождение, хотя подъём даёт только 3,33×:
  это анимация зума успевает уехать вперёд. Теперь `the plugin lifted it` — только когда значение в
  сессии равно цели подъёма; расхождения меньше 0,35× молчат; большие подписаны
  `this is not the plugin`; отсутствие просьбы приложения — `never reported a zoom request of its own`.
- **Объявление тумблера показывает коридор**: `telephoto: the lift switch is on — on the rear camera
  any request from 2.73x to 3.33x goes out as 3.33x (module 3 matches at 2.97x); the 0.7 / 1 / 3
  buttons and the front camera are untouched`. По этой строке сразу видно, широкая ли полоса.
- **`tools/sharpness.py`** — замер резкости по видео (дисперсия лапласиана по 12 равномерно взятым
  кадрам, приведённым к одной ширине) и сравнение двух файлов числом. Нужен, чтобы проверял не
  глаз пользователя, а скрипт: ролик на 3× и ролик на 1× присылаются в чат.
- Тесты: заглушки `MenuItemData`/`MenuItemType` и счётчик пунктов меню, проверка обоих пунктов,
  `toggle_lens_probe` в обе стороны, узкий коридор (`lifted_zoom(2.45) is None`), разделение
  «подъём» / «задержка анимации», needles `TELE_BAND = 0.92` и `this is not the plugin`.

## 3.9 — приложение ничего не знает про модули: подъём включён, чтение модуля переехало в результаты

Журнал 3.8 прожил полную запись кружка и закрылся сам — падение 3.7 не повторилось, стабилизация
поставила ключи в 1105 запросов. Но две его строчки означали, что я сочинил больше, чем измерил:
`hooks 14 of 15, missing: setZoom` и «the app's own lens readout is unavailable».

- **Причина не R8, а версия.** Классы `CameraLensSwitcher` и `CameraActiveLens` есть в выложенных
  исходниках 13.2.2; в установленной сборке их нет — отсюда и «не найдено», и `ClassNotFoundException`.
  Я читал не ту версию и построил на этом схему чтения модуля.
- **Мишень `CameraLensSwitcher.setZoom` снята.** Хуков снова 14, журнал печатает `hooks 14 of 14`:
  вечно отсутствующая строка только мешает читать записку. Измерение и подъём зума остались на
  `CameraXSession.setZoomRatio`, где они и работали (456 различных значений за запись).
- **Новый тумблер `result_probe` («Смотреть, каким модулем отвечает камера»), выключен по умолчанию.**
  Плагин сам подписывается на `onCaptureCompleted` — метод ищется у реального класса колбэка, а не по
  имени — и читает `CaptureResult.LOGICAL_MULTI_CAMERA_ACTIVE_PHYSICAL_ID`. В конце записки:
  `lens map: module 2: 0.88-3.02x, module 3: 3.04-10.00x - the HAL switches by itself, ...`,
  а если модуль за весь диапазон один — `... one module served the whole zoom range, so the requested
  ratio is not what picks the lens here`. Выключен потому, что лишняя подписка на чужой класс — это
  риск формата 3.7; включается на один диагностический ролик.
- **Подъём телевика теперь включён по умолчанию и читается из нового ключа `tele_lift`.** Два журнала
  подряд давали `telephoto lift off`, и проверка 4.0 не состоялась ни разу. Старый `tele_reach` мог
  остаться сохранённым как «выключено», поэтому дефолт живёт под новым именем. Кнопки 0,7 / 1 / 3,
  фронталка и коридор 2,38…3,33× не изменились.
- **`zoom summary` исправлена.** В 3.8 «the camera was told 6.00x» — это последнее значение щипка, а
  не плато кнопки 3×. Теперь диапазон того, что дошло до сессии (`the session was told 0.88x to
  10.00x`), а `(456 changes)` заменено на `456 different values … (12 lines printed)`: лимит строк и
  число изменений — разные вещи.
- **`zoom: the camera is told …` больше не дублирует просьбу приложения.** Если значение совпадает,
  строки нет вовсе; она появляется только когда подъём сработал:
  `zoom: the camera is told 3.33x, although the app asked 2.96x: the plugin lifted it`.
- **Записка начинается с версии приложения** (`app 13.1.1 (72379)`): без неё спор журнала с
  исходниками снова превращается в гадание.
- Тесты: 14 хуков вместо 15, отсутствие `CameraActiveLens`-чтения, карта модулей из подставных
  результатов съёмки, дефолт `tele_lift`, новые формулировки `zoom summary`.

## 3.8 — исправление краша: зум правится в классах приложения, а не в CaptureRequest$Builder

3.7 роняла exteraGram в безопасный режим. Журнал обрывался сразу после `hooks 14 of 14` и
`menu item added`, при `telephoto lift off` — значит умирал не подъём зума, а сам хук на
framework-класс `android.hardware.camera2.CaptureRequest$Builder` (`build()`). Это уже второй
краш на этом классе: в 2.x нативно падал хук на `set()`.

- Хук на `CaptureRequest$Builder` удалён, запрет зафиксирован комментарием у констант.
- `SliderZoomHook` → `com.exteragram.messenger.camera.CameraLensSwitcher.setZoom(float)`:
  общий поток зума для кнопок и щипка, для любого бэкенда камеры (`lensSwitcher → sendRatioZoom
  → сессия`). `SessionZoomHook` → `CameraXSession.setZoomRatio(float)`: значение, которое
  приложение говорит CameraX. Оба — классы приложения, вызываются на изменение зума, а не на кадр.
- `zoom_gate(param, where)` читает `param.args[0]` (primitive float, упаковка не нужна), пишет
  журнал (`zoom: the app asks for 2.96x (slider)`) и заменяет аргумент на поднятое значение.
  `lifted_zoom(value)` сохранила прежний коридор: `tele_ratio·0,8 … tele_ratio·1,12` → 3,33×,
  только тыловая камера, только при включённом тумблере, NaN и не-float не ломают хук.
- `active_lens()`: приложение само читает `CaptureResult.LOGICAL_MULTI_CAMERA_ACTIVE_PHYSICAL_ID`
  и держит его в `CameraActiveLens` (статический `ConcurrentHashMap`) — плагин берёт оттуда
  значение без хуков. Строка журнала: `→ the HAL streams module 3` или
  `→ no lens readout: the app never got an active physical id`. Пустой кэш объясняет поведение
  приложения: `CameraLensSwitcher` при `activeLensIndex() = −1` считает, что всё в порядке
  (`isExpectedLens` → true), и не «пинает» HAL — его логика пинка вообще закрыта guard-ключом
  `camera_lens_guard_…` по `Build.FINGERPRINT`.
- `observe_repeating` больше не считает диапазон (это делает slider-хук), но пишет, что ушло в
  сессию: `zoom: the camera is told 3.33x (lifted by the plugin) → …`; `zoom summary` печатает
  и то, и другое: `…, the camera was told 3.33x`.
- Хуков 15 (было 14). `__description__` переписана: в ней теперь есть и про перископ, и про то,
  где правится зум.
- Смоук-тест: отсутствие `REQUEST_BUILDER` и запрет хуков на `CaptureRequest$Builder`, регистрация
  двух zoom-хуков, `zoom_gate` (поднятие args[0], None-аргумент, NaN, строка), коридор
  `lifted_zoom`, передняя камера, дедупликация рампы (7 значений → 6 строк), `active_lens()`
  с заглушками `static_call` (модуль / пустой кэш / недоступный класс), `zoom summary` с обеих точек.

## 3.7 — приложение зум просит: измерено, и добавлен тумблер «Телевик в упор»

Журнал 3.6 на V2509A (Android 17) показал рампу настоящего запроса:
`1.00x → 1.04x → 1.27x → 2.06x → 2.54x → 2.71x → 2.80x → 2.86x → 2.91x → 2.94x → 2.96x`,
при этом отчёт по модулям дал `cam 3: via=manager, focal=13.3mm, equiv≈70mm, ratio=2.97x,
ois=on` и `phys_keys=0`. Вывод: кнопка 3× **действительно** просит у камеры приближение, но
останавливается на 2,96 — на сотые доли ниже оптического отношения перископа, а прикрепить поток
к модулю напрямую нельзя (`phys_keys=0`, плюс правила AOSP: физические потоки — только
bayer/monochrome). Отсюда мыло: HAL дописывает кроп основного сенсора.

- **Хук 14: `CaptureRequest$Builder.build()`** — `ZoomReachHook`. Единственная точка, где зум
  ещё правится: `createCaptureRequest` — шаблон, `setRepeatingRequest` получает неизменяемый
  `CaptureRequest`.
- **Тумблер `tele_reach` («Телевик в упор»), по умолчанию выключен.** Для **тыловой** камеры и
  запросов в коридоре `2,38× … 3,33×` поднимает `CONTROL_ZOOM_RATIO` до
  `tele_ratio × (1 + TELE_LIFT) = 2,97 × 1,12 ≈ 3,33×`. `0,7×` и `1×` не трогает, фронталку
  не трогает (пока камера не опознана как тыловая — тоже не трогает), кнопки остаются родными.
- `boxed_float()`: значение упаковывается в `java.lang.Float` (Key<Float> не принимает
  `java.lang.Double` — тот же класс ошибки, что с `Long` в 2.4), тип пишется в журнал:
  `telephoto: the request goes out as 3.33x instead of 2.96x (module 3 matches at 2.97x; the
  request holds java.lang.Float)`.
- Отказ камеры стоит ровно одной попытки: `telephoto: the camera refused the lifted zoom (…) —
  the plugin stopped trying`, дальше зум полностью у приложения.
- `zoom_summary()` в конце записи: `zoom summary: the app asked between 1.00x and 6.02x
  (14 changes), the periscope (cam 3) matches at 2.97x — the request stayed below that point,
  so 3× was a crop of the main sensor` (в 3.6 лимит 12 строк съел и плато, и щипок до 6×).
  Дедупликация строк — по 0,1×, `ZOOM_LOG_MAX` поднят до 26.
- Убран вызов `getActivePhysicalId` (не публичный API) и наблюдение `zoom: the request asks for …`
  в шаблоне: оно всегда писало 1.00x. Вместо него — `module readout: an app cannot ask the HAL
  which sub-camera is streaming …; phys_keys=0 means a stream cannot be pinned to a module either,
  so the zoom ratio is the only lever`.
- Строка настроек журнала теперь содержит `telephoto lift off/on` — по ней видно, был ли тумблер
  включён во время съёмки.
- `cap_names()` не показывает одну возможность дважды; повтор HAL-списка виден явно:
  `(+1 repeated by the HAL)` (у Vivo номер 4 встречался два раза).
- Смоук-тест: коридор подъёма (нижняя граница, уже поднятый запрос, 1×, 4×, пустое значение),
  фронтальная камера, одна попытка после отказа, `maybe_refresh_reach` (неопознанная камера =
  не трогаем, обновление раз в `STAB_RECHECK`), три варианта `zoom_summary`, маркировка
  поднятого запроса, `boxed_float`, 14 хуков, `telephoto lift off/on` в журнале.


## 3.6 — замер настоящего зума: хук на CameraCaptureSession.setRepeatingRequest

Журнал 3.5 дал `zoom: the request asks for 1.00x` один раз и ни разу больше, хотя зум меняли
рукой. Причина: значение читалось в `createCaptureRequest` — это пустой шаблон, а CameraX пишет
`CONTROL_ZOOM_RATIO` в уже собранный запрос. Кроме того `cam 3` и `cam 4` не влезли в журнал:
`log_msg` режет строку на 280 символах.

- Новый хук (13-й): `CameraCaptureSession.setRepeatingRequest(CaptureRequest, CaptureCallback,
  Handler)` → `RepeatingRequestHook.before_hooked_method(param.args[0])`. `CameraCaptureSession`
  абстрактный, поэтому в `IMPL_CLASSES` добавлен `android.hardware.camera2.impl.CameraCaptureSessionImpl`.
- `observe_repeating(request)`: читает `CONTROL_ZOOM_RATIO` из реально уходящего запроса и
  `CameraCharacteristics.getActivePhysicalId(request)` — модуль, которым HAL на него ответит.
  Строка `zoom: the session asks for 3.00x → the HAL answers with module 3` печатается только при
  смене пары (зум, модуль), максимум `ZOOM_LOG_MAX` раз за открытие и только пока кружок открыт
  (`round_camera_open()`), чтобы не слушать чужие сессии.
- `camera_line` возвращает `(главная_строка, [строки суб-модулей])`; `physical_lines()` печатает
  каждый суб-модуль отдельной строкой, `log_msg` получил параметр `limit` (отчёт — 480).
- Поведение камеры не меняется: ключи стабилизации те же, зум плагин по-прежнему не трогает.
- Смоук-тест: регистрация 13-го хука, `CameraCaptureSessionImpl` в IMPL_CLASSES, дедупликация
  (тот же зум + тот же модуль — одна строка), переход 1× → 3× → «нет ratio», тишина при
  закрытом кружке.

## 3.5 — суб-камеры читаются правильно, телевик найден, добавлен мониторинг зума

Журнал 3.4 показал `physical=2,3,4`: три физических модуля приложение видит — вывод 3.3 был
ошибкой (см. 3.4). Но детали модулей не читались:
`cam 2: 'CameraCharacteristics' object has no attribute 'getPhysicalCameraCharacteristics'`.

- `physical_chars()`: сначала `CameraManager.getCameraCharacteristics(physicalId)` (документация
  CameraManager разрешает физические id логической мультикамеры), затем
  `CameraCharacteristics.getPhysicalCameraCharacteristics`, затем `PHYSICAL_CAMERA_SENSOR_INFO`
  (Android 14+). В журнал попадает `via=manager|chars|sensor_info`.
- `sensor_diag()` / `half_fov_tan()` / `focal_of()`: по суб-модулю считаются `equiv≈…mm` и
  `ratio=…x` (отношение тангенсов половин углов — та же математика, что в `CameraLensStops`),
  и `zoom verdict:` называет `telephoto candidate: cam N (optical …, ois …)`.
- `camera_line` принимает `sink` со списком теле-кандидатов; добавлен `phys_keys=N`
  (`getAvailablePhysicalCameraRequestKeys`).
- `cap_values()` перечисляет `REQUEST_AVAILABLE_CAPABILITIES_*` из полей `CameraMetadata`:
  в 3.4 собственный список имён дал `yuv_reprocessing` дважды и `n3`.
- `observe_zoom()`: раз в `STAB_RECHECK` читает `CONTROL_ZOOM_RATIO` из билдера и пишет
  `zoom: the request asks for N.NNx` (до `ZOOM_LOG_MAX = 12` строк за открытие камеры, дедупликация
  ±0.05). Это ответ на вопрос, просит ли приложение зум 3.0 или кропает кадр само.
- Смоук-тест: математика ratio на числах X300 (23 мм ↔ 70 мм ↔ 15 мм), дедупликация и лимит
  мониторинга зума, маркеры новых маршрутов чтения суб-камер.

## 3.4 — «physical=none» был ошибкой плагина, вывод про перископ отозван

`getPhysicalCameraIds()` отдаёт `java.util.Set`, а `java_items()` разворачивал только
Java-массивы через `java.lang.reflect.Array`: на коллекции он ловил исключение, молча возвращал
`[]`, и `camera_line` печатал `physical=none`. Ровно этот вывод в 3.3 я объявил причиной
недоступности телевика — он был неверным.

- `java_items()`: массив → `iterator()` → `toArray()`; пустой результат больше не путается с
  непровариваемой коллекцией.
- `camera_shape()` возвращает `(id, пояснение)`: `physical=2,3`, `physical=none (count=0)`,
  `physical=none (iteration failed (size=2))`, `physical=error (…)`; `lens_stops` и
  `zoom verdict:` используют те же четыре случая.
- `caps`: значения `REQUEST_AVAILABLE_CAPABILITIES_*` читаются из `CameraMetadata` на устройстве
  и печатаются именами (`logical_multi_camera`, `concurrent_camera`, …). В 3.3 `logical=yes`
  считалось от номера 18, а это тоже была догадка — нумерация констант между версиями меняется.
- `streams=…`: добавлены `@fps` самого большого размера (`getOutputMinFrameDuration`) и топ-3
  размера — данные для второго рычага качества 3× (разрешение вместо линзы).
- Описание плагина (RU/EN) и subtext `tele_stop`: ложный запрет «перископ недоступен» убран.
- Смоук-тест: `Set` через `iterator()` доходит до `camera_shape`; четыре разных диагноза;
  подписи стопов `digital crop` / `could not be read` / `telephoto module is exposed`; имена
  возможностей без Java деградируют в `n<число>`.

## 3.3 — телевик на X300 недоступен: вывод по журналу 3.2

```
camera ids: 0, 1 (2 total)
camera 0: back, focal=6.25mm, …, zoom=0.67-10.0x, max_digital=10x, ois=on, physical=none
```

Тыловая логическая камера не объявляет физических модулей, а `CameraLensStops.lensSet()` строит
кнопку телевика только при `getPhysicalCameraIds().size() >= 2`. Значит 3× в кружках — цифровой
кроп с 200 МП модуля, перископ 70 мм CameraX недоступен; правкой стопов это не лечится.

- `camera_shape(chars)` — общий хелпер: возвращает (id, ошибку), так что `physical=none` и
  `physical=error (…)` теперь разные диагнозы (в 3.2 оба выглядели как отсутствие поля).
- `lens_stops`: если суб-камер нет, стопы подписываются `0.7× (wider FOV), 1× (main),
  3× (digital crop)` + строка-объяснение; если есть — `3× (telephoto)` и список id.
- `camera_line`: `caps=<int list>`, `logical=yes/-` (18 = LOGICAL_MULTI_CAMERA),
  `concurrent=yes/-` (15 = CONCURRENT_CAMERA), `streams=N, max=WxH` из
  `SCALER_STREAM_CONFIGURATION_MAP.getOutputSizes(SurfaceTexture)`.
- Описание плагина (RU и EN) и subtext тумблера `tele_stop`: обещание телевика на Vivo убрано,
  причина описана явно.
- Смоук-тест: `lens_name(ratio, real_lens=False)` → «digital crop» / «wider FOV»; маркеры нового
  отчёта в исходнике; версия 3.3.

## 3.2 — горячий путь без Java-вызовов, отчёт о физических модулях

Журнал 3.1: `keys in capture request #116` — то есть `CameraDevice.createCaptureRequest` вызывается
**на каждый кадр** (~30/с). Стабилизация держится именно поэтому, но счётчик забивал 200-строчный
журнал, а на каждый вызов приходилось `builder.get()` + `chars.get()`.

- План стабилизации (`[(ключ, упакованный Integer)]`) считается один раз на открытие камеры и
  хранится в `stab_plan`; `NO_PLAN` — «писать нечего», чтобы не пересчитывать каждый кадр.
- Горячий путь: только `builder.set`, без проверок; раз в `STAB_RECHECK` (0,5 с) — закрылась ли
  камера и не сменилась ли линза (`stab_front`), иначе план сбрасывается.
- Журнал: одна строка при первой записи и одна при закрытии (`the keys went into N capture requests
  while the camera was open`), счётчик больше не печатается на каждый кадр.
- Отчёт о камерах: `camera ids: … (N total)`, явное `physical=none` / `physical=error (…)` вместо
  молчаливого отсутствия поля, и `physical_details()` — фокусные, диафрагма, `zoom` и OIS каждой
  физической камеры (`getPhysicalCameraCharacteristics`). Это данные, по которым решается, видит ли
  приложение перископ X300 или 3× остаётся цифровым кропом.
- Смоук-тест: 31 запрос подряд — один вопрос к Java, одна строка в журнале; `stab_summary()`
  печатает ровно одну строку; `NO_PLAN` для фронталки; проверка исходника на новые маркеры.

## 3.1 — журнал про линзы X300, живой счётчик записей

Уточнение по железу (проверено по vivo.com/en/products/x300, GSMArena, Smartprix): X300 — это
200 МП основная 23 мм (HPB, OIS), 50 МП ширик 15 мм (JN1) и 50 МП **перископ 70 мм (LYT-602, OIS,
3× оптический)**. Четвёртого модуля нет: «6×» в родной камере — кроп с перископа. Значит стопы
`0.7 / 1 / 3` из журнала — корректные, и телевик в кружках уже есть (это 3×).

- `lens_name()` + подпись в журнале: `zoom stops (camera 0, rear, min 0.67x): 0.7× (ultrawide),
  1× (main), 3× (telephoto) — the periscope is here, the app just has no fourth stop`.
- Счётчик записей ключей: в 3.0 строка `the keys went into N capture requests` печаталась в
  `bind_end`, который вызывается **до** записи ключей, — то есть никогда. Теперь `stab_sets`
  считает полностью записанные запросы и печатается сразу после записи:
  `stabilization: keys in capture request #N`.
- `__description__`: добавлено, что 3× — перископ, модуля 6× нет.
- Смоук-тест: имена линз, номер запроса в журнале, версия 3.1.

## 3.0 — релиз: стабилизация работает

2.5 подтвердила на Vivo X300, что кадр держится. Журнал с устройства:

```
stabilization: optical stabilization on written as java.lang.Integer, the request holds int
stabilization: electronic stabilization off written as java.lang.Integer, the request holds int
stabilization: optical stabilization on, electronic off (same as the app's Camera2 path)
```

- `__description__` переписана: путь — ключи захват-запроса (OIS ON + EIS OFF), не Camera2Interop.
- Новый тумблер `front_stab_keys` (по умолчанию выключен): писать ли стабилизацию и во фронтальную
  камеру. Пока выключен, фронталку ведёт CameraX — поведение совпадает с 2.5.
- `stabilization: the keys went into N capture request(s)` пишется и при N = 1.
- Формулировки журнала: строка про Camera2Interop больше не читается как отказ плагина; строка
  `stabilization path:` называет конкретные ключи.
- Смоук-тест: фронтальная камера с новым тумблером, повторная запись в каждый запрос, прекращение
  попыток после отказа, список тумблеров включает `front_stab_keys`.

## 2.5 — значения упаковываются в java.lang.Integer

Хук 2.4 подключился (`hooks 12 of 12`), но камера отвергла оба ключа:
`java.lang.Long cannot be cast to java.lang.Integer` — Python int через SDK пришёл как `Long`,
а `CaptureKey<T>` сериализует значение по его фактическому классу.

- `boxed()` переписан: пробует `Integer.valueOf`, конструктор `Integer`, рефлексию, и оставляет
  тот вариант, у которого `getClass().getName()` действительно `java.lang.Integer` (кэш способа).
- После записи значение читается обратно из билдера и попадает в журнал:
  `stabilization: <что> written as <класс>, the request holds <класс>` — видно и упаковку, и результат.
- Ключи пишутся в каждый `createCaptureRequest` этого открытия камеры (CameraX пересобирает запрос),
  с счётчиком `the keys went into N capture requests`; при отказе попытки прекращаются (`stab_fail`).
- Версия 2.5.

## 2.4 — хук createCaptureRequest доходит до реализации

В журнале 2.3: `hooks 11 of 12, missing: createCaptureRequest` — ключи ни разу не записались.
`CameraDevice` — абстрактный класс, метод в нём только объявлен; вызовы уходят в
`android.hardware.camera2.impl.CameraDeviceImpl`.

- `IMPL_CLASSES = {CAMERA_DEVICE: ("android.hardware.camera2.impl.CameraDeviceImpl",)}` и
  `find_method()` сначала смотрит в реализацию, затем в сам класс; `setAccessible` больше не
  роняет поиск.
- Регистрация хуков логирует причину отказа (`not found in …` / `was refused`), а не только список
  отсутствующих имён.
- Версия 2.4.

## 2.3 — стабилизация как в Camera2-пути приложения: оптика вместо электроники

Пользователь проверил: в Camera2-режиме приложения стабилизация идеальная. В исходниках
`Camera2Session` при доступной оптической стабилизации ставит `LENS_OPTICAL_STABILIZATION_MODE = ON`
и одновременно `CONTROL_VIDEO_STABILIZATION_MODE = OFF` — работает оптика, электронная гасится.

- **Новый хук `CameraDevice.createCaptureRequest(int)`** (`CameraDeviceHook`, 12-й): один вызов на
  сессию вместо перехвата каждого `CaptureRequest.Builder.set` (тот путь в 1.8 и 2.0 валил HAL).
  `apply_request_stabilization()` пишет в билдер `LENS_OPTICAL_STABILIZATION_MODE = ON` +
  `CONTROL_VIDEO_STABILIZATION_MODE = OFF`, один раз на открытие камеры, только тыл.
- **`StabilizationConfigHook` теперь отводит CameraX в сторону**: `getCameraStabilization()` → `false`
  на время открытия камеры кружка, поэтому CameraX не пишет `PREVIEW_STABILIZATION` и не спорит
  за ключ. В журнале — `CameraX out of the way` в строке открытия.
- `request_stab_plan()`: если OIS нет или тумблер `ois` выключен — ставится `EIS on`.
- Наблюдатель `PreviewStabilizationHook` больше не вводит в заблуждение: пишет
  `CameraX left it out on the rear camera, the plugin writes the request keys instead`.
- Журнал: `stabilization path: request keys written by the plugin, CameraX kept out of the way
  (same key set as the app's Camera2 path)`.
- Смоук-тест: без открытого кружка билдер не трогается, повторно не трогается при `stab_written`.
- Версия 2.3.

## 2.2 — энкодер не разгоняется до 60, когда тыл в 30

- `encoder_fps()`: при включённом `rear_no_60` возвращает `None` (энкодер остаётся на 30 кадрах),
  иначе в файл шли двойные кадры тыла: `recording at 30 fps: the rear camera runs at 30 as well
  (stabilization setting)`.
- Смоук-тест: проверка, что `encoder_fps()` не поднимает частоту до 60 при `rear_no_60 = true`.
- Версия 2.2.

## 2.1 — откат записи ключей в запрос камеры (вылеты), 30 FPS на тылу как новый рычаг

2.0 вылетала при переключении на тыловую камеру. Два вылета подряд (1.8 и 2.0) совпали с записью
ключей стабилизации в `CaptureRequest.Builder` — это нативный вылет в камере Vivo, из Python его
не перехватить.

- **Удалено целиком**: хук `CaptureRequest$Builder.set`, `CaptureKeyHook`, `inject_capture_keys()`,
  `put_request_key()`, `capture_stab_mode()`, `note_capture_call()`, `same_key()`, `_INJECTING`,
  `REQUEST_KEY_TRIES`, состояние `req_off` / `key_tries` / `key_written` / `capture_seen` и тумблер
  «EIS ключами запроса камеры». В журнале: `stabilization path: CameraX native only (writing camera
  request keys crashes the Vivo camera HAL, removed in 2.1)`.
- Осталась безопасная часть: `StabilizationConfigHook` (приложение просит стабилизацию родным путём
  CameraX) и `stab_over_dual` (бесшовный режим её не выключает).
- **Новый тумблер `rear_no_60`** («30 FPS на тылу ради стабилизации», по умолчанию выкл):
  `ConfigGetterHook` получил `rear_key`/`rear_label` и гасит расширенный диапазон FPS на тыловой
  камере. EIS на многих телефонах работает только до 30 кадров.
- Хуков снова 11, версия 2.1.

## 2.0 — запрос камеры собирается позже, чем заканчивается открытие

Лог 1.9: вылетов нет, но впрыска тоже — ни `ON put into the rear capture request`, ни отказа.
Причина: `inject_capture_keys()` требовал непустой `ctx`, а CameraX строит `CaptureRequest.Builder`
уже после `bindToLifecycle()`, когда контекст открытия закрыт.

- Окно впрыска: `ctx` не пуст **или** камера кружка открыта (`self.active` и не закрыта).
- `key_tries` / `key_written` переехали на плагин и сбрасываются в `bind_begin()`: лимит
  `REQUEST_KEY_TRIES` (6) теперь на одно открытие камеры целиком.
- `note_capture_call()`: одна строка `stabilization: the plugin sees the round camera's capture
  requests` — она подтверждает, что хук вообще видит запросы кружка.
- Самовыключение `req_off` опирается на `key_written`, а не на счётчик в контексте.
- Версия 2.0.

## 1.9 — узкая область впрыска ключей (после вылета в 1.8)

1.8 вылетел на фронталке. Причина — широкий перехват `CaptureRequest.Builder.set`: фронталка
не переваривает стабилизацию, дописанную в запрос.

- **Только тыл**: `inject_capture_keys()` выходит сразу, если сессия фронтальная
  (`stabilization: front camera keeps the CameraX path, no request keys`).
- **Только при сборке превью**: `if not self.ctx: return` (в записи не вмешиваемся).
- **Лимит `REQUEST_KEY_TRIES = 6`** `set`-вызовов на одно открытие камеры.
- **Самовыключение** `req_off`: если в `bind_end` камера не открылась, а ключи впрыскивались —
  путь выключается до перезагрузки плагина (`the camera did not open with the request keys`).
- **`put_request_key()`**: каждая запись ключа в отдельном `try` — отказ камеры пишется строкой
  `the rear camera refused <ключ> (...)` и не рвёт впрыск.
- **Новый тумблер `req_stab`** («EIS ключами запроса камеры», по умолчанию вкл).
- Журнал: `stabilization path: capture request keys, rear only (Camera2Interop is stripped from this build)`.
- Смоук-тест: без открытого кружка и при `req_stab = false` впрыска нет.
- Версия 1.9.

## 1.8 — стабилизация напрямую в запросе камеры

Лог 1.7: `stabilization: the app asked for it on the rear camera` — приложение просит, HAL игнорирует;
`EIS via Camera2Interop failed (ClassNotFoundException: androidx.camera.camera2.interop.Camera2Interop$Extender)`
— R8 вырезал класс из сборки exteraGram.

- **Новый хук `CaptureRequest$Builder.set(Key, value)`** (`CaptureKeyHook`, 12-й хук):
  - при вызове `set` для `CONTROL_VIDEO_STABILIZATION_MODE` значение подменяется на наше
    (`ON`, если камера его умеет, иначе `PREVIEW_STABILIZATION`) — так порядок вызовов CameraX
    больше не важен;
  - при любом другом `set` в тот же билдер добавляются `CONTROL_VIDEO_STABILIZATION_MODE` и
    `LENS_OPTICAL_STABILIZATION_MODE = ON` (по настройке `ois`);
  - защита от рекурсии `_INJECTING`, проверка `getAvailableCaptureRequestKeys()` (иначе запрос
    упал бы с `IllegalArgumentException`), работа только пока кружок открывается/открыт.
- `capture_stab_mode()` / `ois_available()` — общие проверки возможностей камеры (`apply_optical` тоже
  ими пользуется).
- `interop_available()`: класс проверяется один раз, стектрейс больше не попадает в журнал;
  в начале журнала — `stabilization path: …`.
- `one_line()`: журнал в одну строку, длинные сообщения обрезаются до 280 символов.
- Смоук-тест: проверка регистрации хука `CaptureRequest$Builder.set`.
- Версия 1.8.

## 1.7 — стабилизация против бесшовного режима

Лог 1.6 с устройства: `stabilization: seamless mode has it off, the app disables it there`, дрожь
осталась. Причина в самом приложении:
`previewBuilder.setPreviewStabilizationEnabled(!isDualMode && enablePreviewStabilization)` —
при двух открытых камерах стабилизация выключена при любых настройках.

- **`stab_over_dual`** («Стабилизация важнее бесшовности», по умолчанию **вкл**): пока `force_stab`
  включён, `DualAvailableHook` возвращает `isRoundDualAvailable()` → `false`, кружок открывает одну
  камеру, и родная `PREVIEW_STABILIZATION` включается. Журнал: `stabilization: seamless switching is
  off for the round camera (the app disables stabilization in that mode)`.
- **`PreviewStabilizationHook` стал наблюдателем**: значение, которое передало приложение, не
  подменяется (`the app asked for it on the rear camera` / `the app built the rear preview without it`).
  Форс `true` ломал цепочку откатов `bindSingleUseCases()` — при неудаче камера не открылась бы.
- `zoom stops (…, min 0.67x)` — третий аргумент `opticalZoomRatios` это **минимальный** зум, а не максимум.
- Строка настроек в журнале: `stabilization forced (CameraX native, EIS as a fallback)`.
- Смоук-тест: проверки `stab_over_dual` (хук возвращает `false`, выключается настройкой и при
  `force_stab = false`), новые тексты журнала.
- Версия 1.7.

## 1.6 — стабилизация через родной путь CameraX

Лог 1.5 с устройства: `stabilization: Camera2Interop is not available, left as is` — в сборке
exteraGram 13.1.1 класс `Camera2Interop$Extender` для плагина недоступен (R8/сборка), поэтому
инжект ключей Camera2 не работал. Заодно из отчёта о камерах видно, что **обе** камеры заявляют
`video_stab=on/preview` — то есть родная `PREVIEW_STABILIZATION` поддерживается.

- **Новый путь стабилизации — родной для CameraX:**
  - `StabilizationConfigHook`: на время открытия камеры `ExteraConfig.getCameraStabilization()`
    возвращает `true` (на фронталке с включённым «Без стабилизации» — `false`; в бесшовном режиме
    не вмешиваемся, приложение там гасит её само);
  - `PreviewStabilizationHook`: `Preview.Builder.setPreviewStabilizationEnabled(true)`, если камера
    умеет `PREVIEW_STABILIZATION`;
  - Interop (EIS `ON`) остался третьим путём, но теперь пишет в журнал настоящую ошибку:
    `stabilization: EIS via Camera2Interop failed (<тип>: <текст>)`.
- `new_instance()` понимает varargs-конструкторы (fallback через `Object[]`).
- **Исправлены константы `LENS_FACING_FRONT = 0`, `LENS_FACING_BACK = 1`** — в 1.5 было наоборот,
  поэтому в отчёте тыл подписывался как «front». Теперь линза определяется сначала по состоянию
  сессии (`CameraXSession.isFrontface`), потом по характеристикам.
- **`zoom stops (camera <id>, <front|rear>, max <N>x): 0.7×, 1×, 3×`** — в журнале видно камеру,
  линзу и максимум зума (по логу 1.5: у тыла родные стопы 0.7× / 1× / 3×, телевик на 3×).
- В бесшовном режиме стабилизация сознательно не включается (`stabilization: seamless mode has it
  off, the app disables it there`): форс в concurrent-сессии может уронить само бесшовное
  переключение. В настройках появилась строка-пояснение.
- Версия 1.6.

## 1.5 — стабилизация заработала

- **Исправлен баг 1.4: статика Camera2 не читалась.** `Class.forName(...)` (своя `java_class`)
  отдаёт `java.lang.Class` без статических полей, поэтому в журнале было
  `'Class' object has no attribute 'LENS_FACING'` и `'Class' object has no attribute 'from'`,
  а `inject_stabilization()` всегда заканчивался строкой `camera is not identified`.
  Добавлены хелперы `static_field()` (`Field.get(null)`) и `static_call()`
  (поиск метода по имени и числу аргументов + `invoke(null, …)`), на них переведены
  `LENS_FACING`, `CONTROL_VIDEO_STABILIZATION_MODE`, `LENS_OPTICAL_STABILIZATION_MODE`,
  `CONTROL_AVAILABLE_VIDEO_STABILIZATION_MODES`, `LENS_INFO_AVAILABLE_*`,
  `Camera2CameraInfo.from(...)`, `Build.MODEL`, `Build.VERSION.RELEASE`.
- `camera2_extender()` и `ArrayList` создаются через `new_instance()` (конструктор по типу или
  числу аргументов) вместо вызова объекта класса; `set_request_option()` пробует прямой вызов
  и вызов через рефлексию — обобщённый `setCaptureRequestOption(Key, T)` Chaquopy находит не всегда.
- **Родные зум-стопы пишутся в журнал**: `zoom stops (camera <id>): 1×, 2×, 3×…`
  (`lens_stops()` теперь принимает id камеры и логирует результат даже при выключенном `tele_stop`).
- **Сведения о камерах расширены**: `focal`, `aperture`, `zoom` (`CONTROL_ZOOM_RATIO_RANGE`),
  `max_digital`, `video_stab`, `ois`, `physical`, `stab_key` — по каждому id.
- В журнал добавлено `app stabilization setting: on/off` (настройка приложения).

## 1.4 — починка экрана настроек и диагностика

- **Исправлен баг 1.3: экран настроек не открывался.** Причина — `Selector(..., subtext=...)`:
  у `Selector` в SDK нет параметра `subtext`, `create_settings()` падал с `TypeError`, и вместо
  настроек не показывалось ничего (вместе с кнопкой «Скопировать журнал»). `Selector` убран совсем,
  вместо него тумблер `dual_force` «Всегда включать две камеры».
- Импорты `ui.settings` и `MenuItemData` — в `try/except`: если в сборке чего-то нет, хуки камеры
  всё равно встают.
- Каждая строка настроек собирается отдельно (`make_rows`): одна сломанная строка больше не
  убивает весь экран, а если `ui.settings` нет вообще — плагин работает без экрана.
- **Пункт меню «Round Cam Fix: журнал и камеры»** (`DRAWER_MENU`): копирует журнал и сведения о
  камерах в буфер обмена, даже если экран настроек недоступен.
- **Сведения о камерах** (`copy_camera_report`): по каждой камере — линза, фокусные расстояния,
  диапазон `CONTROL_ZOOM_RATIO_RANGE`, поддержка EIS/OIS, `physical` id, наличие ключа стабилизации.
  Нужно для правильной правки кнопки телевика.
- **Проверка типа камеры** при загрузке: `camera type: CAMERA_X` в журнале и предупреждение на
  экране, если выбран Camera 1 / Camera 2 (плагин работает только с Camera X).
- Предупреждения на экране теперь показываются только при реальной проблеме (не тот тип камеры,
  не встали обязательные хуки, нет билдера превью), а не всегда.

## 1.3 — Vivo X300 (V2509A, Android 17)

Основа — `Round Cam Fix (Pixel)` 1.2 (автор Вадим). Исходный файл был испорчен экспортом из PDF
(разорванные строковые литералы, потерянные `def java_class(...)`), код восстановлен и сверен со
структурой приложения.

Исправлено под Vivo:

- **Стабилизация.** В 1.2 на фронталке она принудительно выключалась (`getCameraStabilization() →
  false`), а на тыле не включалась, потому что CameraX требует `PREVIEW_STABILIZATION`, которого
  Vivo не заявляет. Теперь плагин сам дописывает в билдер превью CameraX ключи Camera2:
  `CONTROL_VIDEO_STABILIZATION_MODE` (`PREVIEW_STABILIZATION`, иначе `ON`) и
  `LENS_OPTICAL_STABILIZATION_MODE` (`ON`). Ключи ставятся только после проверки, что камера их
  поддерживает. Переключатели: «Включить стабилизацию принудительно», «Оптическая стабилизация (OIS)».
- **Бесшовное переключение.** `single_cam` (всегда выключено) заменён на выбор
  «Режим двух камер»: как в приложении / выключено / всегда включено. По умолчанию — как в приложении.
- **Кнопка телевика.** `tele_stop` по умолчанию выключен: используются родные зум-стопы Vivo.
- **Широкий угол 1280×720** (`uw_720p`) выключен по умолчанию — это был хак для Pixel 11 Pro.
- **«Без стабилизации» для фронталки** (`front_no_stab`) выключено по умолчанию.
- Новые хуки: `CameraXSession.buildPreview` (узнаём камеру) и `androidx.camera.core.Preview$Builder.build`
  (точка вставки стабилизации). Отсутствие любого из них не мешает остальному.
- В журнал добавлена строка с действующими настройками и записи о стабилизации
  (`stabilization: rear camera, ON, optical on` и т. п.), в строке открытия камеры — применённые правки.
- Метаданные: `__id__ = round_cam_vivo` (не конфликтует со старым `round_cam_pixel`),
  `__name__ = Round Cam Fix (Vivo)`, версия 1.3.

Сохранено без изменений: автоперезапуск камеры (watchdog), «без замираний раз в 10 секунд»
(`sweepNative`), гашение 60 FPS на фронталке, обработка отсутствующих методов, `__min_version__ 13.1.1`.

Добавлено в репозиторий: `extera-plugins.json` (индекс для менеджера плагинов),
`tools/build_index.py`, `tests/smoke_test.py`, документация.
