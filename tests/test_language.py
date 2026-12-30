import io

import pytest

from abasic import CompileError, ParseError, RuntimeAbasicError, run_source


def run(code, args=None):
    out = io.StringIO()
    interp = run_source(code, script_path="test.bas", out=out,
                        program_args=["test.bas"] + (args or []))
    return interp, out.getvalue()


# ---------------------------------------------------------------- basics

def test_print_and_variables():
    _, out = run("""
DEFSTR userName
DEFINT age
userName = "Amit"
age = 25
PRINT "Hello " + userName
PRINT age
""")
    assert out == "Hello Amit\n25\n"


def test_keywords_case_insensitive_identifiers_case_sensitive():
    _, out = run("""
DEFINT Value
Value = 41
PRINT Value
defstr greeting
greeting = "hi"
PRINT greeting
""")
    assert out == "41\nhi\n"


def test_keywords_case_insensitive_identifiers_case_sensitive_distinct():
    _, out = run("""
DEFINT total
DEFINT Total
total = 1
Total = 2
PRINT total + Total
""")
    assert out == "3\n"


def test_comments():
    _, out = run("""
' leading comment
DEFINT x  ' trailing comment
x = 5
PRINT x
""")
    assert out == "5\n"


def test_multiple_statements_with_semicolon():
    _, out = run("DEFINT a, b, c\na = 1; b = 2; c = a + b\nPRINT c\n")
    assert out == "3\n"


def test_constants_cannot_be_reassigned():
    with pytest.raises(CompileError):
        run("CONST APPNAME = \"x\"\nAPPNAME = \"y\"\n")


# ---------------------------------------------------------------- operators

def test_arithmetic_and_precedence():
    _, out = run("DEFINT r\nr = 2 + 3 * 4\nPRINT r\nPRINT 2 ^ 10\n"
                 "DEFNUM q\nq = 7 / 2\nPRINT q\nPRINT 7 MOD 3\n")
    assert out.splitlines() == ["14", "1024", "3.5", "1"]


def test_string_concatenation():
    _, out = run("""
DEFSTR firstName, lastName, fullName
firstName = "Amit"
lastName = "K"
fullName = firstName + " " + lastName
PRINT fullName
""")
    assert out == "Amit K\n"


def test_string_number_concatenation_rejected():
    with pytest.raises(RuntimeAbasicError):
        run("DEFINT n\nn = 5\nPRINT \"v\" + n\n")


def test_comparisons_and_logic():
    _, out = run("""
DEFBOOL flag
flag = (5 > 3) AND NOT (2 > 3)
PRINT flag
PRINT 5 = 5 OR 1 = 2
PRINT 5 <> 4
""")
    assert out == "TRUE\nTRUE\nTRUE\n"


def test_division_by_zero_message():
    with pytest.raises(RuntimeAbasicError) as excinfo:
        run("DEFINT r\nr = 1 / 0\n")
    assert excinfo.value.kind == "DivisionByZeroException"


# ---------------------------------------------------------------- conditions

def test_if_elseif_else():
    _, out = run("""
DEFINT age
age = 15
IF age >= 18 THEN
    PRINT "Adult"
ELSEIF age >= 13 THEN
    PRINT "Teenager"
ELSE
    PRINT "Child"
ENDIF
age = 30
IF age >= 18 THEN
    PRINT "Adult"
ENDIF
""")
    assert out == "Teenager\nAdult\n"


def test_single_line_if():
    _, out = run("""
DEFINT x
x = 5
IF x = 5 THEN PRINT "five" ELSE PRINT "other"
IF x = 4 THEN PRINT "four"
""")
    assert out == "five\n"


def test_condition_must_be_boolean():
    with pytest.raises(RuntimeAbasicError):
        run("DEFINT x\nx = 1\nIF x THEN\nPRINT 1\nENDIF\n")


# ---------------------------------------------------------------- loops

def test_for_loop_with_step_and_next_var():
    _, out = run("""
DEFINT i
FOR i = 1 TO 5
    PRINT i
NEXT i
FOR i = 10 TO 1 STEP -4
    PRINT i
NEXT
""")
    assert out == "1\n2\n3\n4\n5\n10\n6\n2\n"


def test_while_and_do_until():
    _, out = run("""
DEFINT count
count = 0
WHILE count < 3
    count = count + 1
ENDWHILE
PRINT count
DO
    count = count + 1
UNTIL count = 6
PRINT count
""")
    assert out == "3\n6\n"


