"""Smoke test for round_cam_vivo.plugin without an Android device.

Stubs the Chaquopy / exteraGram SDK modules, loads the plugin as a Python module
and exercises the pure-Python paths (settings, defaults, journal, watchdog state).
Run: python3 tests/smoke_test.py
"""
import importlib.machinery
import importlib.util
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN = os.path.join(ROOT, "round_cam_vivo.plugin")


# ---------- stubs ----------
class _Any:
    def __init__(self, *a, **kw):
        self.args = a
        self.kw = kw

    def __getattr__(self, name):
        return _Any()

    def __call__(self, *a, **kw):
        return _Any()

    def __eq__(self, other):
        return isinstance(other, _Any)

    def __hash__(self):
        return 0

    def __bool__(self):
        return False

    def __iter__(self):
        return iter(())

    def __str__(self):
        return ""


def _module(name, **attrs):
    mod = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(mod, key, value)
    sys.modules[name] = mod
    return mod


class Setting:
    def __init__(self, **kw):
        self.__dict__.update(kw)


class MenuItemData:
    def __init__(self, **kw):
        self.__dict__.update(kw)


class MenuItemType:
    DRAWER_MENU = "drawer"


class BasePlugin:
    def __init__(self):
        self.settings = {}
        self.logs = []

    def get_setting(self, key, default=None):
        return self.settings.get(key, default)

    def set_setting(self, key, value, reload_settings=False):
        self.settings[key] = value

    def hook_method(self, method, hook, priority=0):
        return ("hook", hook, method)

    def unhook_method(self, ref):
        pass

    def log(self, msg):
        self.logs.append(msg)

    def add_menu_item(self, item):
        if not hasattr(self, "menu_items"):
            self.menu_items = []
        self.menu_items.append(item)
        return item.item_id

    def remove_menu_item(self, item_id):
        if hasattr(self, "menu_items"):
            self.menu_items = [i for i in self.menu_items if i.item_id != item_id]


class MethodHook:
    def before_hooked_method(self, param):
        pass

    def after_hooked_method(self, param):
        pass


def jclass(name):
    raise RuntimeError("no Java in this test")


def jarray(_type):
    def make(values):
        return list(values)
    return make


def jfloat(v):
    return float(v)


def jint(v):
    return int(v)


class ClassCastException(Exception):
    """Stand-in for the camera rejecting a Long where an Integer is required."""


class FakeParam:
    """Stand-in for Chaquopy's hooked-method parameter object."""

    def __init__(self, *args):
        self.args = list(args)
        self.result = None
        self._has_result = False

    def setResult(self, value):  # noqa: N802 - Java naming
        self.result = value
        self._has_result = True

    def getResult(self):
        return self.result


_module("android_utils", copy_to_clipboard=lambda *_: None,
        run_on_ui_thread=lambda *_: None)
_module("base_plugin", BasePlugin=BasePlugin, MethodHook=MethodHook,
        MenuItemData=MenuItemData, MenuItemType=MenuItemType)
_module("java", jarray=jarray, jclass=jclass, jfloat=jfloat, jint=jint)
_module("ui")
_module("ui.bulletin", BulletinHelper=_Any())
_module("ui.settings", Divider=Setting, Header=Setting, Selector=Setting,
        Switch=Setting, Text=Setting)
_module("org")


def load_plugin():
    spec = importlib.util.spec_from_loader(
        "round_cam_vivo", importlib.machinery.SourceFileLoader("round_cam_vivo", PLUGIN))
    mod = importlib.util.module_from_spec(spec)
    sys.modules["round_cam_vivo"] = mod
    spec.loader.exec_module(mod)
    return mod


