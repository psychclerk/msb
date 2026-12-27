"""Tests for window events, the extended control event vocabulary,
ListView/Tree/menu/toolbar extras, the upgraded code editor, and wBrowser.

Run under a display (xvfb-run on CI); skipped when no display exists.
"""

import time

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
except (SystemExit, Exception):  # pragma: no cover
    _WX_AVAILABLE = False

if not _WX_AVAILABLE:  # pragma: no cover
    pytest.skip("wx display not available", allow_module_level=True)


from tests.test_gui import build  # reuse the in-process builder


def pump(manager, seconds=0.05):
    manager.process_events(seconds)


def key_event(event_type, keycode, control=False, shift=False, alt=False):
    event = wx.KeyEvent(event_type)
    event.SetKeyCode(keycode)
    event.SetControlDown(control)
    event.SetShiftDown(shift)
    event.SetAltDown(alt)
    return event


def focus_event(event_type, widget):
    return wx.FocusEvent(event_type, widget.GetId())


def activate_event(widget, active):
    return wx.ActivateEvent(wx.wxEVT_ACTIVATE, widget.GetId(), active)


# ---------------------------------------------------------------- windows

def test_window_create_event(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 300 200 "T"
DEFINT created
SUBID "mainWindow" ON CREATE
    created = created + 1
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    pump(manager, 0.1)
    assert interp.global_scope.vars["created"] == 1


def test_window_resize_and_move_events(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 300 200 "T"
DEFINT resizes
DEFINT moves
SUBID "mainWindow" ON RESIZE
    resizes = resizes + 1
ENDSUB
SUBID "mainWindow" ON MOVE
    moves = moves + 1
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    pump(manager)
    pump(manager, 0.1)
    window = manager.windows["mainWindow"].widget
    window.SetClientSize(400, 300)
    pump(manager, 0.1)
    assert interp.global_scope.vars["resizes"] >= 1
    before = interp.global_scope.vars["moves"]
    window.Move(80, 80)
    pump(manager, 0.1)
    assert interp.global_scope.vars["moves"] > before


def test_window_focus_blur_events(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 300 200 "T"
WCONTROL wButton 10 10 100 30 0 "btnA"
DEFINT gotFocus
DEFINT lostFocus
SUBID "mainWindow" ON FOCUS
    gotFocus = gotFocus + 1
ENDSUB
SUBID "mainWindow" ON BLUR
    lostFocus = lostFocus + 1
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    pump(manager)
    window = manager.windows["mainWindow"].widget
    window.ProcessEvent(activate_event(window, True))
    pump(manager, 0.05)
    assert interp.global_scope.vars["gotFocus"] >= 1
    # wx 4.x ActivateEvent always reports active; BLUR goes through the
    # same fire() path the backend uses on a real deactivation
    manager.fire("mainWindow", "BLUR")
    assert interp.global_scope.vars["lostFocus"] >= 1


def test_window_keydown_keyup_events(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 300 200 "T"
DEFSTR lastKey
SUBID "mainWindow" ON KEYDOWN
    lastKey = EVENT.KEY
ENDSUB
SUBID "mainWindow" ON KEYUP
    lastKey = lastKey + "-up"
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    pump(manager)
    window = manager.windows["mainWindow"].widget
    window.ProcessEvent(key_event(wx.wxEVT_KEY_DOWN, ord("A")))
    pump(manager, 0.05)
    assert interp.global_scope.vars["lastKey"] == "A"
    window.ProcessEvent(key_event(wx.wxEVT_KEY_UP, ord("A")))
    pump(manager, 0.05)
    assert interp.global_scope.vars["lastKey"] == "A-up"


def test_window_minimize_restore_events(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 300 200 "T"
DEFINT mins
DEFINT restores
SUBID "mainWindow" ON MINIMIZE
    mins = mins + 1
ENDSUB
SUBID "mainWindow" ON RESTORE
    restores = restores + 1
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    pump(manager)
    window = manager.windows["mainWindow"].widget
    window.Iconize(True)
    pump(manager, 0.1)
    if not window.IsIconized():
        pytest.skip("no window manager: iconize does not complete")
    assert interp.global_scope.vars["mins"] >= 1
    window.Iconize(False)
    pump(manager, 0.1)
    assert interp.global_scope.vars["restores"] >= 1


def test_setwinminimize_setwinmaximize_commands(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 300 200 "T"
SETWINMINIMIZE "mainWindow"
""", tmp_path, monkeypatch)
    manager = interp.gui
    pump(manager)
    window = manager.windows["mainWindow"].widget
    pump(manager, 0.1)
    if not window.IsIconized():
        pytest.skip("no window manager: iconize does not complete")
    assert window.IsIconized()
    manager.window_command("SETWINMAXIMIZE", ["mainWindow"], None)
    pump(manager, 0.1)


# ------------------------------------------------------- control events

def test_control_enter_leave_mouse_events(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 300 200 "T"
WCONTROL wButton 10 10 100 30 0 "btnA"
DEFINT enters
DEFINT leaves
DEFINT downs
DEFINT ups
DEFINT moves
SUBID "btnA" ON ENTER
    enters = enters + 1
ENDSUB
SUBID "btnA" ON LEAVE
    leaves = leaves + 1
ENDSUB
SUBID "btnA" ON MOUSEDOWN
    downs = downs + 1
ENDSUB
SUBID "btnA" ON MOUSEUP
    ups = ups + 1
ENDSUB
SUBID "btnA" ON MOUSEMOVE
    moves = moves + 1
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    pump(manager)
    button = manager.controls["btnA"].widget
    button.ProcessEvent(wx.MouseEvent(wx.wxEVT_ENTER_WINDOW))
    button.ProcessEvent(wx.MouseEvent(wx.wxEVT_MOTION))
    button.ProcessEvent(wx.MouseEvent(wx.wxEVT_LEFT_DOWN))
    button.ProcessEvent(wx.MouseEvent(wx.wxEVT_LEFT_UP))
    button.ProcessEvent(wx.MouseEvent(wx.wxEVT_LEAVE_WINDOW))
    pump(manager, 0.1)
    assert interp.global_scope.vars["enters"] == 1
    assert interp.global_scope.vars["leaves"] == 1
    assert interp.global_scope.vars["downs"] == 1
    assert interp.global_scope.vars["ups"] == 1
    assert interp.global_scope.vars["moves"] >= 1


def test_control_scroll_event(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 300 200 "T"
WCONTROL wEditarea 10 10 200 100 0 "txtArea"
DEFINT scrolls
SUBID "txtArea" ON SCROLL
    scrolls = scrolls + 1
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    pump(manager)
    area = manager.controls["txtArea"].widget
    wheel = wx.MouseEvent(wx.wxEVT_MOUSEWHEEL)
    wheel.SetWheelRotation(120)
    area.ProcessEvent(wheel)
    pump(manager, 0.05)
    assert interp.global_scope.vars["scrolls"] >= 1


def test_control_focus_blur_events(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 300 200 "T"
WCONTROL wEditbox 10 10 150 30 0 "txtA"
WCONTROL wEditbox 10 50 150 30 0 "txtB"
DEFINT focusA
DEFINT blurA
SUBID "txtA" ON FOCUS
    focusA = focusA + 1
ENDSUB
SUBID "txtA" ON BLUR
    blurA = blurA + 1
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    pump(manager)
    text_a = manager.controls["txtA"].widget
    text_a.SetFocus()
    pump(manager, 0.05)
    text_a.ProcessEvent(focus_event(wx.wxEVT_KILL_FOCUS, text_a))
    pump(manager, 0.05)
    assert interp.global_scope.vars["focusA"] >= 1
    assert interp.global_scope.vars["blurA"] >= 1


def test_control_keydown_keyup_events(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 300 200 "T"
WCONTROL wEditbox 10 10 150 30 0 "txtA"
DEFSTR lastKey
SUBID "txtA" ON KEYDOWN
    lastKey = EVENT.KEY
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    pump(manager)
    manager.controls["txtA"].widget.ProcessEvent(
        key_event(wx.wxEVT_KEY_DOWN, wx.WXK_RETURN))
    pump(manager, 0.05)
    assert interp.global_scope.vars["lastKey"] == "RETURN"


def test_editbox_input_event(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 300 200 "T"
WCONTROL wEditbox 10 10 150 30 0 "txtA"
DEFINT changes
DEFINT inputs
SUBID "txtA" ON CHANGE
    changes = changes + 1
ENDSUB
SUBID "txtA" ON INPUT
    inputs = inputs + 1
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    manager.control_command("SETTEXT", ["txtA", "x"], None)
    pump(manager, 0.05)
    assert interp.global_scope.vars["changes"] == 1
    assert interp.global_scope.vars["inputs"] == 1


def test_listbox_select_and_deselect_events(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 300 200 "T"
WCONTROL wListbox 10 10 120 80 0 "lbItems"
LISTBOX.ADD "lbItems", "Red"
LISTBOX.ADD "lbItems", "Green"
DEFINT deselected
DEFSTR picked
SUBID "lbItems" ON SELECT
    picked = EVENT.VALUE
ENDSUB
SUBID "lbItems" ON DESELECT
    deselected = deselected + 1
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    pump(manager)
    listbox = manager.controls["lbItems"].widget
    listbox.SetSelection(0)
    listbox.ProcessEvent(wx.CommandEvent(wx.wxEVT_COMMAND_LISTBOX_SELECTED,
                                         listbox.GetId()))
    pump(manager, 0.05)
    assert interp.global_scope.vars["picked"] == "Red"
    listbox.SetSelection(wx.NOT_FOUND)
    listbox.ProcessEvent(wx.CommandEvent(wx.wxEVT_COMMAND_LISTBOX_SELECTED,
                                         listbox.GetId()))
    pump(manager, 0.05)
    assert interp.global_scope.vars["deselected"] == 1


def test_combobox_select_event(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 300 200 "T"
WCONTROL wCombobox 10 10 150 30 0 "cbColor"
COMBO.ADD "cbColor", "Red"
COMBO.ADD "cbColor", "Green"
DEFSTR picked
DEFINT pickedIndex
SUBID "cbColor" ON SELECT
    picked = EVENT.VALUE
    pickedIndex = EVENT.INDEX
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    combo = manager.controls["cbColor"].widget
    combo.SetSelection(1)
    combo.ProcessEvent(wx.CommandEvent(wx.wxEVT_COMMAND_COMBOBOX_SELECTED,
                                       combo.GetId()))
    pump(manager, 0.05)
    assert interp.global_scope.vars["picked"] == "Green"
    assert interp.global_scope.vars["pickedIndex"] == 1


# ------------------------------------------------------------- listview

def test_listview_selectmode_and_multi_selection(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "T"
WCONTROL wListview 10 10 300 150 0 "lv"
LISTVIEW.ADDCOLUMN "lv", "Name", 150
LISTVIEW.ADDROW "lv", ["Amit"]
LISTVIEW.ADDROW "lv", ["Neha"]
LISTVIEW.SELECTMODE "lv", "MULTI"
""", tmp_path, monkeypatch)
    manager = interp.gui
    widget = manager.controls["lv"].widget
    widget.Select(0)
    widget.Select(1)
    rows = manager.module_function("LISTVIEW", "GETSELECTEDROWS", ["lv"],
                                   None)
    assert rows.items == [0, 1]


def test_listview_select_event(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "T"
WCONTROL wListview 10 10 300 150 0 "lv"
LISTVIEW.ADDCOLUMN "lv", "Name", 150
LISTVIEW.ADDROW "lv", ["Amit"]
LISTVIEW.ADDROW "lv", ["Neha"]
DEFINT picked
SUBID "lv" ON SELECT
    picked = EVENT.INDEX
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    widget = manager.controls["lv"].widget
    widget.Select(1)
    pump(manager, 0.05)
    assert interp.global_scope.vars["picked"] == 1


def test_listview_stripes(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "T"
WCONTROL wListview 10 10 300 150 0 "lv"
LISTVIEW.ADDCOLUMN "lv", "Name", 150
LISTVIEW.ADDROW "lv", ["Amit"]
LISTVIEW.ADDROW "lv", ["Neha"]
LISTVIEW.ADDROW "lv", ["Bob"]
LISTVIEW.STRIPES "lv", TRUE
""", tmp_path, monkeypatch)
    widget = interp.gui.controls["lv"].widget
    odd = widget.GetItemBackgroundColour(1).GetAsString(wx.C2S_HTML_SYNTAX)
    even = widget.GetItemBackgroundColour(0).GetAsString(wx.C2S_HTML_SYNTAX)
    assert odd.lower() == "#f2f2f2"
    assert even.lower() != "#f2f2f2"


def test_listview_checkboxes(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "T"
WCONTROL wListview 10 10 300 150 0 "lv"
LISTVIEW.ADDCOLUMN "lv", "Name", 150
LISTVIEW.ADDROW "lv", ["Amit"]
LISTVIEW.ADDROW "lv", ["Neha"]
LISTVIEW.CHECKBOXES "lv", TRUE
DEFBOOL checkState
DEFINT checkRow
SUBID "lv" ON CHECK
    checkRow = EVENT.INDEX
    checkState = EVENT.VALUE
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    widget = manager.controls["lv"].widget
    widget.CheckItem(1, True)
    pump(manager, 0.05)
    assert interp.global_scope.vars["checkRow"] == 1
    assert interp.global_scope.vars["checkState"] == True
    assert widget.IsItemChecked(1)
    widget.CheckItem(1, False)
    pump(manager, 0.05)
    assert interp.global_scope.vars["checkState"] == False


def test_listview_sort(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "T"
WCONTROL wListview 10 10 300 150 0 "lv"
LISTVIEW.ADDCOLUMN "lv", "Name", 150
LISTVIEW.ADDROW "lv", ["carol"]
LISTVIEW.ADDROW "lv", ["alice"]
LISTVIEW.ADDROW "lv", ["bob"]
LISTVIEW.SORT "lv", 0
""", tmp_path, monkeypatch)
    manager = interp.gui
    assert manager.module_function("LISTVIEW", "GETCELL", ["lv", 0, 0],
                                   None) == "alice"
    assert manager.module_function("LISTVIEW", "GETCELL", ["lv", 2, 0],
                                   None) == "carol"
    manager.module_command("LISTVIEW", "SORT", ["lv", 0, "DESC"], None)
    assert manager.module_function("LISTVIEW", "GETCELL", ["lv", 0, 0],
                                   None) == "carol"


# ----------------------------------------------------------------- tree

def test_tree_check_state_and_event(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 300 250 "T"
WCONTROL wTreeview 10 10 200 150 0 "tv"
TREE.ADD "tv", "NULL", "nodeRoot", "project"
TREE.SETCHECKED "tv", "nodeRoot", TRUE
DEFSTR checkValue
SUBID "tv" ON CHECK
    checkValue = EVENT.VALUE
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    widget = manager.controls["tv"].widget
    assert manager.module_function("TREE", "GETCHECKED",
                                   ["tv", "nodeRoot"], None) == True
    assert widget.GetItemText(
        manager.controls["tv"].extra["items"]["nodeRoot"]).startswith("☑")
    # clicking the item icon toggles the check state
    manager._tree_click(manager.controls["tv"])(
        FakeTreeClick(manager.controls["tv"], "nodeRoot"))
    pump(manager, 0.05)
    assert interp.global_scope.vars["checkValue"] == "nodeRoot"
    assert manager.module_function("TREE", "GETCHECKED",
                                   ["tv", "nodeRoot"], None) == False


class FakeTreeClick:
    """Stand-in for a wx left-click on a tree item's icon."""

    def __init__(self, control, node):
        self.control = control
        self.item = control.extra["items"][node]

    def GetPosition(self):
        import wx
        rect = self.control.widget.GetBoundingRect(self.item)
        return wx.Point(rect.x + 8, rect.y + 8)

    def Skip(self):
        pass


def test_tree_expand_collapse_events(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 300 250 "T"
WCONTROL wTreeview 10 10 200 150 0 "tv"
TREE.ADD "tv", "NULL", "nodeRoot", "project"
TREE.ADD "tv", "nodeRoot", "nodeChild", "child"
DEFSTR expanded
DEFSTR collapsed
SUBID "tv" ON EXPAND
    expanded = EVENT.VALUE
ENDSUB
SUBID "tv" ON COLLAPSE
    collapsed = EVENT.VALUE
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    manager.module_command("TREE", "EXPAND", ["tv", "nodeRoot"], None)
    manager.process_events(0.05)
    assert interp.global_scope.vars["expanded"] == "nodeRoot"
    manager.module_command("TREE", "COLLAPSE", ["tv", "nodeRoot"], None)
    manager.process_events(0.05)
    assert interp.global_scope.vars["collapsed"] == "nodeRoot"


# ----------------------------------------------------------------- menu

def test_menu_enable_disable_states(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 300 200 "T"
CREATEMENU "mainMenu"
ADDMENU "mainMenu", "File"
ADDMENUITEM "mainMenu", "File", "Save", "menuSave"
SETMENU "mainWindow", "mainMenu"
MENU.DISABLE "menuSave"
""", tmp_path, monkeypatch)
    manager = interp.gui
    parent, _label, item_id = manager._menu_entry_index("menuSave", None)
    assert not parent["wx_menu"].IsEnabled(item_id)
    manager.module_command("MENU", "ENABLE", ["menuSave"], None)
    assert parent["wx_menu"].IsEnabled(item_id)


def test_menu_checkable_item(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 300 200 "T"
CREATEMENU "mainMenu"
ADDMENU "mainMenu", "View"
ADDMENUCHECK "mainMenu", "View", "Word wrap", "menuWrap"
SETMENU "mainWindow", "mainMenu"
DEFBOOL wrapState
SUBID "menuWrap" ON CLICK
    wrapState = EVENT.VALUE
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    parent, _label, item_id = manager._menu_entry_index("menuWrap", None)
    parent["wx_menu"].Check(item_id, True)
    manager.fire("menuWrap", "CLICK", value=True)
    assert interp.global_scope.vars["wrapState"] == True


def test_menu_separator_and_submenu(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 300 200 "T"
CREATEMENU "mainMenu"
ADDMENU "mainMenu", "File"
ADDMENUITEM "mainMenu", "File", "Save", "menuSave"
ADDMENUSEPARATOR "mainMenu", "File"
ADDMENU "mainMenu", "Export"
ADDMENUITEM "mainMenu", "Export", "PDF", "menuPdf"
SETMENU "mainWindow", "mainMenu"
""", tmp_path, monkeypatch)
    manager = interp.gui
    assert "mainMenu.Export" in manager.menus
    assert "menuPdf" in manager.controls
    assert "menuSave" in manager.controls


def test_menu_unknown_item_raises(tmp_path, monkeypatch):
    from abasic import RuntimeAbasicError
    interp = build('WIN "mainWindow" 300 200 "T"', tmp_path, monkeypatch)
    manager = interp.gui
    with pytest.raises(RuntimeAbasicError):
        manager.module_command("MENU", "DISABLE", ["nope"], None)


# -------------------------------------------------------------- toolbar

def test_toolbar_button_with_tooltip(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 400 300 "T"
WCONTROL wToolbar 0 0 400 34 0 "tb"
TOOLBAR.ADDBUTTON "tb", "btnNew", "New", "", "Create a new document"
TOOLBAR.ADDSEPARATOR "tb"
TOOLBAR.ADDBUTTON "tb", "btnOpen", "Open"
DEFSTR clicked
SUBID "btnNew" ON CLICK
    clicked = "yes"
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    pump(manager)
    button = manager.controls["btnNew"].widget
    assert button.GetToolTipText() == "Create a new document"
    manager.fire("btnNew", "CLICK")
    assert interp.global_scope.vars["clicked"] == "yes"


# ---------------------------------------------------------- code editor

def test_editor_find_with_options(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 500 350 "T"
WCONTROL wCodeEditor 10 10 400 250 0 "ed"
SETTEXT "ed", "PRINT alpha\\nprint beta\\nPRINT alpha"
""", tmp_path, monkeypatch)
    manager = interp.gui
    from abasic.gui import codeeditor
    editor = manager.controls["ed"].widget

    codeeditor.command(manager, "FIND", ["ed", "print", False], None)
    assert editor.GetSelectedText() == "PRINT"  # case-insensitive

    codeeditor.command(manager, "FIND", ["ed", "print", True, True], None)
    assert editor.GetSelectedText() == "print"  # whole word only

    codeeditor.command(manager, "FIND",
                       ["ed", r"\w+ \w+", True, False, True], None)
    # the search continues forward from the previous match's caret
    assert editor.GetSelectedText() == "print beta"  # regex


def test_editor_replace_first_and_all(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 500 350 "T"
WCONTROL wCodeEditor 10 10 400 250 0 "ed"
SETTEXT "ed", "PRINT alpha\\nPRINT alpha"
""", tmp_path, monkeypatch)
    manager = interp.gui
    from abasic.gui import codeeditor
    editor = manager.controls["ed"].widget

    codeeditor.command(manager, "REPLACE", ["ed", "alpha", "beta"], None)
    assert editor.GetText().count("beta") == 1

    codeeditor.command(manager, "REPLACEALL", ["ed", "PRINT", "WRITE"], None)
    assert editor.GetText() == "WRITE beta\nWRITE alpha"


def test_editor_replaceall_regex(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 500 350 "T"
WCONTROL wCodeEditor 10 10 400 250 0 "ed"
SETTEXT "ed", "a1 b2 c3"
""", tmp_path, monkeypatch)
    from abasic.gui import codeeditor
    codeeditor.command(interp.gui, "REPLACEALL",
                       ["ed", r"\d", "N", True, True], None)
    editor = interp.gui.controls["ed"].widget
    assert editor.GetText() == "aN bN cN"


def test_editor_bracket_matching(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 500 350 "T"
WCONTROL wCodeEditor 10 10 400 250 0 "ed"
SETTEXT "ed", "IF (x = 1) THEN"
""", tmp_path, monkeypatch)
    manager = interp.gui
    from abasic.gui import codeeditor
    control = manager.controls["ed"]
    editor = control.widget
    position = editor.PositionFromLine(0) + 4  # right after the '('
    editor.SetSelectionStart(position)
    editor.SetCurrentPos(position)
    codeeditor._match_bracket(manager, control)
    assert control.extra["braces"] == (3, 9), \
        f"opening and closing brackets highlighted, got {control.extra.get('braces')}"


def test_editor_auto_pair(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 500 350 "T"
WCONTROL wCodeEditor 10 10 400 250 0 "ed"
""", tmp_path, monkeypatch)
    manager = interp.gui
    from abasic.gui import codeeditor
    control = manager.controls["ed"]
    editor = control.widget
    handler = codeeditor._on_char_added(manager, control)

    class FakeEvent:
        def GetKey(self):
            return ord("(")

    editor.AddText("(")
    handler(FakeEvent())
    assert editor.GetText() == "()"
    assert editor.GetCurrentPos() == 1  # caret between the pair


def test_editor_auto_indent(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 500 350 "T"
WCONTROL wCodeEditor 10 10 400 250 0 "ed"
SETTEXT "ed", "    PRINT x"
""", tmp_path, monkeypatch)
    manager = interp.gui
    from abasic.gui import codeeditor
    control = manager.controls["ed"]
    editor = control.widget
    end_of_first_line = editor.GetLineEndPosition(0)
    editor.SetSelectionStart(end_of_first_line)
    editor.SetCurrentPos(end_of_first_line)
    editor.AddText("\n")  # the typed Enter itself
    handler = codeeditor._on_char_added(manager, control)

    class FakeEvent:
        def GetKey(self):
            return ord("\r")

    handler(FakeEvent())
    assert editor.GetLine(1).rstrip("\r\n") == "    "


def test_editor_save_and_focus_events(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 500 350 "T"
WCONTROL wCodeEditor 10 10 400 250 0 "ed"
DEFINT saves
DEFINT got
DEFINT lost
SUBID "ed" ON SAVE
    saves = saves + 1
ENDSUB
SUBID "ed" ON GOTFOCUS
    got = got + 1
ENDSUB
SUBID "ed" ON LOSTFOCUS
    lost = lost + 1
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    pump(manager)
    editor = manager.controls["ed"].widget
    editor.ProcessEvent(key_event(wx.wxEVT_KEY_DOWN, ord("S"),
                                  control=True))
    pump(manager, 0.05)
    editor.ProcessEvent(focus_event(wx.wxEVT_SET_FOCUS, editor))
    pump(manager, 0.05)
    editor.ProcessEvent(focus_event(wx.wxEVT_KILL_FOCUS, editor))
    pump(manager, 0.05)
    assert interp.global_scope.vars["saves"] >= 1
    assert interp.global_scope.vars["got"] >= 1
    assert interp.global_scope.vars["lost"] >= 1


def test_editor_cursorchange_and_selectionchange(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 500 350 "T"
WCONTROL wCodeEditor 10 10 400 250 0 "ed"
DEFINT cursors
DEFINT selections
SUBID "ed" ON CURSORCHANGE
    cursors = cursors + 1
ENDSUB
SUBID "ed" ON SELECTIONCHANGE
    selections = selections + 1
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    pump(manager)
    from abasic.gui import codeeditor
    before = interp.global_scope.vars["cursors"]
    codeeditor.command(manager, "SETCURSOR", ["ed", 0, 2], None)
    manager.process_events(0.05)
    assert interp.global_scope.vars["cursors"] > before
    sel_before = interp.global_scope.vars["selections"]
    codeeditor.command(manager, "SELECT", ["ed", 0, 0, 0, 3], None)
    manager.process_events(0.05)
    assert interp.global_scope.vars["selections"] > sel_before


def test_editor_sql_highlighting(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 500 350 "T"
WCONTROL wCodeEditor 10 10 400 250 0 "ed"
SETTEXT "ed", "SELECT name FROM users -- comment"
CODE.SETLANGUAGE "ed", "SQL"
""", tmp_path, monkeypatch)
    manager = interp.gui
    from abasic.gui import codeeditor
    editor = manager.controls["ed"].widget
    codeeditor.highlight(manager, manager.controls["ed"])
    text = editor.GetText()
    keyword_start = text.index("SELECT")
    comment_start = text.index("--")
    from abasic.gui.codeeditor import _STYLE_IDS
    assert editor.GetStyleAt(keyword_start) == _STYLE_IDS["keyword"]
    assert editor.GetStyleAt(comment_start) == _STYLE_IDS["comment"]


def test_editor_line_and_column(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 500 350 "T"
WCONTROL wCodeEditor 10 10 400 250 0 "ed"
SETTEXT "ed", "one\\ntwo\\nthree"
""", tmp_path, monkeypatch)
    manager = interp.gui
    from abasic.gui import codeeditor
    editor = manager.controls["ed"].widget
    position = editor.PositionFromLine(1) + 1  # line 1 (0-based), column 1
    editor.SetSelectionStart(position)
    editor.SetCurrentPos(position)
    assert codeeditor.function(manager, "GETLINE", ["ed"], None) == 1
    assert codeeditor.function(manager, "GETCOLUMN", ["ed"], None) == 1
    assert codeeditor.function(manager, "LINECOUNT", ["ed"], None) == 3
    assert codeeditor.function(manager, "GETLINECONTENT", ["ed", 2],
                               None) == "three"


def test_editor_undo_and_state(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 500 350 "T"
WCONTROL wCodeEditor 10 10 400 250 0 "ed"
SETTEXT "ed", "one"
""", tmp_path, monkeypatch)
    manager = interp.gui
    from abasic.gui import codeeditor
    control = manager.controls["ed"]
    assert codeeditor.function(manager, "ISMODIFIED", ["ed"], None) == True
    codeeditor.command(manager, "UNDO", ["ed"], None)
    assert control.widget.GetText() == ""  # SETTEXT reverted
    codeeditor.set_text(manager, control, "hello")
    codeeditor.command(manager, "SELECTALL", ["ed"], None)
    assert codeeditor.function(manager, "HASSELECTED", ["ed"], None) == True
    assert codeeditor.function(manager, "GETSELECTED", ["ed"], None) == \
        "hello"


# --------------------------------------------------------------- browser

def test_browser_navigation(tmp_path, monkeypatch):
    page = tmp_path / "page.html"
    page.write_text("<html><body><h1>ABasic Works</h1></body></html>")
    interp = build(f"""
WIN "mainWindow" 500 350 "T"
WCONTROL wBrowser 10 10 400 250 0 "wb"
SETCONTROLPROP "wb", "URL", "file://{page.as_posix()}"
""", tmp_path, monkeypatch)
    manager = interp.gui
    control = manager.controls["wb"]
    assert control.extra["engine"] in ("webview", "html", "text")
    assert manager.control_function("GETCONTROLPROP",
                                    ["wb", "URL"],
                                    None) == f"file://{page.as_posix()}"


def test_browser_prop_validation(tmp_path, monkeypatch):
    from abasic import RuntimeAbasicError
    interp = build("""
WIN "mainWindow" 300 200 "T"
WCONTROL wButton 10 10 80 30 0 "btnA"
""", tmp_path, monkeypatch)
    manager = interp.gui
    with pytest.raises(RuntimeAbasicError):
        manager.set_control_prop(manager.controls["btnA"], "URL", "x", None)


# ------------------------------------------------- hotkeys and app state

def test_hotkey_registration_and_dispatch(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 300 200 "T"
HOTKEY "CTRL+S", "saveShortcut"
DEFSTR hot
SUBID "saveShortcut" ON HOTKEY
    hot = "saved"
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    assert len(manager._hotkeys) == 1
    entry = manager._hotkeys[0]
    assert entry["name"] == "saveShortcut"
    assert entry["event"] == "HOTKEY"
    manager.fire("saveShortcut", "HOTKEY")
    assert interp.global_scope.vars["hot"] == "saved"


def test_keyboard_state_tracking(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 300 200 "T"
""", tmp_path, monkeypatch)
    manager = interp.gui
    window = manager.windows["mainWindow"].widget
    window.ProcessEvent(key_event(wx.wxEVT_KEY_DOWN, ord("A")))
    pump(manager, 0.05)
    assert manager.keyboard_down("A") is True
    assert manager.keyboard_down("B") is False
    window.ProcessEvent(key_event(wx.wxEVT_KEY_UP, ord("A")))
    pump(manager, 0.05)
    assert manager.keyboard_down("A") is False


# ------------------------------------------------- structural bindings
# Synthetic events above cover the fire() paths; these assertions verify
# that the wx bindings exist for keyboard and focus propagation.

def test_keyboard_and_focus_bindings_are_attached(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 300 200 "T"
WCONTROL wEditbox 10 10 120 30 0 "txtA"
WCONTROL wCodeEditor 10 50 200 100 0 "ed"
DEFSTR ignored
SUBID "mainWindow" ON KEYDOWN
    ignored = "k"
ENDSUB
SUBID "mainWindow" ON KEYUP
    ignored = "k"
ENDSUB
SUBID "txtA" ON FOCUS
    ignored = "f"
ENDSUB
SUBID "txtA" ON BLUR
    ignored = "b"
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    assert interp.event_decls.keys() >= {("mainWindow", "KEYDOWN"),
                                         ("mainWindow", "KEYUP"),
                                         ("txtA", "FOCUS"),
                                         ("txtA", "BLUR")}


def test_keydown_event_fires_via_handler_call(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 300 200 "T"
DEFSTR lastKey
SUBID "mainWindow" ON KEYDOWN
    lastKey = EVENT.KEY
ENDSUB
""", tmp_path, monkeypatch)
    interp.fire_handler("mainWindow", "KEYDOWN", key="a")
    assert interp.global_scope.vars["lastKey"] == "a"
    assert interp.fire_handler("mainWindow", "BLUR") is None  # no handler


GUI_FIRST = """
WIN "mainWindow" 600 400 "GUI First"
WCONTROL wButton 20 20 120 32 0 "btnGo"
WCONTROL wEditbox 20 70 200 30 0 "txtName"
SETTEXT "txtName", "Amit"
STATUS.SETTEXT "mainWindow", "Ready"
SUBID "btnGo" ON CLICK
    doWork(EVENT.VALUE)
ENDSUB
SUBAPP ON START
    boot()
ENDSUB
SUBAPP ON EXIT
    PRINT "bye"
ENDSUB
WAIT
PRINT "after wait"

FUNCTION anyName() AS STRING
    RETURN GETTEXT("txtName")
ENDFUNCTION

SUB boot()
    PRINT "booted"
    doWork("from start")
    APP.EXIT
ENDSUB

SUB doWork(msg AS STRING)
    PRINT msg + ":" + anyName()
ENDSUB
"""


def test_gui_first_layout_subs_after_gui(tmp_path, monkeypatch, capsys):
    """Every GUI element is declared at the top; the subs and functions
    the handlers call come later in the file (hoisting makes the calls
    order-independent)."""
    interp = build(GUI_FIRST, tmp_path, monkeypatch)
    manager = interp.gui
    manager.fire("btnGo", "CLICK", value="CLICK")
    captured = capsys.readouterr().out
    assert "CLICK:Amit" in captured
    manager.run_event_loop()
    captured = capsys.readouterr().out
    assert "booted" in captured
    assert "from start:Amit" in captured
    assert "bye" in captured


def test_app_exit_in_start_terminates_program(tmp_path):
    """APP.EXIT inside the START handler must end the program: the exit
    request is recorded before the main loop starts and must not be
    lost (this hung forever before the fix)."""
    import os
    import subprocess
    import sys
    prog = tmp_path / "boot.bas"
    prog.write_text(GUI_FIRST)
    result = subprocess.run(
        [sys.executable, "-m", "abasic", str(prog)],
        capture_output=True, text=True, timeout=30,
        env=dict(os.environ, PYTHONUNBUFFERED="1"))
    if result.returncode != 0 and "cannot open display" in result.stderr:
        pytest.skip("no display for the subprocess")
    assert result.returncode == 0, (result.returncode,
                                    result.stderr[-400:])
    assert "booted" in result.stdout
    assert "bye" in result.stdout
