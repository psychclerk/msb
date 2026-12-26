"""End-to-end tests for the ABasic code editor (examples/editor.bas).

The editor is itself an ABasic program; these tests drive it in-process
the way a user would: open a file via KWARGS, click outline entries,
edit, save, and run. Requires a display (xvfb-run on CI).
"""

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


import os

from abasic.parser import parse
from abasic import Interpreter

EDITOR_PATH = os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "examples", "editor.bas")

SAMPLE = """' sample
DEFINT total
total = 1 + 2
PRINT total

SUB greet(name AS STRING)
    PRINT "hello " + name
ENDSUB

SUBID "btnGo" ON CLICK
    greet("world")
ENDSUB

FUNCTION twice(x AS INTEGER) AS INTEGER
    RETURN x * 2
ENDFUNCTION
"""


def build_editor(tmp_path, monkeypatch, sample_path):
    from abasic import main as main_mod
    monkeypatch.chdir(tmp_path)
    main_mod._script_dir = os.path.dirname(EDITOR_PATH)
    program = parse(open(EDITOR_PATH, "r", encoding="utf-8").read())
    interp = Interpreter(program, script_path=EDITOR_PATH,
                         program_args=["editor.bas", str(sample_path)])
    interp.hoist(program.body)
    for stmt in program.body:
        if type(stmt).__name__ == "WaitStmt":
            break
        interp.exec_stmt(stmt, interp.global_scope)
    interp.gui.process_events(0.4)
    return interp


def teardown_function(function):
    from abasic.gui.backend import get_gui_manager, set_gui_manager
    manager = get_gui_manager()
    if manager is not None:
        manager.shutdown()
        set_gui_manager(None)


def outline_entries(manager):
    lb = manager.controls["lbOutline"].widget
    return [lb.GetString(i) for i in range(lb.GetCount())]


def test_editor_loads_file_and_builds_outline(tmp_path, monkeypatch):
    sample = tmp_path / "demo.bas"
    sample.write_text(SAMPLE)
    interp = build_editor(tmp_path, monkeypatch, sample)
    manager = interp.gui
    assert manager.windows["mainWindow"].title == "ABasic:demo.bas"
    assert manager.windows["mainWindow"].statusbar.widget.GetStatusText(0) \
        == "Location: " + str(sample)
    assert "Lines: " + str(SAMPLE.count("\n") + 1) \
        in manager.windows["mainWindow"].statusbar.widget.GetStatusText(1)
    assert outline_entries(manager) == ["SUB:: greet",
                                        "SUBID:: btnGo ON CLICK",
                                        "FN:: twice"]


def test_editor_outline_click_jumps_to_line(tmp_path, monkeypatch):
    sample = tmp_path / "demo.bas"
    sample.write_text(SAMPLE)
    interp = build_editor(tmp_path, monkeypatch, sample)
    manager = interp.gui
    lb = manager.controls["lbOutline"].widget
    lb.SetSelection(lb.FindString("SUB:: greet"))
    manager.fire("lbOutline", "SELECT")
    manager.process_events(0.1)
    from abasic.gui import codeeditor
    line = codeeditor.function(manager, "GETLINE", ["ed0"], None)
    assert line == 5  # the "SUB greet(...)" line, zero-based


def test_editor_edit_marks_dirty_and_rescans(tmp_path, monkeypatch):
    sample = tmp_path / "demo.bas"
    sample.write_text(SAMPLE)
    interp = build_editor(tmp_path, monkeypatch, sample)
    manager = interp.gui
    from abasic.gui import codeeditor
    editor = manager.controls["ed0"]
    interp.global_scope.vars["loading"] = False
    codeeditor.set_text(manager, editor,
                        editor.widget.GetText() + "\nSUB extraHelper()\n")
    assert manager.windows["mainWindow"].title == "ABasic:demo.bas"
    manager.process_events(0.8)  # poll tick marks dirty and rescans
    assert interp.global_scope.vars["tabDirty"].items[0] is True
    assert manager.windows["mainWindow"].title == "ABasic:demo.bas *"
    assert "SUB:: extraHelper" in outline_entries(manager)


def test_editor_save_writes_file(tmp_path, monkeypatch):
    sample = tmp_path / "demo.bas"
    sample.write_text(SAMPLE)
    interp = build_editor(tmp_path, monkeypatch, sample)
    manager = interp.gui
    from abasic.gui import codeeditor
    editor = manager.controls["ed0"]
    interp.global_scope.vars["loading"] = False
    codeeditor.set_text(manager, editor,
                        editor.widget.GetText() + "\n' saved by test")
    manager.fire("btnSave", "CLICK")
    manager.process_events(0.1)
    assert "' saved by test" in sample.read_text()
    assert interp.global_scope.vars["tabDirty"].items[0] is False
    assert manager.windows["mainWindow"].title == "ABasic:demo.bas"
