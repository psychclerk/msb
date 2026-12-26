"""Status bar panel width test."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests.test_gui import build  # noqa: E402


def test_status_panel_widths(tmp_path, monkeypatch):
    interp = build('''
WIN "w" 800 600 "T"
STATUS.SETTEXT "w", "Ready"
STATUS.ADDPANEL "w", 150
STATUS.SETPANELTEXT "w", 1, "Lines: 42"
''', tmp_path, monkeypatch)
    import wx
    bar = interp.gui.controls["w.statusbar"].widget
    assert bar.GetFieldsCount() == 2
    assert bar.GetStatusWidth(1) == interp.gui.S(150)
    assert bar.GetStatusText(0) == "Ready"
    assert bar.GetStatusText(1) == "Lines: 42"
