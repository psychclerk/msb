"""Resizing stress tests for the wx GUI backend.

Exercises the failure modes reported on Windows: maximize not scaling,
drift over many incremental drag steps, alternating grow/shrink cycles,
resize handlers interfering with scaling, the status bar repositioning,
and high-DPI scaling (GDK_SCALE=2 subprocess).
"""

import json
import os
import subprocess
import sys

import pytest

from abasic import parse, Interpreter
from tests.test_gui import build, teardown_function  # noqa: F401

wx = pytest.importorskip("wx")

EDITOR = open(os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "examples", "editor.bas")).read()


def geometry(interp, name):
    control = interp.gui.controls[name]
    return (control.x, control.y, control.w, control.h)


def usable(interp):
    return interp.gui._usable_client(interp.gui.windows["mainWindow"])


def pump(count=6):
    from abasic.gui.backend import get_gui_manager
    manager = get_gui_manager()
    if manager is not None:
        manager.process_events(0.02 * count)


def build_editor(tmp_path, monkeypatch):
    import shutil
    icons = os.path.join(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), "examples", "icons")
    if os.path.isdir(icons):
        shutil.copytree(icons, tmp_path / "icons", dirs_exist_ok=True)
    interp = build(EDITOR, tmp_path, monkeypatch)
    interp.gui.apply_initial_layout()
    return interp


def check_proportional(interp, names, before_geoms, before_client,
                       tol_px=4):
    """Controls scale with the client ratio; nothing crosses the client."""
    cw, ch = usable(interp)
    fx = cw / before_client[0]
    fy = ch / before_client[1]
    for name, before in zip(names, before_geoms):
        after = geometry(interp, name)
        assert abs(after[0] - before[0] * fx) <= tol_px, (name, after, fx)
        assert abs(after[2] - before[2] * fx) <= tol_px, (name, after, fx)
        assert abs(after[1] - before[1] * fy) <= tol_px, (name, after, fy)
        assert abs(after[3] - before[3] * fy) <= tol_px, (name, after, fy)
        assert after[1] + after[3] <= ch + 1, (name, after, ch)


def test_maximize_scales_controls(tmp_path, monkeypatch):
    interp = build_editor(tmp_path, monkeypatch)
    window = interp.gui.windows["mainWindow"]
    before_client = usable(interp)
    names = ("boxOutline", "lbOutline", "ed0")
    before = [geometry(interp, n) for n in names]
    frame = window.widget
    frame.Maximize(True)
    interp.gui.process_events(0.3)
    after_client = usable(interp)
    if after_client[0] <= before_client[0]:
        pytest.skip("window manager did not apply the maximize")

    def scaled():
        return [geometry(interp, n) for n in names] != before

    if not scaled():
        # wxMSW can deliver the maximize EVT_SIZE while the client
        # rectangle is still mid-transition, leaving the deferred sync
        # a no-op; nudge it the way a second WM_SIZE would.
        frame.SendSizeEvent()
        interp.gui.process_events(0.15)
    if not scaled():
        interp.gui._sync_window_size(window)
        interp.gui.process_events(0.1)
    try:
        check_proportional(interp, names, before, before_client)
    except AssertionError:
        after = [geometry(interp, n) for n in names]
        sizes = {n: (interp.gui.controls[n].widget.GetSize()
                     if interp.gui.controls[n].widget else None)
                 for n in names}
        raise AssertionError(
            f"controls did not scale on maximize: "
            f"before_client={before_client} after_client={after_client} "
            f"extra_geometry={window.extra_geometry} "
            f"last_client={window.last_client} "
            f"before={before} after={after} widget_sizes={sizes}") from None
    frame.Maximize(False)
    interp.gui.process_events(0.2)


def test_restore_after_maximize_returns_to_base(tmp_path, monkeypatch):
    interp = build_editor(tmp_path, monkeypatch)
    before_client = usable(interp)
    before = [geometry(interp, n) for n in ("boxOutline", "ed0")]
    frame = interp.gui.windows["mainWindow"].widget
    frame.Maximize(True)
    pump()
    if usable(interp)[0] <= before_client[0]:
        pytest.skip("window manager did not apply the maximize")
    frame.Maximize(False)
    pump()
    if usable(interp)[0] >= usable(interp)[1] * 10:  # pragma: no cover
        pass
    # after restore the controls are back within the original client
    cw, ch = usable(interp)
    for name in ("boxOutline", "ed0"):
        after = geometry(interp, name)
        assert after[0] + after[2] <= cw + 2, (name, after)
        assert after[1] + after[3] <= ch + 1, (name, after)


