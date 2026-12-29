"""TASK / AWAIT background-execution tests (tree-walker)."""

import time

import pytest

import abasic.ast_nodes as ast
from abasic import Interpreter
from abasic.errors import AbasicError
from abasic.parser import parse
from abasic.stdlib import pump_main_events

DECLS = (ast.EventDecl, ast.AppEventDecl, ast.FunctionDecl, ast.SubDecl,
         ast.ModuleDecl, ast.ClassDecl)


def make_interp(code):
    program = parse(code)
    interp = Interpreter(program, script_path="/tmp/prog.bas")
    interp.hoist(program.body)
    for stmt in program.body:
        if isinstance(stmt, DECLS):
            continue
        interp.exec_stmt(stmt, interp.global_scope)
    return interp


def run_top_level(interp):
    for stmt in interp.program.body:
        if isinstance(stmt, DECLS):
            continue
        interp.exec_stmt(stmt, interp.global_scope)


def test_task_run_with_arguments_and_await():
    interp = make_interp('''
FUNCTION addsquares(a AS INTEGER, b AS INTEGER) AS INTEGER
    RETURN a * a + b * b
ENDFUNCTION
''')
    tm = interp.modules["TASK"]
    tm.command("RUN", ["t1", "addsquares", 5, 6], 1)
    assert tm.call("AWAIT", ["t1"], 1) == 61
    assert tm.call("RUNNING", ["t1"], 1) is False


def test_await_returns_result_and_errors_propagate():
    interp = make_interp('''
FUNCTION slowDouble(n AS INTEGER) AS INTEGER
    RETURN n * 2
ENDFUNCTION
SUB failing()
    DEFINT x
    x = 1 / 0
ENDSUB
''')
    tm = interp.modules["TASK"]
    tm.command("RUN", ["ok", "slowDouble", 21], 1)
    assert tm.call("AWAIT", ["ok"], 1) == 42
    tm.command("RUN", ["bad", "failing"], 1)
    with pytest.raises(AbasicError):
        tm.call("AWAIT", ["bad"], 1)
    assert "division by zero" in tm.call("ERROR", ["bad"], 1)


def test_task_done_result_error_state():
    interp = make_interp('''
FUNCTION work() AS STRING
    RETURN "payload"
ENDFUNCTION
''')
    tm = interp.modules["TASK"]
    tm.command("RUN", ["t", "work"], 1)
    tm.command("WAIT", ["t", 5], 1)
    assert tm.call("DONE", ["t"], 1) is True
    assert tm.call("RUNNING", ["t"], 1) is False
    assert tm.call("RESULT", ["t"], 1) == "payload"
    assert tm.call("ERROR", ["t"], 1) is None


def test_task_cancel_via_yield():
    interp = make_interp('''
FUNCTION loopForever() AS STRING
    WHILE TRUE
        TASK.YIELD
    ENDWHILE
    RETURN "never"
ENDFUNCTION
''')
    tm = interp.modules["TASK"]
    tm.command("RUN", ["t", "loopForever"], 1)
    time.sleep(0.2)
    assert tm.call("RUNNING", ["t"], 1) is True
    tm.command("CANCEL", ["t"], 1)
    assert tm.call("CANCELLED", ["t"], 1) is True
    tm.command("WAIT", ["t", 5], 1)
    assert tm.call("RUNNING", ["t"], 1) is False
    assert "cancelled" in tm.call("ERROR", ["t"], 1)


def test_task_unknown_name_rejected():
    interp = make_interp('''
FUNCTION work() AS INTEGER
    RETURN 1
ENDFUNCTION
''')
    tm = interp.modules["TASK"]
    with pytest.raises(AbasicError):
        tm.command("RUN", ["t", "nosuchsub"], 1)
    with pytest.raises(AbasicError):
        tm.call("AWAIT", ["nosuchtask"], 1)


def test_task_duplicate_running_rejected():
    interp = make_interp('''
SUB slowWork()
    DEFINT i
    FOR i = 0 TO 10000000
        TASK.YIELD
    NEXT
ENDSUB
''')
    tm = interp.modules["TASK"]
    tm.command("RUN", ["dup", "slowWork"], 1)
    with pytest.raises(AbasicError):
        tm.command("RUN", ["dup", "slowWork"], 1)
    tm.command("CANCEL", ["dup"], 1)
    tm.command("WAIT", ["dup", 5], 1)


def test_task_done_event_fires_in_console_mode():
    interp = make_interp('''
DEFLIST got
FUNCTION work() AS INTEGER
    RETURN 7
ENDFUNCTION
SUBID "t" ON DONE
    got.ADD("DONE:" + STR$(EVENT.VALUE))
ENDSUB
''')
    tm = interp.modules["TASK"]
    tm.command("RUN", ["t", "work"], 1)
    assert tm.call("AWAIT", ["t"], 1) == 7
    assert interp.global_scope.vars["got"].items == ["DONE:7"]


def test_task_on_opt_in_after_completion():
    interp = make_interp('''
DEFLIST got
FUNCTION work() AS INTEGER
    RETURN 9
ENDFUNCTION
SUBID "t" ON DONE
    got.ADD("DONE:" + STR$(EVENT.VALUE))
ENDSUB
''')
    tm = interp.modules["TASK"]
    tm.command("RUN", ["t", "work"], 1)
    tm.command("WAIT", ["t", 5], 1)
    tm.command("ON", ["t", "handler"], 1)
    pump_main_events()
    assert interp.global_scope.vars["got"].items == ["DONE:9"]


def test_await_parses_as_function_call():
    program = parse('x = AWAIT("t")')
    call = program.body[0].value
    assert call.callee == "AWAIT"