def main():
    mod = load_plugin()

    # facing constants: CameraMetadata.LENS_FACING_FRONT = 0, LENS_FACING_BACK = 1
    assert mod.LENS_FACING_FRONT == 0
    assert mod.LENS_FACING_BACK == 1

    # metadata
    assert mod.__id__ == "round_cam_vivo"
    assert mod.__version__ == "3.18"

    assert mod.__category__ == ["media"]
    assert "Vivo" in mod.__name__

    plugin = mod.RoundCamVivoPlugin()
    plugin.clear_state()

    # settings: every switch/selector must have a key, and the Vivo defaults must hold
    items = plugin.create_settings()
    keys = {getattr(i, "key", None): i for i in items if getattr(i, "key", None)}
    expected = {
        "front_no_60": True,
        "front_no_stab": False,
        "front_stab_keys": False,  # the front camera stays with CameraX unless the user asks
        "force_stab": True,
        "ois": True,
        "rear_no_60": False,
        "tele_stop": False,
        # 3.13: выключен. Журнал 3.12 прочитал id модулей прямо из результатов съёмки: модуль 2
        # держал 0.76-10.00x, модуль 4 — 0.67-1.68x, модуль 3 не появился ни разу. Крат здесь линзу
        # не выбирает, значит подъём только режет тот же сенсор сильнее и молча меняет кадр 3x.
        "tele_lift": False,
        # 3.11: on by default. Three journals came with the readout off because the user cannot
        # reach the settings screen; without it 4.0 cannot be answered at all. The safety net is
        # the probe_live marker, not the default (see the unfinished-run test below).
        "result_probe": True,
        # 3.14: включён. Единственный рычаг, оставшийся после того, как журнал закрыл крат:
        # размер потока, который умеет только перископ. После TELE_STREAM_TRIES отказов выключается
        # сам — тумблер с телефона никто не просит искать.
        "tele_stream": True,
        # 3.15: плашка с итогом по кружку на 3×. Только показ: журнал пишется всегда.
        "round_verdict": True,
        "uw_720p": False,
        "dual_force": False,
        "stab_over_dual": True,
        "watchdog": True,
        "defer_sweep": True,
    }
    assert set(expected) == set(keys), (sorted(expected), sorted(keys))
    for key, default in expected.items():
        assert keys[key].default == default, (key, keys[key].default, default)

    # settings screen can be translated and hidden switches are dropped
    plugin.absent = ("opticalZoomRatios", "buildPreview")
    hidden_keys = {getattr(i, "key", None) for i in plugin.create_settings()}
    assert "tele_stop" not in hidden_keys
    assert "force_stab" in hidden_keys  # missing buildPreview must not hide the main fix

    # seamless switching: as in the app by default, not "always off"
    assert plugin.dual_mode() == mod.DUAL_AS_APP
    assert plugin.dual_force() is False

    # stabilization wins over seamless: the app disables stabilization in dual mode,
    # so the round camera must get a single camera while stabilization is on
    assert plugin.stab_over_dual() is True
    hook = mod.DualAvailableHook(plugin)
    param = FakeParam()
    hook.before_hooked_method(param)
    assert param.result is False
    assert any("seamless switching is off" in line for line in plugin.journal)

    # ...unless the user asks for seamless switching
    plugin.settings = {"stab_over_dual": False}
    assert plugin.stab_over_dual() is False
    param = FakeParam()
    hook.before_hooked_method(param)
    assert param.result is None
    # ...or turns stabilization off altogether
    plugin.settings = {"force_stab": False}
    assert plugin.stab_over_dual() is False
    plugin.settings = {}

    # watchdog / sweep paths with no camera open
    assert plugin.defer_sweep() is False
    assert plugin.get_setting("uw_720p", False) is False
    plugin.preview_sizes(None, None)
    assert plugin.lens_stops(None) is None
    # tele_stop off -> native stops are kept, but they are written to the journal
    assert plugin.lens_stops([1.0, 4.29], "0") is None
    assert any("zoom stops" in line and "1× (main), 4.29× (telephoto)" in line for line in plugin.journal)
    # tele_stop on -> the Pixel 4.29x -> 5x rewrite
    plugin.settings = {"tele_stop": True}
    assert plugin.lens_stops([1.0, 4.29], "0") == [1.0, 5.0]
    # the Vivo X300 truth: 0.65× is the ultrawide, 3× is the periscope, there is no 6× module
    assert plugin.lens_name(0.65) == "ultrawide" and plugin.lens_name(1.0) == "main"
    assert plugin.lens_name(3.0) == "telephoto" and plugin.lens_name(6.0) == "telephoto crop"
    # physical=none on the X300: above 1x there is no lens behind the button, only a sensor crop
    assert plugin.lens_name(0.65, False) == "wider FOV" and plugin.lens_name(3.0, False) == "digital crop"
    assert plugin.lens_name(10.0, False) == "digital crop"
    plugin.settings = {}

    # with the rear forced to 30 fps the encoder must not be pushed to 60 (double frames in the file)
    class _View:
        useCamera2 = False
        cameraXSession = _Any()
    orig_field, orig_dual, orig_jnum = mod.get_field, mod.is_dual, mod.jnum
    mod.get_field = lambda obj, name: getattr(obj, name)
    mod.is_dual = lambda session: False
    mod.jnum = lambda v: 30
    plugin.settings = {"rear_no_60": True}
    plugin.config_call = lambda name: True
    assert plugin.encoder_fps(_View()) is None
    assert any("recording at 30 fps" in line for line in plugin.journal)
    mod.get_field, mod.is_dual, mod.jnum = orig_field, orig_dual, orig_jnum
    plugin.settings = {}

    # 3.4: capability numbers are read from CameraMetadata, never hardcoded (they move between
    # Android versions); without Java every number must degrade to n<number> instead of a wrong name
    assert mod.cap_values() == {}
    assert mod.cap_names([0, 11, 18]) == "n0,n11,n18"
    assert mod.cap_names([]) == "-"

    class _Chars:
        def __init__(self, ids, size=None, boom=False):
            self.ids, self.size, self.boom = ids, size, boom

        def getPhysicalCameraIds(self):  # noqa: N802
            if self.boom:
                raise RuntimeError("SecurityException")
            if self.size is not None:
                return _SizedSet(self.size)
            return self.ids

    class _SizedSet:
        """java.util.Set-like: size() есть, итерировать our array-reader не умеет."""

        def __init__(self, n):
            self.n = n

        def size(self):
            return self.n

    assert mod.RoundCamVivoPlugin.camera_shape(_Chars([])) == ([], "")
    assert mod.RoundCamVivoPlugin.camera_shape(_Chars([], size=0)) == ([], "count=0")
    ids, note = mod.RoundCamVivoPlugin.camera_shape(_Chars([], size=2))
    assert ids == [] and note.startswith("iteration failed"), note
    ids, note = mod.RoundCamVivoPlugin.camera_shape(_Chars([], boom=True))
    assert ids == [] and note.startswith("error"), note
    # a stream map we cannot read must not break the report
    assert mod.RoundCamVivoPlugin.stream_note(_Chars([])).startswith("streams=?")
    # a Set of ids now survives java_items (this is what silently returned [] up to 3.3)
    class _Set:
        def __init__(self, items):
            self.items = items

        def size(self):
            return len(self.items)

        def iterator(self):
            it = iter(self.items)

            class _It:
                def hasNext(self):  # noqa: N802
                    try:
                        _It.nxt = next(it)
                        return True
                    except StopIteration:
                        return False

                def next(self):  # noqa: N802
                    return _It.nxt
            return _It()

    ids, note = mod.RoundCamVivoPlugin.camera_shape(_Chars(_Set(["2", "3"])))
    assert ids == ["2", "3"], (ids, note)

    # the stops verdict distinguishes "no sub-cameras" from "could not read them"
    chars_of, shape = plugin.characteristics_of, plugin.camera_shape
    plugin.characteristics_of = lambda cam_id: _Any()
    plugin.camera_shape = lambda chars: ([], "count=0")
    plugin.journal, plugin.logged_once = [], set()
    plugin.lens_stops([0.7, 1.0, 3.0], "0", 10.0)
    assert any("3× (digital crop)" in line and "no sub-cameras" in line for line in plugin.journal)
    plugin.camera_shape = lambda chars: ([], "iteration failed (size=2)")
    plugin.logged_once = set()
    plugin.journal = []
    plugin.lens_stops([0.7, 1.0, 3.0], "0", 10.0)
    assert any("could not be read" in line and "3× (telephoto)" in line for line in plugin.journal)
    plugin.camera_shape = lambda chars: (["2", "3"], "count=2")
    plugin.logged_once = set()
    plugin.journal = []
    plugin.lens_stops([0.7, 1.0, 3.0], "0", 10.0)
    assert any("the telephoto module is exposed: 2, 3" in line
               and "3× (telephoto)" in line for line in plugin.journal)
    del plugin.camera_shape, plugin.characteristics_of
    plugin.camera_shape, plugin.characteristics_of = shape, chars_of

    # 3.9: the repeating request shows the ratio that really reaches the camera. Which sub-camera
    # streams cannot be asked of the app in this build (CameraActiveLens is not loadable — journal
    # 3.8), so the plugin reads it from the capture results instead, behind an opt-in switch.
    saved_field = mod.static_field
    mod.static_field = lambda cls_name, name: "zoom-key" if name == "CONTROL_ZOOM_RATIO" else _Any()

    class _Request:
        ratio = 1.0

        def get(self, key):
            return self.ratio

    plugin.ctx = [{"s": _Any(), "t0": 0.0, "applied": set()}]
    plugin.journal, plugin.logged_once = [], set()
    plugin.zoom_key, plugin.zoom_logged = None, 0
    plugin.zoom_last_ask = None
    plugin.zoom_min = plugin.zoom_max = None
    req = _Request()
    plugin.observe_repeating(req)
    assert any("never reported a zoom request of its own" in line
               for line in plugin.journal), plugin.journal
    plugin.observe_repeating(req)  # same ratio -> no new line
    assert len([line for line in plugin.journal if "the camera is told" in line]) == 1
    req.ratio = 1.04  # the zoom animation moves in hundredths; only real steps get logged
    plugin.observe_repeating(req)
    assert len([line for line in plugin.journal if "the camera is told" in line]) == 1
    req.ratio = 2.96
    plugin.zoom_last_ask = 2.96   # the app really asked for this: repeating it is not news
    plugin.observe_repeating(req)
    assert len([line for line in plugin.journal if "the camera is told" in line]) == 1, plugin.journal
    assert plugin.zoom_session == 2.96
    assert plugin.zoom_session_min == 1.0 and plugin.zoom_session_max == 2.96
    # a lifted request is the one case where a second line is worth having
    plugin.tele_pid, plugin.tele_ratio = "3", 2.97
    plugin.tele_cam = "0"
    plugin.journal = []
    plugin.zoom_session_key = None
    plugin.zoom_last_ask = 2.96
    plugin.lift_step = 0
    req.ratio = plugin.lift_target()          # 3.33x on step 0
    plugin.observe_repeating(req)
    assert any("the camera is told 3.33x, although the app asked 2.96x: the plugin lifted it" in line
               for line in plugin.journal), plugin.journal
    assert plugin.zoom_session_max == 2.97 * mod.LIFT_LADDER[0]
    plugin.journal = []
    plugin.lift_step = 1                      # attribution follows the step, not the constant
    plugin.zoom_session_key = None
    req.ratio = plugin.lift_target()
    plugin.observe_repeating(req)
    assert any("the camera is told 3.71x, although the app asked 2.96x: the plugin lifted it" in line
               for line in plugin.journal), plugin.journal
    plugin.lift_step = 0

    # the lens probe: off by default, and it never tries twice after a refusal
    plugin.probe_ref, plugin.key_lens, plugin.key_ratio = None, None, None
    plugin.settings["result_probe"] = False
    plugin.arm_lens_probe(_Any())
    assert plugin.probe_ref is None and plugin.journal[-1].find("lens:") < 0
    # 3.11: with the setting at its default the probe arms itself — no settings screen needed
    plugin.settings.pop("result_probe", None)
    plugin.probe_ref, plugin.lens_probe_state = None, None
    plugin.find_capture_callback = lambda clazz: _Any()
    saved_field = mod.static_field
    mod.static_field = lambda cls_name, name: "zoom-key" if name == "CONTROL_ZOOM_RATIO" else _Any()

    class _Callback:
        def getClass(self):
            return _Any()

    class _Result:
        def __init__(self, module, ratio):
            self.module, self.ratio = module, ratio

        def get(self, key):
            return self.ratio if key == "zoom-key" else self.module

    plugin.arm_lens_probe(_Callback())
    assert plugin.probe_ref is not None and plugin.probe_ref is not False, plugin.probe_ref
    assert any("callback class" in line for line in plugin.journal), plugin.journal
    assert plugin.settings.get("probe_live")            # метка «сессия не закрыта» поставлена
    # и снимается, когда камера закрылась сама
    plugin.settings["probe_live"] = 0
    plugin.probe_ref, plugin.lens_probe_state, plugin.probe_blocked = None, None, False
    # 3.12: журнал 3.11 убил readout нашей же ошибкой — CaptureRequest$Key ушёл в CaptureResult.get().
    # Ключи теперь проверяются по семейству, а недостающий собирается самим Key(name, type).
    class _Key:
        def __init__(self, family, tag):
            self.family, self.tag = family, tag

        def getClass(self):
            return self

        def getName(self):
            return "android.hardware.camera2." + self.family

        def __str__(self):
            return "key:" + self.tag

    assert mod.key_family(_Key("CaptureRequest$Key", "x")) == "request"
    assert mod.key_family(_Key("CaptureResult$Key", "x")) == "result"
    assert mod.key_family(None) == "unknown"

    saved_static, saved_new, saved_class = mod.static_field, mod.new_instance, mod.java_class
    mod.java_class = lambda name: _Key("Class", name)      # в тесте нет ни Java, ни Class.forName
    mod.static_field = lambda cls_name, name: _Key("CaptureRequest$Key", name)   # чужое семейство
    built = []
    mod.new_instance = lambda cls_name, tag, klass: built.append(tag) or _Key("CaptureResult$Key", tag)
    made = mod.result_key("CONTROL_ZOOM_RATIO", mod.META_ZOOM_RATIO, "java.lang.Float")
    assert made is not None and made.family == "CaptureResult$Key"
    assert mod.META_ZOOM_RATIO in built, built          # собран собственный ключ, чужой не отдали
    mod.static_field = lambda cls_name, name: _Key("CaptureResult$Key", name)
    built = []
    got = mod.result_key("LOGICAL_MULTI_CAMERA_ACTIVE_PHYSICAL_ID", mod.META_ACTIVE_ID,
                         "java.lang.String")
    assert got.tag == "LOGICAL_MULTI_CAMERA_ACTIVE_PHYSICAL_ID" and built == []
    mod.static_field, mod.new_instance, mod.java_class = saved_static, saved_new, saved_class

    # отказ одного ключа не имеет права заглушить другой: крат падает, модуль живёт
    plugin.clear_state()
    plugin.ctx = [{"s": _Any(), "t0": 0.0, "applied": set()}]
    plugin.probe_ref, plugin.key_names_done = "ref", True
    plugin.key_lens, plugin.key_ratio, plugin.key_ask, plugin.key_crop = (
        _Key("CaptureResult$Key", "id"), _Key("CaptureResult$Key", "zoom"),
        _Key("CaptureRequest$Key", "zoom"), None)
    plugin.tele_pid, plugin.tele_ratio = "3", 2.97
    plugin.lift_step, plugin.lift_locked, plugin.lift_maxed, plugin.lift_stuck = 0, False, False, 0
    plugin.lens_last, plugin.lens_range, plugin.lens_seen, plugin.lens_named = None, {}, 0, 0

    class _BadResult:
        def get(self, key):
            if key.tag == "id":
                return "3"
            raise TypeError("Cannot convert CaptureRequest$Key object to "
                            "android.hardware.camera2.CaptureResult$Key")

    class _GoodRequest:
        def get(self, key):
            return 3.33

    plugin.journal = []
    plugin.observe_capture_result(_BadResult(), _GoodRequest())
    assert plugin.probe_ref == "ref", plugin.probe_ref          # подписка жива
    assert plugin.lens_named == 1 and plugin.lens_seen == 1
    assert any("the HAL streams module 3" in line for line in plugin.journal), plugin.journal
    assert any("found the switch point" in line for line in plugin.journal), plugin.journal
    assert any("the zoom is not readable from the result" in line for line in plugin.journal), \
        plugin.journal

    # а вот если не читается сам id модуля — readout глушится, и это правда
    plugin.probe_ref, plugin.key_lens = "ref", _Key("CaptureResult$Key", "id")
    plugin.journal = []

    class _Blind:
        def get(self, key):
            raise TypeError("nope")

    plugin.observe_capture_result(_Blind(), _GoodRequest())
    assert plugin.probe_ref is False
    assert any("do not carry the sub-camera id" in line for line in plugin.journal), plugin.journal
    plugin.clear_state()

    # 3.13: журнал 3.12 поймал расхождение — в сессию ушло 3.33x, а результат вернул 2.08x, и из-за
    # этого лесенка не шагнула ни на ступень. Считаться она обязана по запросу.
    plugin.clear_state()
    plugin.ctx = [{"s": _Any(), "t0": 0.0, "applied": set()}]
    plugin.probe_ref, plugin.key_names_done, plugin.key_names_named = "ref", True, True
    plugin.key_lens = _Key("CaptureResult$Key", "id")
    plugin.key_ratio = _Key("CaptureResult$Key", "zoom")
    plugin.key_ask = _Key("CaptureRequest$Key", "zoom")
    plugin.key_crop = None
    plugin.tele_pid, plugin.tele_ratio = "3", 2.97
    plugin.lift_step, plugin.lift_locked, plugin.lift_maxed, plugin.lift_stuck = 0, False, False, 0

    class _Split:
        """Запрос говорит 3.33x, результат — 2.08x: ровно то, что показал журнал 3.12."""

        def get(self, key):
            return "2" if key.tag == "id" else 2.08

    class _SplitReq:
        def get(self, key):
            return 3.33

    plugin.journal, plugin.lens_last, plugin.lens_range = [], None, {}
    plugin.observe_capture_result(_Split(), _SplitReq())
    assert plugin.lens_range["2"] == (3.33, 3.33), plugin.lens_range      # не 2.08
    assert any("the request says 3.33x but the result reports 2.08x" in line
               for line in plugin.journal), plugin.journal
    plugin.journal = []
    plugin.lens_last = "2"
    for _ in range(mod.LIFT_PATIENCE):
        plugin.observe_capture_result(_Split(), _SplitReq())
    assert plugin.lift_step == 1, plugin.lift_step
    assert any("the plugin tries 3.71x" in line for line in plugin.journal), plugin.journal
    plugin.clear_state()

    # чем закончилась слепота — двумя разными строками, а не одной общей
    plugin.probe_ref = "ref"
    plugin.lens_seen, plugin.lens_named = 0, 0
    plugin.journal = []
    plugin.lens_blind_note()
    assert any("no capture result reached the plugin" in line
               for line in plugin.journal), plugin.journal
    plugin.lens_seen, plugin.lens_named = 14, 0
    plugin.journal = []
    plugin.lens_blind_note()
    assert any("14 capture results were read — none of them named a sub-camera" in line
               for line in plugin.journal), plugin.journal
    plugin.lens_seen, plugin.lens_named = 14, 3
    plugin.journal = []
    plugin.lens_blind_note()
    assert plugin.journal == []
    plugin.clear_state()

    # перечень тегов — один раз, и он отвечает, виноваты мы или HAL
    plugin.probe_ref, plugin.key_names_done = "ref", False
    plugin.journal = []

    class _Tag:
        def __init__(self, name):
            self.name = name

        def getName(self):
            return self.name

    class _Tags:
        def __init__(self, tags):
            self.tags = tags

        def getKeys(self):
            return self.tags

        def get(self, key):
            return None

    plugin.probe_key_names(_Tags([_Tag(mod.META_ACTIVE_ID), _Tag(mod.META_ZOOM_RATIO),
                                  _Tag("android.noise.frame")]))
    # 3.14: за «of interest» идёт вторая строка — про приватные теги HAL, поэтому берём нужную
    line = [x for x in plugin.journal if "carries 3 tags" in x][-1]
    assert "the first result carries 3 tags" in line and "activePhysicalId" in line, line
    assert "zoomRatio" in line, line
    # 3.13: фронталка не логическая, её список ничего не доказывает — теги тыла перечисляются
    # отдельной строкой, на первом ответе с названным модулем
    plugin.journal = []
    plugin.clear_state()
    plugin.ctx = [{"s": _Any(), "t0": 0.0, "applied": set()}]
    plugin.probe_ref, plugin.key_names_done, plugin.key_names_named = "ref", False, False
    plugin.key_lens, plugin.key_ratio, plugin.key_ask, plugin.key_crop = (
        _Key("CaptureResult$Key", "id"), _Key("CaptureResult$Key", "zoom"), None, None)

    class _Rear:
        def __init__(self, tags):
            self.tags = tags

        def getKeys(self):
            return self.tags

        def get(self, key):
            return "2" if key.tag == "id" else 1.0

    plugin.observe_capture_result(
        _Rear([_Tag(mod.META_ACTIVE_ID), _Tag("android.noise.frame")]), None)
    got = [line for line in plugin.journal if "carries 2 tags" in line]
    assert len(got) == 2, plugin.journal              # первый ответ + ответ с названным модулем
    assert "the first result naming module 2 carries 2 tags" in got[1], plugin.journal
    assert "activePhysicalId" in got[1], got[1]
    assert plugin.key_names_named is True and plugin.key_names_done is True
    plugin.journal = []
    plugin.key_names_done = False
    plugin.probe_key_names(_Tags([_Tag("android.noise.frame")]))
    assert any("none of activePhysicalId" in line for line in plugin.journal), plugin.journal
    plugin.journal = []
    plugin.key_names_done = False

    class _NoKeys:
        def getKeys(self):
            raise TypeError("getKeys is not here")

    plugin.probe_key_names(_NoKeys())
    assert any("cannot list its own tags" in line for line in plugin.journal), plugin.journal
    plugin.clear_state()

    # кроп: второй признак, независимый от id модуля
    plugin.probe_ref, plugin.key_names_done = "ref", True
    plugin.ctx = [{"s": _Any(), "t0": 0.0, "applied": set()}]
    plugin.key_lens, plugin.key_ratio, plugin.key_ask = _Key("CaptureResult$Key", "id"), None, None
    plugin.key_crop = _Key("CaptureResult$Key", "crop")

    class _Rect:
        def __init__(self, w, h):
            self.w, self.h = w, h

        def width(self):
            return self.w

        def height(self):
            return self.h

    class _CropResult:
        def __init__(self, rect, module="2"):
            self.rect, self.module = rect, module

        def get(self, key):
            return self.rect if key.tag == "crop" else self.module

    plugin.journal = []
    plugin.observe_capture_result(_CropResult(_Rect(4096, 3072), "2"))
    assert any("cropped to 4096x3072" in line and "widest crop of this session" in line
               for line in plugin.journal), plugin.journal
    plugin.observe_capture_result(_CropResult(_Rect(1365, 1024), "2"))
    assert any("cropped to 1365x1024, 11% of the widest crop in this session" in line
               for line in plugin.journal), plugin.journal
    plugin.observe_capture_result(_CropResult(_Rect(1365, 1024), "2"))   # без изменений — без строки
    assert len([x for x in plugin.journal if "cropped to" in x]) == 2, plugin.journal
    plugin.clear_state()

    # 3.11 страховка: прошлый запуск оставил открытую камеру -> в этом запуске не подписываемся
    plugin.settings["probe_live"] = mod.now()
    plugin.journal = []
    plugin.on_plugin_load()
    assert plugin.probe_blocked is True
    assert any("previous run left an open camera" in line for line in plugin.journal), plugin.journal
    assert plugin.settings["probe_live"] == 0           # метка сброшена, дальше как обычно
    plugin.arm_lens_probe(_Callback())
    assert plugin.probe_ref is None                     # и подписки нет
    plugin.probe_blocked = False
    plugin.journal = []
    plugin.settings["probe_live"] = mod.now() - 4000.0   # старая метка — не краш, а просто давний запуск
    plugin.on_plugin_load()
    assert plugin.probe_blocked is False
    mod.static_field = saved_field
    # on_plugin_load чистит состояние — вернём то, на что смотрят следующие проверки
    plugin.ctx = [{"s": _Any(), "t0": 0.0, "applied": set()}]
    plugin.tele_pid, plugin.tele_ratio, plugin.lift_step = "3", 2.97, 0
    plugin.lift_locked, plugin.lift_maxed, plugin.lift_stuck = False, False, 0
    plugin.probe_logged, plugin.lens_last, plugin.lens_range = 0, None, {}

    class _Callback:
        def getClass(self):
            return _Any()

    class _Result:
        def __init__(self, module, ratio):
            self.module, self.ratio = module, ratio

        def get(self, key):
            return self.ratio if key == "zoom-key" else self.module

    plugin.settings["result_probe"] = True
    plugin.find_capture_callback = lambda clazz: None      # build without the callback method
    plugin.arm_lens_probe(_Callback())
    assert plugin.probe_ref is False
    assert any("no onCaptureCompleted" in line for line in plugin.journal), plugin.journal
    plugin.journal = []
    plugin.arm_lens_probe(_Callback())   # refusal is remembered, not retried per frame
    assert plugin.journal == []
    plugin.probe_ref, plugin.find_capture_callback = None, lambda clazz: _Any()
    plugin.arm_lens_probe(_Callback())
    assert plugin.probe_ref is not None and plugin.probe_ref is not False
    assert any("watches the capture results" in line for line in plugin.journal), plugin.journal
    # 3.11: an off-target frame is not evidence about the lift, so it must not move the ladder
    plugin.journal, plugin.lens_last, plugin.lens_range = [], None, {}
    plugin.lift_step, plugin.lift_stuck, plugin.lift_locked = 0, 0, False
    plugin.zoom_session_min = plugin.zoom_session_max = 3.33
    for _ in range(mod.LIFT_PATIENCE):
        plugin.observe_capture_result(_Result("2", 6.0))    # the user pinched to 6x on cam 0
    assert plugin.lift_step == 0 and plugin.lift_stuck == 0, (plugin.lift_step, plugin.lift_stuck)
    plugin.journal = []
    for _ in range(mod.LIFT_PATIENCE):
        plugin.observe_capture_result(_Result("2", None))   # no ratio in the result, session says 3.33
    assert plugin.lift_step == 1, plugin.lift_step          # so the observer is trusted
    plugin.lift_step, plugin.lift_stuck, plugin.lift_locked = 0, 0, False
    plugin.journal, plugin.lens_last, plugin.lens_range = [], None, {}
    plugin.observe_capture_result(_Result("2", 1.0))
    plugin.observe_capture_result(_Result("2", 2.96))     # same module: no second line
    plugin.observe_capture_result(_Result("3", 3.33))
    plugin.observe_capture_result(_Result("3", 10.0))
    got = [line for line in plugin.journal if "the HAL streams module" in line]
    assert len(got) == 2 and "module 2 at 1.00x" in got[0] and "module 3 at 3.33x" in got[1], got
    assert plugin.lens_range["2"][1] == 2.96 and plugin.lens_range["3"][1] == 10.0
    plugin.journal = []
    plugin.lens_map_summary()
    # 3.13: если перископ в карте есть — это и есть ответ 4.0, и строка обязана это назвать
    assert any("lens map: module 2: 1.00-2.96x, module 3: 3.33-10.00x" in line
               and "the periscope (module 3) does stream" in line
               for line in plugin.journal), plugin.journal
    assert plugin.lens_range == {}
    plugin.journal = []
    plugin.lens_range = {"2": (1.0, 10.0)}
    plugin.lens_map_summary()
    # 3.13: с известным перископом строка обязана называть его по имени, а не прятать за «whole range»
    assert any("one module served the zoom range" in line and "module 3 never appeared" in line
               for line in plugin.journal), plugin.journal
    plugin.journal = []
    plugin.probe_ref, plugin.lens_range = None, {}
    plugin.lens_map_summary()
    assert plugin.journal == []          # nothing measured: nothing claimed
    plugin.settings["result_probe"] = False

    # the plateau matters more than the ramp: the summary keeps it even after the line cap
    plugin.tele_pid, plugin.tele_ratio = "3", 2.97
    plugin.zoom_min, plugin.zoom_max = 1.0, 2.96   # их считает slider-хук, не repeating request
    plugin.journal = []
    plugin.zoom_summary()
    assert any("between 1.00x and 2.96x" in line and "cam 3" in line
               and "stayed below that point" in line for line in plugin.journal), plugin.journal
    assert plugin.zoom_min is None and plugin.zoom_max is None  # counted once
    plugin.journal = []
    plugin.zoom_logged, plugin.zoom_min, plugin.zoom_max, plugin.nudge_sets = 3, 1.0, 6.0, 12
    plugin.zoom_printed = 3
    plugin.zoom_session_min = plugin.zoom_session = 1.0
    plugin.zoom_session_max = 3.33
    plugin.zoom_summary()
    # 3.11: the journal has to say which step the ladder is on and how it ended
    plugin.journal = []
    plugin.zoom_logged, plugin.zoom_min, plugin.zoom_max, plugin.nudge_sets = 2, 1.0, 2.96, 3
    plugin.zoom_printed = 2
    plugin.zoom_session_min = plugin.zoom_session_max = plugin.zoom_session = 3.33
    plugin.lift_locked = True
    plugin.zoom_summary()
    assert any("the lift stopped climbing at 3.33x, where the HAL switched" in line
               for line in plugin.journal), plugin.journal
    plugin.journal = []
    plugin.lift_locked, plugin.lift_maxed = False, True
    plugin.zoom_logged, plugin.zoom_min, plugin.zoom_max, plugin.nudge_sets = 2, 1.0, 2.96, 3
    plugin.zoom_printed = 2
    plugin.zoom_summary()
    assert any("the lift ran out of steps at 3.33x without a switch" in line
               for line in plugin.journal), plugin.journal
    plugin.lift_maxed = False
    plugin.journal = []
    plugin.zoom_logged, plugin.zoom_min, plugin.zoom_max, plugin.nudge_sets = 3, 1.0, 6.0, 12
    plugin.zoom_printed = 3
    plugin.zoom_session_min = plugin.zoom_session = 1.0
    plugin.zoom_session_max = 3.33
    plugin.zoom_summary()
    assert any("the plugin lifted 12 requests to 3.33x" in line
               and "the session was told 1.00x to 3.33x" in line
               and "3 lines printed" in line for line in plugin.journal), plugin.journal
    # 3.8 printed the LAST session value here, which was the pinch, not the plateau
    plugin.journal = []
    plugin.zoom_logged, plugin.zoom_min, plugin.zoom_max, plugin.nudge_sets = 1, 1.0, 4.0, 0
    plugin.zoom_summary()
    assert any("the request passed that point" in line for line in plugin.journal)
    # 3.10: a mismatch that is not our target is animation lag, not the plugin. The 3.9 journal
    # printed "the camera is told 2.36x, although the app asked 2.45x: the plugin lifted it" — a
    # lie, the lift never produces 2.36x. Small gaps stay silent, big ones are named as lag.
    plugin.journal = []
    plugin.zoom_key, plugin.zoom_logged, plugin.zoom_last_ask = None, 0, 2.45
    plugin.zoom_session_key, plugin.zoom_session_logged = None, 0
    req.ratio = 1.30
    plugin.observe_repeating(req)
    assert any("this is not the plugin" in line and "1.30x" in line
               for line in plugin.journal), plugin.journal
    assert not any("the plugin lifted it" in line for line in plugin.journal), plugin.journal
    plugin.journal = []
    plugin.zoom_last_ask, plugin.zoom_session_key = 2.45, None
    req.ratio = 2.40                # a hair apart: the animation, nothing to report
    plugin.observe_repeating(req)
    assert plugin.journal == [], plugin.journal
    plugin.journal, plugin.logged_once = [], set()
    plugin.zoom_last_ask, plugin.zoom_session_key = None, None
    req.ratio = 5.0                 # nothing measured: log_once, so exactly one line ever
    plugin.observe_repeating(req)
    plugin.zoom_session_key = None
    req.ratio = 6.0
    plugin.observe_repeating(req)
    assert len([line for line in plugin.journal if "never reported a zoom request" in line]) == 1
    req.ratio = None
    plugin.observe_repeating(req)
    assert any("leaves CONTROL_ZOOM_RATIO unset" in line for line in plugin.journal)
    # nothing is observed while no round camera is open
    plugin.ctx = []
    plugin.active = None
    plugin.zoom_key = None
    plugin.journal = []
    plugin.zoom_min = plugin.zoom_max = None
    req.ratio = 6.0
    plugin.observe_repeating(req)
    assert plugin.journal == [] and plugin.zoom_key is None and plugin.zoom_max is None
    mod.static_field = saved_field
    plugin.clear_state()

    # camera_line now returns the main line plus one line per sub-camera (3.5 cut cam 3 and cam 4
    # off at the journal width)
    assert mod.RoundCamVivoPlugin.log_msg.__code__.co_varnames[2] == "limit"

    # 3.5: the telephoto is identified by the field-of-view ratio, the way CameraLensStops does it
    cls = mod.RoundCamVivoPlugin
    # оптические форматы: 1/1.4" -> 11.43 мм, 1/1.95" -> 8.21 мм, 1/2.76" -> 5.80 мм диагонали
    base = cls.half_fov_tan(6.25, 11.43)          # main: 23 mm equivalent, HAL says 6.25 mm
    tele = base / cls.half_fov_tan(13.3, 8.21)    # periscope: 70 mm equivalent
    wide = base / cls.half_fov_tan(2.01, 5.80)    # ultrawide: 15 mm equivalent
    assert 2.8 < tele < 3.2, tele                 # ~3.0x: the X300 periscope
    assert 0.55 < wide < 0.8, wide                # ~0.65x: the ultrawide
    assert round(6.25 * 43.27 / 11.43) == 24      # эквивалент считается так же, как в отчёте
    assert cls.half_fov_tan(0, 1) == 0.0 and cls.sensor_diag(None) == 0.0

    # 3.8: the lift lives on the app's own zoom calls. The framework class
    # CaptureRequest$Builder cannot be hooked at all: in 3.7 that hook crashed the app into safe
    # mode even with the switch off (and hooking set() on it crashed natively back in 2.x).
    plugin.journal, plugin.logged_once = [], set()
    plugin.tele_pid, plugin.tele_ratio = "3", 2.97
    plugin.lift_step, plugin.lift_locked, plugin.lift_maxed = 0, False, False
    target = plugin.lift_target()          # 3.33x: первая ступень лесенки, а не константа
    plugin.reach_on, plugin.reach_off, plugin.reach_front, plugin.nudge_sets = False, False, False, 0
    plugin.reach_check_at = mod.now()      # состояние задаём руками, как это делает hot path

    assert plugin.lifted_zoom(2.96) is None            # the switch is off: the app is not touched
    plugin.reach_on = True
    assert abs(plugin.lifted_zoom(2.96) - target) < 0.01 and plugin.nudge_sets == 1
    assert any("instead of 2.96x" in line and "3.33x" in line for line in plugin.journal), plugin.journal
    assert plugin.lifted_zoom(target) is None          # already lifted: no second line
    assert plugin.nudge_sets == 1 and len([x for x in plugin.journal if "is lifted to" in x]) == 1
    assert plugin.lifted_zoom(1.0) is None             # the 1x button stays on the main sensor
    # 3.10: TELE_BAND 0.80 -> 0.92. The 3.9 journal lifted 401 requests in one recording because
    # everything above 2.38x was pulled to 3.33x, including pinch values nowhere near telephoto.
    assert plugin.lifted_zoom(2.45) is None            # a pinch, not a shot at the telephoto
    assert plugin.nudge_sets == 1                      # it was not counted either
    assert abs(plugin.lifted_zoom(2.74) - target) < 0.01
    assert plugin.nudge_sets == 2
    plugin.nudge_sets = 1                     # дальше считаем, что новых подъёмов не было
    assert plugin.lifted_zoom(4.0) is None             # already past the switch point
    assert plugin.lifted_zoom(float("nan")) is None    # the slider's "nothing chosen yet"
    assert plugin.nudge_sets == 1
    plugin.reach_front = True
    assert plugin.lifted_zoom(2.96) is None            # front camera: never lifted
    plugin.reach_front = False
    plugin.tele_ratio = 0.0
    assert plugin.lifted_zoom(2.96) is None            # no telephoto found: nothing to lift to
    plugin.tele_ratio = 2.97

    # zoom_gate пишет поднятое значение обратно в primitive-аргумент
    param = FakeParam(2.96)
    plugin.journal = []
    plugin.zoom_key, plugin.zoom_logged = None, 0
    plugin.zoom_gate(param, "slider")
    assert abs(float(param.args[0]) - target) < 0.01
    assert any("the app asks for 2.96x (slider)" in line for line in plugin.journal), plugin.journal
    param = FakeParam(1.0)
    plugin.zoom_key, plugin.zoom_logged = None, 0
    plugin.zoom_gate(param, "session")
    assert float(param.args[0]) == 1.0
    assert any("the app asks for 1.00x (session)" in line for line in plugin.journal)
    # неfloat-аргумент и NaN не ломают хук
    plugin.zoom_key = None
    for junk in (None, "x", float("nan")):
        param = FakeParam(junk)
        plugin.zoom_gate(param, "slider")
        assert param.args[0] == junk or param.args[0] != param.args[0]

    # дедупликация рампы: анимация 2.94 → 2.96 — это одно значение для журнала
    plugin.journal, plugin.zoom_key, plugin.zoom_logged = [], None, 0
    for value in (1.0, 1.04, 1.27, 2.54, 2.80, 2.91, 2.96):
        plugin.zoom_gate(FakeParam(value), "slider")
    asked = [line for line in plugin.journal if "the app asks for" in line]
    # 1.0/1.04 -> одно, дальше 1.3, 2.5, 2.8, 2.9, 3.0: шесть строк вместо семи, и плато видно
    assert len(asked) == 6, asked
    assert "1.00x (slider)" in asked[0] and "2.96x (slider)" in asked[-1]
    assert plugin.zoom_min == 1.0 and plugin.zoom_max == 2.96
    plugin.clear_state()

    # 3.11: the lift is a ladder, not a constant. 3.9 and 3.10 journals: 3.33x really reaches
    # the session ("the camera is told 3.33x", 296 lifted requests) and the telephoto is still
    # missing, so Vivo's switch point is higher and has to be searched, not guessed.
    plugin.clear_state()
    plugin.tele_pid, plugin.tele_ratio = "3", 2.97
    assert abs(plugin.lift_target() - 2.97 * mod.LIFT_LADDER[0]) < 0.001
    assert len(mod.LIFT_LADDER) == 5 and mod.LIFT_LADDER[0] == 1.12
    # lifted_zoom follows the current step
    plugin.reach_on, plugin.reach_off, plugin.reach_front, plugin.nudge_sets = True, False, False, 0
    plugin.reach_check_at = mod.now()
    assert abs(plugin.lifted_zoom(2.96) - plugin.lift_target()) < 0.01
    plugin.lift_step = 2
    assert abs(plugin.lifted_zoom(2.96) - 2.97 * mod.LIFT_LADDER[2]) < 0.01
    assert plugin.lifted_zoom(2.97 * mod.LIFT_LADDER[2]) is None    # already at the step
    # 3.11 guard: the corridor stays narrow. A step of 5.05x must not drag the user's own 4x
    # pinch up to 5.05x — the ladder changes what is sent for a 3x aim, not when the plugin acts.
    plugin.reach_on, plugin.reach_off, plugin.reach_front = True, False, False
    plugin.reach_check_at = mod.now()
    for step in range(len(mod.LIFT_LADDER)):
        plugin.lift_step = step
        plugin.nudge_sets = 0
        assert abs(plugin.lifted_zoom(2.96) - 2.97 * mod.LIFT_LADDER[step]) < 0.01
        assert plugin.nudge_sets == 1
        assert plugin.lifted_zoom(4.0) is None          # an intentional pinch above the stop
        assert plugin.nudge_sets == 1
        assert plugin.lifted_zoom(2.54) is None         # a pinch, not a shot at the telephoto
    plugin.lift_step = 0
    # patience: nothing changes until LIFT_PATIENCE results say the same module is still streaming
    plugin.lift_step, plugin.lift_stuck = 0, 0
    plugin.journal = []
    for _ in range(mod.LIFT_PATIENCE - 1):
        plugin.lift_step_up("2")
    assert plugin.lift_step == 0 and plugin.journal == []
    plugin.lift_step_up("2")
    assert plugin.lift_step == 1
    assert any("the HAL stayed on module 2 for" in line and "the plugin tries 3.71x" in line
               for line in plugin.journal), plugin.journal
    # the top of the ladder is a finding, not a silent stop
    plugin.journal = []
    plugin.lift_step = len(mod.LIFT_LADDER) - 1
    plugin.lift_stuck = 0
    for _ in range(mod.LIFT_PATIENCE):
        plugin.lift_step_up("2")
    assert plugin.lift_maxed is True and plugin.lift_step == len(mod.LIFT_LADDER) - 1
    assert any("not what picks the lens here" in line for line in plugin.journal), plugin.journal
    plugin.journal = []
    plugin.lift_step_up("2")
    assert plugin.journal == []                     # nothing to escalate any more
    # a locked switch freezes the step for good
    plugin.lift_maxed, plugin.lift_locked, plugin.lift_step, plugin.lift_stuck = False, False, 0, 0
    plugin.journal = []
    for _ in range(mod.LIFT_PATIENCE):
        plugin.lift_step_up("2")
    assert plugin.lift_step == 1
    plugin.lift_locked = True
    plugin.lift_stuck = 0
    plugin.journal = []
    for _ in range(mod.LIFT_PATIENCE):
        plugin.lift_step_up("2")
    assert plugin.lift_step == 1 and plugin.journal == []
    plugin.clear_state()

    # 3.11: the ladder moves during a recording, so the summary has to show the whole path and
    # the attribution has to follow the value that was actually sent, not the current step
    plugin.clear_state()
    plugin.ctx = [{"s": _Any(), "t0": 0.0, "applied": set()}]   # observe_repeating смотрит на кружок
    plugin.tele_pid, plugin.tele_ratio = "3", 2.97
    plugin.reach_on, plugin.reach_off, plugin.reach_front = True, False, False
    plugin.reach_check_at = mod.now()
    assert abs(plugin.lifted_zoom(2.96) - 3.33) < 0.01
    plugin.lift_step = 3
    assert abs(plugin.lifted_zoom(2.96) - 5.05) < 0.01
    assert (round(plugin.lift_sent_min, 2), round(plugin.lift_sent_max, 2)) == (3.33, 5.05)
    plugin.zoom_logged, plugin.zoom_min, plugin.zoom_max, plugin.zoom_printed = 2, 1.0, 2.96, 2
    plugin.zoom_session_key, plugin.zoom_session_min, plugin.zoom_session_max = None, 1.0, 5.05
    plugin.zoom_summary()
    assert any("the plugin lifted 2 requests to 3.33x, then up to 5.05x (the current step is 5.05x)"
               in line for line in plugin.journal), plugin.journal
    plugin.journal = []
    # a session value from the previous step is still the plugin's doing
    plugin.zoom_session_logged = 0
    plugin.zoom_last_ask = 2.96
    plugin.lift_sent = 3.33
    class _Req2:
        def __init__(self, ratio):
            self.ratio = ratio

        def get(self, key):
            return self.ratio
    saved_static = mod.static_field
    mod.static_field = lambda cls_name, name: "zoom-key"
    plugin.lift_step = 4                      # current target 5.94x, but 3.33x was what we sent
    plugin.observe_repeating(_Req2(3.33))
    assert any("although the app asked 2.96x: the plugin lifted it" in line
               for line in plugin.journal), plugin.journal
    plugin.journal = []
    plugin.zoom_session_logged = 0
    plugin.zoom_session_key = None
    plugin.observe_repeating(_Req2(7.4))      # neither ask nor our value -> animation lag, not us
    assert any("this is not the plugin" in line for line in plugin.journal), plugin.journal
    mod.static_field = saved_static
    plugin.clear_state()

    # the switch is re-read on the hot path and announced once it takes effect
    plugin.journal, plugin.logged_once = [], set()
    plugin.reach_on = None
    plugin.tele_pid, plugin.tele_ratio = "3", 2.97
    plugin.settings = {}
    plugin.refresh_reach()
    # 3.13: подъём по умолчанию выключен, и журнал обязан сказать почему — «off» без объяснения
    # читается ровно как в 3.7/3.8, где выключенным оказывалось то, что никто не включал.
    assert plugin.reach_on is False, plugin.reach_on
    assert any("the lift is off by default since 3.13" in line and "never streamed" in line
               for line in plugin.journal), plugin.journal
    assert any("module 3" in line for line in plugin.journal), plugin.journal
    plugin.journal = []
    plugin.settings["tele_lift"] = False
    plugin.refresh_reach()
    assert plugin.reach_on is False and plugin.journal == []      # то же состояние — без повтора
    plugin.settings["tele_lift"] = True
    plugin.refresh_reach()
    assert plugin.reach_on is True
    # 3.10 named the corridor; 3.13 fixed what it promised: the ceiling of the corridor is
    # tele_ratio * 1.05 (3.12x), not the step itself, otherwise the line claimed the plugin also
    # rewrites a deliberate pinch at 4x.
    assert any("the lift switch is on" in line and "2.73x to 3.12x goes out as 3.33x" in line
               and "a deliberate pinch above 3.12x is left alone" in line
               for line in plugin.journal), plugin.journal
    plugin.journal = []
    plugin.reach_on = None
    plugin.tele_ratio = 0.0
    plugin.refresh_reach()
    assert any("no telephoto module" in line for line in plugin.journal)
    plugin.journal = []
    plugin.refresh_reach()
    assert plugin.journal == []  # the same state is not repeated every half second
    plugin.clear_state()

    # the request builder is only touched while a round camera is being opened or is open
    plugin.clear_state()
    class _Builder:
        def __init__(self):
            self.written = []
        def set(self, key, value):
            self.written.append((key, value))
        def get(self, key):
            if key == "zoom-key":
                return 1.0
            return self.written[-1][1]
    b = _Builder()
    assert plugin.apply_request_stabilization(b) is None
    assert b.written == [] and plugin.journal == []
    # a refused write stops further attempts (no hammering on the hot path)
    plugin.ctx = [{"s": _Any(), "t0": 0.0, "applied": set()}]
    plugin.stab_fail = True
    assert plugin.apply_request_stabilization(b) is None
    assert b.written == []
    plugin.stab_fail = False
    # the rear camera: both keys go in, and the journal shows the value class that landed
    calls = {"chars": 0}
    orig = mod.is_front, plugin.session, plugin.camera_characteristics, plugin.request_stab_plan

    def counted_chars():
        calls["chars"] += 1
        return _Any()

    mod.is_front = lambda session: False
    plugin.session = lambda: _Any()
    plugin.camera_characteristics = counted_chars
    plugin.request_stab_plan = lambda chars: (
        [("ois-key", 1, "optical stabilization on"), ("stab-key", 0, "electronic stabilization off")],
        "optical stabilization on, electronic off (same as the app's Camera2 path)")
    plugin.apply_request_stabilization(b)
    assert [k for k, _v in b.written] == ["ois-key", "stab-key"]
    assert plugin.stab_written is True and plugin.stab_sets == 1 and plugin.stab_fail is False
    assert plugin.stab_plan == [("ois-key", 1), ("stab-key", 0)]  # boxed once, reused every frame
    assert calls["chars"] == 1
    assert any("keys in capture request #1" in line for line in plugin.journal)
    assert any("written as int, the request holds" in line for line in plugin.journal)
    assert any("optical stabilization on, electronic off" in line for line in plugin.journal)
    # CameraX rebuilds the request on every frame: the keys go in silently, no Java lookups
    for _i in range(30):
        plugin.apply_request_stabilization(b)
    assert plugin.stab_sets == 31 and calls["chars"] == 1
    assert len([k for k, _v in b.written]) == 2 + 60
    assert len([line for line in plugin.journal if "keys in capture request" in line]) == 1
    assert len([line for line in plugin.journal
                if "optical stabilization on, electronic off" in line]) == 1
    # closing the camera prints one summary line instead of 116 like in 3.1
    plugin.journal = []
    plugin.stab_summary()
    assert plugin.stab_sets == 0 and plugin.stab_plan is None
    assert any("the keys went into 31 capture requests while the camera was open" in line
               for line in plugin.journal)
    plugin.journal = []
    plugin.stab_summary()
    assert plugin.journal == []  # nothing written since the last summary -> nothing to report

    # the front camera stays with CameraX unless front_stab_keys is turned on
    plugin.stab_written, plugin.stab_fail, plugin.stab_sets, plugin.stab_plan = False, False, 0, None
    b2 = _Builder()
    mod.is_front = lambda session: True
    plugin.request_stab_plan = lambda chars: ([("stab-key", 1, "EIS on")], "electronic stabilization on")
    plugin.apply_request_stabilization(b2)
    assert b2.written == [] and plugin.stab_sets == 0 and plugin.stab_plan is mod.NO_PLAN
    assert any("the front camera is left to CameraX" in line for line in plugin.journal)
    plugin.settings = {"front_stab_keys": True}
    plugin.stab_plan = None
    plugin.apply_request_stabilization(b2)
    assert [k for k, _v in b2.written] == ["stab-key"] and plugin.stab_sets == 1
    assert plugin.stab_front is True
    assert any("electronic stabilization on" in line for line in plugin.journal)
    plugin.settings = {}
    mod.is_front = lambda session: False

    # a refusal (the camera wants java.lang.Integer) is logged once and never retried
    plugin.request_stab_plan = lambda chars: (
        [("ois-key", 1, "optical stabilization on"), ("stab-key", 0, "electronic stabilization off")],
        "optical stabilization on, electronic off (same as the app's Camera2 path)")

    class _Reject(_Builder):
        def set(self, key, value):
            raise ClassCastException("java.lang.Long cannot be cast to java.lang.Integer")

    plugin.stab_written, plugin.stab_fail, plugin.stab_sets, plugin.stab_plan = False, False, 0, None
    plugin.apply_request_stabilization(_Reject())
    assert plugin.stab_fail is True and plugin.stab_sets == 0 and plugin.stab_plan is None
    b3 = _Builder()
    plugin.apply_request_stabilization(b3)  # stopped after the refusal: no hammering on the hot path
    assert b3.written == []
    assert any("refused optical stabilization on" in line for line in plugin.journal)
    mod.is_front, plugin.session, plugin.camera_characteristics, plugin.request_stab_plan = orig
    plugin.clear_state()

    # 3.7: a capability the HAL repeats is shown once, but the repeat stays visible
    saved_caps = mod._caps[0]
    mod._caps[0] = {"BACKWARD_COMPATIBLE": 0, "YUV_REPROCESSING": 4, "RAW": 6}
    assert mod.cap_names([0, 4, 4, 6]) == "backward_compatible,yuv_reprocessing,raw (+1 repeated by the HAL)"
    assert mod.cap_names([0, 6]) == "backward_compatible,raw"
    assert mod.cap_names([]) == "-"
    mod._caps[0] = saved_caps

    # journal keeps its shape and is capped
    plugin.clear_state()
    for i in range(mod.JOURNAL_LINES + 20):
        plugin.log_msg(f"line {i}")
    assert len(plugin.journal) == mod.JOURNAL_LINES
    assert plugin.journal[-1].endswith(f"line {mod.JOURNAL_LINES + 19}")
    assert len(plugin.journal[0].split(" ")[0].split(":")) == 3  # HH:MM:SS

    # hooks: the stabilization hook must be registered and Vivo-relevant hooks present
    registered = []

    def fake_find_method(cls_name, method_name, nparams=0):
        registered.append((cls_name, method_name, nparams))
        return _Any()

    mod.find_method = fake_find_method
    plugin.clear_state()
    plugin.on_plugin_load()
    names = {name for _cls, name, _n in registered}
    assert "buildPreview" in names
    assert "build" in names
    assert "setPreviewStabilizationEnabled" in names
    assert "isRoundDualAvailable" in names
    assert "getCameraStabilization" in names
    # the capture-request hook is the last resort: Camera2Interop is stripped from the build
    # the per-set hook (which crashed the HAL) must stay gone; keys go in once per session instead
    assert ("android.hardware.camera2.CaptureRequest$Builder", "set", 2) not in registered
    assert ("android.hardware.camera2.CameraDevice", "createCaptureRequest", 1) in registered
    # 3.6: the repeating request is where the app's real zoom lives
    assert ("android.hardware.camera2.CameraCaptureSession", "setRepeatingRequest", 3) in registered
    # 3.9: zoom is read and lifted on the app's own methods, never on CaptureRequest$Builder —
    # hooking that framework class crashed the app into safe mode in 3.7 (and natively in 2.x).
    # CameraLensSwitcher.setZoom is gone from the target list: the 3.8 journal showed it is not
    # present in the installed build, and a permanently missing hook only dirties the report.
    assert (mod.LENS_SWITCHER, "setZoom", 1) not in registered
    assert not hasattr(mod, "SliderZoomHook")
    assert hasattr(mod, "LensResultHook")
    assert (mod.SESSION, "setZoomRatio", 1) in registered
    assert len(registered) == 14 and len(plugin.hook_refs) == 14
    assert any("hooks 14 of 14" in line for line in plugin.journal), plugin.journal
    assert not hasattr(mod, "REQUEST_BUILDER")
    assert ("android.hardware.camera2.CaptureRequest$Builder", "build", 0) not in registered
    assert ("android.hardware.camera2.CaptureRequest$Builder", "set", 2) not in registered
    assert "android.hardware.camera2.impl.CameraCaptureSessionImpl" \
        in mod.IMPL_CLASSES[mod.CAPTURE_SESSION]
    # the abstract class only declares the method; the hook has to reach CameraDeviceImpl
    assert "android.hardware.camera2.impl.CameraDeviceImpl" in mod.IMPL_CLASSES[mod.CAMERA_DEVICE]
    assert not hasattr(mod, "CaptureKeyHook")
    assert not hasattr(plugin, "inject_capture_keys")
    assert hasattr(plugin, "apply_request_stabilization") and hasattr(plugin, "stab_summary")
    assert hasattr(plugin, "zoom_gate") and hasattr(plugin, "zoom_summary")
    assert hasattr(plugin, "lifted_zoom")
    assert hasattr(plugin, "arm_lens_probe") and hasattr(plugin, "observe_capture_result")
    assert hasattr(plugin, "lens_map_summary") and hasattr(plugin, "find_capture_callback")
    # 3.8 asked the app which module it streams; the class was not there, so 3.9 stopped claiming it
    assert not hasattr(plugin, "active_lens") and not hasattr(mod, "ACTIVE_LENS")
    assert hasattr(plugin, "maybe_refresh_reach")
    # 3.8: boxed_float был написан для записи ratio в билдер; после переезда на primitive-аргумент
    # он не нужен, и в плагине не осталось ни одной записи в CaptureRequest$Builder
    assert not hasattr(mod, "boxed_float")
    assert "builder.set(key, jfloat" not in open(PLUGIN, encoding="utf-8").read()
    assert not hasattr(plugin, "nudge_zoom")
    # 3.5/3.6 leftovers are gone: the template read-out always said 1.00x, and the HAL module
    # call is not public API. observe_zoom came back in 3.8, but as the app-level slider read-out
    assert not hasattr(plugin, "nudge_zoom")
    assert mod.RoundCamVivoPlugin.observe_zoom.__code__.co_varnames[2] == "where"
    # 3.2/3.3: the hot path must not ask Java per frame, and the camera report has to name
    # the sub-cameras (physical=none vs error) plus what the HAL is capable of
    src = open(PLUGIN, encoding="utf-8").read()
    needles = ["NO_PLAN", "STAB_RECHECK", "getPhysicalCameraCharacteristics",
               "def camera_shape", "self.stream_note", "REQUEST_AVAILABLE_CAPABILITIES",
               "getOutputSizes", "getOutputMinFrameDuration", "cap_values", "cap_names",
               "REQUEST_AVAILABLE_CAPABILITIES_", "LOGICAL_MULTI_CAMERA", "zoom verdict:",
               "value.iterator()", "value.toArray()",
               "logical=", "streams=", "physical=", "camera ids: ",
               "def zoom_summary", "def refresh_reach",
               "TELE_LIFT", "TELE_BAND", "tele_lift",
               "module readout", "the plugin lifted it", "def physical_lines",
               "result_probe", "lens map:", "LOGICAL_MULTI_CAMERA_ACTIVE_PHYSICAL_ID",
               "this is not the plugin", "round_cam_vivo_probe", "TELE_BAND = 0.92",
               "the lift switch is on", "toggle_lens_probe", "LIFT_LADDER", "def lift_step_up",
               "the plugin tries", "not what picks the lens here", "found the switch point",
               "probe_live", "previous run left an open camera", "callback class",
               "def key_family", "def result_key", "android.logicalMultiCamera.activePhysicalId",
               "android.control.zoomRatio", "android.scaler.cropRegion", "CaptureResult$Key",
               "cannot list its own tags", "def probe_physical_support", "physical-camera APIs:",
               "the lift is off by default since 3.13", "although the camera was told up to",
               "stream, and this is where it takes over", "the request says",
               "def size_lever_note", "size lever:", "offering", "is offered by every module",
               "the first result naming module",
               "the zoom is not readable from the result", "def probe_vendor_keys",
               "def tele_preview_size", "outside the android namespace", "preview rebuild:",
               "the size lever is closed", "the preview was bound at", "tele_stream",
               "no size that only the periscope can serve survived",
               "left out of the map above", "answered by the lens map line",
               "no capture result reached the plugin", "cropped to", "readable from the request",
               "def observe_zoom", "def maybe_refresh_reach",
               "def zoom_gate", "def lifted_zoom", "def arm_lens_probe", "def zoom_summary",
               "com.exteragram.messenger.camera.CameraLensSwitcher",
               "CameraActiveLens", "the HAL streams module", "is not loadable here",
               "app version", "не хукается"]
    for needle in needles:
        assert needle in src, needle
    # 3.10: the lens readout is switched on by an app-menu item. Three journals in a row came
    # with the readout off, because the plugin settings screen was never found on the phone.
    ids = [i.item_id for i in plugin.menu_items]
    assert "round_cam_vivo_log" in ids and "round_cam_vivo_probe" in ids, ids
    assert any("the lens readout can be turned on from the app menu" in line
               for line in plugin.journal), plugin.journal
    journal_before = list(plugin.journal)   # ниже журнал чистится, а строки загрузки ещё нужны
    # 3.11: the tap flips whatever is in effect now — with the default on, the first tap turns it off
    plugin.journal = []
    plugin.probe_ref, plugin.lens_probe_state = "ref", None
    plugin.settings["result_probe"] = True
    plugin.toggle_lens_probe()
    assert plugin.lens_probe_state is False and plugin.probe_ref is False
    assert plugin.settings["result_probe"] is False
    assert any("readout is turned off from the menu" in line for line in plugin.journal), plugin.journal
    plugin.journal = []
    plugin.toggle_lens_probe()
    assert plugin.lens_probe_state is True and plugin.probe_ref is None
    assert plugin.settings["result_probe"] is True
    assert any("readout is turned on from the menu" in line for line in plugin.journal), plugin.journal
    # подписка ставится из меню даже с выключенным тумблером настроек
    saved_field = mod.static_field
    mod.static_field = lambda cls_name, name: "zoom-key" if name == "CONTROL_ZOOM_RATIO" else _Any()
    plugin.probe_ref, plugin.find_capture_callback = None, lambda clazz: _Any()
    saved_field = mod.static_field
    mod.static_field = lambda cls_name, name: "zoom-key" if name == "CONTROL_ZOOM_RATIO" else _Any()
    plugin.lens_probe_state = True
    plugin.arm_lens_probe(_Callback())
    assert plugin.probe_ref is not None and plugin.probe_ref is not False, plugin.probe_ref
    plugin.lens_probe_state, plugin.probe_ref = None, None
    mod.static_field = saved_field
    mod.static_field = saved_field
    plugin.journal = journal_before + plugin.journal
    assert plugin.absent == ()
    assert any("version 3.18" in line for line in plugin.journal)
    # 3.14: состояние рычага размера обязано быть видно в журнале — иначе «не сработало» и
    # «не включено» неотличимы
    assert any("periscope size lever on" in line for line in plugin.journal), plugin.journal
    # 3.9: the report names the installed app version — that is what 3.8 misread as R8 renaming
    assert any("app version unknown" in line or "app " in line for line in plugin.journal)
    assert any("the plugin writes the request keys itself" in line for line in plugin.journal)
    assert any("off while stabilization is on" in line for line in plugin.journal)
    assert any("zoom buttons native" in line for line in plugin.journal)
    # 3.9: журнал обязан показывать, был ли тумблер телевика включён во время съёмки,
    # и по умолчанию он включён — иначе 4.0 снова уедет непроверенной
    # 3.13: по умолчанию выключен — и в строке настроек должно быть видно именно это
    assert any("telephoto lift off" in line for line in plugin.journal), plugin.journal
    plugin.settings["tele_lift"] = True
    plugin.journal = []
    plugin.on_plugin_load()
    assert any("telephoto lift on" in line for line in plugin.journal), plugin.journal
    plugin.settings["tele_lift"] = False
    plugin.journal = []
    plugin.on_plugin_load()
    assert any("telephoto lift off" in line for line in plugin.journal), plugin.journal
    plugin.settings["tele_lift"] = True
    assert any("camera type:" in line for line in plugin.journal)
    assert any("app stabilization setting:" in line for line in plugin.journal)
    assert any("cameras:" in line or "camera " in line for line in plugin.journal)

    # the stabilization hook is a no-op when switched off
    plugin.settings = {"force_stab": False}
    plugin.clear_state()
    plugin.inject_stabilization(_Any())
    assert plugin.journal == []

    # with no camera identified nothing is written to the frame config
    plugin.settings = {}
    plugin.clear_state()
    plugin.inject_stabilization(_Any())
    assert any("camera is not identified" in line for line in plugin.journal)

    # one broken row must not kill the whole settings screen
    plugin.clear_state()

    def broken_row(*a, **kw):
        raise TypeError("bad row")

    plugin.make_rows((lambda: _Any(), broken_row, lambda: _Any()))
    assert len(plugin.make_rows((lambda: _Any(), broken_row, lambda: _Any()))) == 2
    assert any("settings row 1" in line for line in plugin.journal)

    # static access helpers exist (they were the 1.4 bug: Class.forName has no statics)
    for helper in ("static_field", "static_call", "new_instance", "boxed", "camera2_extender"):
        assert hasattr(mod, helper), helper

    # camera report is a string even without Android
    # 3.13: журнал 3.12 показал переключение 4 ↔ 2 и ни одного кадра на cam 3. Строка
    # «the HAL switches by itself» на таких данных вводила в заблуждение.
    plugin.clear_state()
    plugin.probe_ref = "ref"
    plugin.tele_pid, plugin.tele_ratio = "3", 2.97
    plugin.zoom_session_max = 10.0
    plugin.journal = []
    plugin.lens_range = {"2": (0.76, 10.0), "4": (0.67, 1.68)}
    plugin.lens_map_summary()
    assert any("module 3 (the periscope) never streamed, although the camera was told up to 10.00x"
               in line for line in plugin.journal), plugin.journal
    assert not any("switches modules by itself" in line for line in plugin.journal), plugin.journal
    plugin.journal = []
    plugin.lens_range = {"2": (0.76, 3.0), "3": (3.05, 10.0)}
    plugin.lens_map_summary()
    assert any("the periscope (module 3) does stream" in line
               for line in plugin.journal), plugin.journal
    plugin.journal = []
    plugin.lens_range = {"2": (0.76, 10.0)}
    plugin.lens_map_summary()
    assert any("one module served the zoom range up to 10.00x" in line
               for line in plugin.journal), plugin.journal
    plugin.journal = []
    plugin.tele_pid = None
    plugin.lens_range = {"2": (0.76, 10.0), "4": (0.67, 1.68)}
    plugin.lens_map_summary()
    assert any("switches modules by itself" in line for line in plugin.journal), plugin.journal
    plugin.clear_state()

    # 3.15: итог по кружку на 3× решается по кадрам на телевике, а не по карте всей сессии
    plugin.clear_state()
    plugin.ctx = [{"s": _Any(), "t0": 0.0, "applied": set()}]
    plugin.probe_ref, plugin.key_names_done, plugin.key_names_named = "ref", True, True
    plugin.key_lens = "zoom-id"
    plugin.key_ratio = "zoom-ratio"
    plugin.key_ask = None
    plugin.tele_pid, plugin.tele_ratio = "3", 2.97
    plugin.lift_step, plugin.lift_locked, plugin.lift_maxed = 0, False, False
    plugin.settings["round_verdict"] = True

    class _Shown:
        def __init__(self):
            self.items = []

        def show_success(self, text):
            self.items.append(("ok", str(text)))

        def show_error(self, text):
            self.items.append(("bad", str(text)))

    class _Frame:
        def __init__(self, module, ratio):
            self.module, self.ratio = module, ratio

        def get(self, key):
            if key == "zoom-id":
                return self.module
            if key == "zoom-ratio":
                return self.ratio
            return None

    def run_recording(frames):
        plugin.journal, plugin.tele_frames, plugin.lens_range = [], {}, {}
        for module, ratio in frames:
            plugin.observe_capture_result(_Frame(module, ratio))
        plugin.round_verdict()                  # то же, что делает poll() при закрытии камеры
        return [line for line in plugin.journal if "round video" in line]

    shown = _Shown()
    saved_toast = mod.BulletinHelper
    mod.BulletinHelper = shown
    try:
        # периск на 3x: все кадры на телевике пришли с cam 3
        lines = run_recording([("2", 1.0)] * 3 + [("3", 2.96)] * 20)
        assert lines == ["round video: telephoto 3x = periscope (module 3) on 20 of 20 frames"] or \
            any("telephoto 3x = periscope (module 3) on 20 of 20 frames" in l for l in lines), lines
        assert shown.items == [("ok", "Кружок на 3× снят перископом (модуль 3)")] or \
            shown.items[-1][0] == "ok", shown.items
        assert plugin.tele_frames == {}          # verdict consumes the counters

        # кроп основного модуля: 3x пришёл с модуля 2, перископ не включился
        shown.items = []
        lines = run_recording([("2", 2.96)] * 30 + [("2", 1.0)] * 10)
        assert any("digital crop of module 2" in l and "never streamed in 30 frames" in l
                   for l in lines), lines
        assert shown.items and shown.items[-1][0] == "bad", shown.items

        # смешанный: половина кадров на перископе — не говорим «перископ» и не говорим «кроп»
        shown.items = []
        lines = run_recording([("2", 2.96)] * 20 + [("3", 2.96)] * 20)
        assert any("telephoto 3x = mixed, module 3 on 20 of 40 frames" in l for l in lines), lines
        assert shown.items[-1][0] == "bad", shown.items

        # мало кадров на телевике — это проход зума, вердикта нет
        shown.items = []
        lines = run_recording([("2", 2.96)] * 5 + [("2", 1.0)] * 50)
        assert any("too few for a verdict" in l for l in lines), lines
        assert shown.items == [], shown.items

        # только 1x — на телевике кадров не было, и строки нет вовсе
        shown.items = []
        lines = run_recording([("2", 1.0)] * 40)
        assert lines == [] and shown.items == [], (lines, shown.items)

        # плашка выключена тумблером: журнал пишется, всплывашки нет
        shown.items = []
        plugin.settings["round_verdict"] = False
        lines = run_recording([("3", 2.96)] * 20)
        assert any("periscope (module 3)" in l for l in lines), lines
        assert shown.items == [], shown.items
        plugin.settings["round_verdict"] = True

        # чтение модулей выключено: вердикт не выносим, даже если кадры как-то накопились
        shown.items = []
        plugin.tele_frames = {"2": 40}
        plugin.probe_ref = False
        plugin.round_verdict()
        assert shown.items == [] and plugin.tele_frames == {}, shown.items
        plugin.probe_ref = "ref"

        # перископ не опознан вообще: честно говорим, что вердикта нет
        shown.items = []
        plugin.tele_pid = None
        lines = run_recording([("2", 2.96)] * 40)
        assert any("the periscope candidate is unknown - no verdict" in l for l in lines), lines
        assert shown.items == [], shown.items
        plugin.tele_pid = "3"
    finally:
        mod.BulletinHelper = saved_toast
    plugin.ctx = []
    plugin.clear_state()

    # 3.17: один заход в коридор 3× — одна просьба пересобрать превью; уход ниже 3× даёт новый заход
    plugin.clear_state()
    plugin.ctx = [{"s": _Any(), "t0": 0.0, "applied": set()}]
    plugin.tele_pid, plugin.tele_ratio = "3", 2.97
    plugin.settings["tele_stream"] = True
    scheduled = []
    saved_ui, saved_find, saved_inv = mod.run_on_ui_thread, mod.find_method, mod.invoke_no_args
    mod.run_on_ui_thread = lambda fn, delay: scheduled.append((fn, delay))
    try:
        plugin.maybe_tele_rebind(1.0)
        assert scheduled == [], scheduled
        plugin.maybe_tele_rebind(2.96)
        plugin.maybe_tele_rebind(3.2)
        plugin.maybe_tele_rebind(2.9)
        assert len(scheduled) == 1 and scheduled[0][1] == mod.TELE_REBIND_DELAY_MS, scheduled
        plugin.maybe_tele_rebind(1.5)          # ушли ниже коридора: счётчик сброшен
        plugin.maybe_tele_rebind(3.0)
        assert len(scheduled) == 2, scheduled
        plugin.maybe_tele_rebind(1.5)
        plugin.settings["tele_stream"] = False  # рычаг выключен — не просим ничего
        plugin.maybe_tele_rebind(3.0)
        assert len(scheduled) == 2, scheduled
        plugin.settings["tele_stream"] = True
        plugin.size_closed = True               # рычаг закрыт после трёх неудач — тоже не просим
        plugin.maybe_tele_rebind(1.5)
        plugin.maybe_tele_rebind(3.0)
        assert len(scheduled) == 2, scheduled
        plugin.size_closed = False
        # общий предел за запуск: после TELE_REBIND_TOTAL просьб больше не шлём, даже при новых заходах
        plugin.tele_rebind_total = mod.TELE_REBIND_TOTAL
        plugin.maybe_tele_rebind(1.5)
        plugin.maybe_tele_rebind(3.0)
        assert len(scheduled) == 2, scheduled
        plugin.tele_rebind_total = 0

        # сам перезапуск: rebindCamera у текущей сессии и понятная строка в журнале
        calls = []
        plugin.journal = []
        plugin.zoom_last_ask = 2.96
        mod.find_method = lambda cls, name, n=0: ("rebind", name) if name == "rebindCamera" else None
        mod.invoke_no_args = lambda method, obj: calls.append(method)
        plugin.tele_rebind(2.96)
        assert calls == [("rebind", "rebindCamera")], calls
        assert any("asking the app to rebuild the preview" in l for l in plugin.journal), plugin.journal

        # приложение отказало: строка в журнале, без падения
        plugin.journal = []
        def refuse(method, obj):
            raise RuntimeError("refused")
        mod.invoke_no_args = refuse
        plugin.tele_rebind(2.96)
        assert any("the rebuild was refused" in l for l in plugin.journal), plugin.journal
    finally:
        mod.run_on_ui_thread, mod.find_method, mod.invoke_no_args = saved_ui, saved_find, saved_inv
    plugin.ctx = []
    plugin.clear_state()

    # 3.13: последний рычаг после провала крата — размер потока. Плагин обязан честно сказать,
    # есть ли у перископа размер, которого нет у соседей, и списокит ли его логическая камера.
    plugin.clear_state()
    plugin.tele_pid, plugin.tele_cam = "3", "0"
    plugin.phys_sizes = {"2": {(4080, 3072), (1792, 1008), (3840, 2160)},
                         "3": {(4096, 3072), (1792, 1008), (3840, 2160)},
                         "4": {(3264, 2448), (1792, 1008)}}
    plugin.cam_sizes = {"0": {(4096, 3072), (4080, 3072), (1792, 1008), (3840, 2160)}}
    line = plugin.size_lever_note()
    assert "module 3 is the only sub-camera offering 4096x3072" in line, line
    assert "the other modules top out at 4080x3072" in line, line
    assert "the logical camera does list 4096x3072" in line, line
    assert "1792x1008 is offered by every module" in line, line
    # размер есть у модуля, но логическая камера его не отдаёт стороннему приложению — ветка закрыта
    plugin.cam_sizes = {"0": {(4080, 3072), (1792, 1008), (3840, 2160)}}
    line = plugin.size_lever_note()
    assert "none of those sizes is listed by the logical camera" in line, line
    # уникальных размеров нет вовсе: рычага нет и выдумывать его нельзя
    plugin.phys_sizes = {"2": {(4080, 3072)}, "3": {(4080, 3072)}}
    assert "no size of its own" in plugin.size_lever_note()
    plugin.phys_sizes, plugin.tele_pid = {}, None
    assert "not measured" in plugin.size_lever_note()
    plugin.clear_state()

    # 3.13: существование API для физического потока проверяется только рефлекцией, ничего не
    # вызывается и не хукается — это решение о том, вообще возможна ветка 4.1 или нет
    class _M:
        def __init__(self, n):
            self.n = n

        def getName(self):
            return self.n

    class _Cls:
        def __init__(self, methods):
            self.methods = methods

        def getDeclaredMethods(self):
            return [_M(n) for n in self.methods]

    classes = {
        "androidx.camera.core.CameraSelector$Builder": ["setPhysicalCameraId", "setLensFacing"],
        "androidx.camera.core.resolutionselector.ResolutionSelector$Builder":
            ["setResolutionStrategy", "setAspectRatioStrategy"],
        "androidx.camera.core.resolutionselector.ResolutionStrategy$Builder":
            ["addSupportedSize", "setFallbackStrategy"],
        "androidx.camera.core.Preview$Builder": ["setResolutionSelector", "setSurfaceProvider"],
        "android.hardware.camera2.params.OutputConfiguration": ["setPhysicalCameraId"],
        "android.hardware.camera2.CaptureRequest$Builder": ["setPhysicalCameraId", "getCameraId"],
    }
    saved_class = mod.java_class
    mod.java_class = lambda name: _Cls(classes[name]) if name in classes else None
    line = plugin.probe_physical_support()
    assert "CameraSelector.Builder: setPhysicalCameraId" in line, line
    assert "ResolutionSelector.Builder: setAspectRatioStrategy, setResolutionStrategy" in line, line
    assert "ResolutionStrategy.Builder: addSupportedSize" in line, line
    assert "Preview.Builder: setResolutionSelector" in line, line
    assert "CaptureRequest.Builder: setPhysicalCameraId" in line, line

    class _Boom:
        def getDeclaredMethods(self):
            raise RuntimeError("denied")

    mod.java_class = lambda name: _Boom()
    assert "unreadable" in plugin.probe_physical_support()
    class ClassAbsent(Exception):
        pass

    def _raise_absent(name):
        raise ClassAbsent(name)

    mod.java_class = _raise_absent
    assert "class absent" in plugin.probe_physical_support()
    mod.java_class = saved_class
    plugin.clear_state()

    # 3.14: размер потока как последний рычаг. Плагин имеет право ставить в список приложения
    # только тот размер, который там уже есть, и только когда приложение уже в коридоре телевика.
    class _Size:
        def __init__(self, w, h):
            self.w, self.h = w, h

        def getWidth(self):
            return self.w

        def getHeight(self):
            return self.h

    class _Sizes:
        def __init__(self, items):
            self.items = items

        def toArray(self):
            return list(self.items)

    class _JList:
        """java.util.ArrayList на питоне: remove + add(index, value) — тот же манёвр, что в коде."""

        def __init__(self, src):
            self.items = list(src.toArray())

        def remove(self, item):
            self.items.remove(item)

        def add(self, index, item):
            self.items.insert(index, item)

    orig_ni, orig_jint, orig_front, orig_dual = (
        mod.new_instance, mod.jint, mod.is_front, mod.is_dual)
    mod.new_instance = lambda name, *a: _JList(*a)
    mod.jint = lambda v: int(v)
    mod.is_front = lambda session: False
    mod.is_dual = lambda session: False

    plugin.clear_state()
    plugin.ctx = [{"s": _Any(), "t0": 0.0, "applied": set()}]
    plugin.tele_pid, plugin.tele_ratio, plugin.tele_cam = "3", 2.97, "0"
    plugin.phys_sizes = {"2": {(4080, 3072), (1792, 1008), (4096, 3072)},
                         "3": {(4096, 3072), (4096, 2304), (1792, 1008)},
                         "4": {(4080, 3060), (1792, 1008)}}
    plugin.cam_sizes = {"0": {(4096, 3072), (4080, 3072), (1792, 1008)}}

    # 1.00× — список не трогаем вообще: иначе кружок на 1× стал бы кадром с 70 мм
    big = _Size(4080, 3072)
    ask = _Size(1792, 1008)
    plugin.zoom_last_ask = plugin.zoom_wish = 1.0
    plugin.journal = []
    assert plugin.tele_preview_size(_Sizes([big, ask])) is None
    assert plugin.journal == [] and plugin.size_tries == 0

    # 3.00× — самый большой перископный размер из списка уходит на первое место
    small = _Size(4096, 2304)
    plugin.zoom_last_ask = plugin.zoom_wish = 3.0
    plugin.journal = []
    res = plugin.tele_preview_size(_Sizes([ask, small, big]))
    assert res is not None and res.items[0] is small, res.items if res else None
    assert any("the plugin moves 4096x2304 to the front" in line for line in plugin.journal), \
        plugin.journal
    assert plugin.size_pending == (4096, 2304) and plugin.size_tries == 1
    assert "frame 4096x2304" in plugin.ctx[-1]["applied"]

    # фронталка — никогда
    mod.is_front = lambda session: True
    assert plugin.tele_preview_size(_Sizes([ask, small])) is None
    mod.is_front = lambda session: False

    # 3.17: пересборка превью (bind_begin) сбрасывает zoom_last_ask, но зум 3× остаётся — размер должен встать
    plugin.zoom_last_ask = None
    plugin.size_pending = None
    plugin.journal = []
    res = plugin.tele_preview_size(_Sizes([ask, small, big]))
    assert res is not None and res.items[0] is small, "rebuild after a rebind must still apply the size"
    plugin.zoom_wish = None                  # зум ещё ни разу не запрошен — ничего не трогаем
    assert plugin.tele_preview_size(_Sizes([ask, small, big])) is None
    plugin.zoom_wish = 3.0

    # приложение отфильтровало перископные размеры само: это ответ, а не молчание
    plugin.journal = []
    plugin.logged_once.add("tele-size-none")
    plugin.logged_once.clear()
    assert plugin.tele_preview_size(_Sizes([ask, big])) is None
    assert any("no size that only the periscope can serve survived" in line
               for line in plugin.journal), plugin.journal

    # отказ засчитывается в lens map и закрывает рычаг после TELE_STREAM_TRIES сессий
    plugin.clear_state()
    plugin.probe_ref = "ref"
    plugin.tele_pid, plugin.tele_ratio = "3", 2.97
    plugin.size_pending = (4096, 2304)
    plugin.lens_range = {"2": (1.0, 10.0)}
    plugin.journal = []
    plugin.lens_map_summary()
    assert any("the preview was bound at 4096x2304 and the HAL still answered module 2 (1 of 3"
               in line for line in plugin.journal), plugin.journal
    for _ in range(2):
        plugin.lens_range = {"2": (1.0, 10.0)}
        plugin.size_pending = (4096, 2304)
        plugin.lens_map_summary()
    assert plugin.size_closed is True and plugin.settings.get("tele_stream") is False
    assert any("the size lever is closed" in line for line in plugin.journal), plugin.journal
    plugin.journal = []
    plugin.zoom_last_ask = 3.0
    assert plugin.tele_preview_size(_Sizes([ask, small])) is None
    assert plugin.journal == []          # закрытый рычаг молчит

    # успех тоже виден: перископ назвал себя — отказа нет, счётчик стоит
    plugin.clear_state()
    plugin.probe_ref = "ref"
    plugin.tele_pid, plugin.tele_ratio = "3", 2.97
    plugin.size_pending = (4096, 2304)
    plugin.lens_range = {"2": (1.0, 2.9), "3": (2.95, 10.0)}
    plugin.journal = []
    plugin.lens_map_summary()
    assert plugin.size_fails == 0 and plugin.size_closed is False
    assert any("the periscope (module 3) does stream" in line for line in plugin.journal), \
        plugin.journal

    # «none» из фронталки больше не считается модулем в карте
    plugin.clear_state()
    plugin.probe_ref = "ref"
    plugin.tele_pid, plugin.tele_ratio = "3", 2.97
    plugin.lens_range = {"2": (0.71, 10.0), "4": (0.67, 1.0), "none": (1.0, 1.0)}
    plugin.journal = []
    plugin.lens_map_summary()
    assert any("left out of the map above" in line for line in plugin.journal), plugin.journal
    assert not any("module none:" in line for line in plugin.journal), plugin.journal
    assert any("although the camera was told up to" in line for line in plugin.journal), \
        plugin.journal

    # buildPreview: по этим строкам видно, в какой момент вообще можно просить размер
    plugin.clear_state()
    plugin.zoom_last_ask = None
    plugin.journal = []
    plugin.remember_selector(_Any())
    plugin.zoom_last_ask = 3.4
    plugin.remember_selector(_Any())
    assert any("#1" in line and "while the zoom was at an unknown value" in line
               for line in plugin.journal), plugin.journal
    assert any("#2" in line and "while the zoom was at 3.40x" in line
               for line in plugin.journal), plugin.journal
    plugin.remember_selector(_Any())
    plugin.remember_selector(_Any())
    assert len([line for line in plugin.journal if "preview rebuild" in line]) == 3

    # вендорные ключи HAL: там, где производитель прячет переключатель линз
    class _VTag:
        def __init__(self, name):
            self.name = name

        def getName(self):
            return self.name

    class _VChars:
        def __init__(self, request, result, static):
            self.d = {"getAvailableCaptureRequestKeys": request,
                      "getAvailableCaptureResultKeys": result, "getKeys": static}

        def __getattr__(self, name):
            return lambda: self.d[name]

    plugin.chars_cache = {}
    chars = _VChars([_VTag("android.control.zoomRatio"), _VTag("android.noise.frame"),
                     _VTag("com.vivo.camera3.requests.lensMode"),
                     _VTag("com.vivo.camera3.requests.multiCamMain"),
                     _VTag("com.vivo.camera3.requests.aieffect"),
                     _VTag("com.vivo.camera3.requests.bokeh"),
                     _VTag("com.vivo.camera3.requests.facebeauty"),
                     _VTag("com.vivo.camera3.requests.hdr")],
                    [_VTag("android.control.zoomRatio")],
                    [_VTag("android.lens.info"), _VTag("com.vivo.camera3.capabilities.zoomSwitch")])
    line = plugin.probe_vendor_keys(chars, "0")
    assert "request: 8 keys, private: com.vivo.camera3.requests.aieffect, " \
           "com.vivo.camera3.requests.bokeh" in line, line
    assert "(+1 more)" in line, line
    assert "result: 1 keys, none outside android.*" in line, line
    assert "static: 2 keys, private: com.vivo.camera3.capabilities.zoomSwitch" in line, line
    empty = _VChars([_VTag("android.control.zoomRatio")], [], [])
    # все три списка состоят из android.* — значит приватных ключей у HAL для приложений нет
    assert plugin.probe_vendor_keys(empty, "0").count("none outside android.*") == 3

    # теги результата: приватные имена печатаются и там же, где «of interest»
    plugin.clear_state()
    plugin.ctx = [{"s": _Any(), "t0": 0.0, "applied": set()}]

    class _Tags2:
        def __init__(self, tags):
            self.tags = tags

        def getKeys(self):
            return self.tags

        def get(self, key):
            return None

    plugin.journal = []
    plugin.probe_key_names(_Tags2([_Tag(mod.META_ACTIVE_ID), _Tag("android.control.zoomRatio"),
                                   _Tag("com.vivo.camera3.results.activeModule"),
                                   _Tag("com.vivo.camera3.results.lensState")]), "rear test")
    assert any("2 of them are outside the android namespace" in line
               and "com.vivo.camera3.results.activeModule" in line
               for line in plugin.journal), plugin.journal
    plugin.journal = []
    plugin.probe_key_names(_Tags2([_Tag("android.control.zoomRatio")]), "clean test")
    assert any("not a single tag outside android.*" in line for line in plugin.journal), \
        plugin.journal

    mod.new_instance, mod.jint, mod.is_front, mod.is_dual = orig_ni, orig_jint, orig_front, orig_dual
    plugin.clear_state()

    assert isinstance(plugin.camera_report(), str)
    assert plugin.camera_type_name() == "unknown"

    print("smoke test: OK")
    print("\n".join(plugin.journal[:4]))


if __name__ == "__main__":
    main()
