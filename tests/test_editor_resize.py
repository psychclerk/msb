"""Proportional auto-resize behaviour of examples/editor.bas."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests.test_gui import build  # noqa: E402

SOURCE = open(os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "examples", "editor.bas")).read()
EDITOR_PATH = os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "examples", "editor.bas")


def geometry(interp, name):
    control = interp.gui.controls[name]
    return (control.x, control.y, control.w, control.h)


def client(interp):
    return interp.gui._usable_client(interp.gui.windows["mainWindow"])


def factors(interp, before_client):
    cw, ch = client(interp)
    return cw / before_client[0], ch / before_client[1]


def pump():
    from abasic.gui.backend import get_gui_manager
    manager = get_gui_manager()
    if manager is None:
        return
    previous = None
    for _ in range(20):
        manager.process_events(0.03)
        state = (manager.windows["mainWindow"].last_client,)
        if state == previous:
            break
        previous = state


def uniform_y_scale(interp, names, bases):
    """All named controls must scale y by the same factor (proportional).

    Compares positions in pixels against the height ratio of the
    control with the largest geometry (rounding of small values makes
    raw ratios jittery).
    """
    heights = [(geometry(interp, name)[3] / base[3], name, base)
               for name, base in zip(names, bases)]
    fy = max(heights)[0]
    for name, base in zip(names, bases):
        after = geometry(interp, name)
        assert abs(after[1] - base[1] * fy) <= 4, (name, after, fy)
        assert abs(after[3] - base[3] * fy) <= 4, (name, after, fy)
    return fy


def build_editor(tmp_path, monkeypatch):
    import shutil
    icons = os.path.join(os.path.dirname(EDITOR_PATH), "icons")
    if os.path.isdir(icons):
        shutil.copytree(icons, tmp_path / "icons", dirs_exist_ok=True)
    interp = build(SOURCE, tmp_path, monkeypatch)
    interp.gui.apply_initial_layout()
    return interp


def test_window_is_resizable(tmp_path, monkeypatch):
    interp = build_editor(tmp_path, monkeypatch)
    assert interp.gui.windows["mainWindow"].widget.GetMaxWidth() == -1


def test_no_output_window(tmp_path, monkeypatch):
    interp = build_editor(tmp_path, monkeypatch)
    assert "edOutput" not in interp.gui.controls
    assert "lblOutput" not in interp.gui.controls


def test_code_editor_scales_proportionally(tmp_path, monkeypatch):
    interp = build_editor(tmp_path, monkeypatch)
    before_client = client(interp)
    before = geometry(interp, "ed0")
    frame = interp.gui.windows["mainWindow"].widget
    frame.SetClientSize(int(before_client[0] * 0.5),
                        int(before_client[1] * 0.5))
    pump()
    fx, _ = factors(interp, before_client)
    after = geometry(interp, "ed0")
    assert abs(after[0] - before[0] * fx) <= 2
    assert abs(after[2] - before[2] * fx) <= 2
    assert abs(after[1] - before[1] * (after[3] / before[3])) <= 3
    assert after[3] < before[3], (
        "ed0 height did not shrink: "
        f"before={before} after={after} "
        f"last_client={interp.gui.windows['mainWindow'].last_client} "
        f"client_now={client(interp)}")


def test_outline_panel_and_listbox_scale_proportionally(
        tmp_path, monkeypatch):
    interp = build_editor(tmp_path, monkeypatch)
    before_client = client(interp)
    box_before = geometry(interp, "boxOutline")
    lb_before = geometry(interp, "lbOutline")
    frame = interp.gui.windows["mainWindow"].widget
    frame.SetClientSize(interp.gui.S(1300), interp.gui.S(900))
    pump()
    fx, _ = factors(interp, before_client)
    for name, before in (("boxOutline", box_before),
                         ("lbOutline", lb_before)):
        after = geometry(interp, name)
        assert abs(after[0] - before[0] * fx) <= 2, (name, after)
        assert abs(after[2] - before[2] * fx) <= 2, (name, after)
    uniform_y_scale(interp, ["boxOutline", "lbOutline"],
                    [box_before, lb_before])


def test_function_nav_sits_below_caption(tmp_path, monkeypatch):
    interp = build_editor(tmp_path, monkeypatch)
    box = interp.gui.controls["boxOutline"]
    lb = interp.gui.controls["lbOutline"]
    # listbox is a window sibling placed just under the group caption,
    # not a staticbox child, so the offset is identical on all platforms
    assert lb.parent_name not in interp.gui.controls
    assert 0 < lb.y - box.y < 40
    assert lb.x > box.x
    assert lb.x + lb.w < box.x + box.w


def test_shrinking_window_shrinks_controls(tmp_path, monkeypatch):
    interp = build_editor(tmp_path, monkeypatch)
    frame = interp.gui.windows["mainWindow"].widget
    frame.SetClientSize(interp.gui.S(1300), interp.gui.S(900))
    pump()
    grown = geometry(interp, "ed0")
    frame.SetClientSize(interp.gui.S(700), interp.gui.S(500))
    pump()
    shrunk = geometry(interp, "ed0")
    assert shrunk[2] < grown[2]
    assert shrunk[3] < grown[3]


def test_controls_do_not_cross_the_status_bar(tmp_path, monkeypatch):
    interp = build_editor(tmp_path, monkeypatch)
    frame = interp.gui.windows["mainWindow"].widget
    frame.SetClientSize(interp.gui.S(1536), interp.gui.S(811))
    pump()
    client_h = client(interp)[1]
    for name in ("ed0", "boxOutline", "lbOutline"):
        control = interp.gui.controls[name]
        assert control.y + control.h <= client_h + 1, (name, geometry(
            interp, name))


def test_window_size_tracking(tmp_path, monkeypatch):
    interp = build_editor(tmp_path, monkeypatch)
    frame = interp.gui.windows["mainWindow"].widget
    frame.SetClientSize(interp.gui.S(1234), interp.gui.S(567))
    pump()
    assert interp.gui.windows["mainWindow"].width == 1234
    assert interp.gui.windows["mainWindow"].height == 567


def test_toolbar_buttons_stay_visible_after_resize(tmp_path, monkeypatch):
    interp = build_editor(tmp_path, monkeypatch)
    frame = interp.gui.windows["mainWindow"].widget
    names = ("btnNew", "btnOpen", "btnSave", "btnUndo", "btnCut",
             "btnCopy", "btnPaste", "btnRun")

    def button_sizes():
        return {n: tuple(interp.gui.controls[n].widget.GetSize())
                for n in names}

    before = button_sizes()
    assert all(w > 0 and h > 0 for (w, h) in before.values()), before
    for size, minimum in (((1200, 700), len(names)),
                          ((700, 500), 6), ((1500, 800), len(names))):
        frame.SetClientSize(interp.gui.S(size[0]), interp.gui.S(size[1]))
        pump()
        sizes = button_sizes()
        visible = [n for n in names if sizes[n][0] > 0 and sizes[n][1] > 0]
        # a narrow window clips trailing toolbar buttons (normal
        # toolbar behaviour); wide windows must show every button
        assert len(visible) >= minimum, (size, sizes)
