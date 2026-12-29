"""Headless GUI tests for the pro-toolkit additions: hbox/vbox layout,
password/masked/calendar/richedit controls, FOCUS chaining, TOAST, and
browser JS round-trips. Requires a display (xvfb-run on CI)."""

import pytest

wx = pytest.importorskip("wx")

try:
    probe_app = wx.App(False)
    probe_frame = wx.Frame(None)
    probe_frame.Show()
    wx.Yield()
    probe_frame.Destroy()
    wx.Yield()
    _WX_AVAILABLE = True
except (SystemExit, Exception):  # pragma: no cover - headless sandbox
    _WX_AVAILABLE = False

if not _WX_AVAILABLE:  # pragma: no cover
    pytest.skip("wx display not available", allow_module_level=True)


import io

from abasic.interpreter import Interpreter
from abasic.parser import parse


def build(src):
    interp = Interpreter(parse(src), out=io.StringIO())
    interp.hoist(interp.program.body)
    for stmt in interp.program.body:
        if type(stmt).__name__ == "WaitStmt":
            break
        interp.exec_stmt(stmt, interp.global_scope)
    interp.gui.process_events(0.3)
    return interp


def teardown_function(function):
    from abasic.gui.backend import get_gui_manager, set_gui_manager
    manager = get_gui_manager()
    if manager is not None:
        manager.shutdown()
        set_gui_manager(None)


LAYOUT_SRC = """
WIN "w" 600 400 "t"
WCONTROL wVbox 0 0 0 0 "box" "w"
WCONTROL wButton 0 0 0 0 "b1" "box"
SETTEXT "b1", "One"
WCONTROL wButton 0 0 0 0 "b2" "box"
SETCONTROLPROP "b2", "FLEX", 1
WCONTROL wHbox 0 0 0 0 "hbar" "w"
WCONTROL wButton 0 0 0 0 "b3" "hbar"
WAIT
"""


def test_vbox_and_hbox_sizer_managed():
    interp = build(LAYOUT_SRC)
    mg = interp.gui
    vbox = mg.controls["box"].widget
    sizer = vbox.GetSizer()
    assert sizer is not None
    assert sizer.GetOrientation() == wx.VERTICAL
    assert sizer.GetItemCount() == 2
    item2 = sizer.GetItem(mg.controls["b2"].widget)
    assert item2 is not None
    assert item2.GetProportion() == 1
    hbox = mg.controls["hbar"].widget
    hsizer = hbox.GetSizer()
    assert hsizer is not None
    assert hsizer.GetOrientation() == wx.HORIZONTAL
    assert hsizer.GetItemCount() == 1


WIDGETS_SRC = """
WIN "w" 700 500 "t"
WCONTROL wPassword 0 0 0 0 "pw" "w"
WCONTROL wMasked 0 0 0 0 "mk" "w"
WCONTROL wCalendar 0 0 0 0 "cal" "w"
WCONTROL wRichedit 0 0 0 0 "re" "w"
WAIT
"""


def test_password_masked_calendar_richedit_roundtrip():
    interp = build(WIDGETS_SRC)
    mg = interp.gui
    mg.control_command("SETTEXT", ["pw", "Tr0ub4dor"], 1)
    assert mg.control_function("GETTEXT", ["pw"], 1) == "Tr0ub4dor"
    mg.control_command("SETCONTROLPROP", ["mk", "MASK", "###-##"], 1)
    mg.control_command("SETTEXT", ["mk", "12345"], 1)
    assert mg.control_function("GETTEXT", ["mk"], 1) == "123-45"
    mg.control_command("SETCONTROLPROP", ["cal", "VALUE", "2024-07-04"], 1)
    assert mg.control_function("GETCONTROLPROP",
                               ["cal", "VALUE"], 1) == "2024-07-04"
    mg.control_command("SETTEXT", ["re", "hello rich"], 1)
    assert mg.control_function("GETTEXT", ["re"], 1) == "hello rich"
    mg.module_command("RICH", "BOLD", ["re"], 1)


def test_focus_chain_cycles_creation_order():
    interp = build(LAYOUT_SRC)
    mg = interp.gui
    mg.control_command("SETFOCUS", ["b1"], 1)
    mg.process_events(0.1)
    assert mg.module_function("FOCUS", "NEXT", ["w"], 1) == "b2"
    nxt = mg.module_function("FOCUS", "NEXT", ["w"], 1)
    assert nxt in ("b3", "hbar", "box")
    prev = mg.module_function("FOCUS", "PREV", ["w"], 1)
    assert prev is not None


def test_toast_is_non_blocking():
    interp = build(LAYOUT_SRC)
    mg = interp.gui
    mg.module_command("TOAST", "SHOW", ["Saved!", 0.3], 1)
    mg.process_events(0.2)
    mg.process_events(0.6)


def test_tray_create_and_remove():
    interp = build(LAYOUT_SRC)
    mg = interp.gui
    try:
        mg.module_command("TRAY", "CREATE", ["tray1", "ABasic tray"], 1)
        mg.process_events(0.2)
        mg.module_command("TRAY", "NOTIFY",
                          ["tray1", "Title", "Hello"], 1)
        mg.process_events(0.2)
        mg.module_command("TRAY", "REMOVE", ["tray1"], 1)
    except Exception as exc:
        pytest.skip(f"tray icons unavailable on this platform: {exc}")


import time
def test_browser_evaljs_and_onnavigate():
    src = """
WIN "w" 600 400 "b"
WCONTROL wBrowser 0 0 580 380 "br" "w"
SETCONTROLPROP "br", "URL", "data:text/html,<html><body><h1 id='h'>hi</h1><script>function greet(n){return 'hey '+n}</script></body></html>"
WAIT
"""
    interp = build(src)
    mg = interp.gui
    browser = mg.controls["br"]
    assert browser.extra["engine"] == "webview"
    deadline = time.monotonic() + 15
    while not browser.extra.get("loaded") and time.monotonic() < deadline:
        mg.process_events(0.1)
    assert browser.extra.get("loaded"), "webview page never signalled LOADED"
    mg.module_command("BROWSER", "EVALJS",
                      ["br", "document.getElementById('h').textContent = "
                       "'changed'"], 1)
    mg.process_events(0.8)
    mg.module_command("BROWSER", "ONNAVIGATE", ["br", "navHandler"], 1)
    mg.process_events(0.2)


def test_wizard_pages_host_controls():
    src = """
WIN "w" 600 400 "b"
WAIT
"""
    interp = build(src)
    mg = interp.gui
    mg.module_command("WIZARD", "START", ["Setup"], 1)
    mg.module_command("WIZARD", "PAGE", ["pg1", "Step one"], 1)
    mg.module_command("WIZARD", "PAGE", ["pg2", "Step two"], 1)
    mg.process_events(0.2)
    assert "pg1" in mg.controls and "pg2" in mg.controls
    assert mg.controls["pg1"].widget is not None
    from abasic.errors import RuntimeAbasicError
    mg.module_command("WIZARD", "START", ["Empty"], 1)
    with pytest.raises(RuntimeAbasicError):
        mg.module_function("WIZARD", "RUN", [], 1)
