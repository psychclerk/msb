"""Tests for window events, the extended control event vocabulary,
ListView/Tree/menu/toolbar extras, the upgraded code editor, and wBrowser.

Run under a display (xvfb-run on CI); skipped when no display exists.
"""

import time

import pytest

tkinter = pytest.importorskip("tkinter")

try:
    root_probe = tkinter.Tk()
    root_probe.destroy()
    _TK_AVAILABLE = True
except Exception:  # pragma: no cover
    _TK_AVAILABLE = False

if not _TK_AVAILABLE:  # pragma: no cover
    pytest.skip("Tk display not available", allow_module_level=True)


from tests.test_gui import build  # reuse the in-process builder



def _input_events_supported():
    try:
        root = tkinter.Tk()
        hits = []
        widget = tkinter.Entry(root)
        widget.pack()
        widget.bind("<KeyPress>", lambda e: hits.append(1))
        root.update()
        root.update_idletasks()
        widget.event_generate("<KeyPress>", keysym="a", when="now")
        root.update()
        root.destroy()
        return bool(hits)
    except Exception:
        return False


INPUT_EVENTS = _input_events_supported()
NEEDS_INPUT = pytest.mark.skipif(
    not INPUT_EVENTS,
    reason="environment cannot deliver synthetic keyboard/focus events")

def pump(manager, seconds=0.05):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        manager.root.update()
        time.sleep(0.01)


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
    window.geometry("400x300")
    pump(manager, 0.1)
    assert interp.global_scope.vars["resizes"] >= 1
    before = interp.global_scope.vars["moves"]
    window.geometry("400x300+80+80")
    pump(manager, 0.1)
    assert interp.global_scope.vars["moves"] > before


@NEEDS_INPUT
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
    manager.controls["btnA"].widget.focus_set()
    pump(manager, 0.05)
    window.focus_set()
    pump(manager, 0.05)
    assert interp.global_scope.vars["gotFocus"] >= 1


@NEEDS_INPUT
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
    window.event_generate("<KeyPress>", keysym="a", when="now")
    pump(manager, 0.05)
    assert interp.global_scope.vars["lastKey"] == "a"
    window.event_generate("<KeyRelease>", keysym="a", when="now")
    pump(manager, 0.05)
    assert interp.global_scope.vars["lastKey"] == "a-up"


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
    window.iconify()
    pump(manager, 0.1)
    if window.state() != "iconified":
        pytest.skip("no window manager: iconify does not complete")
    assert interp.global_scope.vars["mins"] >= 1
    window.deiconify()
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
    if window.state() != "iconified":
        pytest.skip("no window manager: iconify does not complete")
    assert window.state() == "iconified"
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
    button.event_generate("<Enter>", when="now")
    button.event_generate("<Motion>", x=5, y=5, when="now")
    button.event_generate("<Button-1>", x=5, y=5, when="now")
    button.event_generate("<ButtonRelease-1>", x=5, y=5, when="now")
    button.event_generate("<Leave>", when="now")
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
    area.event_generate("<Button-4>", when="now")
    pump(manager, 0.05)
    assert interp.global_scope.vars["scrolls"] >= 1


@NEEDS_INPUT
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
    manager.controls["txtA"].widget.focus_set()
    pump(manager, 0.05)
    manager.controls["txtB"].widget.focus_set()
    pump(manager, 0.05)
    assert interp.global_scope.vars["focusA"] >= 1
    assert interp.global_scope.vars["blurA"] >= 1


@NEEDS_INPUT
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
    manager.controls["txtA"].widget.event_generate(
        "<KeyPress>", keysym="Return", when="now")
    pump(manager, 0.05)
    assert interp.global_scope.vars["lastKey"] == "Return"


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


