"""GUI backend tests.

These tests drive the DPI-aware Tkinter backend in-process: they execute a
program's top level (skipping WAIT, which would block in the Tk main loop),
then fire handlers directly and inspect widget state.

They require a display; they are skipped automatically when Tk or a
display is unavailable (run pytest under xvfb-run on CI).
"""

import io

import pytest

import abasic.main as main_mod
from abasic import Interpreter, ParseError
from abasic.parser import parse

tkinter = pytest.importorskip("tkinter")

try:
    root_probe = tkinter.Tk()
    root_probe.destroy()
    _TK_AVAILABLE = True
except Exception:  # pragma: no cover - headless sandbox
    _TK_AVAILABLE = False

if not _TK_AVAILABLE:  # pragma: no cover
    pytest.skip("Tk display not available", allow_module_level=True)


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
WCONTROL wButton 10 10 120 34 0 "btnSave"
SETTEXT "btnSave", "Save it"
""", tmp_path, monkeypatch)
    manager = interp.gui
    window = manager.windows["mainWindow"]
    assert window.title == "Demo"
    assert manager.controls["btnSave"].ctype == "wButton"
    button = manager.controls["btnSave"].widget
    assert button.cget("text") == "Save it"
    manager.root.update_idletasks()
    assert button.winfo_width() >= manager.S(120) - 2


def test_click_handler_and_gettext(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "Demo"
WCONTROL wEditbox 10 10 200 30 0 "txtName"
SETTEXT "txtName", "Amit"
WCONTROL wButton 10 50 100 30 0 "btnGo"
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


def test_event_object_in_handler(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "Demo"
WCONTROL wListbox 10 10 120 90 0 "lbItems"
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
    assert not manager.windows["mainWindow"].visible


def test_listview(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 500 400 "Demo"
WCONTROL wListview 10 10 400 200 0 "lvUsers"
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
    assert manager.module_function("LISTVIEW", "GETSELECTEDROW", ["lvUsers"],
                                   None) == 1


def test_treeview(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "Demo"
WCONTROL wTreeview 10 10 200 200 0 "tvFiles"
TREE.ADD "tvFiles", "NULL", "nodeRoot", "project"
TREE.ADD "tvFiles", "nodeRoot", "nodeSrc", "src"
""", tmp_path, monkeypatch)
    manager = interp.gui
    tree = manager.controls["tvFiles"].widget
    assert tree.exists("nodeSrc")
    assert tree.parent("nodeSrc") == "nodeRoot"
    manager.module_command("TREE", "EXPAND", ["tvFiles", "nodeRoot"], None)
    assert tree.item("nodeRoot", "open")


def test_tabcontrol(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "Demo"
WCONTROL wTabcontrol 10 10 300 200 0 "tcMain"
TAB.ADD "tcMain", "General"
TAB.ADD "tcMain", "Advanced"
WCONTROL wButton 10 10 100 30 "tcMain.tab0" "btnTab"
""", tmp_path, monkeypatch)
    manager = interp.gui
    assert manager.module_function("TAB", "COUNT", ["tcMain"], None) == 2
    assert "tcMain.tab0" in manager.controls
    manager.module_command("TAB", "SELECT", ["tcMain", 1], None)
    assert manager.module_function("TAB", "GETSELECTED", ["tcMain"],
                                   None) == 1


def test_timer_tick_fires(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "Demo"
WCONTROL wTimer 0 0 0 0 0 "tmClock"
TIMER.SETINTERVAL "tmClock", 20
DEFINT ticks
SUBID "tmClock" ON TICK
    ticks = ticks + 1
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    manager.timer_command("START", ["tmClock"], None)
    import time
    for _ in range(40):
        time.sleep(0.01)
        manager.root.update()
    assert interp.global_scope.vars["ticks"] >= 1
    manager.timer_command("STOP", ["tmClock"], None)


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
WCONTROL wToolbar 0 0 400 30 0 "mainToolbar"
TOOLBAR.ADDBUTTON "mainToolbar", "btnNew", "New"
DEFSTR toolbarClick
SUBID "btnNew" ON CLICK
    toolbarClick = "new"
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    statusbar = manager.windows["mainWindow"].statusbar
    assert statusbar is not None
    assert statusbar.extra["panels"][0].cget("text") == "Ready"
    manager.fire("btnNew", "CLICK")
    assert interp.global_scope.vars["toolbarClick"] == "new"


def test_canvas_drawing(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "Demo"
WCONTROL wCanvas 10 10 300 200 0 "drawingArea"
LINE "drawingArea", 10, 10, 100, 100
CIRCLE "drawingArea", 100, 100, 50
RECT "drawingArea", 20, 20, 100, 80
ELLIPSE "drawingArea", 100, 100, 80, 40
PSET "drawingArea", 10, 10
""", tmp_path, monkeypatch)
    canvas = interp.gui.controls["drawingArea"].widget
    assert len(canvas.find_all()) == 5


def test_dialogs_return_cancellation(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "Demo"
""", tmp_path, monkeypatch)
    manager = interp.gui
    from unittest.mock import patch
    with patch("tkinter.simpledialog.askstring", return_value=None):
        assert manager.inputbox(["Name?"]) is None


def test_control_properties(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "Demo"
WCONTROL wButton 10 10 100 30 0 "btnSave"
SETCONTROLPROP "btnSave", "BGCOLOR", "#3366CC"
SETCONTROLPROP "btnSave", "FGCOLOR", "#FFFFFF"
""", tmp_path, monkeypatch)
    manager = interp.gui
    button = manager.controls["btnSave"].widget
    assert button.cget("bg") == "#3366CC"
    assert button.cget("fg") == "#FFFFFF"
    value = manager.control_function("GETCONTROLPROP",
                                     ["btnSave", "BGCOLOR"], None)
    assert value == "#3366CC"


def test_unknown_control_raises(tmp_path, monkeypatch):
    interp = build('WIN "mainWindow" 400 300 "Demo"', tmp_path, monkeypatch)
    from abasic import RuntimeAbasicError
    with pytest.raises(RuntimeAbasicError):
        interp.gui.control_command("SETTEXT", ["nope", "x"], None)


def test_code_editor_text_ops(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 600 400 "Demo"
WCONTROL wCodeEditor 10 10 500 300 0 "txtCode"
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
