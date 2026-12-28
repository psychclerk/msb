"""Tests for examples/editor1.bas - the layout-driven editor.

editor1.bas is editor.bas without absolute positioning: the toolbar is
docked TOP, the navigation panel docked LEFT, the tab area docked FILL,
and every editor fills its tab page through a vertical sizer (FLEX 1).
"""

import os

import pytest

wx = pytest.importorskip("wx")

from abasic import main as main_mod
from abasic.parser import parse
from abasic.interpreter import Interpreter

EDITOR1_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "examples", "editor1.bas"))

SAMPLE = """SUB greet()
    PRINT "hi"
ENDSUB

SUBID "btnGo" ON CLICK
    greet()
ENDSUB
"""


def build_editor1(tmp_path, monkeypatch, sample_path):
    monkeypatch.chdir(tmp_path)
    main_mod._script_dir = os.path.dirname(EDITOR1_PATH)
    program = parse(open(EDITOR1_PATH, "r", encoding="utf-8").read())
    interp = Interpreter(program, script_path=EDITOR1_PATH,
                         program_args=["editor1.bas", str(sample_path)])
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


def test_editor1_builds_with_sizers_and_docks(tmp_path, monkeypatch):
    sample = tmp_path / "demo.bas"
    sample.write_text(SAMPLE, encoding="utf-8")
    interp = build_editor1(tmp_path, monkeypatch, sample)
    manager = interp.gui

    toolbar = manager.controls["tbMain"]
    nav = manager.controls["navPanel"]
    tabs = manager.controls["tabs"]
    assert toolbar.dock_side == "TOP"
    assert nav.dock_side == "LEFT"
    assert tabs.dock_side == "FILL"

    nav_sizer = manager.controls["navPanel"].widget.GetSizer()
    assert nav_sizer is not None and nav_sizer.GetOrientation() == wx.VERTICAL
    assert nav_sizer.GetItemCount() == 2
    list_item = nav_sizer.GetItem(manager.controls["lbOutline"].widget)
    assert list_item.GetProportion() == 1, "the outline list should grow"

    # the code editor fills its tab page through the page's sizer
    editor = manager.controls["ed0"]
    page = editor.widget.GetParent()
    page_sizer = page.GetSizer()
    assert page_sizer is not None and page_sizer.GetOrientation() == wx.VERTICAL
    item = page_sizer.GetItem(editor.widget)
    assert item is not None and item.GetProportion() == 1

    # docking gave the tab area everything the toolbar and panel left
    window_client = manager.windows["mainWindow"].widget.GetClientSize()
    tab_size = tabs.widget.GetSize()
    assert tab_size.width < window_client.width
    assert tab_size.height < window_client.height
    nav_size = nav.widget.GetSize()
    assert nav_size.width < window_client.width
    assert tabs.widget.GetPosition().y >= toolbar.widget.GetSize().height

    assert manager.windows["mainWindow"].title == "ABasic layout:demo.bas"
    text = editor.widget.GetText()
    assert "greet" in text

    # the outline filled from the sample: SUB and SUBID entries
    lb = manager.controls["lbOutline"].widget
    entries = [lb.GetString(i) for i in range(lb.GetCount())]
    assert entries == ["SUB:: greet", "SUBID:: btnGo ON CLICK"]


def test_editor1_second_tab_also_fills(tmp_path, monkeypatch):
    sample = tmp_path / "demo.bas"
    sample.write_text(SAMPLE, encoding="utf-8")
    interp = build_editor1(tmp_path, monkeypatch, sample)
    manager = interp.gui
    recentPaths = interp.global_scope.vars["recentPaths"]
    recentPaths.call("CLEAR", [], 0)
    interp.call_sub("refreshRecentMenu", [], 0)

    from abasic import ast_nodes as ast

    def call(name, *args):
        wrapped = [ast.Arg(name=None,
                           value=ast.StrLit(value=str(a), line=0))
                   for a in args]
        interp.call_sub(name, wrapped, 0)
        manager.process_events(0.3)

    second = tmp_path / "two.bas"
    second.write_text(SAMPLE, encoding="utf-8")
    call("openPath", second)

    editor = manager.controls["ed1"]
    page = editor.widget.GetParent()
    page_sizer = page.GetSizer()
    assert page_sizer is not None and page_sizer.GetOrientation() == wx.VERTICAL
    item = page_sizer.GetItem(editor.widget)
    assert item is not None and item.GetProportion() == 1

    recent = manager.menus["mainMenu.File.Recent"]["wx_menu"]
    assert recent.GetMenuItemCount() == 1
    assert recent.FindItemByPosition(0).GetItemLabelText() == str(second)
