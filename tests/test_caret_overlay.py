"""Tests for the native Scintilla caret in the code editor.

The caret is Scintilla's own (no overlay child window, no blink timer
of ours): visible, blinking, and switchable between BLOCK and LINE via
CODE.SETCARET. These tests assert the native caret is actually enabled
and configured, using the real examples/editor.bas program.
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


from abasic.gui import codeeditor

from test_editor import SAMPLE, build_editor


def editor_of(manager):
    return manager.controls["ed0"]


def caret_diagnostics(editor):
    return (
        "caret_style={} caret_period={} caret_foreground={} "
        "focused={}"
        .format(editor.GetCaretStyle(), editor.GetCaretPeriod(),
                editor.GetCaretForeground().Get(), editor.HasFocus()))


def test_native_caret_enabled(tmp_path, monkeypatch):
    interp = build_editor(tmp_path, monkeypatch,
                          _sample(tmp_path))
    editor = editor_of(interp.gui).widget

    assert editor.GetCaretStyle() != wx.stc.STC_CARETSTYLE_INVISIBLE, (
        "native caret must not be invisible: " + caret_diagnostics(editor))
    assert editor.GetCaretPeriod() > 0, (
        "native caret should blink: " + caret_diagnostics(editor))
    assert not any("caretOverlay" in extra
                   for extra in (interp.gui.controls["ed0"].extra,)), (
        "overlay machinery should be gone")

    editor.SetFocus()
    interp.gui.process_events(0.3)
    assert editor.HasFocus(), (
        "editor did not take focus: " + caret_diagnostics(editor))


def test_setcaret_switches_native_styles(tmp_path, monkeypatch):
    interp = build_editor(tmp_path, monkeypatch,
                          _sample(tmp_path))
    manager = interp.gui
    editor = editor_of(manager).widget

    editor.SetFocus()
    manager.process_events(0.3)

    codeeditor.command(manager, "SETCARET", ["ed0", "LINE"], None)
    manager.process_events(0.2)
    assert editor.GetCaretStyle() == wx.stc.STC_CARETSTYLE_LINE, (
        "CODE.SETCARET LINE did not switch the native caret: "
        + caret_diagnostics(editor))
    assert editor.GetCaretPeriod() > 0, (
        "LINE caret should still blink: " + caret_diagnostics(editor))

    codeeditor.command(manager, "SETCARET", ["ed0", "BLOCK"], None)
    manager.process_events(0.2)
    assert editor.GetCaretStyle() == wx.stc.STC_CARETSTYLE_BLOCK, (
        "CODE.SETCARET BLOCK did not switch the native caret: "
        + caret_diagnostics(editor))


def _sample(tmp_path):
    sample = tmp_path / "demo.bas"
    sample.write_text(SAMPLE)
    return sample
