"""Compiler front-end tests: semantic analysis, dead-code elimination,
dependency analysis, AST serialization, and packaged executables."""

import io
import json
import os
import subprocess
import sys
import zipfile

import pytest

from abasic import CompileError, ParseError
from abasic.compiler import (ast_from_dict, ast_to_dict, build_executable,
                             deserialize_program, remove_dead_code,
                             required_modules, semantic_check,
                             serialize_program)
from abasic.interpreter import Interpreter
from abasic.parser import parse


def check_ok(code):
    warnings = semantic_check(parse(code))
    return warnings


def check_error(code, message_part):
    with pytest.raises(CompileError) as excinfo:
        semantic_check(parse(code))
    assert message_part in str(excinfo.value)


# ---------------------------------------------------------------- semantic

def test_undeclared_variable_detected_statically():
    check_error("x = 5\n", "variable 'x' is not declared")


def test_undeclared_in_function_body():
    check_error("""
DEFINT top
top = 1
PRINT top
FUNCTION f() AS INTEGER
    DEFINT local
    local = 2
    RETURN other
ENDFUNCTION
""", "variable 'other' is not declared")


def test_declared_program_passes():
    warnings = check_ok("""
DEFSTR userName
DEFINT age
userName = "Amit"
age = 25
PRINT userName
PRINT age
""")
    assert warnings == []


def test_unknown_function_call():
    check_error("DEFINT r\nr = mystery(1)\n", "unknown function 'mystery'")


def test_unknown_sub_call():
    check_error('doWork()\n', "unknown function 'doWork'")


def test_call_arity_too_many():
    check_error("""
FUNCTION add(a AS INTEGER, b AS INTEGER) AS INTEGER
    RETURN a + b
ENDFUNCTION
DEFINT r
r = add(1, 2, 3)
""", "expects at most 2 argument(s)")


def test_call_missing_required_argument():
    check_error("""
FUNCTION add(a AS INTEGER, b AS INTEGER) AS INTEGER
    RETURN a + b
ENDFUNCTION
DEFINT r
r = add(1)
""", "missing 1 required argument")


def test_call_bad_keyword_name():
    check_error("""
FUNCTION calc(price AS NUMBER) AS NUMBER
    RETURN price
ENDFUNCTION
DEFNUM r
r = calc(wrong = 5)
""", "has no parameter 'wrong'")


def test_call_with_default_is_complete():
    warnings = check_ok("""
FUNCTION greet(name AS STRING, message AS STRING = "Hi") AS STRING
    RETURN message + " " + name
ENDFUNCTION
PRINT greet("A")
""")
    assert warnings == []


def test_unknown_module_command():
    check_error('NOSUCH.MODULE "x"\n', "unknown module 'NOSUCH'")


def test_unknown_module_function():
    check_error("DEFSTR s\ns = NOSUCH.THING(1)\n", "unknown module 'NOSUCH'")


def test_known_module_passes():
    warnings = check_ok('DEFDICT parts\nparts = URL.PARSE("https://x.y/a")\n'
                        'PRINT parts["host"]\n')
    assert warnings == []


def test_unknown_control_type():
    check_error('WIN "w" 100 100 "T"\n'
                'WCONTROL wBogus 0 0 10 10 0 "b"\n',
                "unknown control type 'wBogus'")


def test_return_outside_callable():
    check_error("RETURN 5\n", "RETURN outside")


def test_exit_for_outside_loop():
    check_error("EXIT FOR\n", "outside a loop")


def test_duplicate_declaration():
    check_error("DEFINT x\nDEFINT x\n", "already declared")


def test_builtin_call_passes():
    warnings = check_ok("PRINT SQR(4)\nPRINT LEFT$(\"abc\", 1)\n")
    assert warnings == []


# ---------------------------------------------------------------- warnings

def test_unused_function_warning():
    warnings = check_ok("""
FUNCTION unused(a AS INTEGER) AS INTEGER
    RETURN a
ENDFUNCTION
PRINT "hi"
""")
    assert any("FUNCTION 'unused'" in w for w in warnings)


