"""GUI backend tests.

These tests drive the DPI-aware wxPython backend in-process: they execute
a program's top level (skipping WAIT, which would block in the main loop),
then fire handlers directly and inspect widget state.

They require a display; they are skipped automatically when wxPython or a
display is unavailable (run pytest under xvfb-run on CI).
"""

import io

import pytest

import abasic.main as main_mod
from abasic import Interpreter, ParseError
from abasic.parser import parse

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


def build(code, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    program = parse(code)
    interp = Interpreter(program, script_path=str(tmp_path / "prog.bas"),
                         program_args=["prog.bas"])
    main_mod._script_dir = str(tmp_path)
    interp.hoist(program.body)
    for stmt in program.body:
        if type(stmt).__name__ == "WaitStmt":
            continue
        interp.exec_stmt(stmt, interp.global_scope)
    return interp


def teardown_function(function):
    from abasic.gui.backend import get_gui_manager, set_gui_manager
    manager = get_gui_manager()
    if manager is not None:
        manager.shutdown()
        set_gui_manager(None)


def test_dpi_scale_factor_is_positive(tmp_path, monkeypatch):
    interp = build('WIN "w" 400 300 "T"', tmp_path, monkeypatch)
    manager = interp.gui
    assert manager.scale >= 1.0
    assert manager.S(100) >= 100


def test_window_and_button(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "Demo"
WCONTROL wButton 10 10 120 34 "btnSave" 0
SETTEXT "btnSave", "Save it"
""", tmp_path, monkeypatch)
    manager = interp.gui
    window = manager.windows["mainWindow"]
    assert window.title == "Demo"
    assert manager.controls["btnSave"].ctype == "wButton"
    button = manager.controls["btnSave"].widget
    assert button.GetLabel() == "Save it"
    manager.process_events(0.05)
    assert button.GetSize().width >= manager.S(120) - 20


def test_click_handler_and_gettext(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "Demo"
WCONTROL wEditbox 10 10 200 30 "txtName" 0
SETTEXT "txtName", "Amit"
WCONTROL wButton 10 50 100 30 "btnGo" 0
DEFSTR seen
SUBID "btnGo" ON CLICK
    seen = GETTEXT("txtName")
    SETTEXT "txtName", "clicked"
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    assert manager.control_function("GETTEXT", ["txtName"], None) == "Amit"
    manager.fire("btnGo", "CLICK")
    assert interp.global_scope.vars["seen"] == "Amit"
    assert manager.control_function("GETTEXT", ["txtName"], None) == "clicked"


def test_real_button_click_event(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "Demo"
WCONTROL wButton 10 10 100 30 "btnGo" 0
DEFINT clicks
SUBID "btnGo" ON CLICK
    clicks = clicks + 1
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    button = manager.controls["btnGo"].widget
    button.ProcessEvent(wx.CommandEvent(wx.wxEVT_COMMAND_BUTTON_CLICKED,
                                        button.GetId()))
    manager.process_events(0.05)
    assert interp.global_scope.vars["clicks"] == 1


def test_event_object_in_handler(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "Demo"
WCONTROL wListbox 10 10 120 90 "lbItems" 0
DEFSTR seenValue
DEFINT seenIndex
SUBID "lbItems" ON SELECT
    seenValue = EVENT.VALUE
    seenIndex = EVENT.INDEX
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    manager.fire("lbItems", "SELECT", value="Green", index=1)
    assert interp.global_scope.vars["seenValue"] == "Green"
    assert interp.global_scope.vars["seenIndex"] == 1


def test_close_event_cancellation(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "Demo"
DEFBOOL keepOpen
keepOpen = TRUE
SUBID "mainWindow" ON CLOSE
    IF keepOpen THEN
        EVENT.CANCEL = TRUE
    ENDIF
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    manager.close_window("mainWindow")
    assert "mainWindow" in manager.windows
    interp.global_scope.vars["keepOpen"] = False
    manager.close_window("mainWindow")
    assert "mainWindow" not in manager.windows


def test_listview(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 500 400 "Demo"
WCONTROL wListview 10 10 400 200 "lvUsers" 0
LISTVIEW.ADDCOLUMN "lvUsers", "Name", 200
LISTVIEW.ADDCOLUMN "lvUsers", "Age", 80
LISTVIEW.ADDROW "lvUsers", ["Amit", 25]
LISTVIEW.ADDROW "lvUsers", ["Neha", 30]
""", tmp_path, monkeypatch)
    manager = interp.gui
    assert manager.module_function("LISTVIEW", "ROWCOUNT", ["lvUsers"],
                                   None) == 2
    assert manager.module_function("LISTVIEW", "COLUMNCOUNT", ["lvUsers"],
                                   None) == 2
    assert manager.module_function("LISTVIEW", "GETCELL",
                                   ["lvUsers", 1, 0], None) == "Neha"
    manager.module_command("LISTVIEW", "SETCELL", ["lvUsers", 0, 1, "26"],
                           None)
    assert manager.module_function("LISTVIEW", "GETCELL",
                                   ["lvUsers", 0, 1], None) == "26"
    manager.module_command("LISTVIEW", "SELECTROW", ["lvUsers", 1], None)
    manager.process_events(0.05)
    assert manager.module_function("LISTVIEW", "GETSELECTEDROW",
                                   ["lvUsers"], None) == 1


def test_listview_addrow_fires_change(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 500 400 "Demo"
WCONTROL wListview 10 10 400 200 "lv" 0
LISTVIEW.ADDCOLUMN "lv", "Name", 200
DEFINT changes
SUBID "lv" ON CHANGE
    changes = changes + 1
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    manager.module_command("LISTVIEW", "ADDROW", ["lv", ["Amit"]], None)
    manager.module_command("LISTVIEW", "CLEAR", ["lv"], None)
    assert interp.global_scope.vars["changes"] == 2


def test_treeview(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "Demo"
WCONTROL wTreeview 10 10 200 200 "tvFiles" 0
TREE.ADD "tvFiles", "NULL", "nodeRoot", "project"
TREE.ADD "tvFiles", "nodeRoot", "nodeSrc", "src"
""", tmp_path, monkeypatch)
    manager = interp.gui
    tree = manager.controls["tvFiles"].widget
    assert "nodeSrc" in manager.controls["tvFiles"].extra["items"]
    parent_item = manager.controls["tvFiles"].extra["items"]["nodeRoot"]
    child_item = manager.controls["tvFiles"].extra["items"]["nodeSrc"]
    assert tree.GetItemParent(child_item) == parent_item
    manager.module_command("TREE", "EXPAND", ["tvFiles", "nodeRoot"], None)
    assert tree.IsExpanded(parent_item)
    manager.module_command("TREE", "COLLAPSE", ["tvFiles", "nodeRoot"], None)
    assert not tree.IsExpanded(parent_item)
    assert manager.module_function("TREE", "GETSELECTED", ["tvFiles"],
                                   None) is None


def test_treeview_selection_event(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "Demo"
WCONTROL wTreeview 10 10 200 200 "tv" 0
TREE.ADD "tv", "NULL", "nodeRoot", "project"
DEFSTR selected
SUBID "tv" ON SELECT
    selected = EVENT.VALUE
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    control = manager.controls["tv"]
    item = control.extra["items"]["nodeRoot"]
    control.widget.SelectItem(item)
    manager.process_events(0.05)
    assert interp.global_scope.vars["selected"] == "nodeRoot"


def test_tabcontrol(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "Demo"
WCONTROL wTabcontrol 10 10 300 200 "tcMain" 0
TAB.ADD "tcMain", "General"
TAB.ADD "tcMain", "Advanced"
WCONTROL wButton 10 10 100 30 "btnTab" "tcMain.tab0"
""", tmp_path, monkeypatch)
    manager = interp.gui
    assert manager.module_function("TAB", "COUNT", ["tcMain"], None) == 2
    assert "tcMain.tab0" in manager.controls
    manager.module_command("TAB", "SELECT", ["tcMain", 1], None)
    manager.process_events(0.05)
    assert manager.module_function("TAB", "GETSELECTED", ["tcMain"],
                                   None) == 1


def test_timer_tick_fires(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "Demo"
WCONTROL wTimer 0 0 0 0 "tmClock" 0
TIMER.SETINTERVAL "tmClock", 20
DEFINT ticks
SUBID "tmClock" ON TICK
    ticks = ticks + 1
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    manager.timer_command("START", ["tmClock"], None)
    manager.process_events(0.15)
    assert interp.global_scope.vars["ticks"] >= 1
    manager.timer_command("STOP", ["tmClock"], None)
    after = interp.global_scope.vars["ticks"]
    manager.process_events(0.1)
    assert interp.global_scope.vars["ticks"] == after


def test_menu_bar(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "Demo"
CREATEMENU "mainMenu"
ADDMENU "mainMenu", "File"
ADDMENUITEM "mainMenu", "File", "Save", "menuSave"
SETMENU "mainWindow", "mainMenu"
DEFSTR clicked
SUBID "menuSave" ON CLICK
    clicked = "yes"
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    manager.fire("menuSave", "CLICK")
    assert interp.global_scope.vars["clicked"] == "yes"


def test_statusbar_and_toolbar(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "Demo"
STATUS.SETTEXT "mainWindow", "Ready"
WCONTROL wToolbar 0 0 400 30 "mainToolbar" 0
TOOLBAR.ADDBUTTON "mainToolbar", "btnNew", "New"
DEFSTR toolbarClick
SUBID "btnNew" ON CLICK
    toolbarClick = "new"
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    statusbar = manager.windows["mainWindow"].statusbar
    assert statusbar is not None
    assert statusbar.widget.GetStatusText(0) == "Ready"
    manager.fire("btnNew", "CLICK")
    assert interp.global_scope.vars["toolbarClick"] == "new"


def test_statusbar_panels(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "Demo"
STATUS.SETTEXT "mainWindow", "Ready"
STATUS.ADDPANEL "mainWindow", 150
STATUS.SETPANELTEXT "mainWindow", 1, "Zoom: 100%"
""", tmp_path, monkeypatch)
    manager = interp.gui
    statusbar = manager.windows["mainWindow"].statusbar
    assert statusbar.widget.GetStatusText(1) == "Zoom: 100%"
    assert statusbar.widget.GetFieldsCount() == 2


def test_canvas_drawing(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "Demo"
WCONTROL wCanvas 10 10 300 200 "drawingArea" 0
LINE "drawingArea", 10, 10, 100, 100
CIRCLE "drawingArea", 100, 100, 50
RECT "drawingArea", 20, 20, 100, 80
ELLIPSE "drawingArea", 100, 100, 80, 40
PSET "drawingArea", 10, 10
""", tmp_path, monkeypatch)
    canvas = interp.gui.controls["drawingArea"]
    assert len(canvas.extra["ops"]) == 5


def test_canvas_save_bitmap(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "Demo"
WCONTROL wCanvas 10 10 300 200 "drawingArea" 0
LINE "drawingArea", 10, 10, 100, 100
SAVEBITMAP "drawingArea", "canvas.png"
""", tmp_path, monkeypatch)
    assert (tmp_path / "canvas.png").exists()


def test_dialogs_return_cancellation(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "Demo"
""", tmp_path, monkeypatch)
    manager = interp.gui
    from unittest.mock import patch
    with patch.object(wx.TextEntryDialog, "ShowModal",
                      return_value=wx.ID_CANCEL):
        assert manager.inputbox(["Name?"]) is None


def test_control_properties(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "Demo"
WCONTROL wButton 10 10 100 30 "btnSave" 0
SETCONTROLPROP "btnSave", "BGCOLOR", "#3366CC"
SETCONTROLPROP "btnSave", "FGCOLOR", "#FFFFFF"
""", tmp_path, monkeypatch)
    manager = interp.gui
    button = manager.controls["btnSave"].widget
    assert button.GetBackgroundColour().GetAsString(wx.C2S_HTML_SYNTAX) \
        == "#3366CC"
    assert button.GetForegroundColour().GetAsString(wx.C2S_HTML_SYNTAX) \
        == "#FFFFFF"
    value = manager.control_function("GETCONTROLPROP",
                                     ["btnSave", "BGCOLOR"], None)
    assert value == "#3366CC"


def test_progressbar_and_slider_properties(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "Demo"
WCONTROL wProgressbar 10 10 200 24 "pb" 0
WCONTROL wSlider 10 50 200 30 "sl" 0
SETCONTROLPROP "pb", "VALUE", 42
SETCONTROLPROP "sl", "VALUE", 60
SETCONTROLPROP "sl", "MAX", 200
""", tmp_path, monkeypatch)
    manager = interp.gui
    assert manager.control_function("GETCONTROLPROP", ["pb", "VALUE"],
                                    None) == 42
    assert manager.control_function("GETCONTROLPROP", ["sl", "VALUE"],
                                    None) == 60
    assert manager.control_function("GETCONTROLPROP", ["sl", "MAX"],
                                    None) == 200


def test_unknown_control_raises(tmp_path, monkeypatch):
    interp = build('WIN "mainWindow" 400 300 "Demo"', tmp_path, monkeypatch)
    from abasic import RuntimeAbasicError
    with pytest.raises(RuntimeAbasicError):
        interp.gui.control_command("SETTEXT", ["nope", "x"], None)


def test_code_editor_text_ops(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 600 400 "Demo"
WCONTROL wCodeEditor 10 10 500 300 "txtCode" 0
SETTEXT "txtCode", "DEFINT x"
CODE.SETLANGUAGE "txtCode", "ABASIC"
CODE.SETTHEME "txtCode", "DARK"
CODE.SETLINENUMBERS "txtCode", TRUE
""", tmp_path, monkeypatch)
    manager = interp.gui
    editor = manager.controls["txtCode"]
    from abasic.gui import codeeditor
    assert codeeditor.function(manager, "LINECOUNT", ["txtCode"], None) == 1
    assert codeeditor.function(manager, "GETSELECTED", ["txtCode"],
                               None) is None
    assert manager.control_function("GETTEXT", ["txtCode"], None) == \
        "DEFINT x"
    codeeditor.command(manager, "INSERTLINE",
                       ["txtCode", 1, "PRINT x"], None)
    assert codeeditor.function(manager, "LINECOUNT", ["txtCode"], None) == 2
    assert codeeditor.function(manager, "GETLINECONTENT",
                               ["txtCode", 1], None) == "PRINT x"
    codeeditor.command(manager, "DELETELINE", ["txtCode", 1], None)
    assert codeeditor.function(manager, "LINECOUNT", ["txtCode"], None) == 1


def test_radio_buttons_are_exclusive(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "Demo"
WCONTROL wRadiobutton 10 10 100 30 "rbA" 0
WCONTROL wRadiobutton 10 50 100 30 "rbB" 0
SETCONTROLPROP "rbA", "CHECKED", TRUE
DEFSTR picked
SUBID "rbB" ON CLICK
    picked = "b"
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    radio = manager.controls["rbB"].widget
    radio.SetValue(True)
    radio.ProcessEvent(wx.CommandEvent(
        wx.wxEVT_COMMAND_RADIOBUTTON_SELECTED, radio.GetId()))
    manager.process_events(0.05)
    assert interp.global_scope.vars["picked"] == "b"
    assert not manager.controls["rbA"].widget.GetValue()


def test_checkbox_click_event(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "Demo"
WCONTROL wCheckbox 10 10 140 30 "cbAgree" 0
DEFBOOL state
SUBID "cbAgree" ON CLICK
    state = EVENT.VALUE
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    checkbox = manager.controls["cbAgree"].widget
    checkbox.SetValue(True)
    checkbox.ProcessEvent(wx.CommandEvent(wx.wxEVT_COMMAND_CHECKBOX_CLICKED,
                                          checkbox.GetId()))
    manager.process_events(0.05)
    assert interp.global_scope.vars["state"] == True


def test_control_parent_must_belong_to_a_window(tmp_path, monkeypatch):
    from abasic.errors import AbasicError
    interp = build("""
WIN "mainWindow" 400 300 "Demo"
WCONTROL wTimer 0 0 0 0 "tm" 0
""", tmp_path, monkeypatch)
    program = parse('WCONTROL wButton 10 10 100 30 "btnX" "tm"')
    try:
        for stmt in program.body:
            interp.exec_stmt(stmt, interp.global_scope)
        assert False, "parenting to a windowless control should fail"
    except AbasicError:
        pass


def test_close_window_forgets_its_controls(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "Demo"
WIN "subWin" 300 200 "Sub"
WCONTROL wButton 10 10 100 30 "btnSub" "subWin"
""", tmp_path, monkeypatch)
    manager = interp.gui
    assert "btnSub" in manager.controls
    manager.close_window("subWin")
    assert "subWin" not in manager.windows
    assert "btnSub" not in manager.controls


def test_destroy_control_forgets_descendants(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "Demo"
WCONTROL wPanel 10 10 300 200 "panel" 0
WCONTROL wButton 5 5 100 30 "btnInside" "panel"
""", tmp_path, monkeypatch)
    manager = interp.gui
    manager.control_command("DESTROYCONTROL", ["panel"], 1)
    assert "panel" not in manager.controls
    assert "btnInside" not in manager.controls


def test_wcontrol_parent_pins_the_window(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "Main"
WIN "subWin" 300 200 "Sub"
""", tmp_path, monkeypatch)
    program = parse('WCONTROL wButton 10 10 100 30 "btnPinned" "subWin"')
    for stmt in program.body:
        interp.exec_stmt(stmt, interp.global_scope)
    assert interp.gui.controls["btnPinned"].window_name == "subWin"


def test_wcontrol_unknown_parent_window_is_rejected(tmp_path, monkeypatch):
    from abasic.errors import AbasicError
    interp = build("""
WIN "mainWindow" 400 300 "Main"
WIN "subWin" 300 200 "Sub"
WCONTROL wPanel 10 10 200 100 "panel" "mainWindow"
""", tmp_path, monkeypatch)
    program = parse('WCONTROL wButton 5 5 80 26 "btnOk2" "noSuchWindow"')
    try:
        for stmt in program.body:
            interp.exec_stmt(stmt, interp.global_scope)
        assert False, "unknown parent window should be rejected"
    except AbasicError:
        pass


def test_declared_statusbar_belongs_to_its_window(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "Demo"
WCONTROL wStatusbar 0 0 0 24 "sbMain" "mainWindow"
""", tmp_path, monkeypatch)
    manager = interp.gui
    sb = manager.controls["sbMain"]
    assert sb.window_name == "mainWindow"
    assert sb.widget is not None
    manager.module_command("STATUS", "SETTEXT", ["sbMain", "hello"], 1)
    manager.process_events(0.05)
    assert sb.widget.GetStatusText(0) == "hello"


def test_menu_items_get_the_window_on_setmenu(tmp_path, monkeypatch):
    interp = build("""
CREATEMENU "mainMenu"
ADDMENU "mainMenu", "File"
ADDMENUITEM "mainMenu", "File", "Quit", "mQuit"
WIN "mainWindow" 400 300 "Demo"
SETMENU "mainWindow", "mainMenu"
""", tmp_path, monkeypatch)
    item = interp.gui.controls["mQuit"]
    assert item.window_name == "mainWindow"


def test_timepicker_text_value_and_change(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "Demo"
WCONTROL wTimepicker 10 10 120 28 "tpWhen" 0
DEFSTR picked
SUBID "tpWhen" ON CHANGE
    picked = EVENT.VALUE
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    manager.control_command("SETTEXT", ["tpWhen", "12:45"], 1)
    manager.process_events(0.05)
    assert manager.control_function("GETTEXT", ["tpWhen"], 1) == "12:45:00"
    assert interp.global_scope.vars["picked"] == "12:45:00"
    assert manager.control_function("GETCONTROLPROP",
                                    ["tpWhen", "VALUE"], 1) == "12:45:00"
    from abasic.errors import AbasicError
    try:
        manager.control_command("SETTEXT", ["tpWhen", "not a time"], 1)
        assert False, "invalid time should be rejected"
    except AbasicError:
        pass


def test_datepicker_text_value_and_change(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "Demo"
WCONTROL wDatepicker 10 10 140 28 "dpWhen" 0
DEFSTR picked
SUBID "dpWhen" ON CHANGE
    picked = EVENT.VALUE
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    manager.control_command("SETTEXT", ["dpWhen", "2025-03-14"], 1)
    manager.process_events(0.05)
    assert manager.control_function("GETTEXT", ["dpWhen"], 1) == "2025-03-14"
    assert interp.global_scope.vars["picked"] == "2025-03-14"
    assert manager.control_function("GETCONTROLPROP",
                                    ["dpWhen", "VALUE"], 1) == "2025-03-14"
    from abasic.errors import AbasicError
    try:
        manager.control_command("SETTEXT", ["dpWhen", "not a date"], 1)
        assert False, "invalid date should be rejected"
    except AbasicError:
        pass


def test_datepicker_format_property(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "Demo"
WCONTROL wDatepicker 10 10 140 28 "dpDue" 0
DEFSTR picked
SUBID "dpDue" ON CHANGE
    picked = EVENT.VALUE
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    manager.control_command("SETCONTROLPROP", ["dpDue", "FORMAT",
                                               "DD-MM-YYYY"], 1)
    manager.control_command("SETTEXT", ["dpDue", "25-12-2025"], 1)
    manager.process_events(0.05)
    assert manager.control_function("GETTEXT", ["dpDue"], 1) == "25-12-2025"
    assert manager.control_function("GETCONTROLPROP",
                                    ["dpDue", "VALUE"], 1) == "25-12-2025"
    assert manager.control_function("GETCONTROLPROP",
                                    ["dpDue", "FORMAT"], 1) == "DD-MM-YYYY"
    assert interp.global_scope.vars["picked"] == "25-12-2025"
    from abasic.errors import AbasicError
    for bad in ("2025-12-25", "25-13-2025", "not a date"):
        try:
            manager.control_command("SETTEXT", ["dpDue", bad], 1)
            assert False, f"invalid date {bad} should be rejected"
        except AbasicError:
            pass
    try:
        manager.control_command("SETCONTROLPROP", ["dpDue", "FORMAT",
                                                   "DD-YYYY"], 1)
        assert False, "invalid format should be rejected"
    except AbasicError:
        pass


def test_datepicker_format_slash_order(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "Demo"
WCONTROL wDatepicker 10 10 140 28 "dp" 0
""", tmp_path, monkeypatch)
    manager = interp.gui
    manager.control_command("SETCONTROLPROP", ["dp", "FORMAT",
                                               "MM/DD/YYYY"], 1)
    manager.control_command("SETTEXT", ["dp", "12/25/2025"], 1)
    assert manager.control_function("GETTEXT", ["dp"], 1) == "12/25/2025"
    manager.control_command("SETCONTROLPROP", ["dp", "FORMAT",
                                               "YYYY.MM.DD"], 1)
    manager.control_command("SETTEXT", ["dp", "2025.01.02"], 1)
    assert manager.control_function("GETCONTROLPROP",
                                    ["dp", "VALUE"], 1) == "2025.01.02"


def test_new_widgets_props_and_events(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 500 400 "Demo"
WCONTROL wSpinner 10 10 120 28 "spCount" 0
WCONTROL wToggle 10 50 140 30 "tbToggle" 0
SETTEXT "tbToggle", "Toggle me"
WCONTROL wHyperlink 10 90 200 26 "hlDocs" 0
WCONTROL wColorPicker 10 130 120 28 "cpColor" 0
WCONTROL wMarkdown 10 170 300 150 "mdView" 0
DEFSTR seen
SUBID "spCount" ON CHANGE
    seen = "spin:" + STR$(EVENT.VALUE)
ENDSUB
SUBID "tbToggle" ON CLICK
    seen = "toggle:" + STR$(GETCONTROLPROP("tbToggle", "CHECKED"))
ENDSUB
SUBID "hlDocs" ON CLICK
    seen = "link"
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui

    manager.control_command("SETCONTROLPROP", ["spCount", "VALUE", 7], 1)
    assert manager.control_function("GETCONTROLPROP",
                                    ["spCount", "VALUE"], 1) == 7
    manager.control_command("SETCONTROLPROP", ["spCount", "MIN", 5], 1)
    manager.control_command("SETCONTROLPROP", ["spCount", "MAX", 20], 1)
    assert manager.control_function("GETCONTROLPROP",
                                    ["spCount", "MIN"], 1) == 5
    assert manager.control_function("GETCONTROLPROP",
                                    ["spCount", "MAX"], 1) == 20

    manager.controls["tbToggle"].widget.SetValue(True)
    manager.controls["tbToggle"].widget.ProcessEvent(wx.CommandEvent(
        wx.wxEVT_COMMAND_TOGGLEBUTTON_CLICKED,
        manager.controls["tbToggle"].widget.GetId()))
    manager.process_events(0.05)
    assert interp.global_scope.vars["seen"] == "toggle:TRUE"

    manager.control_command("SETCONTROLPROP",
                            ["hlDocs", "URL", "https://x.example"], 1)
    assert manager.control_function("GETCONTROLPROP",
                                    ["hlDocs", "URL"], 1) == "https://x.example"

    manager.control_command("SETCONTROLPROP",
                            ["cpColor", "VALUE", "#3366CC"], 1)
    assert manager.control_function("GETCONTROLPROP",
                                    ["cpColor", "VALUE"], 1) == "#3366CC"

    manager.control_command("SETTEXT", ["mdView", "# Head\n- item"], 1)
    assert manager.control_function("GETTEXT", ["mdView"], 1) == "# Head\n- item"


def test_settooltip_and_placeholder(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "Demo"
WCONTROL wButton 10 10 100 30 "btnX" 0
WCONTROL wEditbox 10 50 200 28 "txtX" 0
""", tmp_path, monkeypatch)
    manager = interp.gui
    manager.control_command("SETTOOLTIP", ["btnX", "helpful hint"], 1)
    manager.control_command("SETCONTROLPROP",
                            ["txtX", "PLACEHOLDER", "type here"], 1)
    manager.process_events(0.05)
    assert manager.controls["txtX"].widget.GetHint() == "type here"


def test_browser_url_and_module_commands(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 500 400 "Demo"
WCONTROL wBrowser 10 10 400 300 "brView" 0
""", tmp_path, monkeypatch)
    manager = interp.gui
    manager.control_command("SETCONTROLPROP",
                            ["brView", "URL", "http://127.0.0.1:1/x"], 1)
    manager.process_events(0.1)
    assert manager.control_function("GETCONTROLPROP",
                                    ["brView", "URL"], 1) == "http://127.0.0.1:1/x"
    manager.module_command("BROWSER", "BACK", ["brView"], 1)
    manager.module_command("BROWSER", "FORWARD", ["brView"], 1)
    manager.module_command("BROWSER", "STOP", ["brView"], 1)
    manager.module_command("BROWSER", "RELOAD", ["brView"], 1)


def test_ask_dialog_button_sets(tmp_path, monkeypatch):
    from unittest.mock import patch
    interp = build("""
WIN "mainWindow" 400 300 "Demo"
""", tmp_path, monkeypatch)
    manager = interp.gui

    import wx

    def modal_yes(self):
        return wx.ID_YES

    def modal_cancel(self):
        return wx.ID_CANCEL

    with patch.object(wx.MessageDialog, "ShowModal", modal_yes):
        assert manager.ask(["T", "m", "YESNOCANCEL", "WARNING"], 1) == "YES"
    with patch.object(wx.MessageDialog, "ShowModal", modal_cancel):
        assert manager.ask(["T", "m", "YESNOCANCEL", "WARNING"], 1) == "CANCEL"

    from abasic.errors import AbasicError
    try:
        manager.ask(["T", "m", "BOGUS"], 1)
        assert False, "unknown button set should be rejected"
    except AbasicError:
        pass
    try:
        manager.ask(["T", "m", "OK", "BOGUS"], 1)
        assert False, "unknown icon should be rejected"
    except AbasicError:
        pass


def test_progressbar_keeps_native_colours_under_themes(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "Demo"
WCONTROL wProgressbar 10 10 200 24 "pbWork" 0
""", tmp_path, monkeypatch)
    import wx
    gauge = interp.gui.controls["pbWork"].widget
    gauge.SetValue(70)
    before = gauge.GetForegroundColour()
    interp.gui.set_theme("DARK", 1)
    interp.gui.set_theme("LIGHT", 1)
    assert gauge.GetForegroundColour() == before
    assert gauge.GetValue() == 70


def test_listview_grid_and_column_widths(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 500 400 "Demo"
WCONTROL wListview 10 10 400 300 "lv" 0
LISTVIEW.ADDCOLUMN "lv", "Name", 120
LISTVIEW.ADDCOLUMN "lv", "Age", 60
""", tmp_path, monkeypatch)
    manager = interp.gui
    manager.module_command("LISTVIEW", "GRID", ["lv", True], 1)
    assert manager.controls["lv"].extra["grid"] is True
    manager.module_command("LISTVIEW", "GRID", ["lv", False], 1)
    assert manager.controls["lv"].extra["grid"] is False
    manager.module_command("LISTVIEW", "SETCOLUMNWIDTH", ["lv", 0, 180], 1)
    assert manager.module_function("LISTVIEW", "GETCOLUMNWIDTH",
                                   ["lv", 0], 1) == 180
    assert manager.module_function("LISTVIEW", "GETCOLUMNWIDTH",
                                   ["lv", 1], 1) == 60
    from abasic.errors import AbasicError
    try:
        manager.module_command("LISTVIEW", "SETCOLUMNWIDTH", ["lv", 5, 100], 1)
        assert False, "column index should be range-checked"
    except AbasicError:
        pass