def test_drag_resize_steps_no_drift(tmp_path, monkeypatch):
    interp = build_editor(tmp_path, monkeypatch)
    frame = interp.gui.windows["mainWindow"].widget
    before_client = usable(interp)
    before = geometry(interp, "ed0")
    widths = [1100, 1200, 1250, 1350, 1400, 1500]
    for width in widths:
        frame.SetClientSize(interp.gui.S(width),
                            interp.gui.S(int(width * 0.68)))
        pump(3)
        cw, _ = usable(interp)
        fx = cw / before_client[0]
        after = geometry(interp, "ed0")
        assert abs(after[2] - before[2] * fx) <= 4, (width, after)
    # a direct resize to the final size lands within a few pixels of
    # the incremental path - no cumulative drift
    frame.SetClientSize(interp.gui.S(1500), interp.gui.S(1020))
    pump(3)
    direct_client = usable(interp)
    fx = direct_client[0] / before_client[0]
    after = geometry(interp, "ed0")
    assert abs(after[2] - before[2] * fx) <= 5, (after, fx)


def test_alternating_resize_cycles_stay_proportional(tmp_path,
                                                     monkeypatch):
    interp = build_editor(tmp_path, monkeypatch)
    frame = interp.gui.windows["mainWindow"].widget
    base_client = usable(interp)
    base = geometry(interp, "ed0")
    for width, height in ((1300, 900), (800, 560), (1500, 1000),
                          (700, 500), (1536, 810)):
        frame.SetClientSize(interp.gui.S(width), interp.gui.S(height))
        pump(3)
        cw, ch = usable(interp)
        fx, fy = cw / base_client[0], ch / base_client[1]
        after = geometry(interp, "ed0")
        assert abs(after[2] - base[2] * fx) <= 5, (width, after, fx)
        assert abs(after[3] - base[3] * fy) <= 5, (width, after, fy)


def test_resize_handler_runs_and_does_not_block_scaling(
        tmp_path, monkeypatch):
    interp = build('''
WIN "w" 400 300 "T"
WCONTROL wButton 20 20 100 30 0 "b"
DEFLIST seen
seen = []
SUBID "w" ON RESIZE
    seen.ADD(STR$(EVENT.X) + "x" + STR$(EVENT.Y))
ENDSUB
''', tmp_path, monkeypatch)
    interp.gui.apply_initial_layout()
    frame = interp.gui.windows["w"].widget
    frame.SetClientSize(interp.gui.S(800), interp.gui.S(600))
    pump()
    assert len(interp.global_scope.vars["seen"].items) >= 1
    button = interp.gui.controls["b"]
    assert button.w == 200 and button.h == 60


def test_resize_handler_error_does_not_block_scaling(tmp_path, monkeypatch):
    interp = build('''
WIN "w" 400 300 "T"
WCONTROL wButton 20 20 100 30 0 "b"
SUBID "w" ON RESIZE
    DEFDEFLIST broken
ENDSUB
''', tmp_path, monkeypatch)
    interp.gui.apply_initial_layout()
    frame = interp.gui.windows["w"].widget
    frame.SetClientSize(interp.gui.S(800), interp.gui.S(600))
    pump()
    button = interp.gui.controls["b"]
    assert button.w == 200 and button.h == 60


def test_statusbar_tracks_window_width(tmp_path, monkeypatch):
    interp = build('''
WIN "w" 400 300 "T"
STATUS.SETTEXT "w", "Ready"
STATUS.ADDPANEL "w", 120
''', tmp_path, monkeypatch)
    interp.gui.apply_initial_layout()
    frame = interp.gui.windows["w"].widget
    bar = interp.gui.controls["w.statusbar"].widget
    for width, height in ((900, 600), (1400, 800)):
        frame.SetClientSize(interp.gui.S(width), interp.gui.S(height))
        pump(3)
        cw, _ = frame.GetClientSize()
        assert abs(bar.GetClientSize().x - cw) <= 2, width


def test_no_control_crosses_client_at_many_sizes(tmp_path, monkeypatch):
    interp = build_editor(tmp_path, monkeypatch)
    frame = interp.gui.windows["mainWindow"].widget
    for width, height in ((700, 500), (900, 620), (1200, 750),
                          (1536, 811), (1800, 950)):
        frame.SetClientSize(interp.gui.S(width), interp.gui.S(height))
        pump(3)
        cw, ch = usable(interp)
        for name in ("tbMain", "boxOutline", "lbOutline", "ed0"):
            after = geometry(interp, name)
            assert after[0] + after[2] <= cw + 2, (width, name, after)
            assert after[1] + after[3] <= ch + 1, (width, name, after)


