"""Proportional auto-resize behaviour of examples/editor.bas."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests.test_gui import build  # noqa: E402

SOURCE = open(os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "examples", "editor.bas")).read()


def geometry(interp, name):
    control = interp.gui.controls[name]
    return (control.x, control.y, control.w, control.h)


def client(interp):
    return interp.gui._usable_client(interp.gui.windows["mainWindow"])


def factors(interp, before_client):
    cw, ch = client(interp)
    return cw / before_client[0], ch / before_client[1]




def build_editor(tmp_path, monkeypatch):
    interp = build(SOURCE, tmp_path, monkeypatch)
    interp.gui.apply_initial_layout()
    return interp


def pump():
    import wx
    for _ in range(5):
        wx.Yield()


def uniform_y_scale(interp, names, bases):
    """All named controls must scale y by the same factor (proportional)."""
    ratios = []
    for name, base in zip(names, bases):
        after = geometry(interp, name)
        ratios.append((after[1] / base[1], after[3] / base[3]))
    ys = [r[0] for r in ratios]
    hs = [r[1] for r in ratios]
    assert max(ys) - min(ys) < 0.03, ratios
    assert max(hs) - min(hs) < 0.03, ratios
    return sum(ys) / len(ys)


def test_window_is_resizable(tmp_path, monkeypatch):
    interp = build_editor(tmp_path, monkeypatch)
    assert interp.gui.windows["mainWindow"].widget.GetMaxWidth() == -1


def test_code_editor_scales_proportionally(tmp_path, monkeypatch):
    interp = build_editor(tmp_path, monkeypatch)
    before_client = client(interp)
    frame = interp.gui.windows["mainWindow"].widget
    frame.SetClientSize(interp.gui.S(1300), interp.gui.S(900))
    pump()
    fx, _ = factors(interp, before_client)
    control = interp.gui.controls["edCode"]
    after = geometry(interp, "edCode")
    assert abs(after[0] - control.auto_base[0] * fx) <= 2
    assert abs(after[2] - control.auto_base[2] * fx) <= 2
    fy = uniform_y_scale(interp, ["edCode"],
                         [control.auto_base])
    assert fy > 1.1


def test_outline_panel_and_listbox_scale_proportionally(
        tmp_path, monkeypatch):
    interp = build_editor(tmp_path, monkeypatch)
    before_client = client(interp)
    frame = interp.gui.windows["mainWindow"].widget
    frame.SetClientSize(interp.gui.S(1300), interp.gui.S(900))
    pump()
    fx, _ = factors(interp, before_client)
    box = interp.gui.controls["boxOutline"]
    lb = interp.gui.controls["lbOutline"]
    for control in (box, lb):
        after = geometry(interp, control.name)
        assert abs(after[0] - control.auto_base[0] * fx) <= 2
        assert abs(after[2] - control.auto_base[2] * fx) <= 2
    uniform_y_scale(interp, ["boxOutline", "lbOutline"],
                    [box.auto_base, lb.auto_base])


def test_output_pane_scales_proportionally(tmp_path, monkeypatch):
    interp = build_editor(tmp_path, monkeypatch)
    before_client = client(interp)
    frame = interp.gui.windows["mainWindow"].widget
    frame.SetClientSize(interp.gui.S(1300), interp.gui.S(900))
    pump()
    fx, _ = factors(interp, before_client)
    control = interp.gui.controls["edOutput"]
    after = geometry(interp, "edOutput")
    assert abs(after[0] - control.auto_base[0] * fx) <= 2
    assert abs(after[2] - control.auto_base[2] * fx) <= 2
    uniform_y_scale(interp, ["edOutput"], [control.auto_base])


def test_shrinking_window_shrinks_controls(tmp_path, monkeypatch):
    interp = build_editor(tmp_path, monkeypatch)
    import wx
    frame = interp.gui.windows["mainWindow"].widget
    frame.SetClientSize(interp.gui.S(1300), interp.gui.S(900))
    pump()
    grown = geometry(interp, "edCode")
    frame.SetClientSize(interp.gui.S(700), interp.gui.S(500))
    pump()
    shrunk = geometry(interp, "edCode")
    assert shrunk[2] < grown[2]
    assert shrunk[3] < grown[3]


def test_controls_do_not_cross_the_status_bar(tmp_path, monkeypatch):
    interp = build_editor(tmp_path, monkeypatch)
    import wx
    frame = interp.gui.windows["mainWindow"].widget
    frame.SetClientSize(interp.gui.S(1566), interp.gui.S(810))
    pump()
    client_h = client(interp)[1]
    for name in ("edCode", "edOutput", "boxOutline", "lbOutline"):
        control = interp.gui.controls[name]
        assert control.y + control.h <= client_h + 1, (name, geometry(interp,
                                                                     name))


def test_window_size_tracking(tmp_path, monkeypatch):
    interp = build_editor(tmp_path, monkeypatch)
    import wx
    frame = interp.gui.windows["mainWindow"].widget
    frame.SetClientSize(interp.gui.S(1234), interp.gui.S(567))
    pump()
    assert interp.gui.windows["mainWindow"].width == 1234
    assert interp.gui.windows["mainWindow"].height == 567
