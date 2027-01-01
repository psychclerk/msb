"""Comprehensive end-to-end tests for the ABasic implementation.

One test area per spec section: the core language (lexer, parser,
declarations, operators, statements, callables, collections, exceptions),
every standard-library module, the IMPORT bridge to Python, the compiler
checks, the CLI, and the wxPython GUI backend.

Console tests run everywhere; GUI tests need a display and are skipped
automatically under headless sandboxes (run pytest under xvfb-run).
"""

import io
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from abasic import (CompileError, ParseError, RuntimeAbasicError, parse,
                    run_source)
from abasic.compiler import remove_dead_code, required_modules, semantic_check
from abasic.parser import parse as parse_source


def run(code, args=None, tmp_path=None, script_name="test.bas"):
    out = io.StringIO()
    if tmp_path is not None:
        script_path = str(tmp_path / script_name)
    else:
        script_path = "test.bas"
    interp = run_source(code, script_path=script_path, out=out,
                        program_args=[script_path] + (args or []))
    return interp, out.getvalue()


def run_error(code, args=None):
    """Run and return the RuntimeAbasicError (kind, message)."""
    try:
        run(code, args=args)
    except RuntimeAbasicError as exc:
        return exc.kind, exc.message
    raise AssertionError("expected a runtime error, program succeeded")


def check(code):
    """Semantic-check a program; returns warnings, raises CompileError."""
    program = parse(code)
    return semantic_check(program)


# ---------------------------------------------------------------------------
# 1. Lexer, parser, naming
# ---------------------------------------------------------------------------

def test_keywords_case_insensitive():
    _, out = run("DEFINT x\nx = 5\nif x = 5 Then\nPRINT \"y\"\nEndIf\n")
    assert out == "y\n"


def test_identifiers_case_sensitive():
    _, out = run("DEFINT total\nDEFINT Total\ntotal = 1\nTotal = 2\n"
                 "PRINT total + Total\n")
    assert out == "3\n"


def test_comments_single_quote():
    _, out = run("' whole line\nDEFINT x  ' trailing\nx = 1\nPRINT x\n")
    assert out == "1\n"


def test_string_escapes():
    _, out = run('PRINT "a\\tb\\n" + "q\\"r"\n')
    assert out == "a\tb\nq\"r\n"


def test_multiple_statements_on_one_line():
    _, out = run("DEFINT a, b, total\na = 10; b = 20; total = a + b\n"
                 "PRINT total\n")
    assert out == "30\n"


def test_parse_error_has_position():
    with pytest.raises(ParseError) as excinfo:
        parse("DEFINT x\nx = = 3\n")
    assert excinfo.value.line is not None


# ---------------------------------------------------------------------------
# 2. Declarations, defaults, constants
# ---------------------------------------------------------------------------

def test_all_def_types_and_defaults():
    _, out = run("""
DEFINT i
DEFNUM n
DEFSTR s
DEFBOOL b
DEFLIST l
DEFDICT d
DEFBYTES by
DEFFILE f
DEFDB db
PRINT i
PRINT n
PRINT "[" + s + "]"
PRINT b
PRINT l.COUNT
PRINT d.COUNT
PRINT ISNULL(f)
PRINT ISNULL(db)
PRINT TYPEOF(by)
""")
    assert out == "0\n0.0\n[]\nFALSE\n0\n0\nTRUE\nTRUE\nBYTES\n"


def test_declaration_groups():
    _, out = run("DEFINT a, b, c\na = 1; b = 2; c = 3\nPRINT a + b + c\n")
    assert out == "6\n"


def test_double_declaration_rejected():
    with pytest.raises(CompileError, match="already declared"):
        run("DEFINT x\nDEFSTR x\n")


def test_undeclared_variable_rejected():
    with pytest.raises(CompileError, match="not declared"):
        run("x = 5\n")


def test_constants_and_reassignment_error():
    _, out = run("CONST PI2 = 3.14\nCONST APPNAME = \"A\"\nPRINT APPNAME\n")
    assert out == "A\n"
    with pytest.raises(CompileError, match="cannot be reassigned"):
        run("CONST APPNAME = \"A\"\nAPPNAME = \"B\"\n")


# ---------------------------------------------------------------------------
# 3. Operators
# ---------------------------------------------------------------------------

def test_arithmetic_operators():
    _, out = run("""
DEFNUM r
r = 7 + 2
PRINT r
r = 7 - 2
PRINT r
r = 7 * 2
PRINT r
r = 7 / 2
PRINT r
r = 7 MOD 2
PRINT r
r = 2 ^ 10
PRINT r
""")
    assert out == "9.0\n5.0\n14.0\n3.5\n1.0\n1024.0\n"


def test_division_by_zero_raises():
    kind, message = run_error("DEFNUM r\nr = 1 / 0\n")
    assert kind == "DivisionByZeroException"


def test_comparison_operators():
    _, out = run("""
DEFBOOL b
b = 1 = 1
PRINT b
b = 1 <> 2
PRINT b
b = 2 > 1
PRINT b
b = 1 < 2
PRINT b
b = 2 >= 2
PRINT b
b = 2 <= 1
PRINT b
""")
    assert out == "TRUE\nTRUE\nTRUE\nTRUE\nTRUE\nFALSE\n"


def test_logical_operators_and_precedence():
    _, out = run("""
PRINT TRUE AND TRUE
PRINT TRUE AND FALSE
PRINT TRUE OR FALSE
PRINT FALSE OR FALSE
PRINT NOT FALSE
PRINT 1 + 2 * 3
PRINT (1 + 2) * 3
PRINT -2 ^ 2
""")
    assert out == "TRUE\nFALSE\nTRUE\nFALSE\nTRUE\n7\n9\n-4\n"


def test_string_concatenation():
    _, out = run('DEFSTR a, b\na = "Hello"\nb = a + " " + "World"\nPRINT b\n')
    assert out == "Hello World\n"


def test_string_number_concatenation_via_str():
    _, out = run('DEFINT age\nage = 25\nPRINT "User: Amit, age: " + STR$(age)\n')
    assert out == "User: Amit, age: 25\n"


# ---------------------------------------------------------------------------
# 4. Statements: conditions and loops
# ---------------------------------------------------------------------------

def test_if_elseif_else():
    _, out = run("""
DEFINT age
age = 25
IF age >= 18 THEN
    PRINT "Adult"
ELSEIF age >= 13 THEN
    PRINT "Teenager"
ELSE
    PRINT "Child"
ENDIF
age = 15
IF age >= 18 THEN
    PRINT "Adult"
ELSEIF age >= 13 THEN
    PRINT "Teenager"
ELSE
    PRINT "Child"
ENDIF
age = 8
IF age >= 18 THEN
    PRINT "Adult"
ELSEIF age >= 13 THEN
    PRINT "Teenager"
ELSE
    PRINT "Child"
ENDIF
""")
    assert out == "Adult\nTeenager\nChild\n"


def test_single_line_if_then_else():
    _, out = run("DEFINT x\nx = 5\nIF x = 5 THEN PRINT \"five\" ELSE "
                 "PRINT \"other\"\nIF x = 4 THEN PRINT \"four\" ELSE "
                 "PRINT \"other\"\n")
    assert out == "five\nother\n"