def test_listbox_deselect_event(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 300 200 "T"
WCONTROL wListbox 10 10 120 80 0 "lbItems"
DEFLIST items
items.ADD("Red")
items.ADD("Green")
LISTBOX.ADD "lbItems", "Red"
LISTBOX.ADD "lbItems", "Green"
DEFINT deselected
SUBID "lbItems" ON DESELECT
    deselected = deselected + 1
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    pump(manager)
    listbox = manager.controls["lbItems"].widget
    listbox.selection_set(0)
    listbox.event_generate("<<ListboxSelect>>", when="now")
    pump(manager, 0.05)
    listbox.selection_clear(0, "end")
    listbox.event_generate("<<ListboxSelect>>", when="now")
    pump(manager, 0.05)
    assert interp.global_scope.vars["deselected"] == 1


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
    assert str(widget.cget("selectmode")) == "extended"
    children = widget.get_children()
    widget.selection_set(children)
    rows = manager.module_function("LISTVIEW", "GETSELECTEDROWS", ["lv"],
                                   None)
    assert rows.items == [0, 1]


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
    children = widget.get_children()
    assert "stripe" in widget.item(children[1], "tags")
    assert "stripe" not in widget.item(children[0], "tags")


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
    iid = widget.get_children()[1]
    widget.update()
    row_y = next(y for y in range(300)
                 if widget.identify_row(y) == iid)

    class FakeEvent:
        x = 5
        y = row_y

    handler = manager._listview_checkbox_click(manager.controls["lv"])
    handler(FakeEvent())
    pump(manager, 0.05)
    assert interp.global_scope.vars["checkRow"] == 1
    assert interp.global_scope.vars["checkState"] == True
    assert widget.item(iid, "values")[0].startswith("☑")
    handler(FakeEvent())
    assert widget.item(iid, "values")[0].startswith("☐")


# ----------------------------------------------------------------- tree

def test_tree_check_state_and_event(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 300 250 "T"
WCONTROL wTreeview 10 10 200 150 0 "tv"
TREE.ADD "tv", "NULL", "nodeRoot", "project"
TREE.SETCHECKED "tv", "nodeRoot", TRUE
DEFBOOL checkValue
SUBID "tv" ON CHECK
    checkValue = EVENT.VALUE
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    widget = manager.controls["tv"].widget
    assert manager.module_function("TREE", "GETCHECKED", ["tv", "nodeRoot"],
                                   None) == True
    assert widget.item("nodeRoot", "text").startswith("☑")
    widget.update()
    row_y = next(y for y in range(300)
                 if widget.identify_row(y) == "nodeRoot")

    class FakeEvent:
        x = 5
        y = row_y

    handler = manager._tree_click(widget, "tv")
    handler(FakeEvent())
    pump(manager, 0.05)
    assert interp.global_scope.vars["checkValue"] == False
    assert manager.module_function("TREE", "GETCHECKED", ["tv", "nodeRoot"],
                                   None) == False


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
    menu, index = manager._menu_entry_index("menuSave", None)
    assert menu["menu"].entrycget(index, "state") == "disabled"
    manager.module_command("MENU", "ENABLE", ["menuSave"], None)
    assert menu["menu"].entrycget(index, "state") == "normal"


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
DEFSTR clicked
SUBID "btnNew" ON CLICK
    clicked = "yes"
ENDSUB
""", tmp_path, monkeypatch)
    manager = interp.gui
    pump(manager)
    button = manager.controls["btnNew"].widget
    button.event_generate("<Enter>", when="now")
    pump(manager, 0.05)
    button.event_generate("<Leave>", when="now")
    pump(manager, 0.05)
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
    text = manager.controls["ed"].text

    codeeditor.command(manager, "FIND", ["ed", "print", False], None)
    assert text.get("sel.first", "sel.last") == "PRINT"  # case-insensitive

    codeeditor.command(manager, "FIND", ["ed", "print", True, True], None)
    assert text.get("sel.first", "sel.last") == "print"  # whole word only

    codeeditor.command(manager, "FIND",
                       ["ed", r"\w+ \w+", True, False, True], None)
    assert "alpha" in text.get("sel.first", "sel.last")  # regex


def test_editor_replace_first_and_all(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 500 350 "T"
WCONTROL wCodeEditor 10 10 400 250 0 "ed"
SETTEXT "ed", "PRINT alpha\\nPRINT alpha"
""", tmp_path, monkeypatch)
    manager = interp.gui
    from abasic.gui import codeeditor
    text = manager.controls["ed"].text

    codeeditor.command(manager, "REPLACE", ["ed", "alpha", "beta"], None)
    assert text.get("1.0", "end-1c").count("beta") == 1

    codeeditor.command(manager, "REPLACEALL", ["ed", "PRINT", "WRITE"], None)
    assert text.get("1.0", "end-1c") == "WRITE beta\nWRITE alpha"


def test_editor_replaceall_regex(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 500 350 "T"
WCONTROL wCodeEditor 10 10 400 250 0 "ed"
SETTEXT "ed", "a1 b2 c3"
""", tmp_path, monkeypatch)
    from abasic.gui import codeeditor
    codeeditor.command_manager = None
    codeeditor.command(interp.gui, "REPLACEALL",
                       ["ed", r"\d", "N", True, True], None)
    text = interp.gui.controls["ed"].text
    assert text.get("1.0", "end-1c") == "aN bN cN"


def test_editor_bracket_matching(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 500 350 "T"
WCONTROL wCodeEditor 10 10 400 250 0 "ed"
SETTEXT "ed", "IF (x = 1) THEN"
""", tmp_path, monkeypatch)
    manager = interp.gui
    from abasic.gui import codeeditor
    text = manager.controls["ed"].text
    text.mark_set("insert", "1.4")  # right after the '(' at column 3
    codeeditor._match_bracket(manager, manager.controls["ed"])
    ranges = [str(t) for t in text.tag_ranges("matchbracket")]
    assert ranges, "opening and closing brackets highlighted"
    assert any(r.startswith("1.9") for r in ranges), \
        f"closing bracket at 1.9 tagged, got {ranges}"


def test_editor_auto_pair(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 500 350 "T"
WCONTROL wCodeEditor 10 10 400 250 0 "ed"
""", tmp_path, monkeypatch)
    manager = interp.gui
    from abasic.gui import codeeditor

    class FakeEvent:
        char = "("

    control = manager.controls["ed"]
    codeeditor._on_auto_pair(manager, control, FakeEvent())
    assert control.text.get("1.0", "end-1c") == "()"
    assert control.text.index("insert") == "1.1"


def test_editor_auto_indent(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 500 350 "T"
WCONTROL wCodeEditor 10 10 400 250 0 "ed"
SETTEXT "ed", "    PRINT x"
""", tmp_path, monkeypatch)
    manager = interp.gui
    from abasic.gui import codeeditor
    control = manager.controls["ed"]
    control.text.mark_set("insert", "1.end")

    class FakeEvent:
        pass

    result = codeeditor._on_return(manager, control, FakeEvent())
    assert result == "break"
    assert control.text.get("2.0", "2.end") == "    "


@NEEDS_INPUT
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
    editor = manager.controls["ed"].text
    editor.focus_set()
    pump(manager, 0.05)
    manager.controls["ed"].widget.focus_set()
    pump(manager, 0.05)
    editor.event_generate("<Control-s>", when="now")
    pump(manager, 0.05)
    assert interp.global_scope.vars["saves"] >= 1
    assert interp.global_scope.vars["got"] >= 1
    assert interp.global_scope.vars["lost"] >= 1


@NEEDS_INPUT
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
    editor = manager.controls["ed"].text
    before = interp.global_scope.vars["cursors"]
    editor.insert("1.0", "hello")
    editor.event_generate("<KeyRelease>", keysym="o", when="now")
    pump(manager, 0.05)
    assert interp.global_scope.vars["cursors"] > before
    sel_before = interp.global_scope.vars["selections"]
    editor.tag_add("sel", "1.0", "1.3")
    editor.event_generate("<<Selection>>", when="now")
    pump(manager, 0.05)
    assert interp.global_scope.vars["selections"] > sel_before


def test_editor_sql_highlighting(tmp_path, monkeypatch):
    interp = build("""
WIN "mainWindow" 500 350 "T"
WCONTROL wCodeEditor 10 10 400 250 0 "ed"
SETTEXT "ed", "SELECT name FROM users -- comment"
CODE.SETLANGUAGE "ed", "SQL"
""", tmp_path, monkeypatch)
    manager = interp.gui
    text = manager.controls["ed"].text
    assert text.tag_ranges("keyword"), "SQL keywords highlighted"
    assert text.tag_ranges("comment"), "SQL comment highlighted"


# --------------------------------------------------------------- browser

def test_browser_fallback_navigation(tmp_path, monkeypatch):
    page = tmp_path / "page.html"
    page.write_text("<html><body><h1>ABasic Works</h1></body></html>")
    interp = build(f"""
WIN "mainWindow" 500 350 "T"
WCONTROL wBrowser 10 10 400 250 0 "wb"
SETCONTROLPROP "wb", "URL", "file://{page}"
""", tmp_path, monkeypatch)
    manager = interp.gui
    control = manager.controls["wb"]
    assert control.extra["engine"] in ("text", "tkinterweb")
    assert manager.control_function("GETCONTROLPROP",
                                    ["wb", "URL"], None) == f"file://{page}"
    if control.extra["engine"] == "text":
        content = control.extra["text"].get("1.0", "end-1c")
        assert "ABasic Works" in content
    else:
        pump(manager, 0.8)
        assert "ABasic Works" in control.widget.get_page_text()


def test_browser_prop_validation(tmp_path, monkeypatch):
    from abasic import RuntimeAbasicError
    interp = build("""
WIN "mainWindow" 300 200 "T"
WCONTROL wButton 10 10 80 30 0 "btnA"
""", tmp_path, monkeypatch)
    manager = interp.gui
    with pytest.raises(RuntimeAbasicError):
        manager.set_control_prop(manager.controls["btnA"], "URL", "x", None)


# ------------------------------------------------- structural bindings
# Synthetic keyboard/focus events cannot be delivered in every environment
# (no X input focus without a window manager), so these assertions verify
# the bindings exist; behavior on real desktops follows the same fire()
# paths already covered by the mouse/enter tests above.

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
    window = manager.windows["mainWindow"].widget
    editbox = manager.controls["txtA"].widget
    editor_text = manager.controls["ed"].text

    for widget in (window, editbox, editor_text):
        assert widget.bind("<KeyPress>")
        assert widget.bind("<KeyRelease>")
        assert widget.bind("<FocusIn>")
        assert widget.bind("<FocusOut>")

    assert window.bind("<Unmap>")
    assert window.bind("<Map>")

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
    assert interp.fire_handler("mainWindow", "FOCUS") is None
