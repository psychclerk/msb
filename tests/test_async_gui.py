"""GUI-mode async tests: TASK / WSOCKET events marshaled through the wx
event loop, and the worker-thread GUI guard."""

import http.server
import struct
import threading
import time

import pytest

import abasic.main as main_mod
from abasic import Interpreter
from abasic.parser import parse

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

import sys
sys.path.insert(0, "/workspace/abasic")
from tests.test_websocket import WsEchoServer  # noqa: E402


def build(code, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    program = parse(code)
    interp = Interpreter(program, script_path=str(tmp_path / "prog.bas"),
                         program_args=["prog.bas"])
    main_mod._script_dir = str(tmp_path)
    interp.hoist(program.body)
    for stmt in program.body:
        if type(stmt).__name__ == "WaitStmt":
            continue
        interp.exec_stmt(stmt, interp.global_scope)
    return interp


def teardown_function(function):
    from abasic.gui.backend import get_gui_manager, set_gui_manager
    manager = get_gui_manager()
    if manager is not None:
        manager.shutdown()
        set_gui_manager(None)


def pump(manager, seconds=2.0, until=""):
    deadline = time.time() + seconds
    while time.time() < deadline:
        manager.process_events(0.05)
        text = manager.controls["txtLog"].widget.GetValue() \
            if "txtLog" in manager.controls else ""
        if until and until in text:
            return text
    return text


def test_task_done_event_via_wx_loop(tmp_path, monkeypatch):
    interp = build('''
WIN "w" 400 300 "Async"
WCONTROL wEditarea 0 0 0 0 "txtLog" 0
FUNCTION slowWork() AS STRING
    RETURN "computed"
ENDFUNCTION
SUBID "t1" ON DONE
    APPENDTEXT "txtLog", "DONE:" + EVENT.VALUE
ENDSUB
TASK.RUN "t1", "slowWork"
''', tmp_path, monkeypatch)
    manager = interp.gui
    text = pump(manager, until="DONE:computed")
    assert "DONE:computed" in text


def test_task_error_event_via_wx_loop(tmp_path, monkeypatch):
    interp = build('''
WIN "w" 400 300 "Async"
WCONTROL wEditarea 0 0 0 0 "txtLog" 0
SUB boom()
    DEFINT x
    x = 1 / 0
ENDSUB
SUBID "t2" ON ERROR
    APPENDTEXT "txtLog", "ERR:" + EVENT.VALUE
ENDSUB
TASK.RUN "t2", "boom"
''', tmp_path, monkeypatch)
    manager = interp.gui
    text = pump(manager, until="ERR:")
    assert "ERR:" in text and "division by zero" in text


def test_worker_thread_gui_call_rejected(tmp_path, monkeypatch):
    interp = build('''
WIN "w" 400 300 "Async"
WCONTROL wEditarea 0 0 0 0 "txtLog" 0
WCONTROL wButton 0 0 0 0 "btnTry" 0
DEFLIST errors
SUB touchGui()
    SETTEXT "btnTry", "from worker"
ENDSUB
''', tmp_path, monkeypatch)
    manager = interp.gui
    from abasic.errors import RuntimeAbasicError
    caught = []

    def worker():
        try:
            manager.control_command("SETTEXT", ["btnTry", "from worker"], 1)
        except RuntimeAbasicError as exc:
            caught.append(exc)

    thread = threading.Thread(target=worker)
    thread.start()
    thread.join(5)
    assert caught and "TASK thread" in str(caught[0])


def test_wsocket_message_event_via_wx_loop(tmp_path, monkeypatch):
    server = WsEchoServer()
    try:
        interp = build(f'''
WIN "w" 400 300 "Async"
WCONTROL wEditarea 0 0 0 0 "txtLog" 0
SUBID "chat" ON MESSAGE
    APPENDTEXT "txtLog", "MSG:" + EVENT.VALUE
ENDSUB
WSOCKET.OPEN "chat", "ws://127.0.0.1:{server.port}/echo"
WSOCKET.ON "chat", "onMessage"
WSOCKET.SEND "chat", "hi there"
''', tmp_path, monkeypatch)
        manager = interp.gui
        text = pump(manager, until="MSG:echo:hi there")
        assert "MSG:echo:hi there" in text
    finally:
        server.close()