def test_for_loop_up_down_step():
    _, out = run("""
DEFINT i
FOR i = 1 TO 3
    PRINT i
NEXT
FOR i = 3 TO 1 STEP -1
    PRINT i
NEXT
FOR i = 0 TO 10 STEP 5
    PRINT i
NEXT
""")
    assert out == "1\n2\n3\n3\n2\n1\n0\n5\n10\n"


def test_while_loop():
    _, out = run("""
DEFINT count
count = 0
WHILE count < 3
    count = count + 1
ENDWHILE
PRINT count
""")
    assert out == "3\n"


def test_do_until_loop():
    _, out = run("""
DEFINT count
count = 0
DO
    count = count + 1
UNTIL count = 4
PRINT count
""")
    assert out == "4\n"


def test_exit_and_continue_all_loops():
    _, out = run("""
DEFINT i, total
total = 0
FOR i = 1 TO 10
    IF i = 4 THEN
        EXIT FOR
    ENDIF
    IF i MOD 2 = 1 THEN
        CONTINUE FOR
    ENDIF
    total = total + i
NEXT
PRINT total

DEFINT n
n = 0
WHILE TRUE
    n = n + 1
    IF n >= 3 THEN
        EXIT WHILE
    ENDIF
ENDWHILE
PRINT n

DEFINT m
m = 0
DO
    m = m + 1
    IF m MOD 2 = 0 THEN
        CONTINUE DO
    ENDIF
    IF m > 8 THEN
        EXIT DO
    ENDIF
UNTIL FALSE
PRINT m
""")
    assert out == "2\n3\n9\n"


# ---------------------------------------------------------------------------
# 5. FUNCTION and SUB
# ---------------------------------------------------------------------------

def test_function_return_and_call():
    _, out = run("""
FUNCTION addNumbers(a AS INTEGER, b AS INTEGER) AS INTEGER
    RETURN a + b
ENDFUNCTION
DEFINT result
result = addNumbers(10, 20)
PRINT result
""")
    assert out == "30\n"


def test_sub_without_return():
    _, out = run("""
SUB showMessage(message AS STRING)
    PRINT message
ENDSUB
showMessage("Hello")
showMessage("World")
""")
    assert out == "Hello\nWorld\n"


def test_default_arguments():
    _, out = run("""
FUNCTION greet(name AS STRING, message AS STRING = "Hello") AS STRING
    RETURN message + " " + name
ENDFUNCTION
PRINT greet("Amit")
PRINT greet("Amit", "Hi")
""")
    assert out == "Hello Amit\nHi Amit\n"


def test_keyword_arguments():
    _, out = run("""
FUNCTION calculate(price AS INTEGER, tax AS INTEGER) AS NUMBER
    RETURN price + price * tax / 100
ENDFUNCTION
DEFNUM result
result = calculate(price = 100, tax = 5)
PRINT result
result = calculate(100, 5)
PRINT result
""")
    assert out == "105.0\n105.0\n"


def test_recursion():
    _, out = run("""
FUNCTION fact(n AS INTEGER) AS INTEGER
    IF n <= 1 THEN
        RETURN 1
    ENDIF
    RETURN n * fact(n - 1)
ENDFUNCTION
PRINT fact(6)
""")
    assert out == "720\n"


def test_primitives_by_value_lists_by_reference():
    _, out = run("""
SUB mutate(x AS INTEGER, listParam AS LIST)
    x = 99
    listParam.ADD("changed")
ENDSUB
DEFINT x
DEFLIST items
x = 1
mutate(x, items)
PRINT x
PRINT items[0]
""")
    assert out == "1\nchanged\n"


def test_arity_errors():
    with pytest.raises(CompileError, match="expects at most"):
        check("FUNCTION f(a AS INTEGER) AS INTEGER\nRETURN a\n"
              "ENDFUNCTION\nDEFINT r\nr = f(1, 2)\n")
    with pytest.raises(CompileError, match="missing"):
        check("FUNCTION f(a AS INTEGER) AS INTEGER\nRETURN a\n"
              "ENDFUNCTION\nDEFINT r\nr = f()\n")


# ---------------------------------------------------------------------------
# 6. Lists
# ---------------------------------------------------------------------------

def test_list_methods():
    _, out = run("""
DEFLIST colors
colors.ADD("Red")
colors.ADD("Green")
colors.ADD("Blue")
PRINT colors[0]
PRINT colors.COUNT
colors.INSERT(1, "Yellow")
PRINT colors[1]
colors[0] = "Crimson"
PRINT colors[0]
PRINT colors.INDEX("Blue")
colors.REMOVE(2)
PRINT colors.COUNT
colors.CLEAR()
PRINT colors.COUNT
""")
    assert out == "Red\n3\nYellow\nCrimson\n3\n3\n0\n"


def test_list_index_out_of_range():
    kind, _ = run_error("DEFLIST l\nPRINT l[3]\n")
    assert kind == "IndexException"


def test_list_literal():
    _, out = run("DEFLIST l\nl = [10, 20, 30]\nPRINT l[1]\n"
                 "PRINT l.COUNT\n")
    assert out == "20\n3\n"


# ---------------------------------------------------------------------------
# 7. Dictionaries
# ---------------------------------------------------------------------------

def test_dict_methods():
    _, out = run("""
DEFDICT user
user["name"] = "Amit"
user["age"] = 25
PRINT user["name"]
PRINT user.COUNT
user.ADD("city", "Pune")
PRINT user.COUNT
PRINT user.CONTAINS("city")
DEFSTR keys
keys = JOIN$(user.KEYS(), ",")
PRINT keys
user.REMOVE("age")
PRINT user.COUNT
user.CLEAR()
PRINT user.COUNT
""")
    assert out == "Amit\n2\n3\nTRUE\nname,age,city\n2\n0\n"


def test_dict_literal_and_unique_keys():
    _, out = run('DEFDICT d\nd = {"name": "Amit"}\nPRINT d["name"]\n')
    assert out == "Amit\n"
    kind, _ = run_error('DEFDICT d\nd.ADD("k", 1)\nd.ADD("k", 2)\n')
    assert kind == "KeyException"


def test_dict_literal():
    _, out = run('DEFDICT d\nd = {"name": "Amit", "age": 25}\n'
                 'PRINT d["age"]\n')
    assert out == "25\n"


# ---------------------------------------------------------------------------
# 8. Exceptions
# ---------------------------------------------------------------------------

def test_try_catch_typed():
    _, out = run("""
TRY
    DEFNUM r
    r = 1 / 0
CATCH FileNotFoundException
    PRINT "file"
CATCH DivisionByZeroException
    PRINT "caught: division by zero"
CATCH Exception
    PRINT "unexpected"
ENDTRY
""")
    assert out == "caught: division by zero\n"


def test_try_catch_fallback_and_finally():
    _, out = run("""
DEFSTR result
TRY
    result = "try"
CATCH Exception
    result = "catch"
FINALLY
    PRINT result
    PRINT "FINALLY always runs"
ENDTRY
""")
    assert out == "try\nFINALLY always runs\n"


def test_finally_runs_on_error():
    _, out = run("""
TRY
    DEFNUM r
    r = 1 / 0
CATCH DivisionByZeroException
    PRINT "handled"
FINALLY
    PRINT "cleanup"
ENDTRY
""")
    assert out == "handled\ncleanup\n"


def test_catch_finally_order_with_return():
    _, out = run("""
FUNCTION f() AS INTEGER
    TRY
        RETURN 1
    FINALLY
        PRINT "cleanup"
    ENDTRY
    RETURN 2
ENDFUNCTION
PRINT f()
""")
    assert out == "cleanup\n1\n"