def test_exit_and_continue():
    _, out = run("""
DEFINT i, total
total = 0
FOR i = 1 TO 10
    IF i MOD 2 = 0 THEN
        CONTINUE FOR
    ENDIF
    IF i > 7 THEN
        EXIT FOR
    ENDIF
    total = total + i
NEXT
PRINT total
DEFINT n
n = 0
WHILE TRUE
    n = n + 1
    IF n > 4 THEN
        EXIT WHILE
    ENDIF
ENDWHILE
PRINT n
DEFINT m
m = 0
DO
    m = m + 1
    IF m = 3 THEN
        EXIT DO
    ENDIF
UNTIL m = 100
PRINT m
""")
    assert out == "16\n5\n3\n"


# ---------------------------------------------------------------- functions

def test_function_return_and_typing():
    _, out = run("""
FUNCTION addNumbers(a AS INTEGER, b AS INTEGER) AS INTEGER
    RETURN a + b
ENDFUNCTION
DEFINT result
result = addNumbers(10, 20)
PRINT result
""")
    assert out == "30\n"


def test_default_and_keyword_arguments():
    _, out = run("""
FUNCTION greet(name AS STRING, message AS STRING = "Hello") AS STRING
    RETURN message + " " + name
ENDFUNCTION
PRINT greet("Bob")
PRINT greet("Bob", "Hi")
FUNCTION calculate(price AS NUMBER, tax AS NUMBER) AS NUMBER
    RETURN price * (100 + tax) / 100
ENDFUNCTION
DEFNUM result
result = calculate(price = 100, tax = 5)
PRINT result
""")
    assert out == "Hello Bob\nHi Bob\n105.0\n"


def test_param_type_mismatch():
    with pytest.raises(RuntimeAbasicError):
        run("""
FUNCTION f(x AS INTEGER) AS INTEGER
    RETURN x
ENDFUNCTION
DEFSTR s
s = "no"
PRINT f(s)
""")


def test_sub_and_return():
    _, out = run("""
SUB showMessage(message AS STRING)
    PRINT message
    IF message = "stop" THEN
        RETURN
    ENDIF
    PRINT "after"
ENDSUB
showMessage("stop")
showMessage("go")
""")
    assert out == "stop\ngo\nafter\n"


def test_functions_are_hoisted():
    _, out = run("""
DEFINT r
r = later(3)
PRINT r
FUNCTION later(x AS INTEGER) AS INTEGER
    RETURN x * 2
ENDFUNCTION
""")
    assert out == "6\n"


def test_locals_do_not_leak():
    with pytest.raises(CompileError):
        run("""
FUNCTION f() AS INTEGER
    DEFINT local
    local = 1
    RETURN local
ENDFUNCTION
DEFINT r
r = f()
PRINT local
""")


# ---------------------------------------------------------------- collections

def test_list_operations():
    _, out = run("""
DEFLIST colors
colors.ADD("Red")
colors.ADD("Green")
colors.ADD("Blue")
colors[0] = "Yellow"
PRINT colors[0]
PRINT colors.COUNT
colors.INSERT(1, "Pink")
PRINT colors[1]
PRINT colors.INDEX("Blue")
PRINT colors.REMOVE(2)
PRINT colors.COUNT
colors.CLEAR()
PRINT colors.COUNT
""")
    assert out == "Yellow\n3\nPink\n3\nGreen\n3\n0\n"


def test_list_index_out_of_range():
    with pytest.raises(RuntimeAbasicError) as excinfo:
        run("DEFLIST items\nPRINT items[3]\n")
    assert excinfo.value.kind == "IndexException"


def test_list_by_reference():
    _, out = run("""
DEFLIST items
SUB addThree(list)
    list.ADD(3)
ENDSUB
items.ADD(1)
addThree(items)
PRINT items.COUNT
""")
    assert out == "2\n"


def test_primitives_by_value():
    _, out = run("""
DEFINT value
SUB change(x AS INTEGER)
    x = 99
ENDSUB
value = 1
change(value)
PRINT value
""")
    assert out == "1\n"


def test_dict_operations():
    _, out = run("""
DEFDICT user
user["name"] = "Amit"
user.ADD("age", 25)
PRINT user["name"]
PRINT user.COUNT
PRINT user.CONTAINS("age")
DEFSTR keys
keys = JOIN$(user.KEYS(), ",")
PRINT keys
user.REMOVE("age")
PRINT user.COUNT
user.CLEAR()
PRINT user.COUNT
""")
    assert out == "Amit\n2\nTRUE\nname,age\n1\n0\n"


def test_dict_duplicate_key():
    with pytest.raises(RuntimeAbasicError) as excinfo:
        run('DEFDICT d\nd["a"] = 1\nd.ADD("a", 2)\n')
    assert excinfo.value.kind == "KeyException"


def test_dict_literal():
    _, out = run('DEFDICT d\nd = {"name": "Amit", "age": 25}\n'
                 'PRINT d["age"]\n')
    assert out == "25\n"


# ---------------------------------------------------------------- types

def test_type_enforcement_on_assignment():
    with pytest.raises(RuntimeAbasicError):
        run("DEFINT n\nn = 1.5\n")


