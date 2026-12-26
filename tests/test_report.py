"""Tests for the rust-style CLI error reports and the call stack."""

import io
import os

import pytest

from abasic import (LexerError, ParseError, RuntimeAbasicError,
                    run_source)
from abasic import report as report_module


def run(code, script_path="program.bas"):
    out = io.StringIO()
    interp = run_source(code, script_path=script_path, out=out,
                        program_args=[script_path])
    return interp, out.getvalue()


def test_str_does_not_double_the_kind():
    err = RuntimeAbasicError("IOException", "boom", 5)
    assert str(err) == "IOException: boom (line 5)"
    assert "IOException: IOException" not in str(err)


def test_classification_codes():
    cases = [
        (LexerError("unexpected character '?'", 1, 5), "E1000"),
        (ParseError("expected THEN", 3, 7, 1), "E1100"),
        (RuntimeAbasicError("DivisionByZeroException", "x", 2), "E2010"),
        (RuntimeAbasicError("TypeException", "x", 2), "E2020"),
        (RuntimeAbasicError("ArgumentException", "x", 2), "E2020"),
        (RuntimeAbasicError("FileNotFoundException", "x", 2), "E2101"),
        (RuntimeAbasicError("IOException", "x", 2), "E2101"),
        (RuntimeAbasicError("DatabaseException", "x", 2), "E2102"),
        (RuntimeAbasicError("HttpException", "x", 2), "E2103"),
        (RuntimeAbasicError("GuiException", "x", 2), "E3000"),
        (RuntimeAbasicError("IndexException", "x", 2), "E2100"),
        (RuntimeAbasicError("ValueException", "x", 2), "E2100"),
        (RuntimeError("unexpected"), "E1999"),
    ]
    codes = [report_module.classify(err) for err, _ in cases]
    assert codes == ["E1000", "E1100", "E2010", "E2020", "E2020", "E2101",
                     "E2101", "E2102", "E2103", "E3000", "E2100", "E2100",
                     "E1999"]


def test_report_layout_without_colors():
    src = "DEFINT x\nx = 1 / 0\nPRINT x\n"
    err = RuntimeAbasicError("DivisionByZeroException", "division by zero",
                             2)
    text = report_module.report_for(err, src, "prog.bas", colors=False)
    lines = text.splitlines()
    assert lines[0] == "error[E2010]: DivisionByZeroException: division by zero"
    assert lines[1] == "  --> prog.bas:2"
    assert not any("|" in line for line in lines)
    assert not any("^" in line for line in lines)
    assert not any("x = 1 / 0" in line for line in lines)
    assert any(line.startswith("help:") for line in lines)


def test_report_colors_on_demand():
    err = RuntimeAbasicError("TypeException", "bad", 1)
    colored = report_module.report_for(
        err, "x = 1", "p.bas", colors=True)
    assert "\033[1;31m" in colored
    plain = report_module.report_for(err, "x = 1", "p.bas", colors=False)
    assert "\033[" not in plain


def test_no_color_environment(monkeypatch):
    monkeypatch.setenv("NO_COLOR", "1")
    assert report_module.use_color() is False


def test_call_stack_attached_and_rendered():
    code = """
FUNCTION inner() AS INTEGER
    DEFINT zero
    zero = 0
    RETURN 1 / zero
ENDFUNCTION

FUNCTION outer() AS INTEGER
    DEFINT r
    r = inner()
    RETURN r
ENDFUNCTION

DEFINT result
result = outer()
"""
    with pytest.raises(RuntimeAbasicError) as excinfo:
        run(code)
    err = excinfo.value
    assert err.stack is not None
    text = report_module.report_for(err, code, "p.bas")
    assert "call stack:" in text
    assert "in FUNCTION inner" in text
    assert "in FUNCTION outer" in text


def test_runtime_error_line_pointer():
    code = "DEFINT a\nDEFLIST items\nPRINT items[9]\n"
    with pytest.raises(RuntimeAbasicError) as excinfo:
        run(code)
    text = report_module.report_for(excinfo.value, code, "p.bas")
    assert "--> p.bas:3" in text
    assert "items[9]" not in text


def_parse_case = None


def test_main_prints_report_and_writes_log(tmp_path, monkeypatch, capsys):
    import abasic.main as abasic_main
    monkeypatch.chdir(tmp_path)
    source = tmp_path / "bad.bas"
    source.write_text("DEFINT x\nx = 1 / 0\n")
    rc = abasic_main.main([str(source)])
    captured = capsys.readouterr()
    assert rc == 1
    assert "error[E2010]" in captured.err
    assert "--> " in captured.err
    assert "help:" in captured.err
    log = tmp_path / "errors.log"
    assert log.exists()
    log_text = log.read_text()
    assert "error[E2010]" in log_text
    assert "[" and "]" in log_text.splitlines()[0]  # timestamped


def test_main_reports_python_errors_without_traceback(
        tmp_path, monkeypatch, capsys):
    import abasic.main as abasic_main
    monkeypatch.chdir(tmp_path)
    source = tmp_path / "crash.bas"
    source.write_text('PRINT "hello"\n')
    monkeypatch.setattr(
        "abasic.interpreter.Interpreter.run",
        lambda self: (_ for _ in ()).throw(
            RuntimeError("WinError 32 simulated")),
    )
    rc = abasic_main.main([str(source)])
    captured = capsys.readouterr()
    assert rc == 1
    assert "error[E1999]" in captured.err
    assert "WinError 32" in captured.err
    assert "Traceback" not in captured.err
    assert "please report" in captured.err


def test_parse_error_report_has_column(tmp_path, capsys):
    import abasic.main as abasic_main
    source = tmp_path / "p.bas"
    source.write_text("DEFINT x\nx = = 3\n")
    rc = abasic_main.main([str(source)])
    captured = capsys.readouterr()
    assert rc == 1
    assert "E1100" in captured.err
    assert ":2:" in captured.err  # line:column location
    assert "^" not in captured.err
    assert "-->" in captured.err


def test_uncaught_runtime_error_exit_code(tmp_path):
    import abasic.main as abasic_main
    source = tmp_path / "bad2.bas"
    source.write_text('PRINT "a"\nDEFLIST l\nPRINT l[5]\n')
    assert abasic_main.main([str(source)]) == 1