def test_uncaught_error_propagates_line():
    try:
        run("DEFINT x\nx = 1 / 0\n")
    except RuntimeAbasicError as exc:
        assert exc.kind == "DivisionByZeroException"
        assert exc.line == 2
    else:
        raise AssertionError("expected error")


# ---------------------------------------------------------------------------
# 9. ENV module
# ---------------------------------------------------------------------------

def test_env_properties():
    _, out = run("""
PRINT ENV.OS <> ""
PRINT ENV.ARCH <> ""
PRINT ENV.TEMP <> ""
PRINT ENV.HOME <> ""
PRINT ENV.CWD <> ""
""")
    assert out == "TRUE\nTRUE\nTRUE\nTRUE\nTRUE\n"


# ---------------------------------------------------------------------------
# 10. ARGS and KWARGS
# ---------------------------------------------------------------------------

def test_kwargs_and_args():
    interp, out = run('PRINT KWARGS.COUNT\nPRINT KWARGS[0]\n'
                      'PRINT KWARGS.GET(1)\nPRINT ARGS.SCRIPT\n',
                      args=["one", "two"])
    assert out == "2\none\ntwo\ntest.bas\n"
    kind, _ = run_error('PRINT KWARGS[7]\n')
    assert kind == "IndexException"


# ---------------------------------------------------------------------------
# 11. FILE module and file handles
# ---------------------------------------------------------------------------

def test_file_write_read_lines(tmp_path):
    _, out = run(f"""
FILE.WRITE("{tmp_path.as_posix()}/data.txt", "Hello world")
PRINT FILE.READ("{tmp_path.as_posix()}/data.txt")
PRINT FILE.EXISTS("{tmp_path.as_posix()}/data.txt")
PRINT FILE.SIZE("{tmp_path.as_posix()}/data.txt")
PRINT FILE.NAME("{tmp_path.as_posix()}/data.txt")
PRINT FILE.EXTENSION("{tmp_path.as_posix()}/data.txt")
FILE.COPY("{tmp_path.as_posix()}/data.txt", "{tmp_path.as_posix()}/copy.txt")
FILE.MOVE("{tmp_path.as_posix()}/copy.txt", "{tmp_path.as_posix()}/moved.txt")
PRINT FILE.EXISTS("{tmp_path.as_posix()}/moved.txt")
FILE.DELETE("{tmp_path.as_posix()}/moved.txt")
PRINT FILE.EXISTS("{tmp_path.as_posix()}/moved.txt")
""", tmp_path=tmp_path)
    assert out == "Hello world\nTRUE\n11\ndata.txt\ntxt\nTRUE\nFALSE\n"


def test_file_handle_readline_writeline(tmp_path):
    _, out = run(f"""
DEFFILE dataFile
OPENFILE dataFile, "{tmp_path.as_posix()}/h.txt", "WRITE"
dataFile.WRITELINE("first")
dataFile.WRITELINE("second")
CLOSEFILE dataFile
OPENFILE dataFile, "{tmp_path.as_posix()}/h.txt", "READ"
PRINT dataFile.READLINE()
PRINT dataFile.READLINE()
CLOSEFILE dataFile
""", tmp_path=tmp_path)
    assert out == "first\nsecond\n"


def test_binary_files(tmp_path):
    _, out = run(f"""
DEFBYTES imageData
imageData = CONVERT("binary", "BYTES")
FILE.WRITEBYTES("{tmp_path.as_posix()}/img.bin", imageData)
DEFBYTES roundTrip
roundTrip = FILE.READBYTES("{tmp_path.as_posix()}/img.bin")
PRINT FILE.SIZE("{tmp_path.as_posix()}/img.bin")
PRINT CONVERT(roundTrip, "STRING") = "binary"
""", tmp_path=tmp_path)
    assert out == "6\nTRUE\n"


def test_file_not_found_exception():
    kind, _ = run_error('PRINT FILE.READ("/no/such/file.anywhere")\n')
    assert kind == "FileNotFoundException"


def test_file_lines(tmp_path):
    _, out = run(f"""
FILE.WRITE("{tmp_path.as_posix()}/l.txt", "a\\nb\\nc")
DEFLIST rows
rows = FILE.LINES("{tmp_path.as_posix()}/l.txt")
PRINT rows.COUNT
PRINT rows[1]
""", tmp_path=tmp_path)
    assert out == "3\nb\n"


# ---------------------------------------------------------------------------
# 12. DIR module
# ---------------------------------------------------------------------------

def test_dir_operations(tmp_path):
    _, out = run(f"""
DIR.CREATE("{tmp_path.as_posix()}/sub")
PRINT DIR.EXISTS("{tmp_path.as_posix()}/sub")
FILE.WRITE("{tmp_path.as_posix()}/sub/a.txt", "1")
FILE.WRITE("{tmp_path.as_posix()}/sub/b.txt", "2")
DEFLIST names
names = DIR.LIST("{tmp_path.as_posix()}/sub")
PRINT names.COUNT
PRINT names[0]
PRINT DIR.CURRENT() <> ""
DIR.DELETE("{tmp_path.as_posix()}/sub")
PRINT DIR.EXISTS("{tmp_path.as_posix()}/sub")
""", tmp_path=tmp_path)
    assert out == "TRUE\n2\na.txt\nTRUE\nFALSE\n"


# ---------------------------------------------------------------------------
# 13. DATE, TIME, TIMER
# ---------------------------------------------------------------------------

def test_date_and_time_types():
    _, out = run("""
DEFDATE d
DEFTIME t
DEFDATETIME dt
d = DATE(2026, 12, 26)
t = TIME(10, 30, 0)
dt = NOW()
PRINT d = DATE(2026, 12, 26)
PRINT t = TIME(10, 30, 0)
PRINT TYPEOF(d)
PRINT TYPEOF(t)
PRINT TYPEOF(dt)
""")
    assert out == "TRUE\nTRUE\nDATE\nTIME\nDATETIME\n"


def test_date_module_helpers():
    _, out = run("""
DEFDATE d
d = DATE.MAKE(2026, 1, 15)
PRINT DATE.FORMAT(d, "%Y-%m-%d")
DEFDATE later
later = DATEADD("day", 1, d)
PRINT later = DATE(2026, 1, 16)
PRINT DATEDIFF("day", DATE(2026, 2, 15), d)
PRINT ISNULL(DATE.TODAY) = FALSE
""")
    assert out == "2026-01-15\nTRUE\n31\nTRUE\n"


def test_time_module_and_timer():
    _, out = run("""
PRINT TIME.NOW <> NULL
PRINT TIMER.MILLIS >= 0
DEFNUM s
s = TIMER.SECONDS
PRINT s >= 0
""")
    assert out == "TRUE\nTRUE\nTRUE\n"


# ---------------------------------------------------------------------------
# 14. MATH and STRING modules
# ---------------------------------------------------------------------------

def test_math_module():
    _, out = run("""
PRINT MATH.SQR(16)
PRINT MATH.PI > 3.14
PRINT MATH.FLOOR(2.7)
PRINT MATH.CEIL(2.1)
PRINT MATH.POW(2, 8)
PRINT MATH.ATAN2(1, 1) > 0
PRINT MATH.HYPOT(3, 4)
PRINT MATH.DEG(3.14159265358979) > 179
PRINT MATH.RAD(180) > 3.14
""")
    assert out == "4.0\nTRUE\n2\n3\n256.0\nTRUE\n5.0\nTRUE\nTRUE\n"


