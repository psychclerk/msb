"""Tests for the INPUT statement (console keyboard input)."""

import io
import os
import subprocess
import sys

import pytest

from abasic import CompileError, RuntimeAbasicError, run_source


def run(code, stdin_text="", args=None):
    out = io.StringIO()
    stdin = io.StringIO(stdin_text)
    interp = run_source(code, script_path="test.bas", out=out,
                        program_args=["test.bas"] + (args or []),
                        stdin=stdin)
    return interp, out.getvalue()


def test_input_prompt_and_types():
    _, out = run("""
DEFSTR name
DEFINT age
DEFNUM score
INPUT "Name: ", name
INPUT "Age: ", age
INPUT score
PRINT "Hello " + name + " " + STR$(age) + " " + STR$(score)
""", stdin_text="Alice\n42\n3.5\n")
    assert out == "Name: Age: ? Hello Alice 42 3.5\n"


def test_input_semicolon_prompt_prints_question_mark():
    _, out = run("""
DEFSTR name
INPUT "Who"; name
PRINT name
""", stdin_text="Bob\n")
    assert out == "Who? Bob\n"


def test_input_no_prompt_prints_question_mark():
    _, out = run("""
DEFSTR word
INPUT word
PRINT word
""", stdin_text="hi\n")
    assert out == "? hi\n"


def test_input_is_case_insensitive():
    _, out = run("""
DEFSTR name
input "Name: ", name
Print name
""", stdin_text="Cara\n")
    assert out == "Name: Cara\n"


def test_input_multiple_variables_comma_separated():
    _, out = run("""
DEFINT a
DEFINT b
INPUT "two"; a, b
PRINT STR$(a + b)
""", stdin_text="3, 4\n")
    assert out == "two? 7\n"


def test_input_multiple_redo_on_bad_value():
    _, out = run("""
DEFINT a
DEFINT b
INPUT "two"; a, b
PRINT STR$(a + b)
""", stdin_text="abc, 2\n1, 2\n")
    assert out == "two? ? Redo from start\ntwo? 3\n"


def test_input_redo_on_bad_single_value():
    _, out = run("""
DEFBOOL ok
INPUT ok
PRINT ok
""", stdin_text="maybe\nTRUE\n")
    assert out == "? ? Redo from start\n? TRUE\n"


def test_input_integer_accepts_float_form():
    _, out = run("""
DEFINT n
INPUT n
PRINT n
""", stdin_text="3.0\n")
    assert out == "? 3\n"


def test_input_eof_raises_ioexception():
    with pytest.raises(RuntimeAbasicError) as excinfo:
        run("DEFINT x\nINPUT x\n", stdin_text="")
    assert excinfo.value.kind == "IOException"


def test_input_index_target():
    _, out = run("""
DEFLIST xs
xs.ADD("a")
INPUT "give", xs[0]
PRINT xs[0]
""", stdin_text="zed\n")
    assert out == "givezed\n"


def test_input_undeclared_target_is_a_compile_error():
    with pytest.raises(CompileError) as excinfo:
        run('INPUT "p", nope\n', stdin_text="1\n")
    assert "not declared" in str(excinfo.value)


def test_input_unreadable_type_is_rejected():
    with pytest.raises(RuntimeAbasicError) as excinfo:
        run("DEFDATE due\nINPUT due\n", stdin_text="1\n")
    assert "DATE" in str(excinfo.value)


def test_input_in_jit(tmp_path):
    from abasic.parser import parse
    from abasic.compiler import compile_to_python

    source = """
DEFSTR name
DEFINT a
DEFINT b
INPUT "Name: ", name
INPUT "two"; a, b
PRINT "Hello " + name + " " + STR$(a + b)
"""
    path = tmp_path / "prog.bas"
    path.write_text(source, encoding="utf-8")
    out_py = tmp_path / "prog.jit.py"
    compile_to_python(parse(source), str(path), str(out_py))
    completed = subprocess.run(
        [sys.executable, str(out_py)], input="Bob\n3, 4\n",
        capture_output=True, text=True, timeout=60,
        env={**os.environ, "PYTHONPATH": os.path.dirname(
            os.path.dirname(os.path.abspath(__file__)))})
    assert completed.returncode == 0, completed.stderr[-2000:]
    assert completed.stdout == "Name: two? Hello Bob 7\n"