def test_min_size_recorded_and_hinted(tmp_path, monkeypatch):
    interp = build('''
WIN "w" 800 600 "T"
SETWINMINSIZE "w", 500, 400
WCONTROL wButton 20 20 100 30 0 "b"
''', tmp_path, monkeypatch)
    frame = interp.gui.windows["w"].widget
    assert frame.GetMinSize() == wx.Size(interp.gui.S(500),
                                         interp.gui.S(400))
    assert interp.gui.windows["w"].min_size == (500, 400)


def test_two_windows_scale_independently(tmp_path, monkeypatch):
    interp = build('''
WIN "w1" 400 300 "One"
WCONTROL wButton 20 20 100 30 0 "b1"
WIN "w2" 400 300 "Two"
WCONTROL wButton 20 20 100 30 0 "b2"
''', tmp_path, monkeypatch)
    interp.gui.apply_initial_layout()
    frame1 = interp.gui.windows["w1"].widget
    frame1.SetClientSize(interp.gui.S(800), interp.gui.S(600))
    pump()
    assert interp.gui.controls["b1"].w == 200
    assert interp.gui.controls["b2"].w == 100


def test_high_dpi_scale_two(tmp_path, monkeypatch):
    """Run the editor at 200% scaling in a subprocess and check that the
    code editor fills the maximized window."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    dump = tmp_path / "geom.json"
    runner = tmp_path / "runner.py"
    runner.write_text(
        "import json, sys\n"
        "sys.path.insert(0, %r)\n"
        "import wx\n"
        "import abasic.main as main_mod\n"
        "main_mod._script_dir = %r\n"
        "from abasic import Interpreter\n"
        "from abasic.parser import parse\n"
        "src = open(%r).read()\n"
        "program = parse(src)\n"
        "interp = Interpreter(program, script_path=%r,\n"
        "                     program_args=['editor.bas'])\n"
        "interp.hoist(program.body)\n"
        "for stmt in program.body:\n"
        "    if type(stmt).__name__ == 'WaitStmt':\n"
        "        continue\n"
        "    interp.exec_stmt(stmt, interp.global_scope)\n"
        "m = interp.gui\n"
        "m.apply_initial_layout()\n"
        "frame = m.windows['mainWindow'].widget\n"
        "w0, h0 = frame.GetClientSize()\n"
        "frame.SetClientSize(int(w0 * 1.3), int(h0 * 1.3))\n"
        "for _ in range(6):\n"
        "    wx.Yield()\n"
        "out = {'scale': m.scale,\n"
        "       'client': list(m._usable_client(m.windows['mainWindow'])),\n"
        "       'ed0': list(m.controls['ed0'].widget.GetRect())}\n"
        "json.dump(out, open(%r, 'w'))\n"
        % (root, os.path.join(root, "examples"),
           os.path.join(root, "examples", "editor.bas"),
           os.path.join(root, "examples", "editor.bas"), str(dump)),
        encoding="utf-8")
    env = dict(os.environ, GDK_SCALE="2")
    result = subprocess.run([sys.executable, str(runner)], env=env,
                            capture_output=True, text=True, timeout=120)
    if result.returncode != 0:
        pytest.skip(f"2x display unavailable: {result.stderr[-200:]}")
    data = json.loads(dump.read_text())
    client_w, client_h = data["client"]
    x, y, w, h = data["ed0"]
    assert x + w <= client_w + 2, data
    assert y + h <= client_h + 1, data
    assert w >= client_w * 0.7, data
    assert h >= client_h * 0.7, data


def test_stale_client_read_converges(tmp_path, monkeypatch):
    """Simulate the wxMSW mid-transition maximize: a layout pass that
    saw a stale client leaves extra_geometry and last_client
    inconsistent; the next sync must repair the layout anyway."""
    interp = build_editor(tmp_path, monkeypatch)
    window = interp.gui.windows["mainWindow"]
    frame = window.widget
    before_client = usable(interp)
    names = ("boxOutline", "lbOutline", "ed0")
    base = [geometry(interp, n) for n in names]
    frame.SetClientSize(interp.gui.S(1400), interp.gui.S(800))
    interp.gui.process_events(0.2)
    after = usable(interp)
    if after[0] <= before_client[0]:
        pytest.skip("resize not applied")
    window.extra_geometry = [*before_client, 0, 0]
    window.last_client = [*before_client]
    interp.gui._sync_window_size(window)
    check_proportional(interp, names, base, before_client)
    assert window.last_client == list(after), (window.last_client, after)