def test_string_module():
    _, out = run("""
PRINT STRING.REPEAT("ab", 3)
PRINT STRING.REVERSE("abc")
PRINT STRING.FORMAT("Name: {0}, age: {1}", "Amit", 25)
PRINT STRING.UPPER("aBc")
PRINT STRING.TONUMBER("42") + 1
""")
    assert out == "ababab\ncba\nName: Amit, age: 25\nABC\n43\n"


# ---------------------------------------------------------------------------
# 15. Built-in functions
# ---------------------------------------------------------------------------

def test_builtin_math_functions():
    _, out = run("""
PRINT ABS(-5)
PRINT SGN(-3)
PRINT SGN(3)
PRINT INT(2.9)
PRINT SQR(9)
PRINT MIN(3, 7)
PRINT MAX(3, 7)
PRINT SIN(0)
PRINT COS(0)
PRINT TAN(0) = 0
PRINT EXP(0)
PRINT LN(1)
PRINT LOG(1)
PRINT RND() >= 0
""")
    assert out == "5\n-1\n1\n2\n3.0\n3\n7\n0.0\n1.0\nTRUE\n1.0\n0.0\n0.0\nTRUE\n"


def test_builtin_string_functions():
    _, out = run("""
PRINT STRLEN("Hello")
PRINT LEFT$("Hello", 2)
PRINT RIGHT$("Hello", 2)
PRINT MID$("Hello", 1, 3)
PRINT INSTR("Hello", "ll")
PRINT INSTR("Hello", "zz")
PRINT CHR$(65)
PRINT STR$(42)
PRINT VAL("3.5") + 1
PRINT TRIM$("  x  ")
PRINT UPPER$("aBc")
PRINT LOWER$("aBc")
PRINT REPLACE$("aXa", "X", "Y")
DEFLIST parts
parts = SPLIT$("a,b,c", ",")
PRINT parts.COUNT
PRINT JOIN$(parts, "-")
""")
    assert out == "5\nHe\nlo\nell\n2\n-1\nA\n42\n4.5\nx\nABC\nabc\naYa\n3\na-b-c\n"


def test_builtin_conversion_functions():
    _, out = run("""
PRINT TYPEOF(1)
PRINT TYPEOF(1.5)
PRINT TYPEOF("x")
PRINT TYPEOF(TRUE)
PRINT TYPEOF(NULL)
PRINT TYPEOF([1])
PRINT ISNUMBER(1.5)
PRINT ISSTRING("x")
PRINT ISBOOLEAN(FALSE)
PRINT ISNULL(NULL)
PRINT ISLIST([1])
PRINT ISDICT({"a": 1})
PRINT CONVERT("12", "INTEGER")
PRINT CONVERT(2.9, "STRING")
""")
    assert ("INTEGER\nNUMBER\nSTRING\nBOOLEAN\nNULL\nLIST\nTRUE\nTRUE\nTRUE\n"
            "TRUE\nTRUE\nTRUE\n12\n2.9\n") == out


# ---------------------------------------------------------------------------
# 16. JSON and CSV
# ---------------------------------------------------------------------------

def test_json_round_trip():
    _, out = run("""
DEFSTR text
text = "{\\"name\\": \\"Amit\\", \\"age\\": 25, \\"tags\\": [\\"dev\\", \\"basic\\"]}"
DEFDICT user
user = JSON.PARSE(text)
PRINT user["name"]
PRINT user["age"]
PRINT user["tags"][1]
DEFSTR encoded
encoded = JSON.STRINGIFY(user)
PRINT JSON.PARSE(encoded)["tags"][0]
""")
    assert out == "Amit\n25\nbasic\ndev\n"


def test_json_parse_error():
    kind, _ = run_error('DEFDICT d\nd = JSON.PARSE("{bad}")\n')
    assert kind == "ValueException"


def test_csv_round_trip(tmp_path):
    path = (tmp_path / "rows.csv").as_posix()
    _, out = run(f"""
DEFLIST rows
DEFLIST row1
DEFLIST row2
row1.ADD("Amit")
row1.ADD("25")
row2.ADD("Neha")
row2.ADD("30")
rows.ADD(row1)
rows.ADD(row2)
CSV.WRITE("{path}", rows)
DEFLIST back
back = CSV.READ("{path}")
PRINT back.COUNT
PRINT back[0][0]
PRINT back[1][1]
""", tmp_path=tmp_path)
    assert out == "2\nAmit\n30\n"


def test_csv_readdict(tmp_path):
    path = (tmp_path / "d.csv").as_posix()
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("name,age\nAmit,25\n")
    _, out = run(f"""
DEFLIST rows
rows = CSV.READDICT("{path}")
PRINT rows[0]["name"]
PRINT rows[0]["age"]
""", tmp_path=tmp_path)
    assert out == "Amit\n25\n"


# ---------------------------------------------------------------------------
# 17. URL, REGEX
# ---------------------------------------------------------------------------

def test_url_module():
    _, out = run("""
DEFDICT u
u = URL.PARSE("https://example.com:8080/path/page?q=1#frag")
PRINT u["scheme"]
PRINT u["host"]
PRINT u["port"]
PRINT u["path"]
PRINT u["query"]
PRINT u["fragment"]
PRINT URL.ENCODE("a b/c")
PRINT URL.DECODE("a%20b%2Fc")
""")
    assert out == ("https\nexample.com\n8080\n/path/page\nq=1\nfrag\n"
                   "a%20b%2Fc\na b/c\n")


def test_regex_module():
    _, out = run("""
PRINT REGEX.MATCH("\\d+", "123abc")
PRINT REGEX.MATCH("\\d+", "abc")
PRINT REGEX.FIND("[a-z]+", "  hello  ")
PRINT REGEX.FINDALL("\\d+", "a1b22c333").COUNT
PRINT REGEX.REPLACE("\\d", "#", "a1b2")
""")
    assert out == "TRUE\nFALSE\nhello\n3\na#b#\n"


# ---------------------------------------------------------------------------
# 18. LOG, PROCESS, ZIP, CONFIG
# ---------------------------------------------------------------------------

def test_log_to_file(tmp_path):
    from abasic.stdlib import LogModule
    log_path = (tmp_path / "app.log").as_posix()
    try:
        _, out = run(f"""
LOG.SETFILE("{log_path}")
LOG.SETLEVEL "WARN"
LOG.INFO "hidden info"
LOG.DEBUG "hidden debug"
LOG.ERROR "bad thing"
""", tmp_path=tmp_path)
        with open(log_path, encoding="utf-8") as fh:
            content = fh.read()
        assert "bad thing" in content
        assert "hidden info" not in content
        assert "hidden debug" not in content
        assert getattr(LogModule, "_file", None) is None
        with open(log_path, "a", encoding="utf-8") as fh:
            fh.write("append without a lock conflict")
    finally:
        LogModule._path = None
        LogModule._level = 20


def test_process_run_and_output(tmp_path):
    _, out = run(f"""
DEFSTR result
result = PROCESS.OUTPUT("{sys.executable}", "-c", "print(6 * 7)")
PRINT STRLEN(TRIM$(result)) = 2
DEFINT code
code = PROCESS.RUN("{sys.executable}", "-c", "import sys; sys.exit(3)")
PRINT code
""")
    assert out == "TRUE\n3\n"


