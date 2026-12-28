"""Language feature tests: classes, modules, ERR introspection, string
interpolation, heredocs, line continuation, TRY/CATCH/FINALLY."""

from abasic.errors import CompileError
from abasic.interpreter import Interpreter
from abasic.parser import parse


def run(src):
    interp = Interpreter(parse(src))
    interp.hoist(interp.program.body)
    interp.run()
    return interp


def test_class_fields_init_methods():
    src = """
DEFOBJ a
CLASS Animal
    DEFSTR name
    DEFINT legs

    SUB init(nm, legs)
        ME.name = nm
        ME.legs = legs
    ENDSUB

    FUNCTION describe() AS STRING
        RETURN ME.name + " has " + STR$(ME.legs) + " legs"
    ENDFUNCTION
ENDCLASS

a = NEW Animal("Cat", 4)
PRINT a.describe()
"""
    import io
    interp = Interpreter(parse(src), out=io.StringIO())
    interp.hoist(interp.program.body)
    interp.run()
    assert interp.out.getvalue() == "Cat has 4 legs\n"


def test_class_inheritance_and_super():
    src = """
DEFOBJ a, d
CLASS Animal
    DEFSTR name
    SUB init(nm)
        ME.name = nm
    ENDSUB
    FUNCTION speak() AS STRING
        RETURN ME.name + " makes a sound"
    ENDFUNCTION
ENDCLASS

CLASS Dog EXTENDS Animal
    FUNCTION speak() AS STRING
        RETURN "Dog: " + Animal.speak(ME)
    ENDFUNCTION
ENDCLASS

d = NEW Dog("Rex")
PRINT d.speak()
a = NEW Animal("Thing")
PRINT a.name
"""
    import io
    interp = Interpreter(parse(src), out=io.StringIO())
    interp.hoist(interp.program.body)
    interp.run()
    assert interp.out.getvalue() == ("Dog: Rex makes a sound\n"
                                     "Thing\n")


def test_class_field_write_and_typeof():
    src = """
DEFOBJ d
CLASS Dog
    DEFSTR name
ENDCLASS
d = NEW Dog()
d.name = "Fido"
PRINT d.name
PRINT TYPEOF(d)
"""
    import io
    interp = Interpreter(parse(src), out=io.StringIO())
    interp.hoist(interp.program.body)
    interp.run()
    assert interp.out.getvalue() == "Fido\nDog\n"


def test_class_const_and_defaults():
    src = """
DEFOBJ p
CLASS Config
    CONST TIMEOUT = 30
    DEFINT retries
ENDCLASS
p = NEW Config()
PRINT STR$(p.TIMEOUT)
PRINT STR$(p.retries)
"""
    import io
    interp = Interpreter(parse(src), out=io.StringIO())
    interp.hoist(interp.program.body)
    interp.run()
    assert interp.out.getvalue() == "30\n0\n"


def test_class_method_error_messages():
    src = """
DEFOBJ d
CLASS Dog
    FUNCTION speak() AS STRING
        RETURN "woof"
    ENDFUNCTION
ENDCLASS
d = NEW Dog()
s = d.speak
"""
    try:
        interp = Interpreter(parse(src))
        interp.hoist(interp.program.body)
        interp.run()
        raise AssertionError("expected an error")
    except Exception as exc:
        assert "call it as" in str(exc)


def test_module_scope_functions_subs_consts():
    src = """
DEFOBJ unused
MODULE Geo
    CONST SCALE = 2
    FUNCTION area(w, h) AS NUMBER
        RETURN w * h * SCALE
    ENDFUNCTION
    SUB ping()
        PRINT "pong"
    ENDSUB
ENDMODULE
PRINT STR$(Geo.area(3, 4))
Geo.ping()
PRINT STR$(Geo.SCALE)
"""
    import io
    interp = Interpreter(parse(src), out=io.StringIO())
    interp.hoist(interp.program.body)
    interp.run()
    assert interp.out.getvalue() == "24.0\npong\n2\n"


def test_module_command_form():
    src = """
MODULE Counter
    SUB reset()
        PRINT "reset"
    ENDSUB
ENDMODULE
COUNTER.RESET
"""
    import io
    interp = Interpreter(parse(src), out=io.StringIO())
    interp.hoist(interp.program.body)
    interp.run()
    assert interp.out.getvalue() == "reset\n"