def test_used_function_no_warning():
    warnings = check_ok("""
FUNCTION used(a AS INTEGER) AS INTEGER
    RETURN a
ENDFUNCTION
PRINT used(1)
""")
    assert not any("FUNCTION 'used'" in w for w in warnings)


def test_unreachable_after_end_warning():
    warnings = check_ok("""
DEFINT x
x = 1
PRINT x
END
PRINT "never"
""")
    assert any("unreachable" in w for w in warnings)


def test_subid_handler_counts_as_used():
    warnings = check_ok("""
WIN "w" 200 200 "T"
WCONTROL wButton 0 0 10 10 0 "b"
SUBID "b" ON CLICK
    onSave()
ENDSUB
SUB onSave()
    PRINT "saved"
ENDSUB
""")
    assert not any("SUB 'onSave'" in w for w in warnings)


# ---------------------------------------------------------------- DCE

def test_dead_code_removal():
    program = parse("""
FUNCTION unused() AS INTEGER
    RETURN 0
ENDFUNCTION

FUNCTION used() AS INTEGER
    RETURN 42
ENDFUNCTION

DEFINT r
r = used()
PRINT r
""")
    removed = remove_dead_code(program)
    assert removed == ["FUNCTION unused"]
    names = [type(s).__name__ for s in program.body]
    assert "FunctionDecl" in names  # 'used' survives


def test_dead_code_keeps_event_handlers():
    program = parse("""
WIN "w" 200 200 "T"
WCONTROL wButton 0 0 10 10 0 "b"
SUBID "b" ON CLICK
    PRINT "clicked"
ENDSUB
WAIT
""")
    removed = remove_dead_code(program)
    assert removed == []


# ---------------------------------------------------------------- deps

def test_required_modules_detection():
    program = parse("""
DEFSTR payload
payload = JSON.STRINGIFY(1)
DEFDB db
db = DB.OPEN("x.db")
FILE.WRITE("f.txt", CSV.READ("c.csv").COUNT)
HTTP.GET("https://example.com")
""")
    assert required_modules(program) == ["CSV", "DB", "FILE", "HTTP", "JSON"]


def test_no_modules():
    program = parse("DEFINT x\nx = 1\nPRINT x\n")
    assert required_modules(program) == []


# ---------------------------------------------------------------- AST io

def test_ast_round_trip_preserves_semantics():
    source = """
FUNCTION twice(x AS INTEGER) AS INTEGER
    RETURN x * 2
ENDFUNCTION
DEFINT v
v = twice(21)
PRINT v
"""
    program = parse(source)
    clone = deserialize_program(serialize_program(program))
    out_original = io.StringIO()
    out_clone = io.StringIO()
    Interpreter(program, program_args=["p.bas"], out=out_original).run()
    Interpreter(clone, program_args=["p.bas"], out=out_clone).run()
    assert out_original.getvalue() == out_clone.getvalue() == "42\n"


def test_ast_round_trip_all_statement_kinds():
    source = open(os.path.join(os.path.dirname(__file__), "..",
                               "examples", "hello.bas"),
                  encoding="utf-8").read()
    program = parse(source)
    clone = deserialize_program(serialize_program(program))
    out = io.StringIO()
    Interpreter(clone, program_args=["p.bas"], out=out).run()
    assert "done." in out.getvalue()


# ---------------------------------------------------------------- packaging

PACK_PROGRAM = """
FUNCTION unusedHelper() AS INTEGER
    RETURN 0
ENDFUNCTION

DEFSTR who
IF KWARGS.COUNT > 0 THEN
    who = KWARGS[0]
ELSE
    who = "world"
ENDIF
PRINT "hello " + who
DEFNUM piValue
piValue = MATH.PI
PRINT piValue > 3
"""


def test_build_release_runs_standalone(tmp_path):
    source = tmp_path / "app.bas"
    source.write_text(PACK_PROGRAM)
    output = tmp_path / "app.pyz"
    result = build_executable(str(source), str(output), mode="release",
                              quiet=True)
    assert result["dead_code_removed"] == ["FUNCTION unusedHelper"]
    assert result["modules"] == ["KWARGS", "MATH"]
    completed = subprocess.run([sys.executable, str(output)],
                               capture_output=True, text=True, timeout=60)
    assert completed.returncode == 0, completed.stderr
    assert "hello world" in completed.stdout
    assert "TRUE" in completed.stdout