def test_zip_round_trip(tmp_path):
    _, out = run(f"""
FILE.WRITE("{tmp_path.as_posix()}/one.txt", "1")
FILE.WRITE("{tmp_path.as_posix()}/two.txt", "2")
ZIP.CREATE("{tmp_path.as_posix()}/arch.zip", "{tmp_path.as_posix()}/one.txt")
ZIP.ADD("{tmp_path.as_posix()}/arch.zip", "{tmp_path.as_posix()}/two.txt")
DEFLIST names
names = ZIP.LIST("{tmp_path.as_posix()}/arch.zip")
PRINT names.COUNT
ZIP.EXTRACT("{tmp_path.as_posix()}/arch.zip", "{tmp_path.as_posix()}/out")
PRINT FILE.EXISTS("{tmp_path.as_posix()}/out/two.txt")
""", tmp_path=tmp_path)
    assert out == "2\nTRUE\n"


def test_config_set_get_remove(tmp_path, monkeypatch):
    import abasic.main as main_mod
    from abasic.stdlib import ConfigModule
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(main_mod, "_script_dir", str(tmp_path))
    ConfigModule._data = None
    ConfigModule._path = None
    try:
        _, out = run("""
CONFIG.SET("window.width", 800)
PRINT CONFIG.GET("window.width")
PRINT CONFIG.GET("missing", "fallback")
CONFIG.REMOVE("window.width")
PRINT CONFIG.GET("window.width", 0)
""")
        assert out == "800\nfallback\n0\n"
    finally:
        ConfigModule._data = None
        ConfigModule._path = None


# ---------------------------------------------------------------------------
# 19. DB (SQLite)
# ---------------------------------------------------------------------------

def test_database_crud_and_transactions(tmp_path):
    db_path = (tmp_path / "app.db").as_posix()
    _, out = run(f"""
DEFDB database
database = DB.OPEN("{db_path}")
database.EXECUTE("CREATE TABLE users (id INTEGER, name TEXT)")
database.EXECUTE("INSERT INTO users VALUES (1, 'Amit')")
database.EXECUTE("INSERT INTO users VALUES (2, 'Neha')")
DEFLIST rows
rows = database.QUERY("SELECT * FROM users ORDER BY id")
PRINT rows.COUNT
PRINT rows[0]["name"]
PRINT rows[1]["name"]
database.BEGIN()
database.EXECUTE("INSERT INTO users VALUES (3, 'Raj')")
database.ROLLBACK()
rows = database.QUERY("SELECT COUNT(*) AS c FROM users")
PRINT rows[0]["c"]
database.BEGIN()
database.EXECUTE("INSERT INTO users VALUES (3, 'Raj')")
database.COMMIT()
rows = database.QUERY("SELECT COUNT(*) AS c FROM users")
PRINT rows[0]["c"]
PRINT database.LASTINSERTID()
PRINT database.PATH = "{db_path}"
database.CLOSE()
""", tmp_path=tmp_path)
    assert out == "2\nAmit\nNeha\n2\n3\n3\nTRUE\n"


def test_database_parameterized_queries(tmp_path):
    db_path = (tmp_path / "params.db").as_posix()
    _, out = run(f"""
DEFDB database
database = DB.OPEN("{db_path}")
database.EXECUTE("CREATE TABLE t (a INTEGER, b TEXT)")
database.EXECUTE("INSERT INTO t VALUES (?, ?)", 7, "seven")
DEFLIST rows
rows = database.QUERY("SELECT b FROM t WHERE a = ?", 7)
PRINT rows[0]["b"]
database.CLOSE()
""", tmp_path=tmp_path)
    assert out == "seven\n"


def test_database_errors(tmp_path):
    kind, _ = run_error(
        'DEFDB database\n'
        f'database = DB.OPEN("{tmp_path.as_posix()}/bad.db")\n'
        'database.EXECUTE("INSERT INTO missing_table VALUES (1)")\n')
    assert kind == "DatabaseException"


# ---------------------------------------------------------------------------
# 20. HTTP (against a local loopback server)
# ---------------------------------------------------------------------------

class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/data":
            body = b"hello from loopback"
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("X-Marker", "abasic-test")
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        payload = self.rfile.read(length).decode()
        body = f"echo:{payload}".encode()
        self.send_response(201)
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        pass


@pytest.fixture(scope="module")
def http_server():
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


def test_http_get_body(http_server):
    _, out = run(f"""
DEFSTR response
response = HTTP.GET("{http_server}/data")
PRINT response
""")
    assert out == "hello from loopback\n"


def test_http_request_status_headers(http_server):
    _, out = run(f"""
DEFDICT result
result = HTTP.REQUEST("GET", "{http_server}/data")
PRINT result["status"]
PRINT result["headers"]["X-Marker"]
PRINT result["body"]
""")
    assert out == "200\nabasic-test\nhello from loopback\n"


def test_http_post_and_headers(http_server):
    _, out = run(f"""
DEFDICT headers
headers.ADD("X-Tag", "t1")
DEFSTR response
response = HTTP.POST("{http_server}/echo", "ping")
PRINT response
DEFDICT result
result = HTTP.REQUEST("POST", "{http_server}/echo", "ping", headers)
PRINT result["status"]
""")
    assert out == "echo:ping\n201\n"


def test_http_404_raises(http_server):
    kind, _ = run_error(f'DEFSTR r\nr = HTTP.GET("{http_server}/missing")\n')
    assert kind == "HttpException"


def test_http_download(http_server, tmp_path):
    _, out = run(f"""
HTTP.DOWNLOAD("{http_server}/data", "{tmp_path.as_posix()}/dl.bin")
PRINT FILE.EXISTS("{tmp_path.as_posix()}/dl.bin")
PRINT FILE.SIZE("{tmp_path.as_posix()}/dl.bin")
""", tmp_path=tmp_path)
    assert out == "TRUE\n19\n"


# ---------------------------------------------------------------------------
# 21. IMPORT - Python interop
# ---------------------------------------------------------------------------

def test_import_module_calls_and_members():
    _, out = run("""
IMPORT math
IMPORT json AS j
IMPORT os.path AS p

DEFNUM root
root = math.sqrt(16)
PRINT root
PRINT math.pi > 3

DEFSTR encoded
encoded = j.dumps([1, 2, 3])
PRINT encoded

DEFSTR joined
joined = p.join("folder", "file.txt")
PRINT INSTR(joined, "folder") = 0
""")
    assert out == "4.0\nTRUE\n[1, 2, 3]\nTRUE\n"


def test_import_dotted_module():
    _, out = run("""
IMPORT os.path AS p
PRINT ISNULL(p) = FALSE
PRINT p.isdir("/tmp") OR p.isdir(".")
""")
    assert out == "TRUE\nTRUE\n"


def test_import_converts_abasic_collections():
    _, out = run("""
IMPORT json
DEFDICT user
user.ADD("name", "Amit")
user.ADD("age", 25)
DEFSTR encoded
encoded = json.dumps(user)
PRINT encoded
DEFDICT back
back = json.loads(encoded)
PRINT back["name"]
PRINT back["age"]
""")
    assert out == '{"name": "Amit", "age": 25}\nAmit\n25\n'


def test_import_typeof_and_null_checks():
    _, out = run("""
IMPORT math
PRINT TYPEOF(math)
PRINT ISNULL(math) = FALSE
""")
    assert out == "MODULE\nTRUE\n"