def test_module_name_collision_with_globals():
    src = """
MODULE Math2
    FUNCTION dbl(x) AS NUMBER
        RETURN x * 2
    ENDFUNCTION
ENDMODULE
FUNCTION dbl(x AS NUMBER) AS NUMBER
    RETURN x
ENDFUNCTION
PRINT STR$(dbl(5))
PRINT STR$(Math2.dbl(5))
"""
    import io
    interp = Interpreter(parse(src), out=io.StringIO())
    interp.hoist(interp.program.body)
    interp.run()
    assert interp.out.getvalue() == "5.0\n10.0\n"


def test_err_introspection_and_finally():
    src = """
DEFSTR x
TRY
    x = 1 / 0
CATCH DivisionByZeroException AS msg
    PRINT "caught: " + msg
    PRINT ERR.TYPE
    PRINT STR$(ERR.LINE)
    PRINT STR$(ERR.COL > 0)
    PRINT STR$(ERR.STACK.COUNT > 0)
FINALLY
    PRINT "finally ran"
ENDTRY
"""
    import io
    interp = Interpreter(parse(src), out=io.StringIO())
    interp.hoist(interp.program.body)
    interp.run()
    lines = interp.out.getvalue().splitlines()
    assert lines[0] == "caught: division by zero"
    assert lines[1] == "DivisionByZeroException"
    assert lines[3] == "FALSE"
    assert lines[4] == "FALSE"
    assert lines[5] == "finally ran"


def test_finally_runs_on_propagation():
    src = """
DEFINT x
SUB boom()
    x = 1 / 0
ENDSUB
TRY
    TRY
        boom()
    FINALLY
        PRINT "inner finally"
    ENDTRY
CATCH DivisionByZeroException
    PRINT "outer catch"
ENDTRY
"""
    import io
    interp = Interpreter(parse(src), out=io.StringIO())
    interp.hoist(interp.program.body)
    interp.run()
    assert interp.out.getvalue() == "inner finally\nouter catch\n"


def test_string_interpolation():
    src = """
DEFSTR name, s
DEFBOOL flag
DEFINT n
name = "World"
flag = TRUE
n = 7
PRINT "Hello ${name}! n=${n + 1} flag=${flag} esc=\\${literal}"
s = "${name} has ${STRLEN(name)} chars"
PRINT s
"""
    import io
    interp = Interpreter(parse(src), out=io.StringIO())
    interp.hoist(interp.program.body)
    interp.run()
    assert interp.out.getvalue() == (
        "Hello World! n=8 flag=TRUE esc=${literal}\n"
        "World has 5 chars\n")


def test_heredoc_triple_quoted():
    src = (
        'DEFSTR sql\n'
        'sql = """SELECT *\n'
        "FROM users\n"
        'WHERE active = 1"""\n'
        "PRINT sql\n"
    )
    import io
    interp = Interpreter(parse(src), out=io.StringIO())
    interp.hoist(interp.program.body)
    interp.run()
    assert interp.out.getvalue() == ("SELECT *\nFROM users\n"
                                     "WHERE active = 1\n")


def test_line_continuation():
    src = """
DEFINT total
DEFSTR s
total = 1 + ...
    2 + ...
    3
s = "a" + ...
    "b"
PRINT STR$(total)
PRINT s
"""
    import io
    interp = Interpreter(parse(src), out=io.StringIO())
    interp.hoist(interp.program.body)
    interp.run()
    assert interp.out.getvalue() == "6\nab\n"


def test_unknown_class_and_module_errors():
    src = "DEFOBJ x\nx = NEW Missing()\n"
    try:
        interp = Interpreter(parse(src))
        interp.hoist(interp.program.body)
        interp.run()
        raise AssertionError("expected CompileError")
    except CompileError as exc:
        assert "unknown class 'Missing'" in str(exc)

    src2 = """
MODULE M1
    FUNCTION f() AS INTEGER
        RETURN 1
    ENDFUNCTION
ENDMODULE
M2.f()
"""
    try:
        interp = Interpreter(parse(src2))
        interp.hoist(interp.program.body)
        interp.run()
        raise AssertionError("expected CompileError")
    except Exception as exc:
        assert ("unknown" in str(exc) or "not declared" in str(exc))
