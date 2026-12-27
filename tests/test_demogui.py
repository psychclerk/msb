import os

from abasic import main as main_mod
from abasic.parser import parse
from abasic.interpreter import Interpreter

DEMOGUI_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "examples", "demogui.bas"))


def build_demogui(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    main_mod._script_dir = os.path.dirname(DEMOGUI_PATH)
    program = parse(open(DEMOGUI_PATH, "r", encoding="utf-8").read())
    interp = Interpreter(program, script_path=DEMOGUI_PATH,
                         program_args=["demogui.bas"])
    interp.hoist(program.body)
    for stmt in program.body:
        if type(stmt).__name__ == "WaitStmt":
            break
        interp.exec_stmt(stmt, interp.global_scope)
    interp.gui.process_events(0.3)
    return interp


def teardown_function(function):
    from abasic.gui.backend import get_gui_manager, set_gui_manager
    manager = get_gui_manager()
    if manager is not None:
        manager.shutdown()
        set_gui_manager(None)


def test_demogui_builds_with_four_tabs(tmp_path, monkeypatch):
    interp = build_demogui(tmp_path, monkeypatch)
    manager = interp.gui
    tabs = manager.controls["tabs"]
    assert tabs.widget.GetPageCount() == 6
    assert "txtLog" in manager.controls
    assert manager.controls["txtLog"].parent_name == "tabs.tab5"
    assert manager.controls["tbMain"].window_name == "mainWindow"


def test_subwindow_opens_modal_and_closes_clean(tmp_path, monkeypatch):
    interp = build_demogui(tmp_path, monkeypatch)
    manager = interp.gui
    interp.call_sub("openSubWindow", [], interp.global_scope)
    manager.process_events(0.1)
    assert "subWin" in manager.windows
    for name in ("lblSub", "txtSub", "btnApply", "btnCloseSub"):
        assert manager.controls[name].window_name == "subWin", name
    manager.controls["txtSub"].widget.SetValue("hello sub")
    manager.fire("btnApply", "CLICK")
    manager.process_events(0.1)
    log_text = manager.controls["txtLog"].widget.GetValue()
    assert "hello sub" in log_text
    manager.fire("btnCloseSub", "CLICK")
    manager.process_events(0.1)
    assert "subWin" not in manager.windows
    for name in ("lblSub", "txtSub", "btnApply", "btnCloseSub"):
        assert name not in manager.controls, name


def test_subwindow_can_reopen_after_close(tmp_path, monkeypatch):
    interp = build_demogui(tmp_path, monkeypatch)
    manager = interp.gui
    interp.call_sub("openSubWindow", [], interp.global_scope)
    manager.process_events(0.1)
    manager.fire("btnCloseSub", "CLICK")
    manager.process_events(0.1)
    interp.call_sub("openSubWindow", [], interp.global_scope)
    manager.process_events(0.1)
    assert "subWin" in manager.windows
    assert "txtSub" in manager.controls


def test_modal_subwindow_x_close_releases_the_main_window(tmp_path,
                                                          monkeypatch):
    interp = build_demogui(tmp_path, monkeypatch)
    manager = interp.gui
    main_frame = manager.windows["mainWindow"].widget
    assert main_frame.IsEnabled()
    interp.call_sub("openSubWindow", [], interp.global_scope)
    manager.process_events(0.1)
    assert not main_frame.IsEnabled()
    sub_frame = manager.windows["subWin"].widget
    sub_frame.Close()
    manager.process_events(0.1)
    assert "subWin" not in manager.windows
    assert main_frame.IsEnabled()
    assert not manager._modal_blocked


def test_slider_drives_progressbar_and_status_mirror(tmp_path, monkeypatch):
    interp = build_demogui(tmp_path, monkeypatch)
    manager = interp.gui
    assert manager.control_function("GETCONTROLPROP",
                                    ["pbWork", "VALUE"], 1) == 0
    manager.control_command("SETCONTROLPROP", ["slVolume", "VALUE", 60], 1)
    manager.process_events(1.3)
    assert manager.control_function("GETCONTROLPROP",
                                    ["pbWork", "VALUE"], 1) == 60
    manager.fire("btnGreet", "CLICK")
    manager.process_events(0.05)
    status = manager.controls["mainWindow.statusbar"].widget.GetStatusText(1)
    assert status == "hello world"


def test_toggle_buttons_start_in_the_enabled_branch(tmp_path, monkeypatch):
    interp = build_demogui(tmp_path, monkeypatch)
    manager = interp.gui
    manager.fire("btnDisable", "CLICK")
    manager.process_events(0.05)
    assert not manager.control_function("GETCONTROLENABLED",
                                        ["btnGreet"], 1)
    manager.fire("btnDisable", "CLICK")
    manager.process_events(0.05)
    assert manager.control_function("GETCONTROLENABLED", ["btnGreet"], 1)