def test_import_missing_module():
    kind, message = run_error("IMPORT no_such_module_xyz\n")
    assert kind == "ImportException"
    assert "no_such_module_xyz" in message


def test_import_member_missing():
    kind, _ = run_error("IMPORT math\nPRINT math.no_such_member\n")
    assert kind == "MemberException"


def test_import_name_is_constant():
    with pytest.raises(CompileError, match="cannot be reassigned"):
        run("IMPORT math\nmath = 5\n")


def test_import_duplicate_rejected():
    with pytest.raises(CompileError, match="already declared"):
        run("IMPORT math\nIMPORT math\n")


def test_import_undeclared_use_rejected_by_checker():
    with pytest.raises(CompileError, match="not declared"):
        check("PRINT unknownmod.pi\n")


def test_import_in_function():
    _, out = run("""
FUNCTION hypotenuse(a AS NUMBER, b AS NUMBER) AS NUMBER
    IMPORT math
    RETURN math.sqrt(a * a + b * b)
ENDFUNCTION
PRINT hypotenuse(3, 4)
""")
    assert out == "5.0\n"


# ---------------------------------------------------------------------------
# 22. Compiler: semantic checks, dead code, dependencies
# ---------------------------------------------------------------------------

def test_semantic_type_mismatch():
    kind, _ = run_error("DEFINT age\nage = \"no\"\n")
    assert kind == "TypeException"
    assert check("DEFINT age\nage = 5\n") == []


def test_dead_code_elimination():
    program = parse("""
FUNCTION unusedHelper(a AS INTEGER) AS INTEGER
    RETURN a
ENDFUNCTION
DEFINT x
x = 1
PRINT x
""")
    removed = remove_dead_code(program)
    assert removed == ["FUNCTION unusedHelper"]
    assert len(program.body) == 3


def test_dependency_analysis():
    program = parse("""
DEFSTR s
s = JSON.STRINGIFY([1])
PRINT HTTP.GET("http://example.invalid")
PRINT FILE.EXISTS("x")
""")
    used = required_modules(program)
    assert {"JSON", "HTTP", "FILE"} <= set(used)


def test_unknown_command_rejected():
    with pytest.raises(CompileError, match="unknown command"):
        run("NOSUCHCOMMAND 1, 2\n")


# ---------------------------------------------------------------------------
# 23. CLI: --check and Rust-style error reports
# ---------------------------------------------------------------------------

def _cli(tmp_path, source, *flags):
    path = tmp_path / "prog.bas"
    path.write_text(source, encoding="utf-8")
    return subprocess.run(
        [sys.executable, "-m", "abasic", *flags, str(path)],
        capture_output=True, text=True, cwd=os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))), timeout=60)


def test_cli_check_ok(tmp_path):
    result = _cli(tmp_path, 'DEFINT x\nx = 1\nPRINT x\n', "--check")
    assert result.returncode == 0
    assert "compile OK" in result.stdout


def test_cli_check_reports_errors(tmp_path):
    result = _cli(tmp_path, 'x = 1\n', "--check")
    assert result.returncode != 0
    assert "error" in result.stdout + result.stderr


def test_cli_runtime_error_report(tmp_path):
    result = _cli(tmp_path, 'DEFINT x\nx = 1 / 0\n')
    combined = result.stdout + result.stderr
    assert "error[E" in combined
    assert "DivisionByZeroException" in combined
    assert "-->" in combined


def test_cli_runs_program(tmp_path):
    result = _cli(tmp_path, 'PRINT "cli works"\n')
    assert "cli works" in result.stdout


# ---------------------------------------------------------------------------
# 24. GUI backend (wx) - needs a display
# ---------------------------------------------------------------------------

wx = pytest.importorskip("wx")

try:
    probe = wx.App(False)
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

from tests.test_gui import build, teardown_function  # noqa: E402


def test_gui_window_and_controls(tmp_path, monkeypatch):
    interp = build('''
WIN "mainWindow" 400 300 "Test Window"
WCONTROL wButton 10 10 100 30 "btnSave" 0
WCONTROL wEditbox 10 50 200 30 "txtName" 0
SETTEXT "btnSave", "Save"
SETTEXT "txtName", "Amit"
''', tmp_path, monkeypatch)
    manager = interp.gui
    assert "mainWindow" in manager.windows
    assert manager.windows["mainWindow"].title == "Test Window"
    assert manager.controls["btnSave"].ctype == "wButton"
    assert manager._fn_gettext(["btnSave"], None) == "Save"
    assert manager._fn_gettext(["txtName"], None) == "Amit"


def test_gui_generic_control_operations(tmp_path, monkeypatch):
    interp = build('''
WIN "w" 400 300 "T"
WCONTROL wButton 10 10 100 30 "b" 0
WCONTROL wEditbox 10 50 200 30 "e" 0
''', tmp_path, monkeypatch)
    manager = interp.gui
    manager._cmd_hidecontrol(["b"], None)
    assert manager._fn_getcontrolvisible(["b"], None) is False
    manager._cmd_showcontrol(["b"], None)
    assert manager._fn_getcontrolvisible(["b"], None) is True
    manager._cmd_disablecontrol(["b"], None)
    assert manager._fn_getcontrolenabled(["b"], None) is False
    manager._cmd_enablecontrol(["b"], None)
    assert manager._fn_getcontrolenabled(["b"], None) is True
    manager._cmd_setcontrolxy(["e", 40, 60], None)
    assert manager.controls["e"].x == 40
    assert manager.controls["e"].y == 60
    manager._cmd_setcontrolsize(["e", 250, 30], None)
    assert manager._fn_getcontrolwidth(["e"], None) == 250
    assert manager._fn_getcontrolheight(["e"], None) == 30


def test_gui_control_properties(tmp_path, monkeypatch):
    interp = build('''
WIN "w" 400 300 "T"
WCONTROL wButton 10 10 100 30 "b" 0
SETCONTROLPROP "b", "BGCOLOR", "#3366CC"
SETCONTROLPROP "b", "FGCOLOR", "#FFFFFF"
''', tmp_path, monkeypatch)
    manager = interp.gui
    assert manager._fn_getcontrolprop(["b", "BGCOLOR"], None) == "#3366CC"
    assert manager._fn_getcontrolprop(["b", "FGCOLOR"], None) == "#FFFFFF"


def test_gui_click_event(tmp_path, monkeypatch):
    interp = build('''
WIN "w" 400 300 "T"
WCONTROL wButton 10 10 100 30 "b" 0
DEFINT clicks
clicks = 0
SUBID "b" ON CLICK
    clicks = clicks + 1
ENDSUB
''', tmp_path, monkeypatch)
    manager = interp.gui
    manager.fire("b", "CLICK")
    manager.fire("b", "CLICK")
    assert interp.global_scope.vars["clicks"] == 2


def test_gui_event_object(tmp_path, monkeypatch):
    interp = build('''
WIN "w" 400 300 "T"
WCONTROL wEditbox 10 10 200 30 "e" 0
DEFSTR seen
seen = ""
SUBID "e" ON CHANGE
    seen = EVENT.CONTROL + ":" + EVENT.TYPE + ":" + EVENT.VALUE
ENDSUB
''', tmp_path, monkeypatch)
    interp.gui.fire("e", "CHANGE", value="abc")
    assert interp.global_scope.vars["seen"] == "e:CHANGE:abc"


