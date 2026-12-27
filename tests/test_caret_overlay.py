"""Tests for the self-drawn caret in the code editor.

The native Scintilla caret does not render reliably on some platforms
(notably wxMSW at high DPI), so the editor draws its own caret: an
overlay child window (LINE style) or an alpha indicator (BLOCK style).
These tests assert the drawn caret is actually visible and tracks the
caret position, using the real examples/editor.bas program.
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
from abasic.gui import codeeditor

from test_editor import EDITOR_PATH, SAMPLE, build_editor, teardown_function


def caret_state(manager):
    control = manager.controls["ed0"]
    return control, control.extra["caretOverlay"], control.extra["caretState"]


def caret_diagnostics(control, overlay, state):
    editor = control.widget
    point = editor.PointFromPosition(editor.GetCurrentPos())
    return (
        "overlay shown={} focused={} want={} phase={} "
        "overlay_pos={} overlay_size={} caret_point={} "
        "overlay_bg={} editor_bg={} parent_shown={} native_style={}"
        .format(overlay.IsShown(), editor.HasFocus(), state.get("want"),
                state.get("phase"), overlay.GetPosition().Get(),
                overlay.GetSize().Get(), (point.x, point.y),
                overlay.GetBackgroundColour().Get(),
                editor.StyleGetBackground(
                    wx.stc.STC_STYLE_DEFAULT).Get(),
                overlay.GetParent().IsShown(),
                editor.GetCaretStyle()))


def test_caret_overlay_visible_at_caret_position(tmp_path, monkeypatch):
    sample = tmp_path / "demo.bas"
    sample.write_text(SAMPLE)
    interp = build_editor(tmp_path, monkeypatch, sample)
    manager = interp.gui
    control, overlay, state = caret_state(manager)
    editor = control.widget

    assert overlay is not None, "caret overlay was never created"
    assert editor.GetCaretStyle() == wx.stc.STC_CARETSTYLE_INVISIBLE, (
        "native caret should be disabled in favour of the drawn caret")

    editor.SetFocus()
    manager.process_events(0.3)

    point = editor.PointFromPosition(editor.GetCurrentPos())
    assert overlay.IsShown(), (
        "drawn caret is not visible although the editor has focus: "
        + caret_diagnostics(control, overlay, state))
    assert overlay.GetPosition().Get() == (point.x, point.y), (
        "drawn caret is not at the caret position: "
        + caret_diagnostics(control, overlay, state))

    line = editor.LineFromPosition(editor.GetCurrentPos())
    assert overlay.GetSize().GetHeight() >= editor.TextHeight(line), (
        "drawn caret is shorter than a text line: "
        + caret_diagnostics(control, overlay, state))

    overlay_rgb = overlay.GetBackgroundColour().Get()[:3]
    editor_rgb = editor.StyleGetBackground(
        wx.stc.STC_STYLE_DEFAULT).Get()[:3]
    assert overlay_rgb != editor_rgb, (
        "drawn caret colour is identical to the editor background: "
        + caret_diagnostics(control, overlay, state))


def test_caret_overlay_tracks_cursor_moves_and_typing(tmp_path, monkeypatch):
    sample = tmp_path / "demo.bas"
    sample.write_text(SAMPLE)
    interp = build_editor(tmp_path, monkeypatch, sample)
    manager = interp.gui
    control, overlay, state = caret_state(manager)
    editor = control.widget

    editor.SetFocus()
    manager.process_events(0.3)
    start = editor.PointFromPosition(editor.GetCurrentPos())

    editor.AddText("X")
    manager.process_events(0.3)
    point = editor.PointFromPosition(editor.GetCurrentPos())
    assert overlay.GetPosition().Get() == (point.x, point.y), (
        "drawn caret did not track typing: "
        + caret_diagnostics(control, overlay, state))
    assert point != start, "caret did not move on typing"

    editor.GotoPos(0)
    manager.process_events(0.3)
    point = editor.PointFromPosition(editor.GetCurrentPos())
    assert overlay.GetPosition().Get() == (point.x, point.y), (
        "drawn caret did not track a cursor move: "
        + caret_diagnostics(control, overlay, state))


def test_setcaret_switches_block_and_line_widths(tmp_path, monkeypatch):
    sample = tmp_path / "demo.bas"
    sample.write_text(SAMPLE)
    interp = build_editor(tmp_path, monkeypatch, sample)
    manager = interp.gui
    control, overlay, state = caret_state(manager)
    editor = control.widget

    editor.SetFocus()
    manager.process_events(0.3)

    codeeditor.command(manager, "SETCARET", ["ed0", "BLOCK"], None)
    manager.process_events(0.2)
    point = editor.PointFromPosition(editor.GetCurrentPos())
    assert overlay.IsShown(), (
        "BLOCK caret overlay should be visible: "
        + caret_diagnostics(control, overlay, state))
    assert overlay.GetPosition().Get() == (point.x, point.y), (
        "BLOCK caret overlay not at the caret position: "
        + caret_diagnostics(control, overlay, state))
    assert overlay.GetSize().GetWidth() >= editor.GetCharWidth(), (
        "BLOCK caret overlay should be a character wide: "
        + caret_diagnostics(control, overlay, state))

    codeeditor.command(manager, "SETCARET", ["ed0", "LINE"], None)
    manager.process_events(0.2)
    assert overlay.IsShown(), (
        "LINE caret overlay should be visible: "
        + caret_diagnostics(control, overlay, state))
    assert overlay.GetSize().GetWidth() < editor.GetCharWidth(), (
        "LINE caret overlay should be a thin bar: "
        + caret_diagnostics(control, overlay, state))


def test_caret_blinks_and_survives_idle(tmp_path, monkeypatch):
    sample = tmp_path / "demo.bas"
    sample.write_text(SAMPLE)
    interp = build_editor(tmp_path, monkeypatch, sample)
    manager = interp.gui
    control, overlay, state = caret_state(manager)
    editor = control.widget

    editor.SetFocus()
    manager.process_events(0.3)
    assert overlay.IsShown(), (
        "drawn caret should be visible on focus: "
        + caret_diagnostics(control, overlay, state))

    wx.MilliSleep(600)
    manager.process_events(0.3)
    point = editor.PointFromPosition(editor.GetCurrentPos())
    assert overlay.IsShown(), (
        "drawn caret disappeared after a blink cycle: "
        + caret_diagnostics(control, overlay, state))
    assert overlay.GetPosition().Get() == (point.x, point.y), (
        "drawn caret drifted during blinking: "
        + caret_diagnostics(control, overlay, state))
