# Техническое описание (для разработчика)

Плагин написан под движок плагинов exteraGram / AyuGram (Python 3.11 через Chaquopy,
`BasePlugin` + Xposed-подобные `MethodHook`). Проверено по исходникам
[`exteraSquad/exteraGram`](https://github.com/exteraSquad/exteraGram):
`TMessagesProj/src/main/java/com/exteragram/messenger/camera/CameraXSession.java`,
`org/telegram/ui/Components/InstantCameraView.java`, `com/exteragram/messenger/ExteraConfig.kt`.

## Карта перехватов

| Класс | Метод | Зачем |
|---|---|---|
| `CameraXSession` | `rebindCamera()` | начало/конец открытия камеры → журнал, watchdog |
| `CameraXSession` | `buildPreview(CameraSelector, boolean, Range, boolean)` | запомнить, для какой камеры собирается превью |
| `androidx.camera.core.Preview$Builder` | `build()` | **главное:** добавить стабилизацию через `Camera2Interop.Extender` |
| `CameraXSession` | `isRoundDualAvailable(Context)` | бесшовное переключение: как в приложении / выкл / вкл |
| `ExteraConfig` | `getExtendedFramesPerSecond()` | 60 FPS на фронталке (по умолчанию гасим) |
| `ExteraConfig` | `getCameraStabilization()` | тумблер «Без стабилизации» для фронталки |
| `InstantCameraView` | `resolveEncoderFrameRate()` | частота записи кружка |
| `CameraXSession` | `sortRoundPreviewSizes(List, Size, Set)` | хак 1280×720 для ширика (выключен) |
| `CameraLensStops` | `opticalZoomRatios(Context, String, float)` | переписывание зум-стопов под Pixel (выключено; в новых сборках метода нет) |
| `com.chaquo.python.PyObject` | `sweepNative()` | не давать уборке памяти плагинов замирать при записи |

Отсутствующие в конкретной сборке методы просто пропускаются (`find_method` → `None`),
плагин не падает; `OPTIONAL` скрывает выключатель, который без этого метода не работает.

## Стабилизация: три пути, по порядку

1. **Родной CameraX (основной).** `ExteraConfig.getCameraStabilization()` → `true` на время
   `rebindCamera`, плюс форс `Preview.Builder.setPreviewStabilizationEnabled(true)`.
   Приложение считает `stabilizationEnabled = config && isPreviewStabilizationSupported(selector)`
   и CameraX сам ставит `CONTROL_VIDEO_STABILIZATION_MODE = PREVIEW_STABILIZATION`.
   Работает, если камера заявляет этот режим (`video_stab=on/preview` в отчёте).
2. **Camera2Interop (EIS `ON`)** — если `PREVIEW_STABILIZATION` у камеры нет. В exteraGram 13.1.1
   `Camera2Interop$Extender` из плагина недоступен (`stabilization: EIS via Camera2Interop failed
   (<ошибка>)`), поэтому путь резервный.
3. **Бесшовный режим** — приложение само вызывает `setPreviewStabilizationEnabled(!isDualMode && …)`,
   то есть при двух камерах стабилизации нет вообще. Поэтому `stab_over_dual` (по умолчанию вкл)
   заставляет `isRoundDualAvailable()` вернуть `false`: одна камера → путь №1 работает.
   Иначе в журнале `stabilization: seamless mode has it off, the app disables it there`.

Почему не форсим `setPreviewStabilizationEnabled`: в `bindSingleUseCases()` есть цепочка откатов,
которая при неудаче собирает preview заново **без** стабилизации. Если подменять аргумент на `true`
всегда, все откаты провалятся и камера не откроется. Поэтому хук только пишет, что попросило
приложение.

## Частота энкодера и 30 FPS на тылу (2.2)

`EncoderFpsHook` поднимает частоту кружка до 60, если запись начинается с фронталки (она у нас в 30),
чтобы куски с тылом не теряли плавность. Но при `rear_no_60` тыл тоже 30 — поднимать нечего, иначе
в файл попадают двойные кадры (визуально рывки). Поэтому `encoder_fps()` в этом случае возвращает
`None`, а в журнал пишется `recording at 30 fps: …`.

## Стабилизация №5 (2.3): один писатель и комбинация из Camera2-пути

Что делает рабочий Camera2-путь приложения (`org/telegram/messenger/camera/Camera2Session.java`):

```java
if (mode == LENS_OPTICAL_STABILIZATION_MODE_ON) {
    set(LENS_OPTICAL_STABILIZATION_MODE, ON);
    set(CONTROL_VIDEO_STABILIZATION_MODE, OFF);      // электронная гасится
} else if (mode == CONTROL_VIDEO_STABILIZATION_MODE_ON) {
    set(CONTROL_VIDEO_STABILIZATION_MODE, ON);
    set(LENS_OPTICAL_STABILIZATION_MODE, OFF);
}
```

Отсюда две поправки к прежним попыткам:

1. **Комбинация**: оптика + выключенная электронная, а не «EIS + OIS одновременно» и не
   `PREVIEW_STABILIZATION` (его Vivo игнорирует).
2. **Один писатель**: раньше в один и тот же ключ писали и CameraX (через `PREVIEW_STABILIZATION`),
   и плагин — в 1.8/2.0 это валило HAL. Теперь `getCameraStabilization()` → `false` на время
   открытия камеры кружка, CameraX в запрос не лезет, ключи ставит только плагин.

Хук — `CameraDevice.createCaptureRequest(int)` (один вызов на сессию), а не
`CaptureRequest$Builder.set` (горячий путь, вызов на каждый параметр).

Важно: `android.hardware.camera2.CameraDevice` **абстрактный**, метод в нём только объявлен.
Хук на объявление вызовы не перехватывает — нужен `android.hardware.camera2.impl.CameraDeviceImpl`
(см. `IMPL_CLASSES` в `find_method`). Именно из-за этого в 2.3 хук молча не встал
(`missing: createCaptureRequest`), и ключи не записались ни разу.

## Стабилизация №4: ключи запроса камеры — ОТКАЧЕНО в 2.1, вызывает нативный вылет

В 1.8 и 2.0 запись ключей стабилизации в `CaptureRequest.Builder.set` дважды вылетала
внутри камерного HAL Vivo (на фронталке и на тыле). Из Python такой вылет не ловится:
процесс умирает до `bind_end`. Путь удалён полностью, возвращать его не нужно.

Осталось: родной путь CameraX + `stab_over_dual` + 30 FPS на тылу как отдельный рычаг.

`Camera2Interop` в сборке exteraGram 13.1.1 **вырезан R8** (класс никем не используется, поэтому
`ClassNotFoundException`), а `PREVIEW_STABILIZATION`, который просит CameraX, Vivo игнорирует.
Остаётся единственный универсальный способ — писать ключи в сам `CaptureRequest.Builder`:

- хук на `android.hardware.camera2.CaptureRequest$Builder.set(Key, value)` (2 параметра);
- если ключ — `CONTROL_VIDEO_STABILIZATION_MODE`, подменяем **значение** (CameraX мог поставить
  `PREVIEW_STABILIZATION`, ставим `ON`: его понимают все камеры);
- на любом другом `set` добавляем в билдер `CONTROL_VIDEO_STABILIZATION_MODE` и
  `LENS_OPTICAL_STABILIZATION_MODE = ON`;
- рекурсию от собственных `set` глушим флагом `_INJECTING`;
- `getAvailableCaptureRequestKeys()` проверяем обязательно: ключа нет — `set` бросит
  `IllegalArgumentException` и камера не откроется;
- вмешиваемся, пока кружок открывается (`ctx`) **или уже открыт** (`active`): CameraX строит
  `CaptureRequest.Builder` после `bindToLifecycle()`, поэтому узкое окно «только внутри открытия»
  в 1.9 не поймало ни одного запроса;
- **только основная камера** — фронталка в 1.8 вылетала, её стабилизацию отдаём CameraX;
- не больше `REQUEST_KEY_TRIES` (6) `set`-вызовов на одно открытие камеры;
- каждая запись ключа в своём `try` (`put_request_key`), иначе один отказ рвёт весь впрыск;
- самовыключение `req_off`, если камера с ключами не открылась: без него каждое следующее открытие
  снова и снова упиралось бы в тот же отказ.

## Как это устроено было задумано (Camera2Interop)

В `CameraXSession` стабилизация включается так:

```java
boolean stabilizationEnabled = ExteraConfig.getCameraStabilization()
        && isPreviewStabilizationSupported(cameraSelector);   // Preview.getPreviewCapabilities(...)
previewUseCase = buildPreview(cameraSelector, stabilizationEnabled, ...);
...
previewBuilder.setPreviewStabilizationEnabled(!isDualMode && enablePreviewStabilization);
```

`isStabilizationSupported()` истинно только когда камера заявляет
`CONTROL_VIDEO_STABILIZATION_MODE_PREVIEW_STABILIZATION` (Android 13+). Vivo его не заявляет,
но умеет обычный EIS — режим `CONTROL_VIDEO_STABILIZATION_MODE_ON`, который и работал на Camera2
(`RoundVideoCamera2Helper.applyStabilization`). Отсюда решение: дописать ключи Camera2 в
билдер превью сами.

Как это делается (по шагам, всё под `try/except`):

1. `buildPreview(...)` запоминает `CameraSelector` (`PreviewSelectorHook`).
2. В `Preview$Builder.build()` (`StabilizationHook`, `before_hooked_method`) вызывается
   `inject_stabilization(builder)`:
   - `selector.filter(provider.getAvailableCameraInfos())` → точная `CameraInfo`;
     через `Camera2CameraInfo.from(info).getCameraId()` + `CameraManager` берём
     `CameraCharacteristics` **именно этой** камеры (фолбэк — поиск по `LENS_FACING`);
   - проверяем `getAvailableCaptureRequestKeys().contains(CONTROL_VIDEO_STABILIZATION_MODE)`
     и `CONTROL_AVAILABLE_VIDEO_STABILIZATION_MODES` → выбираем `PREVIEW_STABILIZATION` (API 33+)
     или `ON`; не поддерживается — **ничего не ставим** и пишем в журнал;
   - `Camera2Interop.Extender(builder).setCaptureRequestOption(...)`;
   - то же для `LENS_OPTICAL_STABILIZATION_MODE_ON`, если в
     `LENS_INFO_AVAILABLE_OPTICAL_STABILIZATION` есть `ON` (тумблер `ois`).
3. Опции Camera2 действуют на всю capture-сессию, поэтому попадают и в запись.

Почему это безопасно:

- ключи не ставятся, если их нет в списке доступных (иначе capture-сессия упала бы с
  `IllegalArgumentException` — это единственный реальный способ «уронить» камеру);
- если камеру не удалось опознать — ничего не ставим;
- камера не открылась — сработает watchdog 1.2 (перепуск `rebindCamera`), а тумблер
  `force_stab` полностью выключает вмешательство.

## Почему в 1.3 не было экрана настроек

`Selector(..., subtext=...)` — у `Selector` в SDK нет параметра `subtext`, `create_settings()`
падал с `TypeError`. Плюс сам `Selector` в старых сборках мог отсутствовать в `ui.settings`,
и тогда падал импорт всего модуля. В 1.4:

* `Selector` не используется, `ui.settings` импортируется в `try/except`;
* строки собираются по одной через `make_rows`, сломанная строка пропускается;
* `create_settings()` целиком в `try/except` → в худшем случае пустой экран, но хуки работают;
* журнал доступен через пункт меню (`MenuItemType.DRAWER_MENU`), а не только с экрана настроек.

## Статика Java: только через рефлексию

`Class.forName(...)` (функция `java_class`) возвращает `java.lang.Class`, у которого **нет**
статических полей представляемого класса — отсюда ошибки 1.4
`'Class' object has no attribute 'LENS_FACING'` / `'from'`. Поэтому:

```python
def static_field(cls_name, field_name):   # Field.get(null)
def static_call(cls_name, method_name, *args):  # поиск по имени+арности, invoke(null, ...)
def new_instance(cls_name, *args):        # конструктор по типу, иначе по числу аргументов
```

`config_call()` пробует `jclass(CONFIG).getX()` (в SDK это работает) и падает в `static_call`.
Через рефлексию обязательно идти за `CameraCharacteristics.LENS_FACING`,
`CaptureRequest.CONTROL_VIDEO_STABILIZATION_MODE`, `LENS_OPTICAL_STABILIZATION_MODE`,
`Camera2CameraInfo.from(CameraInfo)`, `Build.MODEL`.

## Диагностика

* `camera type: <CAMERA_1|CAMERA_2|CAMERA_X>` — `ExteraConfig.getCameraType().name()`.
  Важно: по умолчанию приложение ставит `CameraType.CAMERA_X` только при
  `SharedConfig.getDevicePerformanceClass() == PERFORMANCE_CLASS_HIGH`, иначе `CAMERA_1` —
  в этих режимах хуки `CameraXSession` не срабатывают вообще, и плагин ничего не меняет.
* `zoom stops (camera <id>): 1×, 2×, 3×…` — что вернул `CameraLensStops.opticalZoomRatios`
  (кнопки модулей). Если телевика в списке нет — правится здесь (см. `tele_stop`).
* `camera <id>: ...` — по каждой камере: `focal`, `aperture`, `zoom` (`CONTROL_ZOOM_RATIO_RANGE`),
  `max_digital`,
  `video_stab` (`CONTROL_AVAILABLE_VIDEO_STABILIZATION_MODES`), `ois`
  (`LENS_INFO_AVAILABLE_OPTICAL_STABILIZATION`), `physical` (`getPhysicalCameraIds`),
  `stab_key` (ключ есть в `getAvailableCaptureRequestKeys`). По этим данным правится телевик.

## Бесшовное переключение

`InstantCameraView` берёт возможность из `CameraXSession.isRoundDualAvailable(context)`, а та
требует `SharedConfig.getDevicePerformanceClass() >= AVERAGE`, `allowPreparingHevcPlayers()` и
поддержки concurrent front+back камер. Настройка `dual_mode` (Selector):

* `0` — как в приложении (по умолчанию, ничего не подменяем);
* `1` — всегда `false` (поведение Pixel-версии);
* `2` — всегда `true`. Если телефон не умеет concurrent-пару, `bindDualUseCases()` упадёт в
  `tryBindConcurrentCameras`, вернёт `null` и приложение само откатится на одну камеру — то есть
  форс не ломает камеру, просто не даёт эффекта.

## Настройки и дефолты под Vivo

| key | тип | дефолт | смысл |
|---|---|---|---|
| `front_no_60` | Switch | `true` | гасит 60 FPS на фронталке (в 60 FPS кадр обрезан) |
| `front_no_stab` | Switch | **`false`** | «без стабилизации» только для фронталки (в 1.2 было `true`) |
| `force_stab` | Switch | `true` | стабилизация через Camera2Interop (новое) |
| `ois` | Switch | `true` | оптическая стабилизация, если камера умеет (новое) |
| `tele_stop` | Switch | **`false`** | переписывание зум-стопов под Pixel (в 1.2 было `true`) |
| `uw_720p` | Switch | **`false`** | кадр 1280×720 для ширика (в 1.2 было `true`) |
| `dual_force` | Switch | `false` | всегда включать две камеры (бесшовно); `false` — как в приложении |
| `watchdog` | Switch | `true` | автоперезапуск камеры |
| `defer_sweep` | Switch | `true` | без замираний раз в 10 секунд |

## Сборка индекса и тесты

```bash
python3 tools/build_index.py     # пересобрать extera-plugins.json (sha256 + size обязательны)
python3 tests/smoke_test.py      # логика плагина на заглушках Java/SDK
ruff check --line-length 130 round_cam_vivo.plugin
```

Приложение требует в индексе `schema >= 1`, `sha256` (64 hex), `size > 0` и `file`;
имя файла индекса — `extera-plugins.json` в корне репозитория (`GitPluginRepository.kt`).

## Стабилизация №6 (2.5): Long вместо Integer

2.4 доказала, что путь верный: хук `createCaptureRequest` встал (`hooks 12 of 12`) и вызвался
(`stabilization: the camera refused optical stabilization on (java.lang.Long cannot be cast to
java.lang.Integer | at android.hardware.camera2.marshal.impl.Marsha…)`).

Причина: `CaptureRequest.Builder.set(CaptureKey<T>, T)` принимает значение как `Object`, и Chaquopy
упаковывает Python `int` в `java.lang.Long`. Маршаллер ключа `LENS_OPTICAL_STABILIZATION_MODE`
(и `CONTROL_VIDEO_STABILIZATION_MODE`) ожидает `java.lang.Integer` и падает на касте — сам билдер
при этом не ломается, исключение перехватывается.

Решение: `boxed(value)` перебирает `Integer.valueOf(jint)`, конструктор `Integer(jint)` и
рефлексию, проверяет `getClass().getName()` и запоминает сработавший способ в `_box_way`.
Отладка без догадок: журнал печатает класс записанного значения и класс того, что осталось в
билдере после `builder.get(key)`.

Второй вывод из журнала: записывать нужно в каждый билдер, а не в первый. CameraX зовёт
`createCaptureRequest` заново при пересборке запроса, и ключи живут только в объекте, который
ушёл в `setRepeatingRequest`. Поэтому `stab_written` теперь про журнал, а `stab_sets` — счётчик
записей; `stab_fail` останавливает попытки, если камера отказала (защита горячего пути).

## 3.0: что подтвердила проверка на устройстве

Журнал 2.5 с Vivo X300:

```
hooks 12 of 12
stabilization: optical stabilization on written as java.lang.Integer, the request holds int
stabilization: electronic stabilization off written as java.lang.Integer, the request holds int
stabilization: optical stabilization on, electronic off (same as the app's Camera2 path)
```

Выводы, которые важны для будущих правок:

1. `CameraDevice.createCaptureRequest` — рабочая точка входа: один вызов, в нём уже есть билдер,
   и `builder.set()` принимает наши ключи. Частота — раз на открытие камеры (строки
   `the keys went into 1 capture request`), так что это не горячий путь.
2. Chaquopy читает значение обратно как Python `int` (`the request holds int`), то есть после
   `Integer`-упаковки ключ в билдере лежит целым числом — проверка `builder.get()` пригодна
   как индикатор, но класс она не показывает.
3. Стабилизация держится до конца записи (`camera closed` без ошибок), фреймрейт 30 FPS,
   `#1 rear: bound in 14 ms`.
4. Фронтальная камера остаётся за CameraX (`front_stab_keys` по умолчанию выключен): на ней нет
   оптики, и обрезка кадра — единственный способ всё испортить. Отдельный тумблер даёт способ
   сравнить без смены дефолтов.

Осталось: 4.0 — телевик (ныне стопы 0.7 / 1 / 3, в родной камере 0.6 / 1 / 3 / 6).

## 3.1: железы X300 и мёртвый счётчик

`__version__ = 3.1`. Два вывода из журнала 3.0 (16:00, V2509A, Android 17):

1. Стабилизация подтверждена вторично: `hooks 12 of 12`, оба ключа `written as java.lang.Integer`,
   `#1 rear: bound in 16 ms, 30 fps`, закрытие без ошибок. При переключении на фронталку
   посреди записи (`16:01:03.697 #1 front: bound in 10 ms`) ключи фронту не пишутся — так и задумано.
2. Строки `the keys went into N capture requests` в журнале не было: `bind_end` вызывается на
   привязке use-case, а `createCaptureRequest` — позже (52.490 bind → 52.696 запись). Значит
   счётчик в `bind_end` мёртв; перенесён сразу после записи (`keys in capture request #N`).
   За весь тест `createCaptureRequest` был один раз на открытие — повторной сборки запроса не было.

Железо (сверено с журналом): основная 6.25 мм физ. / 23 мм экв., f/1.68, OIS — HPB 200 МП;
мин. зум 0.67 — ширик JN1 15 мм; стоп 3× — перископ LYT-602 70 мм (70/23 ≈ 3.04, оптический 3×).
Модуля 6× нет; в OriginOS камере 6× — кроп. Отсюда: критерий «кнопка телевика» закрыт самой
природой стопов, задача 4.0 — убедиться, что на 3× снимает перископ, и опционально добавить
цифровую кнопку 6× (переписанные стопы через `jarray(jfloat)`, путь уже есть в `lens_stops`).

## 3.2: createCaptureRequest — это горячий путь

Ожидалось «один вызов на сессию», журнал 3.1 дал **116 вызовов за ~7 с** (шаг 33 мс = 30 fps):
CameraX пересобирает захват-запрос на каждый кадр. Отсюда два правила:

1. Всё, что можно посчитать заранее (ключи, `java.lang.Integer`, список режимов стабилизации),
   считается один раз на открытие камеры (`stab_plan`, `NO_PLAN`) и переиспользуется.
2. В журнал — только события: первая запись и итог при закрытии. Строка на каждый кадр
   съедает 200-строчный буфер и лишает diagnostics смысла.

Заодно 3.1 раскрыла главный след по телевикам: в `camera 0:` нет поля `physical=…`. В коде оно
печаталось только при непустом списке, а исключение глоталось `except: pass` — то есть «физических
камер нет» и «метод упал» выглядели одинаково. В 3.2 печатается и то, и другое, плюс
`getPhysicalCameraCharacteristics(pid)` с фокусной каждого модуля: перископ X300 (70 мм эквивалента,
f/2.57) узнаётся по физической фокусной сильно больше 6,25 мм основного модуля.

Возможные исходы следующего журнала:
- `physical=none` → логическая камера не объявляет модули; приложение не может переключить
  видеопоток на перископ, 3× = цифровой кроп (`max_digital=10x`). Предел HAL, не плагина.
- `physical=error (…)` → Chaquopy/HAL отказали на конкретном вызове; читаем причину.
- `physical=2,3` с фокусными → телевик доступен, и 4.0 = заставить CameraX открыть нужный
  физический модуль (см. `CameraLensStops.lensSet`, требует `getPhysicalCameraIds().size() >= 2`).

## 3.3: перископ закрыт для сторонних приложений — доказательство

Журнал 3.2 (V2509A, Android 17): `camera ids: 0, 1 (2 total)`, у camera 0 `physical=none`,
`zoom=0.67-10.0x`, `max_digital=10x`. В исходнике приложения `CameraLensStops.lensSet(...)`
возвращает `LensSet.EMPTY`, если `getPhysicalCameraIds().size() < 2`, а телевик ищется по
отношению углов обзора физической камеры к логической (`MIN_TELEPHOTO_RATIO = 1.15`). Физических
id нет → кнопки модулей строятся только из диапазона зума, и 3× = кроп. Вывод: 4.0 («включить
телевик») технически невозможна через CameraX на этом телефоне; плагин не может ни добавить id,
ни переопределить логическую камеру.

Что осталось полезным для качества 3×: **разрешение**, а не линза. Превью кружка собирается из
`SurfaceTexture`-размеров, и при 1280 по длинной стороне кроп 3× даёт ~430 px. Поэтому в отчёт
добавлен `streams=N, max=WxH`: если HAL отдаёт заметно больше, чем берёт приложение, есть над чем
работать (поднять размер превью/записи — путь через `preview_sizes` и `sortRoundPreviewSizes`,
он уже обкатан на 1280×720).

Диагностика `caps=`/`logical=`/`concurrent=` нужна, чтобы отличить «HAL не объявляет мультикамеру»
от «объявляет, но прячет id от сторонних приложений»: второе иногда обходится выбором другой
логической камеры, первое — нет.

## 3.4: как я потерял телевик на пустом месте

`java_items(value)` был написан под массивы (`java.lang.reflect.Array.getLength/get`). У
`getPhysicalCameraIds()` тип возврата — `java.util.Set<String>`, рефлективный доступ к нему как к
массиву бросает `IllegalArgumentException`, а утилита глотала исключение и возвращала `[]`.
Итог: `physical=none` на телефоне, который в `caps` объявляет `LOGICAL_MULTI_CAMERA`, и мой же
вывод «Vivo прячет перископ от сторонних приложений». Ошибка типа «молча верни пустоту» — худший
вид: она превращается в достоверный факт в документации.

Правила на будущее (уже в коде):
1. `java_items` пробует массив, потом `iterator()`, потом `toArray()` — и никогда не решает молча.
2. Пустой результат сообщается только с доказательством: `camera_shape` возвращает `(ids, note)`,
   где note — `count=N` / `iteration failed (size=N)` / `error (...)` / `null`.
3. Числа констант Camera2 не пишем в уме: `cap_values()` читает `REQUEST_AVAILABLE_CAPABILITIES_*`
   из `CameraMetadata` (нумерация менялась между Android-версиями), в журнал идут имена.

Что теперь покажет следующий журнал на X300:
- `physical=2,3` → перископ доступен, и 4.0 = реально открыть его для видеопотока (плюс
  `CameraLensStops` сам построит теле-стоп по отношению FOV);
- `physical=none (count=0)` → суб-камер действительно нет, тогда 4.0 = резкость цифрового 3×
  через разрешение (уже видно, что HAL даёт `max=4096x3072` при ~1792×1008 у приложения).

## 3.5: перископ виден — и как теперь выбирать механизм 4.0

Факт из журнала 3.4: `physical=2,3,4` у camera 0. То есть HAL отдаёт список суб-модулей,
и «Vivo скрывает перископ» было артефактом читателя коллекций. Детали модулей при этом не
читались: `getPhysicalCameraCharacteristics` — метод HAL-интерфейса `ICameraDevice`, а не класса
`android.hardware.camera2.CameraCharacteristics`; для приложения правильный вход —
`CameraManager.getCameraCharacteristics(physicalId)` (в документации явно разрешён «physical
camera ID that can only be used as part of a logical multi-camera»). Запасной — статика
`PHYSICAL_CAMERA_SENSOR_INFO` (API 34+).

Идентификация телемодуля (как в `CameraLensStops`): `ratio = tan(½FOV_логическая) / tan(½FOV_модуль)`,
где `tan(½FOV) = диагональ / (2 × фокусная)`. Для X300: main 6,25 мм @ 1/1,4″ (11,43 мм) →
эквивалент ≈23 мм; перископ ≈13,3 мм @ 1/1,95″ (8,21 мм) → ratio ≈3,0; ширик ≈2,0 мм @ 1/2,76″
(5,80 мм) → ratio ≈0,65. Именно эти числа и ищем в новой строке `cam N: … ratio=…x`.

Варианты механизма 4.0, в порядке реалистичности:

1. **Пусть HAL переключится сам.** Логическая камера обязана менять активный модуль по зуму
   (`LOGICAL_MULTI_CAMERA_ACTIVE_PHYSICAL_ID` в результатах). Если `zoom: the request asks for
   3.00x` появится — приложение зум просит, а HAL не переключается (частая причина: threshold
   выше 3.0 или неподходящий размер потока). Тогда правка — поднять запрашиваемый ratio
   (`CONTROL_ZOOM_RATIO` в билдер, упакованный в Float по той же схеме, что Integer в 2.5).
2. **Поток напрямую с модуля** через `OutputConfiguration.setPhysicalCameraId()`: по AOSP
   «physical camera streams are supported only for non-reprocessing requests and only for
   monochrome and bayer sensors» — то есть приложение получит сырой бayer, которого у Telegram
   нет в конвейере. Для кружков это путь в никуда, но `phys_keys=N` покажет, что HAL вообще
   разрешает физические запросы.
3. **Разрешение вместо линзы:** если HAL переключаться не хочет, единственный способ поднять
   резкость 3× — больший исходный размер (журнал даёт `max=4096x3072@…fps`).

## 3.6: где на самом деле живёт зум

`createCaptureRequest` возвращает **шаблон**: поля в него кладёт вызывающий. CameraX собирает
запрос в `CaptureRequestFactory`/`CaptureSharedResources` и пишет `CONTROL_ZOOM_RATIO` уже после
того, как наш хук отработал — поэтому наблюдение в билдере давало вечное `1.00x`. Точка, где
видна правда, — `CameraCaptureSession.setRepeatingRequest(request, callback, handler)`: туда
приходит готовый `CaptureRequest`.

Что из неё достаём:

- `request.get(CaptureRequest.CONTROL_ZOOM_RATIO)` — крат, который приложение реально посылает;
- `characteristics.getActivePhysicalId(request)` (API 30) — какой физический модуль HAL выберет
  для этого запроса. В связке с `camera 0 cam N: ratio=…` это даёт однозначный диагноз:

| Что видно на кнопке 3× | Диагноз | Действие в 4.0 |
|---|---|---|
| `asks for 3.00x → module 2` (основная) | HAL не переключается по этому зуму | довести запрос до порога переключения: подменить запрос в `setRepeatingRequest` (клон через `CaptureRequest.Builder(template)` + `addAll` + `getTargets()`, `setArg(0, …)`) или поднять `CONTROL_ZOOM_RATIO` в билдере |
| `asks for 3.00x → module 3` | модуль меняется, но поток остаётся маленьким | качество = размер потока: `streams=… max=WxH@Ffps` суб-модуля и подбор preview-размера |
| `no ratio (the app crops itself)` | приложение само режет кадр, HAL не знает о зуме | правка на уровне приложения (_zoom_ в `InstantCameraView`), а не камеры |

Почему это безопасно: `setRepeatingRequest` вызывается на смену конфигурации/зума, а не на кадр
(в 3.5 запись 18 с дала 314 вызовов `createCaptureRequest` — это кадры; сессия при этом
пересоздаёт запрос редко), хук только читает и ничего не меняет, всё в `try/except`.
Ограничение на мусор в журнале: строка печатается при смене пары (ratio, модуль), не больше 12 раз
за открытие и только когда кружок открыт.

Разметка `camera_line` → (строка, строки суб-модулей) появилась потому, что `one_line()` режет
на 280: в 3.5 `cam 3` и `cam 4` превратились в `via=ma…`. Урок: телеметрия, которую не видно,
хуже отсутствие телеметрии.

## 3.7: где именно правится зум, и что закрыто наглухо

Данные журнала 3.6 (V2509A, Android 17), которые всё решили:

```
zoom: the session asks for 1.00x → … 1.27x → 2.06x → 2.54x → 2.71x → 2.80x → 2.86x → 2.91x → 2.94x → 2.96x
cam 2: via=manager, focal=6.25mm, equiv≈24mm, ratio=1.00x, ois=on, streams=52, max=4080x3072@30fps
cam 3: via=manager, focal=13.3mm, equiv≈70mm, ratio=2.97x, ois=on, streams=36, max=4096x3072@30fps
cam 4: via=manager, focal=2.32mm, equiv≈15mm, ratio=0.65x, ois=-,  streams=36, max=4080x3060@30fps
camera 0: …, zoom=0.67-10.0x, physical=2,3,4, phys_keys=0, logical=yes
```

Приложение зум **отправляет** (рампа 1,00 → 2,96 за ~300 мс — это анимация кнопки 3×), и
останавливается на сотые доли ниже оптического отношения перископа (2,97). Значит править надо
число в запросе, а не искать спрятанный модуль.

### Что разрешено приложению (проверено по reference Android)

| Механизм | Статус | Почему |
|---|---|---|
| `CameraManager.getCameraCharacteristics("<physical id>")` | ✅ работает | «From API level 29 … can also be used to query the capabilities of physical cameras». Дало `via=manager` и все числа cam 2/3/4 |
| `CameraCharacteristics.getActivePhysicalId(request)` | ❌ нет в публичном API | в списке методов класса его нет (есть `getPhysicalCameraIds`, `getAvailablePhysicalCameraRequestKeys`, `getRecommendedStreamConfigurationMap`…) — журнал 3.6 показывал `module ? (…no attribute…)` |
| `new CaptureRequest.Builder(existingRequest)` (клон готового запроса) | ❌ конструктор скрыт | у `CaptureRequest.Builder` в reference **нет ни одного публичного конструктора** — только методы. То есть в `setRepeatingRequest` запрос уже не переписать |
| `CaptureRequest.Builder.set(key, value)` до `build()` | ✅ единственная рабочая точка | отсюда хук 14: `CaptureRequest$Builder.build()` (before), где билдер ещё живой |
| `setPhysicalCameraKey(...)` / `OutputConfiguration.setPhysicalCameraId()` | ❌ закрыто этим телефоном | `phys_keys=0` — HAL не выдал ни одного ключа для физических камер; плюс по AOSP физические потоки — только bayer/monochrome |
| `CameraCaptureSession.getDevice()` | ✅ публичный (API 21) | на будущее: по нему можно узнать id камеры сессии, если понадобится точнее, чем `is_front(session)` |

### Как устроен подъём зума

`nudge_zoom(builder)` вызывается из `before_hooked_method` хука `build()`:

1. дешёвые выходы: пустой билдер / был отказ камеры / теле-кандидат не найден;
2. `maybe_refresh_reach()` раз в `STAB_RECHECK` перечитывает тумблер и **камера ли это тыловая**
   (`self.session()` + `is_front`); не опознали — считаем фронтальной и ничего не делаем;
3. коридор: поднимаем только если `tele_ratio × TELE_BAND ≤ value < tele_ratio × (1 + TELE_LIFT)`,
   то есть 2,38× … 3,33× для X300. `1×`, `0,7×` и уже большие краты не трогаем;
4. запись `CONTROL_ZOOM_RATIO` значением `java.lang.Float` (`boxed_float()`) — тип пишется в
   журнал один раз, на первой записи;
5. исключение = одна попытка и полный отступ (`reach_off = True`), чтобы не тормозить кадры.

Лимиты журнала: `ZOOM_LOG_MAX = 26`, дедупликация по 0,1×, плюс одна строка `zoom summary`
в конце записи — в ней плато и число поднятых запросов видны всегда, даже если рампа съела лимит.

### Эксперимент и его читка

Тумблер выключен по умолчанию, потому что гипотеза одна из двух:

- **A. порога не хватало** → с тумблером 3× резко становится резче (перископ включился);
- **B. HAL переключается позже** (например, с 4×) → разницы нет, и `zoom summary` покажет верх
  запроса; тогда поднимаем сильнее или переходим к размеру потока;
- **C. перископ работал и при 2,96** → с тумблером станет чуть **хуже** (добавится 12 % цифрового
  кропа поверх телевика). Это тоже ответ: значит вопрос только в потоке/битрейте.

Отличить A от C по одному только журналу нельзя — `getActivePhysicalId` недоступен, — поэтому
в эксперименте участвует глаз пользователя. Это неудобно, но честно: плагин не умеет читать то,
чего Android приложению не отдаёт.

### Почему строка 3.6 «the request asks for 1.00x» была бесполезна

`CameraDevice.createCaptureRequest` возвращает **шаблон** (`TEMPLATE_PREVIEW`), поля в него
кладёт вызывающий. CameraX пишет зум в уже собранный билдер, поэтому значение в шаблоне —
вечно 1.00x. Хук на `build()` решает ту же задачу без ложных показаний; наблюдение в шаблоне
в 3.7 удалено.

### Почему дубли в `caps=` вообще появились

`REQUEST_AVAILABLE_CAPABILITIES` у обеих камер Vivo содержало номер 4 два раза, а имя для 4 в
таблице `CameraMetadata` одно — `yuv_reprocessing`. С 3.7 дубли схлопываются, но не исчезают
бесследно: в конце строки появляется `(+1 repeated by the HAL)`. Правило: телеметрия обязана
показывать сомнение, а не прятать его.

## 3.14: размер потока вместо кратности — и почему это единственный живой путь

### Что добавил журнал 3.13

Строка `size lever:` появилась именно для этого решения и сразу его подтвердила:

```
size lever: module 3 is the only sub-camera offering 4096x3072, 4096x2304; the other modules top out
            at 4080x3072 — and the logical camera does list 4096x3072 / 4096x2304
physical-camera APIs: CameraSelector.Builder: no physical-camera method; OutputConfiguration:
            getPhysicalCameraId, isForPhysicalCamera, setPhysicalCameraId
```

Смысл: логическая камера отдаёт приложениям размеры, которые физически может выдать **только**
перископ. Основной сенсор — 4080×3072, все что шире, приходит с cam 3. Такой поток нельзя получить
кропом, его может выдать только нужный модуль, — и это ровно тот рычаг, которого не осталось после
того, как кратность оказалась бесполезной (журнал 3.12) и после того, как `phys_keys=0` закрыло
прикрепление ключей к модулю.

### Почему не «прикрепить поток к модулю»

`CameraSelector.Builder` в этой сборке не умеет `setPhysicalCameraId` (в CameraX это появилось позже и,
по отчётам разработчиков, для одиночной камеры всё равно не работало), а `OutputConfiguration
.setPhysicalCameraId` живёт в Camera2-пути, который приложению недоступен: приложение сидит на
camera2 pipe и Camera2Interop в сборке отсутствует. По AOSP физические потоки к тому же определены
только для bayer/monochrome, а кружок пишется YUV. Остаётся единственный легальный путь — **попросить
у логической камеры размер, который принадлежит одному модулю**, и позволить HAL выбрать сенсор самому.

### Где именно правится размер

`CameraXSession.sortRoundPreviewSizes(sizes, aspect, sixtyFpsSizes)` — метод приложения, который
сортирует список размеров превью перед сборкой CameraX-юскейса. Тот же путь уже использовал хак
1280×720 для Pixel 11 Pro, то есть механизм проверен и не требует новых хуков. `tele_preview_size()`
берёт пересечение: размер, который есть в списке приложения **и** который умеет только cam 3, и
ставит его первым. Размеры вне списка не используются принципиально: CameraX их отвергнет, и вместо
улучшения получится неоткрывающаяся камера.

Условия, при которых список трогается: камера тыловая, не бесшовная, `tele_stream` включён, и
приложение уже в коридоре телевика (`zoom ≥ 2,73×`). На 1× и на фронталке — никогда: иначе кружок на
1× стал бы кадром с 70 мм.

### Самозакрытие

Если перископный размер был поставлен первым, а `lens map` всё равно не назвал cam 3, это считается
отказом. После трёх отказов `tele_stream` выключается программно (`set_setting`), в журнале появляется
`frame size: the size lever is closed`. Телефон не нужно никуда тыкать: эксперимент оканчивается сам,
и его результат виден по одной строке.

### Приватные ключи: вторая половина этого же вопроса

Там же, где Vivo прячет переключение линз, лежат ключи вне пространства имён `android.` —
`getAvailableCaptureRequestKeys()` обязана возвращать и их. Плагин теперь печатает
`vendor keys (camera 0): request / result / static` и теги результата вне `android.`. Если список пуст —
приватного механизма для стороннего приложения нет, и это ответ без четвёртой попытки на телефоне.
Писать такой ключ, если он найдётся, — тот же путь, которым уже работает стабилизация (ключ + значение
в захват-запрос), так что риска в этом нет.

### Что показал журнал 3.13 ещё

- `lens: the first result naming module 2 carries 196 tags; of interest: … activePhysicalId …` — на
  тылу тег модуля есть (в 3.12 перечень сняли с фронталки, где его быть не могло);
- подъём был выключен всю сессию, и журнал это показал отдельной строкой — раньше «выключено» и
  «не сработало» были неотличимы;
- `module none` в карте — это фронталка, теперь она из карты исключается;
- строка `zoom summary` больше не утверждает, что модуль переключился: это противоречило `lens map`
  в той же записи.

## 3.13: крат не рычаг — что ответил журнал и что теперь проверяется

### Данные, а не догадка

Три релиза плагин не мог прочитать, каким модулем отвечает телефон. В 3.12 readout заработал и за
одну сессию выдал 193 тега результата и три строки «the HAL streams module …»:

```
lens map: module 2: 0.76-10.00x, module 4: 0.67-1.68x
```

Кандидат перископа (cam 3, 13,3 мм, ≈70 мм эквивалента, OIS) не появился ни разу, при 50 поднятых
до 3,33× запросах и при крате сессии вплоть до 10×. Это опровергает главную гипотезу проекта:
**`CONTROL_ZOOM_RATIO` на этой сборке не выбирает физическую камеру**. Ширик и основной сенсор
переключаются кратом, перископ — нет.

### Почему молчала лесенка

Ступень подбиралась по значению из `CaptureResult`, а результат несёт крат, который HAL применил
сам: в сессии 3,33×, в результате 2,08×. Счётчик «мы на своей ступени, а модуль чужой» до 60 кадров
не доходил никогда, и лестница за 10-секундную запись не шагнула ни на ступень — при живых 50
поднятых запросах. Теперь крат читается из **запроса** (`param.args[1]`), а результат остаётся
запасным источником; если два значения расходятся больше чем на 0,15× — плагин печатает это
отдельной строкой, потому что само расхождение тоже ответ.

### Что осталось из рычагов

`phys_keys=0` означало, что ключей на физическую камеру HAL не объявляет; 3.12 не отменяет этого, но
перестаёт делать из него вывод, потому что вывод был бы «рычагов нет вовсе». Проверяются два
конкретных факта, оба — по журналу, без навигации по настройкам:

1. `physical-camera APIs:` — рефлекция по четырём готовым классам (`CameraSelector$Builder`,
   `ResolutionSelector$Builder`, `OutputConfiguration`, `CaptureRequest$Builder`) ищет методы с
   `PhysicalCameraId` в имени. Ничего не вызывается, ни один хук не ставится.
2. `size lever:` — сравнение списков размеров потоков по модулям и с картой логической камеры. Если
   у перископа есть размер, которого нет у соседей, **и** логическая камера его списокит — поток на
   cam 3 возможен, и это следующая попытка. Если нет — ветка закрывается без попытки.

### Честная цена вывода

Подъём кратности выключен по умолчанию. Он три выпуска подряд не включал телевик, но менял кадр
кнопки 3× и кропал основной сенсор сильнее — то есть делал хуже то, что просил пользователь.
Выключенный подъём = родное поведение приложения; включённый остаётся тумблером для других сборок.
Два кружка, присланных после 3.13, — это эталон родного 3×, и по ним впервые считается резкость
(`tools/sharpness.py`), а не впечатления.

## 3.12: readout заработал — и умер от нашего ключа

### Что показал журнал 3.11

```
18:43:05.816 version 3.11, app 13.1.1 (72379), hooks 14 of 14
18:43:05.936 cam 3: via=manager, focal=13.3mm, equiv≈70mm, ratio=2.97x, ois=on, max=4096x3072@30fps
18:43:11.579 telephoto: the lift switch is on — any request from 2.73x to 3.33x goes out as 3.33x
18:43:11.877 lens: the plugin now watches the capture results to see which sub-camera streams
             (callback class androidx.camera.camera2.pipe.creation.Camera2CaptureSequence)
18:43:12.105 lens: the results do not carry the sub-camera id (Cannot convert CaptureRequest$Key
             object to android.hardware.camera2.CaptureResult$Key) - the readout is off
18:43:18.486 telephoto: the zoom is lifted to 3.33x instead of 2.80x
18:43:26.305 zoom summary: the app asked for 14 different values between 1.00x and 6.00x, the
             session was told 1.00x to 5.96x, the plugin lifted 12 requests to 3.33x
18:43:26.306 #2: camera closed
```

Три важных факта.

1. **`result_probe` по умолчанию включён и сработал**: подписка встала на реальный класс
   `androidx.camera.camera2.pipe.creation.Camera2CaptureSequence` — то есть в этой сборке приложение
   пользуется CameraX camera2 *pipe*, а не старым `camera2.impl`. Метод `onCaptureCompleted` найден,
   хук вызывается — иначе не было бы второй строки.
2. **Умер readout не из-за телефона, а из-за нас.** `CaptureResult.get()` принимает только
   `CaptureResult$Key`, а мы передали `CaptureRequest$Key` для `CONTROL_ZOOM_RATIO` (ключ брали с
   `CaptureRequest`). Chaquopy честно отказался конвертировать. Оба чтения сидели в одном
   `try/except`, поэтому вместе с кратом погиб и `LOGICAL_MULTI_CAMERA_ACTIVE_PHYSICAL_ID` — а строка
   в журнале обвинила в этом телефон («the results do not carry the sub-camera id»). Это ровно тот
   тип неправды, который я запрещал себе с 3.10: вывод там, где данных нет.
3. **Лестница не двинулась** — ей нечем было: `lift_step_up()` вызывается только из обработчика
   результатов. 12 подъёмов остались на 3,33×, и «телевика нет» в этом ролике ничего не говорит о
   пороге Vivo.

### Как это починено

| что | как |
| --- | --- |
| ключ проверяется на семейство | `key_family()` по `getClass().getName()` |
| нужного ключа нет | `result_key()` собирает `CaptureResult$Key(tag, type)` сам |
| крат | читается из `CaptureRequest` (`param.args[1]`), где его ключ и лежит |
| модуль и кроп | читаются из `CaptureResult`, каждый в своём `try/except` |
| «виноват ключ или HAL?» | `probe_key_names()` печатает теги результата: `the result carries N tags; of interest: …` |
| второй признак | `observe_crop()`: `cropped to 1365x1024, 11% of the widest crop in this session` |
| чем всё кончилось | `lens_blind_note()`: «результатов не было» или «N прочитано, ни в одном модуль не назван» |

Зачем кроп, если есть id модуля: `LOGICAL_MULTI_CAMERA_ACTIVE_PHYSICAL_ID` HAL заполняет только если
сам считает камеру логической и поддерживает уровень 3.5+; `phys_keys=0` в том же журнале — намёк, что
с этим не всё гладко. Размер `SCALER_CROP_REGION` — величина, которую Vivo обязан отдавать на каждом
кадре, и она меняется в момент переключения линзы: перископ с 70 мм даёт полный массив, основной
сенсор при 3× — вырезанную треть. Два независимых источника вместо одного означают, что четвёртый
релиз подряд без ответа не повторится.

### Что дальше, если и это не сработает

Если журнал 3.12 скажет `none of activePhysicalId / zoomRatio / cropRegion / focalLength` — значит
результаты съёмки в этой сборке вообще не содержат того, по чему видно линзу. Тогда ответ на 4.0
даёт только косвенная ветка: **размер потока** (задача 4.1) — заставить HAL открыть cam 3 большим
`Preview`/`VideoCapture` разрешением, потому что кратом, как уже показал журнал 3.11, он не
переключается ни на 3,33×, ни (вероятно) выше.

## 3.11: четыре журнала без `lens:` — и что из этого следует

### Что показал журнал 3.10

```
18:26:46.489 round_cam_vivo 3.10, V2509A, Android 17, app 13.1.1 (72379), hooks 14 of 14
18:26:…      camera ids: 0, 1 … cam 3: via=manager, focal=13.3mm, equiv≈70mm, ratio=2.97x, ois=on,
             streams=36, max=4096x3072@30fps, physical=2,3,4
18:26:…      zoom stops … 0.7× / 1× / 3×
18:26:…      telephoto: the lift switch is on — on the rear camera any request from 2.73x to 3.33x …
18:27:…      telephoto: the zoom is lifted to 3.33x instead of 2.80x
18:27:27.008 zoom summary: the app asked for 517 different values between 0.86x and 9.42x, the
             session was told 0.86x to 9.42x, the periscope (cam 3) matches at 2.97x, the plugin
             lifted 296 requests to 3.33x
18:27:27.008 stabilization: the keys went into 1646 capture requests
18:27:27.008 #1: camera closed
```

`menu item added: the lens readout can be turned on from the app menu` в журнале есть, а строк
`lens:` и `lens map:` — нет. Значит чтение модулей за четыре релиза не работало ни разу, и вопрос
«переключился ли HAL на cam 3» до сих пор не закрыт ничем, кроме слов пользователя «телевика всё нет
и нет». Узкий коридор 3.10 при этом поработал как надо: на 2,54× и 2,71× подъёма не было (в 3.9 их
поднимали), подъём сработал на 2,80× и 2,78×.

### Почему включено по умолчанию, а не предложено

Правило, которое я для себя вывел: **диагностика, для которой пользователю надо куда-то зайти,
бесполезна.** Экран настроек плагина на этом телефоне не нашли ни разу, поэтому `result_probe`
переехал в `default=True`, а риск — единственная настоящая причина, по которой тумблер был выключен,
— закрыт не надеждой на аккуратность, а состоянием:

| что | где |
| --- | --- |
| `probe_live = now()` при постановке подписки | `arm_lens_probe` |
| `probe_live = 0` при `camera closed` | ветка закрытия в `poll` |
| `probe_live` свечнее 180 с → `probe_blocked = True`, подписка не ставится | `on_plugin_load` |
| тап по меню снимает `probe_blocked` в обе стороны | `toggle_lens_probe` |

Хук при этом остаётся тем же, что и в 3.10: он только читает два значения из `CaptureResult` и
ничего не меняет, работает, пока открыт кружок, и умирает в `False` при первой же неудаче. Класс
колбэка с 3.11 пишется в журнал (`callback class …`), чтобы по одному запуску было видно, на что
мы подписались, — раньше это была единственная вещь, о которой можно было только догадываться.

### Лесенка вместо одного кратa

3,33× (`tele_ratio × 1,12`) уходит в сессию до сессии два журнала подряд, и телевика нет. Вывод
простой: порог переключения у Vivo выше 3,33×, и угадывать его по одному значению за релиз — значит
потратить на это шесть релизов. Плагин подбирает сам:

```python
LIFT_LADDER = (1.12, 1.25, 1.45, 1.70, 2.00)      # 3.33 / 3.71 / 4.31 / 5.05 / 5.94x при 2.97x
LIFT_PATIENCE = 60                                 # кадров съёмки на ступень
```

Счёт ведётся по результатам съёмки, а не по запросам, и только там, где в сессию ушёл **наш** крат
(`abs(seen - target) <= 0.10`; если HAL не положил крат в результат — по наблюдателю
`setRepeatingRequest`). Это принципиально: иначе лесенка поползла бы вверх на щипке пользователя,
который к подъёму отношения не имеет.

| случай | что пишет журнал |
| --- | --- |
| ступень не взяла | `telephoto: at 3.33x the HAL stayed on module 2 for 60 frames, the plugin tries 3.71x` |
| ступень взяла | `lens: the HAL streams module 3 at 4.31x — the lift found the switch point, it stays at 4.31x` |
| лесенка кончилась | `telephoto: even at 5.94x the HAL answers module 2 — the requested ratio is not what picks the lens here, the remaining lever is the stream size` |

Первый случай — рабочая норма, второй закрывает 4.0 и больше не трогает зум никогда за этот запуск
(`lift_locked`), третий закрывает ветку «крат» и открывает ветку 4.1 (размер потока: `Preview` /
`VideoCapture` resolution и суррогатный размер поверхности). Третий случай — тоже ответ, а не
пустышка: он означает, что HAL выбирает линзу не по крату.

### Узкий коридор остаётся узким

Цель подъёма растёт, а полоса вмешательства — нет: `value ∈ [tele_ratio×0.92, tele_ratio×1.05]` =
2,73…3,12×. Верх — не ступень, иначе на 5,94× плагин утаскивал бы в неё и осознанный щипок в 4×, то
есть портил бы кадр, который пользователь выбрал сам. Кнопки 0,7 / 1 / 3 и фронталка не тронуты.

### Что меняется в журнале в итоге

`zoom summary` печатает весь путь подъёма (`to 3.33x, then up to 5.05x (the current step is 5.05x)`),
плюс чем кончилась лесенка: `the lift stopped climbing at 4.31x, where the HAL switched` или
`the lift ran out of steps at 5.94x without a switch`. Строка `the camera is told …` приписывает плагину
только точное совпадение с посланным значением (`lift_sent`), а не с текущей ступенью: между
запросом и сессией лесенка может уйти вверх, и старое значение всё ещё наше.

## 3.10: что показал журнал 3.9 и почему одного тапа мало не было

### Подъём подтверждён на уровне запроса

```
18:14:47.967 telephoto: the zoom is lifted to 3.33x instead of 2.54x (module 3 matches at 2.97x, ...)
18:14:47.973 zoom: the camera is told 3.33x, although the app asked 2.54x: the plugin lifted it
18:15:59.409 zoom summary: ..., the session was told 0.71x to 10.00x, the periscope (cam 3) matches
             at 2.97x, the plugin lifted 401 requests to 3.33x
```

Значит, `param.args[0] = jfloat(...)` в `CameraXSession.setZoomRatio` действительно долетает до
`CONTROL_ZOOM_RATIO` захват-запроса. То, что не удалось через `CaptureRequest$Builder` (3.7 и краш),
работает без единого хука на framework-класс. Вопрос 4.0 сузился до одного факта: считает ли Vivo-HAL
3,33× достаточным, чтобы открыть cam 3.
Ответ на него лежит только в результатах съёмки.

### Почему readout снова не включился

Три версии подряд журнал приходил с выключенным `result_probe`: тумблер спрятан в настройках плагина,
а экран настроек на этом телефоне находится не сразу. Пока проверка требует найти экран настроек —
она не выполняется. Поэтому 3.10 вешает переключение на **пункт меню приложения** («Round Cam Fix:
включить чтение модулей»), который уже доказал надёжность: через него присылаются журналы. Флаг
держится в памяти (`lens_probe_forced`) и дублируется в настройку, если `set_setting` доступен; при
любой неудаче подписка просто не ставится, а `probe_ref = False` не даёт повторять попытку.

### Цена широкой полосы

`TELE_BAND = 0.80` означало: всё, что приложение попросило выше 2,38×, уходит как 3,33×. На щипке это
видно — угол обзора сам прыгает вперёд, — и в журнале 3.9 это выглядело как 401 «полезное» действие,
хотя человек целился примерно в 2,4×. Узкая полоса (0,92 → от 2,73×) оставляет подъём там, где он
нужен: кнопка 3× отправляет 2,96×, а 2,96 ≥ 2,73.

### Журнал не должен приписывать себе чужую работу

Формат `zoom: the camera is told X, although the app asked Y: the plugin lifted it` печатался на любое
|X−Y| > 0,02. Просьба измеряется в момент вызова `setZoomRatio`, а запрос уходит чуть позже: за это
время анимация зума смещается на сотые и десятые. Отсюда строки `2.36x / 2.45x`, `8.62x / 8.74x`,
которые плагин называл своей работой. Правило на будущее: **атрибуция только по совпадению с
собственной целью**. Теперь `the plugin lifted it` печатается, если `|X − 3,33| ≤ 0,02`; расхождения
меньше 0,35× молчат; большие подписаны `this is not the plugin`; отсутствие просьбы приложения —
`never reported a zoom request of its own`.

### Резкость измеряется, а не обсуждается

`tools/sharpness.py`: 12 равномерно взятых кадров, grayscale, приведение к общей ширине, дисперсия
лапласиана, медиана + разброс + дрожание, сравнение двух файлов отношением медиан. Метрика чувствительна
к шуму и освещению, поэтому сравнивать ею можно только два ролика, снятые подряд в одном месте — ровно
тот эксперимент, который нужен для 4.0.

## 3.9: классы, которых нет на телефоне, и как всё-таки увидеть модуль

### Ошибка, которую надо запомнить

Весь план 3.8 («читать `CameraActiveLens.get()`, хукать `CameraLensSwitcher.setZoom`») опирался на
исходники с GitHub. У них один коммит — `chore: release exteraGram 13.2.2 source` от 24.11.2026: это
**снимок 13.2.2**, а не код установленной 13.1.1. В 13.1.1 ни `CameraActiveLens`, ни
`CameraLensSwitcher`, ни `CameraLensStops` не найдены: журнал показал `missing: setZoom` и
`ClassNotFoundException` на загрузке класса. Правильный вывод был не «R8 переименовал метод», а
«плагин смотрит в версию приложения, которой нет на устройстве». С 3.9 первая строка записки содержит
`app <versionName> (<versionCode>)` — чтобы такие выводы снова упирались в факт, а не в догадку.

### Где теперь зум

Один живой перехват вместо двух: `CameraXSession.setZoomRatio(float)`. Он покрыл и кнопки, и щипок
(все 456 изменений журнала 3.8 пришли из него, помеченные `(session)`), поэтому снятая мишень ничего
не потеряла. Хуков 14 — и журнал пишет `hooks 14 of 14`, а не «missing».

### Как узнать, каким модулем телефон стримит, если приложение не знает

Плагин делает ровно то, что делает сам `CameraActiveLens` в новых версиях: читает
`CaptureResult.LOGICAL_MULTI_CAMERA_ACTIVE_PHYSICAL_ID` из результата съёмки. Отличия два.

1. Метод `onCaptureCompleted(session, request, result)` ищется **у реального класса колбэка**, а не
   по имени класса: имена CameraX в этом APK проверить нечем. Подъём по иерархии до 8 шагов,
   `ABSTRACT`/`SYNTHETIC` пропускаются.
2. Подписка **выключена по умолчанию** (`result_probe`). Хук на класс, который найден в рантайме, —
   это тот же тип риска, на котором 3.7 уехала в безопасный режим, а платит за него всем журналом.
   Включённая подписка даёт в конце записки карту:

   ```
   lens map: module 2: 0.88-3.02x, module 3: 3.04-10.00x - the HAL switches by itself, ...
   ```

   Она отвечает на вопрос 4.0 прямым текстом: есть в карте модуль 3 — порог подобран верно и выше
   2,97× HAL переключается; один модуль на всём диапазоне — крат не рычаг, и надо менять размер
   потока (следующая ветка: `Preview`/`VideoCapture` resolution).

### Побочный вывод: в 13.2.2 приложение делает это само

`CameraLensSwitcher` в 13.2.2 — готовый «пинатель» HAL: `STUCK_MARGIN = 1.15`, `MAX_KICKS = 2`,
`RAMP_MS = 120`, состояние в `camera_lens_guard_*`. Ровно та идея, что и в `lifted_zoom`: если
 модуль не переключился на ожидаемый, дослать зум чуть выше. Отсюда дешёвый эксперимент вне плагина:
обновить exteraGram до 13.2.2 и снять кружок на 3× без него. Мыло исчезнет — значит телефон сам
умеет, и задаче 4.0 достаточно не мешать; останется мыльным — значит у Vivo-прошивки порог другой, и
нужна карта модулей из `result_probe`.

## 3.8: урок безопасного режима — и почему зум правится именно в классах приложения

### Что произошло в 3.7

Журнал 3.7 оборвался на `menu item added`, после чего приложение ушло в безопасный режим.
Состояние тумблера в журнале — `telephoto lift off`, то есть подъём зума не выполнялся никогда:
падал не код, а **сам факт хука** на `android.hardware.camera2.CaptureRequest$Builder.build()`.
Тот же класс уже убивал нас нативным крашем в 2.x (`set`). Вывод, зафиксированный в исходнике:
`CaptureRequest$Builder` в этой сборке хуковать нельзя ни под каким предлогом — ни `set`, ни
`build`. (Для сравнения: `CameraDeviceImpl.createCaptureRequest` и
`CameraCaptureSessionImpl.setRepeatingRequest` живут без единого падения через несколько журналов,
поэтому они остались.)

Почему это вообще возможно: `CaptureRequest$Builder` — класс бутимеджа, его методы инлайнятся и
используются самим фреймворком ещё до того, как процесс готов принять hook-callback; попытка
подменить метод превращается в разыменование чего-то уже «вжатого» в другой код. Практический
критерий для плагина: **хукаем либо классы приложения, либо уже проверенные impl-классы, и никогда
— классы, которые фреймворк использует в собственных конструкторах/билдерах.**

### Где теперь зум

| Метод | Кто зовёт | Частота | Что делаем |
|---|---|---|---|
| `CameraLensSwitcher.setZoom(float)` | `InstantCameraZoomSlider` (кнопки, щипок, свайп) | на изменение + рампа раз в 33 мс | измеряем, поднимаем `param.args[0]` |
| `CameraXSession.setZoomRatio(float)` | `InstantCameraZoomSlider.sendRatioZoom` | то же | вторая точка на случай другого бэкенда |
| `CameraCaptureSessionImpl.setRepeatingRequest` | CameraX | на пересборку запроса | только читаем: какое значение ушло в камеру |
| `CaptureRequest$Builder.build()` | — | — | **запрещено** |

`param.args[0]` — primitive float, поэтому замена аргумента не требует упаковки в `Float`
(в отличие от `builder.set(Key<Float>, …)`, где без `java.lang.Float` камера вернула бы
ClassCastException — тот же класс ошибки, что с `Long` в 2.4).

### Как видно, каким модулем телефон стримит (план 3.8 — не сработал на 13.1.1, см. раздел 3.9)

Из источников exteraGram **13.2.2** (файл `CameraActiveLens.java`; в установленной 13.1.1
этого класса нет, и журнал 3.8 это показал):

```java
private static final Map<String, String> ACTIVE_PHYSICAL_CAMERA_IDS = new ConcurrentHashMap<>();

public static void onCaptureResult(String logicalCameraId, TotalCaptureResult result) {
    String physicalCameraId = result.get(CaptureResult.LOGICAL_MULTI_CAMERA_ACTIVE_PHYSICAL_ID);
    ...
}
public static String get(String logicalCameraId) { ... }
```

а наполняется он из `CameraXSession:395`:

```java
new Camera2Interop.Extender<>(previewBuilder).setSessionCaptureCallback(CameraActiveLens.CAPTURE_CALLBACK);
```

Отсюда — две находки сразу:

1. Плагин может читать `CameraActiveLens.get(cam_id)` без всякого хука: это обычный статический
   метод приложения. Так мы получаем тот самый `→ the HAL streams module 3`.
2. Если в сборке нет `Camera2Interop$Extender` (мы установили это в 2.x на exteraGram 13.1.1),
   callback не ставится, кэш пуст, и `CameraLensSwitcher` **сам не видит переключений**:
   `activeLensIndex(null) = −1` → `isExpectedLens()` возвращает true → «пинок» HAL не происходит.
   Более того, логика пинка в `onStuckCheck()` дополнительно закрыта условием `guardKey == null`
   и настройкой `camera_lens_guard_…`, куда приложение записывает `Build.FINGERPRINT` только после
   того, как однажды увидело смену линзы. То есть на Vivo X300 в 13.1.1 переключатель линз
   изначально в режиме «ничего не вижу, ничего не делаю».

Именно поэтому 4.0 — не «заставить приложение переключиться», а **дать ему значение, при котором
HAL переключится сам**: `lifted_zoom` поднимает ratio выше оптического отношения перископа
(2,97 → 3,33), не трогая ни UI, ни внутренние состояния приложения. Если `the HAL streams module 3`
появится в журнале с включённым тумблером — цепочка доказана целиком, и можно будет подумать
о том, чтобы вернуть приложению зрение (тот же `CameraActiveLens.onCaptureResult` плагин может
подкармливать сам, если найдётся способ получать `TotalCaptureResult` без хуков на билдеры).

### Что дальше

- Если 3.8 снова упадёт — виновник может быть только `CameraCaptureSessionImpl.setRepeatingRequest`
  (единственный оставшийся framework-хук в этом пути), и он будет удалён первым.
- Если `zoom: the camera is told …` перестаёт совпадать с `zoom: the app asks for …`, значит
  CameraX пересобирает запрос сам и наш подъём теряется — тогда точка правки переезжает выше
  (в `applyZoom` слайдера), что тоже безопасно: это класс приложения.
