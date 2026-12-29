"""Tests for `abasic --jit`: AST -> Python source compilation.

Each program is compiled with compile_to_python, executed as a
subprocess, and its output compared against the tree-walking
interpreter running the same program.
"""

import os
import subprocess
import sys

from abasic.parser import parse

from abasic.compiler import compile_to_python

wx = None
try:
    import wx as wx  # noqa: F401
    _WX = True
except Exception:
    _WX = False

import pytest


def run_tree_walker(source, tmp_path):
    from abasic.interpreter import Interpreter
    program = parse(source)
    path = tmp_path / "prog.bas"
    path.write_text(source, encoding="utf-8")
    interp = Interpreter(program, script_path=str(path),
                         program_args=[str(path)])
    import io
    buffer = io.StringIO()
    interp.out = buffer
    try:
        interp.run()
    except Exception:
        pass
    return buffer.getvalue()


def run_jit(source, tmp_path):
    path = tmp_path / "prog.bas"
    path.write_text(source, encoding="utf-8")
    out = tmp_path / "prog.jit.py"
    compile_to_python(parse(source), str(path), str(out))
    completed = subprocess.run(
        [sys.executable, str(out)], capture_output=True, text=True,
        timeout=60, env={**os.environ,
                         "PYTHONPATH": os.path.dirname(
                             os.path.dirname(os.path.abspath(
                                 __import__("abasic.__init__", fromlist=["x"]).__file__)))})
    assert completed.returncode == 0, completed.stderr[-2000:]
    return completed.stdout


PROGRAMS = {
    "functions-recursion-loops": """
DEFINT i

FUNCTION fib(n AS INTEGER) AS INTEGER
    IF n < 2 THEN
        RETURN n
    ENDIF
    RETURN fib(n - 1) + fib(n - 2)
ENDFUNCTION

FUNCTION sumTo(n AS INTEGER) AS INTEGER
    DEFINT acc, j
    acc = 0
    FOR j = 1 TO n
        acc = acc + j
    NEXT
    RETURN acc
ENDFUNCTION

DEFINT total
total = 0
FOR i = 10 TO 1 STEP -5
    total = total + i
NEXT
PRINT total
DEFINT skipped
skipped = 0
FOR i = 1 TO 10
    IF i MOD 2 = 0 THEN
        CONTINUE FOR
    ENDIF
    IF i > 7 THEN
        EXIT FOR
    ENDIF
    skipped = skipped + i
NEXT
PRINT skipped
PRINT fib(10)
PRINT sumTo(100)
""",
    "lists-dicts-strings": """
DEFLIST items
items.ADD("alpha")
items.ADD("beta")
DEFDICT ages
ages["ann"] = 31
PRINT items[1]
PRINT ages["ann"]
PRINT JOIN$(items, ",")
DEFSTR s
s = LEFT$("hello", 2) + MID$("hello", 2, 3)
PRINT s
DEFSTR who
who = "jit"
PRINT "hello ${who}, ${1 + 2}"
DEFSTR query
query = \"\"\"SELECT *
FROM t\"\"\"
PRINT query
PRINT UPPER$("abc") + " " + STR$(LEN2(3))

FUNCTION LEN2(x AS INTEGER) AS INTEGER
    RETURN x * 2
ENDFUNCTION
""",
    "classes-modules": """
CLASS Animal
    DEFSTR name
    DEFINT legs
    CONST SPECIES = "generic"

    SUB init(nm, legs)
        ME.name = nm
        ME.legs = legs
    ENDSUB

    FUNCTION describe() AS STRING
        RETURN ME.name + "/" + STR$(ME.legs)
    ENDFUNCTION
ENDCLASS

CLASS Dog EXTENDS Animal
    CONST SPECIES = "canine"

    FUNCTION describe() AS STRING
        RETURN "Dog:" + Animal.describe(ME)
    ENDFUNCTION
ENDCLASS

MODULE Geometry
    CONST TAU = 6.283185

    FUNCTION circ(r AS NUMBER) AS NUMBER
        RETURN TAU * r
    ENDFUNCTION

    SUB reset()
        PRINT "reset"
    ENDSUB
ENDMODULE

DEFOBJ pet
pet = NEW Dog("Rex", 4)
PRINT pet.describe()
PRINT pet.SPECIES
PRINT TYPEOF(pet)
PRINT Geometry.circ(1)
GEOMETRY.RESET()
""",
    "try-finally-err": """
DEFSTR s
TRY
    s = MID$("abc", 10, 2)
CATCH IndexException AS info
    PRINT "caught: " + info
FINALLY
    PRINT "done"
ENDTRY

DEFNUM guarded
TRY
    guarded = 1 / 0
CATCH DivisionByZeroException
    PRINT ERR.TYPE
    PRINT ERR.MESSAGE
    PRINT ERR.LINE > 0
FINALLY
    PRINT "finally ran"
ENDTRY

DEFLIST box
box.ADD("x")
TRY
    PRINT box[5]
CATCH Exception
    PRINT "any"
ENDTRY
""",
    "while-do-globals": """
DEFINT acc
acc = 0
DEFINT n
n = 0
WHILE n < 4
    n = n + 1
    IF n = 2 THEN
        CONTINUE WHILE
    ENDIF
    acc = acc + n
ENDWHILE
PRINT acc
DO
    acc = acc + 10
UNTIL acc > 25
PRINT acc
DEFSTR stamp
bump()
PRINT stamp

SUB bump()
    stamp = "bumped"
ENDSUB
""",
}


@pytest.mark.parametrize("name", sorted(PROGRAMS))
def test_jit_output_matches_tree_walker(name, tmp_path):
    source = PROGRAMS[name]
    tree = run_tree_walker(source, tmp_path)
    jitted = run_jit(source, tmp_path)
    assert jitted == tree, f"JIT output differs:\\n--- jit\\n{jitted}\\n--- tree\\n{tree}"


def test_jit_writes_reusable_python_file(tmp_path):
    source = PROGRAMS["functions-recursion-loops"]
    path = tmp_path / "prog.bas"
    path.write_text(source, encoding="utf-8")
    out = tmp_path / "prog.jit.py"
    result = compile_to_python(parse(source), str(path), str(out))
    assert result == str(out)
    text = out.read_text(encoding="utf-8")
    assert "def fib(" in text
    assert "import sys" in text
    compiled = compile(text, str(out), "exec")
    assert compiled is not None


@pytest.mark.skipif(not _WX, reason="wx display not available")
def test_jit_gui_smoke(tmp_path):
    source = """
WIN "w1" 320 200 "JIT GUI"
WCONTROL wStatic 20 20 200 30 "lbl" 0
SETTEXT "lbl", "ready"
SUBAPP ON START
    APP.EXIT
ENDSUB
WAIT
PRINT "exited cleanly"
"""
    jitted = run_jit(source, tmp_path)
    assert "exited cleanly" in jitted


def test_jit_task_await(tmp_path):
    source = """
DEFINT r
FUNCTION work(n AS INTEGER) AS INTEGER
    DEFINT i
    FOR i = 1 TO n
        TASK.YIELD
    NEXT
    RETURN n * 2
ENDFUNCTION
SUBID "t1" ON DONE
    PRINT "event: " + STR$(EVENT.VALUE)
ENDSUB
TASK.RUN "t1", "work", 21
r = AWAIT("t1")
PRINT "await: " + STR$(r)
END
"""
    jitted = run_jit(source, tmp_path)
    walked = run_tree_walker(source, tmp_path)
    assert "event: 42" in jitted
    assert "await: 42" in jitted
    assert jitted == walked
