"""Resize behaviour of examples/editor.bas (anchored layout)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests.test_gui import build  # noqa: E402

SOURCE = open(os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "examples", "editor.bas")).read()


def geometry(interp, name):
    control = interp.gui.controls[name]
    return (control.x, control.y, control.w, control.h)


def resize(interp, width, height):
    import wx
    frame = interp.gui.windows["mainWindow"].widget
    frame.SetClientSize(interp.gui.S(width), interp.gui.S(height))
    wx.Yield()


def test_window_is_resizable(tmp_path, monkeypatch):
    interp = build(SOURCE, tmp_path, monkeypatch)
    assert interp.gui.windows["mainWindow"].widget.GetMaxWidth() == -1


def test_code_editor_stretches_both_ways(tmp_path, monkeypatch):
    interp = build(SOURCE, tmp_path, monkeypatch)
    before = geometry(interp, "edCode")
    resize(interp, 1300, 900)
    after = geometry(interp, "edCode")
    assert after[2] > before[2]
    assert after[3] > before[3]


def test_outline_panel_stretces_vertically(tmp_path, monkeypatch):
    interp = build(SOURCE, tmp_path, monkeypatch)
    before = geometry(interp, "boxOutline")
    resize(interp, 1300, 900)
    after = geometry(interp, "boxOutline")
    assert after[3] > before[3]
    assert after[0] == before[0]
    assert after[2] == before[2]


def test_nested_listbox_follows_panel(tmp_path, monkeypatch):
    interp = build(SOURCE, tmp_path, monkeypatch)
    before = geometry(interp, "lbOutline")
    resize(interp, 1300, 900)
    after = geometry(interp, "lbOutline")
    assert after[3] > before[3]


def test_output_pane_stretches_with_window(tmp_path, monkeypatch):
    interp = build(SOURCE, tmp_path, monkeypatch)
    before = geometry(interp, "edOutput")
    resize(interp, 1300, 900)
    after = geometry(interp, "edOutput")
    assert after[2] > before[2]
    assert after[3] == before[3]
    assert after[1] > before[1]


def test_shrinking_window_shrinks_editor(tmp_path, monkeypatch):
    interp = build(SOURCE, tmp_path, monkeypatch)
    resize(interp, 1300, 900)
    grown = geometry(interp, "edCode")
    resize(interp, 700, 500)
    shrunk = geometry(interp, "edCode")
    assert shrunk[2] < grown[2]
    assert shrunk[3] < grown[3]


def test_window_size_tracking(tmp_path, monkeypatch):
    interp = build(SOURCE, tmp_path, monkeypatch)
    resize(interp, 1234, 567)
    assert interp.gui.windows["mainWindow"].width == 1234
    assert interp.gui.windows["mainWindow"].height == 567