def test_number_promotes_integer():
    _, out = run("DEFNUM n\nn = 3\nPRINT TYPEOF(n)\n")
    assert out == "NUMBER\n"


def test_typeof_and_checks():
    _, out = run("""
PRINT TYPEOF(1)
PRINT TYPEOF(1.5)
PRINT TYPEOF("s")
PRINT TYPEOF(TRUE)
PRINT ISNUMBER(2)
PRINT ISSTRING("x")
PRINT ISBOOLEAN(FALSE)
PRINT ISNULL(NULL)
""")
    assert out == "INTEGER\nNUMBER\nSTRING\nBOOLEAN\nTRUE\nTRUE\nTRUE\nTRUE\n"


def test_convert():
    _, out = run("""
DEFNUM n
n = CONVERT("3.5", "NUMBER")
PRINT n
DEFSTR s
s = CONVERT(42, "STRING")
PRINT s + "!"
DEFINT i
i = CONVERT("7", "INTEGER")
PRINT i
""")
    assert out == "3.5\n42!\n7\n"


def test_default_values():
    _, out = run("""
DEFINT i
DEFNUM n
DEFSTR s
DEFBOOL b
PRINT i
PRINT n
PRINT "[" + s + "]"
PRINT b
""")
    assert out == "0\n0.0\n[]\nFALSE\n"


# ---------------------------------------------------------------- exceptions

def test_try_catch_finally_ordering():
    _, out = run("""
TRY
    PRINT "body"
CATCH FileNotFoundException
    PRINT "file"
CATCH Exception
    PRINT "any"
FINALLY
    PRINT "finally"
ENDTRY
""")
    assert out == "body\nfinally\n"


def test_catch_first_matching_clause():
    _, out = run("""
TRY
    DEFLIST items
    PRINT items[9]
CATCH IndexException
    PRINT "index problem"
CATCH Exception
    PRINT "generic"
FINALLY
    PRINT "cleanup"
ENDTRY
""")
    assert out == "index problem\ncleanup\n"


def test_uncaught_exception_reports_kind():
    with pytest.raises(RuntimeAbasicError) as excinfo:
        run('DEFLIST items\nPRINT items[0]\n')
    assert excinfo.value.kind == "IndexException"


# ---------------------------------------------------------------- builtins

def test_string_builtins():
    _, out = run("""
PRINT STRLEN("hello")
PRINT LEFT$("hello", 2)
PRINT RIGHT$("hello", 2)
PRINT MID$("hello", 1, 3)
PRINT UPPER$("abc") + LOWER$("ABC")
PRINT TRIM$("  x  ") + "|"
PRINT INSTR("hello", "ll")
PRINT CHR$(65)
PRINT VAL("12.5")
PRINT STR$(12.5)
PRINT REPLACE$("aXbXc", "X", "-")
PRINT JOIN$(SPLIT$("a,b,c", ","), "|")
""")
    assert out == ("5\nhe\nlo\nell\nABCabc\nx|\n2\nA\n12.5\n12.5\n"
                   "a-b-c\na|b|c\n")


def test_math_builtins():
    _, out = run("""
PRINT SQR(16)
PRINT ABS(-3)
PRINT SGN(-3)
PRINT MIN(2, 7)
PRINT MAX(2, 7)
PRINT INT(3.9)
""")
    assert out == "4.0\n3\n-1\n2\n7\n3\n"


def test_undeclared_variable():
    with pytest.raises(CompileError):
        run("x = 5\n")


def test_unknown_function():
    with pytest.raises(CompileError):
        run("PRINT nosuch(1)\n")


# ---------------------------------------------------------------- args/env

def test_kwargs_and_args():
    _, out = run("""
PRINT KWARGS.COUNT
PRINT KWARGS[0]
PRINT ARGS.COUNT
""", args=["one", "two"])
    assert out == "2\none\n3\n"


def test_env_module():
    _, out = run("""
PRINT ENV.OS <> ""
PRINT ENV.HOME <> ""
""")
    assert out == "TRUE\nTRUE\n"


# ---------------------------------------------------------------- declarations

def test_declaration_groups():
    _, out = run("DEFINT a, b, total\na = 2\nb = 3\ntotal = a + b\nPRINT total\n")
    assert out == "5\n"


def test_duplicate_declaration():
    with pytest.raises(CompileError):
        run("DEFINT x\nDEFINT x\n")


# ---------------------------------------------------------------- NULL storage

def test_null_storage_and_isnull():
    _, out = run("""
DEFDICT user
DEFINT idx
DEFSTR name
idx = NULL
PRINT ISNULL(idx)
name = NULL
PRINT ISNULL(name)
idx = 7
PRINT ISNULL(idx)
""")
    assert out == "TRUE\nTRUE\nFALSE\n"


