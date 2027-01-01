"""End-to-end tests for examples/notepad.bas (Notepad clone).

Drives the app in-process under xvfb: menu clicks, the CHANGE event,
file dialogs (monkeypatched), close confirmation, and the F5 time/date
stamp.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests.test_gui import build  # noqa: E402

SOURCE = open(os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "examples", "notepad.bas")).read()


def click(interp, name):
    interp.gui.fire(name, "CLICK")


def text(interp):
    return interp.gui._fn_gettext(["txtDoc"], None)


def title(interp):
    return interp.gui.windows["mainWindow"].widget.GetTitle()


def fake_open(interp, monkeypatch, path):
    def open_dialog(func, args, line=None):
        if func == "OPEN":
            return path
        return None
    monkeypatch.setattr(interp.gui, "filedialog", open_dialog)


def fake_save(interp, monkeypatch, path):
    def save_dialog(func, args, line=None):
        if func == "SAVE":
            return path
        return None
    monkeypatch.setattr(interp.gui, "filedialog", save_dialog)


def test_new_window_starts_untitled_and_clean(tmp_path, monkeypatch):
    interp = build(SOURCE, tmp_path, monkeypatch)
    assert text(interp) == ""
    assert title(interp) == "Untitled - Notepad"


def test_editing_marks_title_dirty(tmp_path, monkeypatch):
    interp = build(SOURCE, tmp_path, monkeypatch)
    interp.gui._cmd_settext(["txtDoc", "hello"], None)
    interp.gui.fire("txtDoc", "CHANGE")
    assert title(interp) == "Untitled * - Notepad"


def test_save_as_writes_file_and_clears_dirty(tmp_path, monkeypatch):
    interp = build(SOURCE, tmp_path, monkeypatch)
    interp.gui._cmd_settext(["txtDoc", "hello world"], None)
    interp.gui.fire("txtDoc", "CHANGE")
    target = tmp_path / "note.txt"
    fake_save(interp, monkeypatch, str(target))
    click(interp, "mSave")
    assert target.read_text(encoding="utf-8") == "hello world"
    assert title(interp) == "note.txt - Notepad"


def test_open_loads_content_and_title(tmp_path, monkeypatch):
    source = tmp_path / "note.txt"
    source.write_text("line one\nline two\n", encoding="utf-8")
    interp = build(SOURCE, tmp_path, monkeypatch)
    fake_open(interp, monkeypatch, str(source))
    click(interp, "mOpen")
    assert text(interp) == "line one\nline two\n"
    assert title(interp) == "note.txt - Notepad"


def test_edit_after_save_marks_dirty_again(tmp_path, monkeypatch):
    interp = build(SOURCE, tmp_path, monkeypatch)
    target = tmp_path / "note.txt"
    fake_save(interp, monkeypatch, str(target))
    interp.gui._cmd_settext(["txtDoc", "v1"], None)
    interp.gui.fire("txtDoc", "CHANGE")
    click(interp, "mSave")
    assert title(interp) == "note.txt - Notepad"
    interp.gui._cmd_settext(["txtDoc", "v2"], None)
    interp.gui.fire("txtDoc", "CHANGE")
    assert title(interp) == "note.txt * - Notepad"
    click(interp, "mSave")
    assert target.read_text(encoding="utf-8") == "v2"


def test_new_prompts_and_keeps_document_when_save_cancelled(
        tmp_path, monkeypatch):
    interp = build(SOURCE, tmp_path, monkeypatch)
    interp.gui._cmd_settext(["txtDoc", "precious"], None)
    interp.gui.fire("txtDoc", "CHANGE")
    monkeypatch.setattr(interp.gui, "confirm", lambda args, line=None: True)
    monkeypatch.setattr(interp.gui, "filedialog",
                        lambda func, args, line=None: None)
    click(interp, "mNew")
    assert text(interp) == "precious"
    assert "Untitled" in title(interp)


def test_new_saves_then_clears_when_user_confirms(tmp_path, monkeypatch):
    interp = build(SOURCE, tmp_path, monkeypatch)
    interp.gui._cmd_settext(["txtDoc", "saved text"], None)
    interp.gui.fire("txtDoc", "CHANGE")
    monkeypatch.setattr(interp.gui, "confirm", lambda args, line=None: True)
    target = tmp_path / "kept.txt"
    fake_save(interp, monkeypatch, str(target))
    click(interp, "mNew")
    assert target.read_text(encoding="utf-8") == "saved text"
    assert text(interp) == ""
    assert title(interp) == "Untitled - Notepad"


def test_close_cancelled_while_dirty(tmp_path, monkeypatch):
    interp = build(SOURCE, tmp_path, monkeypatch)
    interp.gui._cmd_settext(["txtDoc", "keep me"], None)
    interp.gui.fire("txtDoc", "CHANGE")
    monkeypatch.setattr(interp.gui, "confirm", lambda args, line=None: False)
    interp.gui.fire("mainWindow", "CLOSE")
    assert "keep me" in text(interp)


def test_close_after_clean_exit_is_allowed(tmp_path, monkeypatch):
    interp = build(SOURCE, tmp_path, monkeypatch)
    monkeypatch.setattr(interp.gui, "confirm", lambda args, line=None: False)
    assert interp.gui._exit_requested is False
    interp.gui.fire("mainWindow", "CLOSE")
    assert interp.gui._exit_requested is True


def test_close_with_no_discards_and_exits(tmp_path, monkeypatch):
    interp = build(SOURCE, tmp_path, monkeypatch)
    interp.gui._cmd_settext(["txtDoc", "throwaway"], None)
    interp.gui.fire("txtDoc", "CHANGE")
    monkeypatch.setattr(interp.gui, "confirm", lambda args, line=None: False)
    interp.gui.fire("mainWindow", "CLOSE")
    assert interp.gui._exit_requested is True


def test_close_with_cancelled_save_stays_open(tmp_path, monkeypatch):
    interp = build(SOURCE, tmp_path, monkeypatch)
    interp.gui._cmd_settext(["txtDoc", "keep me"], None)
    interp.gui.fire("txtDoc", "CHANGE")
    monkeypatch.setattr(interp.gui, "confirm", lambda args, line=None: True)
    monkeypatch.setattr(interp.gui, "filedialog",
                        lambda func, args, line=None: None)
    interp.gui.fire("mainWindow", "CLOSE")
    assert interp.gui._exit_requested is False
    assert "keep me" in text(interp)


def test_f5_appends_time_date_stamp(tmp_path, monkeypatch):
    interp = build(SOURCE, tmp_path, monkeypatch)
    before = text(interp)
    interp.gui.fire("keyF5", "HOTKEY")
    after = text(interp)
    assert after.startswith(before)
    assert ":" in after
    assert "-" in after
    assert title(interp) == "Untitled * - Notepad"


def test_about_dialog_text(tmp_path, monkeypatch):
    interp = build(SOURCE, tmp_path, monkeypatch)
    shown = {}
    monkeypatch.setattr(interp.gui, "messagebox",
                        lambda args, line=None: shown.setdefault("text",
                                                                 args[0]))
    click(interp, "mAbout")
    assert "ABasic Notepad" in shown["text"]


def test_menu_bar_is_attached_to_the_window(tmp_path, monkeypatch):
    interp = build(SOURCE, tmp_path, monkeypatch)
    menubar = interp.gui.windows["mainWindow"].widget.GetMenuBar()
    assert menubar is not None
    menus = [menubar.GetMenuLabel(i) for i in range(menubar.GetMenuCount())]
    assert menus == ["File", "Edit", "Format", "Help"]


def test_statusbar_shows_document_state(tmp_path, monkeypatch):
    interp = build(SOURCE, tmp_path, monkeypatch)
    status = interp.gui.controls["mainWindow.statusbar"].widget
    assert status.GetStatusText(0) == "New document"
    assert status.GetStatusText(2) == "no file"
    interp.gui._cmd_settext(["txtDoc", "hello"], None)
    interp.gui.fire("txtDoc", "CHANGE")
    assert status.GetStatusText(0) == "Modified"
    assert "Ln 1, Col 1" in status.GetStatusText(1)
    target = tmp_path / "note.txt"
    fake_save(interp, monkeypatch, str(target))
    click(interp, "mSave")
    assert status.GetStatusText(0) == "Saved note.txt"
    assert status.GetStatusText(2) == str(target)


def test_statusbar_shows_opened_file(tmp_path, monkeypatch):
    source = tmp_path / "note.txt"
    source.write_text("content", encoding="utf-8")
    interp = build(SOURCE, tmp_path, monkeypatch)
    fake_open(interp, monkeypatch, str(source))
    click(interp, "mOpen")
    status = interp.gui.controls["mainWindow.statusbar"].widget
    assert status.GetStatusText(0) == "Opened note.txt"
    assert status.GetStatusText(2) == str(source)


def test_word_wrap_toggle(tmp_path, monkeypatch):
    interp = build(SOURCE, tmp_path, monkeypatch)
    editor = interp.gui.controls["txtDoc"].widget
    import wx.stc
    assert editor.GetWrapMode() == wx.stc.STC_WRAP_NONE
    click(interp, "mWrap")
    assert editor.GetWrapMode() == wx.stc.STC_WRAP_WORD
    click(interp, "mWrap")
    assert editor.GetWrapMode() == wx.stc.STC_WRAP_NONE


def test_font_dialog_applies_font(tmp_path, monkeypatch):
    interp = build(SOURCE, tmp_path, monkeypatch)
    monkeypatch.setattr(interp.gui, "fontdialog",
                        lambda args, line=None: "Courier New,14")
    click(interp, "mFont")
    editor = interp.gui.controls["txtDoc"].widget
    assert editor.StyleGetFaceName(0) == "Courier New"
    assert editor.StyleGetSize(0) == 14


def test_font_dialog_cancel_keeps_font(tmp_path, monkeypatch):
    interp = build(SOURCE, tmp_path, monkeypatch)
    monkeypatch.setattr(interp.gui, "fontdialog",
                        lambda args, line=None: None)
    click(interp, "mFont")
    editor = interp.gui.controls["txtDoc"].widget
    assert editor.StyleGetFaceName(0) == "Consolas"


def test_caret_status_updates(tmp_path, monkeypatch):
    interp = build(SOURCE, tmp_path, monkeypatch)
    interp.gui._cmd_settext(["txtDoc", "one\ntwo\nthree"], None)
    editor = interp.gui.controls["txtDoc"].widget
    editor.SetCurrentPos(editor.GetLineEndPosition(2))
    interp.gui.process_events(0.2)
    status = interp.gui.controls["mainWindow.statusbar"].widget
    assert "Ln 3" in status.GetStatusText(1)


def test_resize_keeps_text_area_above_statusbar(tmp_path, monkeypatch):
    interp = build(SOURCE, tmp_path, monkeypatch)
    frame = interp.gui.windows["mainWindow"].widget
    editor = interp.gui.controls["txtDoc"].widget
    status = interp.gui.controls["mainWindow.statusbar"].widget
    frame.SetSize(900, 700)
    interp.gui.process_events(0.3)
    edit_bottom = editor.GetRect().GetBottom()
    status_top = status.GetRect().GetTop()
    assert edit_bottom <= status_top
    edit_right = editor.GetRect().GetRight()
    client_right = frame.GetClientSize().width
    assert edit_right <= client_right