def test_gui_listbox_and_combobox(tmp_path, monkeypatch):
    interp = build('''
WIN "w" 400 300 "T"
WCONTROL wListbox 10 10 200 150 "lb" 0
WCONTROL wCombobox 10 170 200 30 "cb" 0
LISTBOX.ADD "lb", "Red"
LISTBOX.ADD "lb", "Green"
COMBO.ADD "cb", "Small"
COMBO.ADD "cb", "Large"
''', tmp_path, monkeypatch)
    manager = interp.gui
    assert manager.controls["lb"].widget.GetCount() == 2
    assert manager.controls["cb"].widget.GetCount() == 2


def test_gui_listview(tmp_path, monkeypatch):
    interp = build('''
WIN "w" 600 400 "T"
WCONTROL wListview 10 10 500 300 "lv" 0
LISTVIEW.ADDCOLUMN "lv", "Name", 200
LISTVIEW.ADDCOLUMN "lv", "Age", 100
LISTVIEW.ADDROW "lv", ["Amit", 25]
LISTVIEW.ADDROW "lv", ["Neha", 30]
''', tmp_path, monkeypatch)
    manager = interp.gui
    widget = manager.controls["lv"].widget
    assert widget.GetColumnCount() == 2
    assert widget.GetItem(0).GetText() == "Amit"
    assert manager.module_function("LISTVIEW", "ROWCOUNT",
                                   ["lv"], None) == 2


def test_gui_dock_and_anchor(tmp_path, monkeypatch):
    interp = build('''
WIN "w" 400 300 "T"
WCONTROL wPanel 0 0 400 300 "p" 0
SETDOCK "p", "FILL"
WCONTROL wButton 10 10 100 30 "b" "p"
SETANCHOR "b", "RIGHT", "BOTTOM"
''', tmp_path, monkeypatch)
    manager = interp.gui
    manager.apply_initial_layout()
    frame = manager.windows["w"].widget
    frame.SetClientSize(manager.S(800), manager.S(600))
    wx.Yield()
    panel = manager.controls["p"].widget
    pw, ph = panel.GetClientSize()
    assert pw >= manager.S(790)
    assert ph >= manager.S(590)


def test_gui_timer_nonblocking(tmp_path, monkeypatch):
    interp = build('''
WIN "w" 200 200 "T"
WCONTROL wTimer 0 0 0 0 "tm" 0
TIMER.SETINTERVAL "tm", 50
TIMER.START "tm"
DEFINT ticks
ticks = 0
SUBID "tm" ON TICK
    ticks = ticks + 1
ENDSUB
''', tmp_path, monkeypatch)
    manager = interp.gui
    import time
    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline:
        manager.process_events(0.05)
        if interp.global_scope.vars["ticks"] >= 2:
            break
    assert interp.global_scope.vars["ticks"] >= 2
    manager.timer_command("STOP", ["tm"], None)


def test_gui_canvas_drawing(tmp_path, monkeypatch):
    interp = build('''
WIN "w" 400 300 "T"
WCONTROL wCanvas 10 10 300 200 "cv" 0
PSET "cv", 10, 10
LINE "cv", 10, 10, 100, 100
RECT "cv", 20, 20, 100, 80
CIRCLE "cv", 100, 100, 50
ELLIPSE "cv", 100, 100, 80, 40
''', tmp_path, monkeypatch)
    assert "cv" in interp.gui.controls


def test_gui_clipboard(tmp_path, monkeypatch):
    interp = build('''
WIN "w" 200 200 "T"
CLIPBOARD.SETTEXT "clipboard works"
DEFSTR text
text = CLIPBOARD.GETTEXT()
''', tmp_path, monkeypatch)
    assert interp.global_scope.vars["text"] == "clipboard works"


def test_gui_window_api(tmp_path, monkeypatch):
    interp = build('''
WIN "w" 400 300 "T"
SETWINCAPTION "w", "New Title"
SETWINSIZE "w", 500, 400
SETWINPOSITION "w", 20, 30
CENTERWIN "w"
''', tmp_path, monkeypatch)
    manager = interp.gui
    window = manager.windows["w"]
    assert window.title == "New Title"
    assert manager.window_function("GETWINCAPTION", ["w"], None) == \
        "New Title"
    assert manager.window_function("GETWINWIDTH", ["w"], None) == 500
    assert manager.window_function("GETWINHEIGHT", ["w"], None) == 400


def test_gui_close_event_cancellation(tmp_path, monkeypatch):
    interp = build('''
WIN "w" 300 200 "T"
DEFBOOL cancelled
cancelled = FALSE
SUBID "w" ON CLOSE
    cancelled = TRUE
    EVENT.CANCEL = TRUE
ENDSUB
''', tmp_path, monkeypatch)
    info = interp.gui.interp.fire_handler("w", "CLOSE")
    assert info is not None and info.get("CANCEL")
    assert interp.global_scope.vars["cancelled"] is True


def test_gui_statusbar(tmp_path, monkeypatch):
    interp = build('''
WIN "w" 400 300 "T"
STATUS.SETTEXT "w", "Ready"
STATUS.ADDPANEL "w", 120
STATUS.SETPANELTEXT "w", 1, "Lines: 3"
''', tmp_path, monkeypatch)
    bar = interp.gui.controls["w.statusbar"].widget
    assert bar.GetStatusText(0) == "Ready"
    assert bar.GetStatusText(1) == "Lines: 3"
    assert bar.GetStatusWidth(1) == interp.gui.S(120)


def test_gui_menus(tmp_path, monkeypatch):
    interp = build('''
WIN "w" 400 300 "T"
CREATEMENU "m"
ADDMENU "m", "File"
ADDMENUITEM "m", "File", "Save", "menuSave"
ADDMENUSEPARATOR "m", "File"
SETMENU "w", "m"
DEFSTR chosen
chosen = ""
SUBID "menuSave" ON CLICK
    chosen = "save clicked"
ENDSUB
''', tmp_path, monkeypatch)
    interp.gui.fire("menuSave", "CLICK")
    assert interp.global_scope.vars["chosen"] == "save clicked"


def test_gui_toolbar_and_hotkey(tmp_path, monkeypatch):
    interp = build('''
WIN "w" 400 300 "T"
WCONTROL wToolbar 0 0 400 34 "tb" 0
TOOLBAR.ADDBUTTON "tb", "btnSave", "Save"
TOOLBAR.ADDSEPARATOR "tb"
DEFSTR action
action = ""
SUBID "btnSave" ON CLICK
    action = "toolbar save"
ENDSUB
HOTKEY "CTRL+S", "hotSave"
SUBID "hotSave" ON HOTKEY
    action = "hotkey save"
ENDSUB
''', tmp_path, monkeypatch)
    interp.gui.fire("btnSave", "CLICK")
    assert interp.global_scope.vars["action"] == "toolbar save"
    interp.gui.fire("hotSave", "HOTKEY")
    assert interp.global_scope.vars["action"] == "hotkey save"


def test_gui_theme_and_window_background(tmp_path, monkeypatch):
    interp = build('''
WIN "w" 300 200 "T"
THEME.SET "LIGHT"
''', tmp_path, monkeypatch)
    colour = interp.gui.windows["w"].widget.GetBackgroundColour()
    assert min(colour.Red(), colour.Green(), colour.Blue()) >= 230