# ---------------------------------------------------------------- console

def test_cls_clears_screen():
    _, out = run("""
PRINT "before"
CLS
PRINT "after"
""")
    assert "\x1b[2J\x1b[H" in out
    assert out.endswith("after\n")
    assert out.index("before") < out.index("\x1b[2J")


def test_cls_takes_no_arguments():
    with pytest.raises(RuntimeAbasicError) as exc_info:
        run("CLS 1\n")
    assert exc_info.value.kind == "ArgumentException"


def test_color_sets_foreground():
    _, out = run("""
COLOR
COLOR 14
PRINT "yellow"
""")
    assert "\x1b[93m" in out
    assert out.endswith("yellow\n")


def test_color_qbasic_palette_mapping():
    _, out = run("COLOR\nCOLOR 1\nPRINT \"blue\"\nCOLOR 4\nPRINT \"red\"\n")
    assert "\x1b[34m" in out      # QBasic 1 (blue) -> ANSI 34
    assert "\x1b[31m" in out      # QBasic 4 (red) -> ANSI 31


def test_color_foreground_and_background():
    _, out = run("COLOR\nCOLOR 15, 1\nPRINT \"status\"\n")
    assert "\x1b[97;44m" in out


def test_color_256_palette():
    _, out = run("COLOR\nCOLOR 200\nPRINT \"x\"\nCOLOR 16, 100\nPRINT \"y\"\n")
    assert "\x1b[38;5;200m" in out
    assert "\x1b[38;5;16;48;5;100m" in out


def test_color_keeps_background_between_statements():
    _, out = run("COLOR\nCOLOR 15, 1\nCOLOR 15\nPRINT \"x\"\n")
    assert "\x1b[97;44m" in out


def test_color_reset():
    _, out = run("COLOR\nCOLOR 3\nCOLOR\nPRINT \"plain\"\n")
    assert out.endswith("\x1b[0mplain\n")


def test_color_range_checked():
    _, _ = run("COLOR\n")
    with pytest.raises(RuntimeAbasicError) as exc_info:
        run("COLOR 256\n")
    assert exc_info.value.kind == "ArgumentException"
    with pytest.raises(RuntimeAbasicError) as exc_info:
        run("COLOR \"red\"\n")
    assert exc_info.value.kind == "TypeException"


def test_color_case_insensitive_keyword():
    _, out = run("COLOR\ncolor 10\nprint \"ok\"\n")
    assert "\x1b[92m" in out


def test_beep_statement():
    _, out = run("BEEP\nPRINT \"x\"\n")
    assert "\a" in out
    assert out.endswith("x\n")


def test_beep_takes_no_arguments():
    with pytest.raises(RuntimeAbasicError) as exc_info:
        run("BEEP 1\n")
    assert exc_info.value.kind == "ArgumentException"


def test_sound_emits_bell():
    _, out = run("SOUND 440, 18.2\n")
    assert "\a" in out


def test_sound_validates_arguments():
    with pytest.raises(RuntimeAbasicError) as exc_info:
        run("SOUND 440\n")
    assert exc_info.value.kind == "ArgumentException"
    with pytest.raises(RuntimeAbasicError) as exc_info:
        run("SOUND 10, 18\n")
    assert exc_info.value.kind == "ArgumentException"
    with pytest.raises(RuntimeAbasicError) as exc_info:
        run("SOUND \"a\", 18\n")
    assert exc_info.value.kind == "TypeException"


# ------------------------------------------------ case-insensitive builtins

def test_builtin_functions_lowercase():
    _, out = run("""
DEFSTR s
s = "hello"
PRINT strlen(s)
PRINT StrLen(s)
PRINT string.repeat("ab", 3)
PRINT String.Repeat("ab", 2)
""")
    assert out == "5\n5\nababab\nabab\n"


def test_builtin_functions_mixed_case_collections():
    _, out = run("""
DEFLIST xs
xs.add("a")
xs.Add("b")
PRINT xs.count
PRINT xs.Count()
DEFDICT d
d.add("k", 5)
PRINT d.contains("k")
PRINT d.count
""")
    assert out == "2\n2\nTRUE\n1\n"


def test_builtin_constants_lowercase():
    _, out = run("PRINT math.pi > 3\nPRINT Pi > 3\n")
    assert out == "TRUE\nTRUE\n"


def test_user_names_stay_case_sensitive():
    with pytest.raises(CompileError):
        run("""
FUNCTION greet() AS STRING
    RETURN "hi"
ENDFUNCTION
DEFSTR s
s = Greet()
""")


def test_semantic_check_accepts_lowercase_builtins():
    from abasic.compiler import semantic_check
    from abasic.parser import parse
    program = parse("DEFSTR s\ns = \"hi\"\nPRINT strlen(s)\n")
    assert semantic_check(program) == []