def test_build_release_passes_kwargs(tmp_path):
    source = tmp_path / "app.bas"
    source.write_text(PACK_PROGRAM)
    output = tmp_path / "app.pyz"
    build_executable(str(source), str(output), mode="release", quiet=True)
    completed = subprocess.run(
        [sys.executable, str(output), "packaged"], capture_output=True,
        text=True, timeout=60)
    assert "hello packaged" in completed.stdout


def test_release_build_restricts_modules(tmp_path):
    source = tmp_path / "app.bas"
    source.write_text(PACK_PROGRAM)
    output = tmp_path / "app.pyz"
    build_executable(str(source), str(output), mode="release", quiet=True)
    with zipfile.ZipFile(output) as archive:
        manifest = json.loads(archive.read("manifest.json"))
    assert manifest["mode"] == "release"
    assert manifest["modules"] == ["KWARGS", "MATH"]


def test_debug_build_embeds_source(tmp_path):
    source = tmp_path / "app.bas"
    source.write_text(PACK_PROGRAM)
    output = tmp_path / "appd.pyz"
    result = build_executable(str(source), str(output), mode="debug",
                              quiet=True)
    assert result["dead_code_removed"] == []
    with zipfile.ZipFile(output) as archive:
        names = archive.namelist()
    assert any(name.endswith("program.bas") for name in names)
    completed = subprocess.run([sys.executable, str(output)],
                               capture_output=True, text=True, timeout=60)
    assert "hello world" in completed.stdout


def test_build_reports_semantic_errors(tmp_path):
    source = tmp_path / "bad.bas"
    source.write_text("x = 5\n")
    output = tmp_path / "bad.pyz"
    with pytest.raises(CompileError):
        build_executable(str(source), str(output), mode="release",
                         quiet=True)


def _display_available():
    import os
    if not os.environ.get("DISPLAY"):
        try:
            import wx
            app = wx.App(False)
            frame = wx.Frame(None)
            frame.Show()
            wx.Yield()
            frame.Destroy()
            wx.Yield()
            return True
        except (SystemExit, Exception):
            return False
    return True


@pytest.mark.skipif(not _display_available(), reason="no wx display")
def test_build_gui_program(tmp_path):
    source = tmp_path / "guiapp.bas"
    source.write_text("""
WIN "mainWindow" 200 200 "Packaged"
DEFBOOL closed
closed = FALSE
SUBID "mainWindow" ON CLOSE
    closed = TRUE
ENDSUB
PRINT "gui packaged ok"
""")
    output = tmp_path / "guiapp.pyz"
    result = build_executable(str(source), str(output), mode="release",
                              quiet=True)
    assert result["modules"] == []
    completed = subprocess.run([sys.executable, str(output)],
                               capture_output=True, text=True, timeout=60)
    assert "gui packaged ok" in completed.stdout


# ---------------------------------------------------------------- CLI

def test_cli_check_reports_warnings(tmp_path, capsys):
    from abasic.main import main
    source = tmp_path / "w.bas"
    source.write_text("""
FUNCTION orphan() AS INTEGER
    RETURN 1
ENDFUNCTION
PRINT "x"
""")
    assert main(["--check", str(source)]) == 0
    assert "FUNCTION 'orphan'" in capsys.readouterr().out


def test_cli_check_fails_on_error(tmp_path, capsys):
    from abasic.main import main
    source = tmp_path / "e.bas"
    source.write_text("y = 1\n")
    assert main(["--check", str(source)]) == 1


def test_cli_deps(tmp_path, capsys):
    from abasic.main import main
    source = tmp_path / "d.bas"
    source.write_text('DEFSTR s\ns = JSON.STRINGIFY(1)\nPRINT s\n')
    assert main(["--deps", str(source)]) == 0
    assert "JSON" in capsys.readouterr().out
