"""Smoke test for round_cam_vivo.plugin without an Android device.

Stubs the Chaquopy / exteraGram SDK modules, loads the plugin as a Python module and checks
the rear-camera stabilization path, the 30 fps switch, the settings screen and the log.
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


class _Sess:
    """Сессия CameraX: только флаг фронталки и состояние жизни."""

    def __init__(self, front=False, closed=False):
        self.front = front
        self.closed = closed


class _Hooked:
    """Параметр хука метода rebindCamera: объект, на котором он вызван (thisObject)."""

    def __init__(self, session):
        self.thisObject = session


class _Boxed:
    """То, во что боксится int для CaptureRequest.Builder (java.lang.Integer в журнале)."""

    def __init__(self, value):
        self.value = value


class _Builder:
    """CaptureRequest.Builder: запоминает записи, get() отдаёт последнее значение ключа."""

    def __init__(self):
        self.written = []
        self.values = {}

    def set(self, key, value):
        self.written.append((key, value))
        self.values[key] = value

    def get(self, key):
        return self.values.get(key)


class _RejectBuilder(_Builder):
    def set(self, key, value):
        raise RuntimeError("java.lang.Long cannot be cast to java.lang.Integer")


class _Chars:
    """CameraCharacteristics: таблица «ключ → значение» (ключ — имя константы)."""

    def __init__(self, table):
        self.table = table

    def get(self, key):
        return self.table.get(key)


def _rear(optical=(1,), modes=(1,)):
    return _Chars({"LENS_FACING": 1,
                   "CONTROL_AVAILABLE_VIDEO_STABILIZATION_MODES": list(modes),
                   "LENS_INFO_AVAILABLE_OPTICAL_STABILIZATION": list(optical)})


def main():
    mod = load_plugin()

    # ---------- метаданные и описание ----------
    assert mod.__id__ == "round_cam_vivo"
    assert mod.__version__ == "3.20"
    assert mod.__category__ == ["media"]
    assert "Vivo" in mod.__name__
    assert mod.LENS_FACING_FRONT == 0 and mod.LENS_FACING_BACK == 1
    # описание: одно предложение на язык, без старых тем
    parts = [p for p in mod.__description__.split("\n\n") if p.strip()]
    assert len(parts) == 2 and parts[0].startswith("RU:") and parts[1].startswith("EN:"), parts
    for part in parts:
        body = part.split(":", 1)[1].strip()
        assert body.count(".") == 1 and body.endswith("."), body
    lowered = mod.__description__.lower()
    for word in ("перископ", "пересбор", "пауз", "телевик", "периск", "periscope", "rebuild", "pause"):
        assert word not in lowered, word

    # ---------- настройки ----------
    plugin = mod.RoundCamVivoPlugin()
    plugin.clear_state()
    rows = plugin.create_settings()
    switches = [r for r in rows if getattr(r, "key", None)]
    assert [r.key for r in switches] == ["rear_no_60"], [r.key for r in switches]
    assert switches[0].default is False
    texts = [r for r in rows if hasattr(r, "on_click")]
    assert len(texts) == 1, rows  # «Скопировать журнал»
    # одна сломанная строка не убивает экран
    built = plugin.make_rows((lambda: 1, lambda: 1 / 0, lambda: 2))
    assert built == [1, 2] and any("settings row 1" in line for line in plugin.journal)

    # ---------- загрузка: шесть перехватов, одна кнопка в меню ----------
    plugin.clear_state()
    plugin.menu_items = []
    registered = []
    mod.find_method = lambda cls, name, nparams=0: (cls, name, nparams)
    plugin.hook_method = lambda method, hook, priority=0: (registered.append(method) or ("ref", method))
    plugin.on_plugin_load()
    assert len(plugin.hook_refs) == 6 and plugin.absent == (), plugin.absent
    assert any("hooks 6 of 6" in line for line in plugin.journal), plugin.journal
    assert any("version 3.20" in line for line in plugin.journal)
    assert {name for _c, name, _n in registered} == {
        "rebindCamera", "getExtendedFramesPerSecond", "getCameraStabilization",
        "isRoundDualAvailable", "buildPreview", "createCaptureRequest"}
    assert [i.item_id for i in plugin.menu_items] == ["round_cam_vivo_log"]
    assert any("rear 30 fps off" in line for line in plugin.journal)
    # отсутствующий хук отмечается в журнале, остальные встают
    plugin.clear_state()
    plugin.hook_method = lambda method, hook, priority=0: ("ref", method)
    mod.find_method = lambda cls, name, nparams=0: None if name == "getCameraStabilization" else (cls, name)
    plugin.on_plugin_load()
    assert plugin.absent == ("getCameraStabilization",)
    assert any("missing: getCameraStabilization" in line for line in plugin.journal)
    plugin.on_plugin_unload()
    assert plugin.hook_refs == () and plugin.menu_items == []

    # ---------- бесшовный режим всегда выключен ----------
    plugin.clear_state()
    param = FakeParam()
    mod.DualAvailableHook(plugin).before_hooked_method(param)
    assert param.result is False
    assert any("seamless switching is off" in line for line in plugin.journal)

    # ---------- CameraX отводится только на задней камере ----------
    mod.is_front = lambda session: session.front
    plugin.clear_state()
    param = FakeParam()
    mod.StabilizationConfigHook(plugin).before_hooked_method(param)
    assert param.result is None  # нет открытия — настоящее значение
    plugin.ctx = [{"s": _Sess(front=False), "t0": 0.0, "applied": set()}]
    param = FakeParam()
    mod.StabilizationConfigHook(plugin).before_hooked_method(param)
    assert param.result is False and "CameraX out of the way" in plugin.ctx[-1]["applied"]
    plugin.ctx = [{"s": _Sess(front=True), "t0": 0.0, "applied": set()}]
    param = FakeParam()
    mod.StabilizationConfigHook(plugin).before_hooked_method(param)
    assert param.result is None  # фронталка — как в приложении

    # ---------- 30 FPS только на тылу ----------
    plugin.ctx = [{"s": _Sess(front=False), "t0": 0.0, "applied": set()}]
    plugin.settings = {}
    param = FakeParam()
    mod.RearFpsHook(plugin).before_hooked_method(param)
    assert param.result is None  # тумблер выключен
    plugin.settings = {"rear_no_60": True}
    param = FakeParam()
    mod.RearFpsHook(plugin).before_hooked_method(param)
    assert param.result is False and "30 FPS on the rear" in plugin.ctx[-1]["applied"]
    plugin.ctx = [{"s": _Sess(front=True), "t0": 0.0, "applied": set()}]
    param = FakeParam()
    mod.RearFpsHook(plugin).before_hooked_method(param)
    assert param.result is None  # фронталка не трогается
    plugin.ctx = []
    param = FakeParam()
    mod.RearFpsHook(plugin).before_hooked_method(param)
    assert param.result is None  # настройки приложения видят настоящее значение
    plugin.settings = {}

    # ---------- открытие камеры: начало и конец ----------
    plugin.clear_state()
    mod.is_closed = lambda session: session.closed
    mod.get_field = lambda obj, name: 30
    session = _Sess(front=False)
    mod.RebindHook(plugin).before_hooked_method(_Hooked(session))
    assert len(plugin.ctx) == 1 and plugin.active is session
    plugin.ctx[-1]["applied"].add("30 FPS on the rear")
    mod.RebindHook(plugin).after_hooked_method(_Hooked(session))
    assert plugin.ctx == []
    assert any(line.split(" ", 1)[1].startswith("rear: bound in") and "30 fps" in line
               and "30 FPS on the rear" in line for line in plugin.journal), plugin.journal

    # ---------- ключи запроса: план для задней камеры ----------
    stab_names = {"CONTROL_VIDEO_STABILIZATION_MODE": "stab", "LENS_OPTICAL_STABILIZATION_MODE": "ois"}
    mod.static_field = lambda cls_name, name: stab_names.get(name, name)
    mod.int_list = lambda value: list(value or [])
    plugin.clear_state()
    plan, text = plugin.request_stab_plan(_rear(optical=(1,), modes=(0, 1)))
    assert plan == [("ois", 1, "optical stabilization on"), ("stab", 0, "electronic stabilization off")]
    assert text == "optical stabilization on, electronic off (same as the app's Camera2 path)"
    plan, text = plugin.request_stab_plan(_rear(optical=(), modes=(1,)))
    assert plan == [("stab", 1, "EIS on")] and text == "electronic stabilization on"
    assert plugin.request_stab_plan(_rear(optical=(), modes=()))  == (None, None)

    mod.boxed = lambda value: _Boxed(value)
    mod.java_type_name = lambda obj: "java.lang.Integer" if isinstance(obj, _Boxed) else type(obj).__name__

    # ---------- запрос камеры: пишем на задней, не трогаем фронталку ----------
    plugin.clear_state()
    builder = _Builder()
    plugin.apply_request_stabilization(builder)
    assert builder.written == [] and plugin.journal == []  # кружок не открыт
    plugin.ctx = [{"s": _Sess(front=True), "t0": 0.0, "applied": set()}]
    plugin.apply_request_stabilization(builder)
    assert builder.written == [] and plugin.stab_plan is mod.NO_PLAN
    assert any("the front camera is left to the app" in line for line in plugin.journal)

    plugin.clear_state()
    calls = {"chars": 0}
    chars = _rear(optical=(1,), modes=(0, 1))

    def counted():
        calls["chars"] += 1
        return chars

    plugin.camera_characteristics = counted
    plugin.ctx = [{"s": _Sess(front=False), "t0": 0.0, "applied": set()}]
    builder = _Builder()
    plugin.apply_request_stabilization(builder)
    assert [k for k, _v in builder.written] == ["ois", "stab"]
    assert plugin.stab_written and plugin.stab_sets == 1 and plugin.stab_fail is False
    assert any("written as java.lang.Integer" in line for line in plugin.journal), plugin.journal
    assert any("keys in capture request #1" in line for line in plugin.journal)
    assert "optical stabilization on, electronic off" in plugin.ctx[-1]["applied"].pop()
    # CameraX зовёт createCaptureRequest на каждый кадр: ключи идут без новых запросов к системе
    plugin.ctx = [{"s": _Sess(front=False), "t0": 0.0, "applied": set()}]
    for _i in range(30):
        plugin.apply_request_stabilization(builder)
    assert plugin.stab_sets == 31 and calls["chars"] == 1
    assert len(builder.written) == 2 + 60
    # закрытие камеры — одна строка в журнале, а не сотни
    plugin.journal = []
    plugin.stab_summary()
    assert plugin.stab_sets == 0 and plugin.stab_plan is None
    assert any("the keys went into 31 capture requests while the camera was open" in line
               for line in plugin.journal), plugin.journal
    plugin.stab_summary()
    assert len([line for line in plugin.journal if "keys went into" in line]) == 1

    # камера отказала — ключи больше не пишем, в журнал один раз
    plugin.clear_state()
    plugin.camera_characteristics = counted
    plugin.ctx = [{"s": _Sess(front=False), "t0": 0.0, "applied": set()}]
    plugin.apply_request_stabilization(_RejectBuilder())
    assert plugin.stab_fail is True and plugin.stab_plan is None
    later = _Builder()
    plugin.apply_request_stabilization(later)
    assert later.written == []
    assert any("the camera refused optical stabilization on" in line for line in plugin.journal), plugin.journal

    # ---------- камера, если превью её не назвало: ищем заднюю по линзе ----------
    class _Sys:
        def getCameraIdList(self):  # noqa: N802
            return ["0", "1"]

        def getCameraCharacteristics(self, cam_id):  # noqa: N802
            return by_id[cam_id]

    class _Ctx:
        def getSystemService(self, name):  # noqa: N802
            return _Sys()

    by_id = {"0": _Chars({"LENS_FACING": 0, "CONTROL_AVAILABLE_VIDEO_STABILIZATION_MODES": [1],
                          "LENS_INFO_AVAILABLE_OPTICAL_STABILIZATION": []}),
             "1": _rear(optical=(1,), modes=(0, 1))}
    mod.app_context = lambda: _Ctx()
    mod.java_items = lambda value: list(value or [])
    plugin = mod.RoundCamVivoPlugin()  # чистый экземпляр: без подмены camera_characteristics из теста выше
    plugin.clear_state()
    plugin.active = _Sess(front=False)
    plugin.preview_camera_info = lambda: None
    picked = plugin.camera_characteristics()
    assert picked is by_id["1"], picked  # задняя с оптикой, а не фронталка
    plugin.active = None
    assert plugin.camera_characteristics() is None

    # ---------- журнал и текст пункта меню ----------
    plugin.clear_state()
    plugin.log_msg("first")
    plugin.log_once("k", "once")
    plugin.log_once("k", "once")
    assert len([line for line in plugin.journal if line.endswith("once")]) == 1
    for _i in range(mod.JOURNAL_LINES + 10):
        plugin.log_msg(f"line {_i}")
    assert len(plugin.journal) == mod.JOURNAL_LINES

    # ---------- в плагине не осталось лишнего ----------
    text = open(PLUGIN, encoding="utf-8").read()
    lowered_src = text.lower()
    for word in ("tele_", "telephoto", "uw_720p", "defer_sweep", "watchdog", "round_verdict", "dual_force",
                 "front_no_60", "front_stab_keys", "front_no_stab", "result_probe", "probe",
                 "zoom", "lens map", "readout", "periscope", "перископ", "пересбор", "пауз", "interop$extender"):
        assert word not in lowered_src, word
    compile(text, PLUGIN, "exec")

    print("smoke test: OK")


if __name__ == "__main__":
    main()