def test_gui_setwinminsize(tmp_path, monkeypatch):
    interp = build('''
WIN "w" 800 600 "T"
SETWINMINSIZE "w", 500, 400
''', tmp_path, monkeypatch)
    window = interp.gui.windows["w"]
    assert window.min_size == (500, 400)
    frame = window.widget
    assert frame.GetMinSize() == wx.Size(interp.gui.S(500),
                                         interp.gui.S(400))


def test_gui_statusbar_creation_relies_out_controls(tmp_path, monkeypatch):
    interp = build('''
WIN "w" 400 300 "T"
WCONTROL wPanel 0 0 400 300 "p" 0
STATUS.SETTEXT "w", "Ready"
''', tmp_path, monkeypatch)
    manager = interp.gui
    window = manager.windows["w"]
    frame = window.widget
    manager.process_events(0.1)
    client_w, client_h = frame.GetClientSize()
    width, height = manager._usable_client(window)
    assert (width, height) == (client_w, client_h)
    panel = manager.controls["p"]
    bar = window.statusbar.widget
    panel_widget_h = panel.widget.GetSize().y
    assert panel.widget.GetPosition().y + panel_widget_h <= bar.GetPosition().y + 1, (panel.h, panel_widget_h, tuple(frame.GetClientSize()))
    assert abs(panel_widget_h - height) <= 2, (panel.h, panel_widget_h, height)
    docked = build('''
WIN "w" 400 300 "T"
WCONTROL wPanel 0 0 400 300 "p" 0
SETDOCK "p", "FILL"
STATUS.SETTEXT "w", "Ready"
''', tmp_path, monkeypatch)
    docked.gui.process_events(0.1)
    docked_panel = docked.gui.controls["p"]
    assert docked_panel.h <= docked.gui.windows["w"].widget.GetClientSize().y


def test_gui_autoresize_proportional(tmp_path, monkeypatch):
    interp = build('''
WIN "w" 400 300 "T"
WCONTROL wButton 20 20 100 30 "b" 0
WCONTROL wEditbox 20 60 200 30 "e" 0
''', tmp_path, monkeypatch)
    manager = interp.gui
    manager.apply_initial_layout()
    frame = manager.windows["w"].widget
    frame.SetClientSize(manager.S(800), manager.S(600))
    wx.Yield()
    button = manager.controls["b"]
    assert button.x == 40
    assert button.y == 40
    assert button.w == 200
    assert button.h == 60


def test_gui_autoresize_none_keeps_geometry(tmp_path, monkeypatch):
    interp = build('''
WIN "w" 400 300 "T"
WCONTROL wButton 20 20 100 30 "b" 0
SETWINAUTORESIZE "w", "NONE"
''', tmp_path, monkeypatch)
    manager = interp.gui
    frame = manager.windows["w"].widget
    frame.SetClientSize(manager.S(800), manager.S(600))
    wx.Yield()
    button = manager.controls["b"]
    assert (button.x, button.y, button.w, button.h) == (20, 20, 100, 30)


def test_gui_autoresize_children_follow_container(tmp_path, monkeypatch):
    interp = build('''
WIN "w" 400 300 "T"
WCONTROL wPanel 10 10 380 280 "p" 0
WCONTROL wButton 10 10 100 30 "b" "p"
''', tmp_path, monkeypatch)
    manager = interp.gui
    manager.apply_initial_layout()
    frame = manager.windows["w"].widget
    frame.SetClientSize(manager.S(800), manager.S(600))
    wx.Yield()
    panel = manager.controls["p"]
    button = manager.controls["b"]
    assert panel.w == 760
    assert panel.h == 560
    assert button.w == 200
    assert button.h == 60


def test_gui_code_editor(tmp_path, monkeypatch):
    interp = build('''
WIN "w" 600 400 "T"
WCONTROL wCodeEditor 10 10 500 300 "ed" 0
CODE.SETLANGUAGE "ed", "ABASIC"
CODE.SETTHEME "ed", "DARK"
SETTEXT "ed", "DEFINT x\\nx = 1\\n"
DEFINT lines
lines = CODE.LINECOUNT("ed")
''', tmp_path, monkeypatch)
    manager = interp.gui
    assert manager._fn_gettext(["ed"], None) == "DEFINT x\nx = 1\n"
    assert interp.global_scope.vars["lines"] == 3
    assert manager.controls["ed"].widget.GetModify() is True


def test_gui_wait_and_app_exit(tmp_path, monkeypatch):
    interp = build('''
WIN "w" 200 200 "T"
''', tmp_path, monkeypatch)
    assert "w" in interp.gui.windows
    interp._app_command("EXIT", [], None)


# ------------------------------------------------------------- LOCATE/INKEY

def test_locate_positions_cursor():
    interp, text = run("LOCATE 3, 5\nPRINT \"x\"")
    assert text == "\x1b[3;5Hx\n"


def test_locate_row_only_and_cursor_visibility():
    interp, text = run("LOCATE 7\nPRINT \"y\"\nLOCATE 1, 1, 0\nLOCATE 2, 2, 1")
    assert "\x1b[7H" in text
    assert "\x1b[?25l" in text and "\x1b[?25h" in text


def test_locate_fractional_position_truncated():
    interp, text = run("LOCATE 3.0, 5.0\nPRINT \"z\"")
    assert text == "\x1b[3;5Hz\n"


def test_locate_errors():
    assert run_error("LOCATE")[0] == "ArgumentException"
    assert run_error("LOCATE 0")[0] == "ArgumentException"
    assert run_error("LOCATE 1, 0")[0] == "ArgumentException"
    assert run_error("LOCATE 1, 2, 3, 4")[0] == "ArgumentException"
    assert run_error('LOCATE "a", 1')[0] == "TypeException"


def test_inkey_reads_pending_keystroke():
    out = io.StringIO()
    run_source('IF INKEY = "a" THEN\nPRINT "got a"\nENDIF',
               script_path="t.bas", out=out,
               stdin=io.StringIO("ab\n"))
    assert out.getvalue() == "got a\n"


def test_inkey_dollar_form_and_call_parens():
    out = io.StringIO()
    run_source('DEFSTR k\nk = INKEY$\nIF k <> "" THEN\nPRINT "k="\nENDIF\n'
               'IF INKEY() = "" THEN\nPRINT "none"\nENDIF',
               script_path="t.bas", out=out,
               stdin=io.StringIO("ab\n"))
    assert out.getvalue() == "k=\n"


def test_inkey_empty_when_no_key():
    out = io.StringIO()
    run_source('DEFSTR k\nk = INKEY\nPRINT "[" + k + "]"',
               script_path="t.bas", out=out,
               stdin=io.StringIO())
    assert out.getvalue() == "[]\n"


def test_inkey_takes_no_arguments():
    assert run_error('PRINT INKEY(1)')[0] == "ArgumentException"


# ------------------------------------------------------------ SLEEP statement

def test_sleep_zero_and_fractional_seconds():
    import time as _time
    start = _time.monotonic()
    interp, text = run("SLEEP 0\nSLEEP 0.2\nPRINT \"done\"")
    elapsed = _time.monotonic() - start
    assert text == "done\n"
    assert elapsed >= 0.19


def test_sleep_bare_returns_without_keyboard():
    interp, text = run("SLEEP\nPRINT \"ok\"")
    assert text == "ok\n"


def test_sleep_errors():
    assert run_error("SLEEP 1, 2")[0] == "ArgumentException"
    assert run_error("SLEEP -1")[0] == "ArgumentException"
    assert run_error('SLEEP "x"')[0] == "TypeException"
