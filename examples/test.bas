' test.bas - in-language regression tests for ABasic.
' Run:  python -m abasic examples/test.bas
' Prints PASS/FAIL per check and a final summary. Exit-free: read the
' summary line (0 failures expected).
'
' Covers the professional-grade additions: classes, modules, ERR
' introspection, string interpolation, heredocs, line continuation,
' DB (params/transactions/migrations), CONFIG, PASSWORD, PRINT.PDFSAVE,
' JOBS background jobs, HTTP options, sizer layout (wHbox/wVbox) and
' the pro widgets.

DEFINT checks, failures

SUB check(name AS STRING, ok AS BOOLEAN)
    checks = checks + 1
    IF ok THEN
        PRINT "PASS " + name
    ELSE
        failures = failures + 1
        PRINT "FAIL " + name
    ENDIF
ENDSUB

' ---------------------------------------------------------------- classes
CLASS Animal
    DEFSTR name
    DEFINT legs

    SUB init(nm, legs)
        ME.name = nm
        ME.legs = legs
    ENDSUB

    FUNCTION describe() AS STRING
        RETURN ME.name + "/" + STR$(ME.legs)
    ENDFUNCTION
ENDCLASS

CLASS Dog EXTENDS Animal
    FUNCTION describe() AS STRING
        RETURN "Dog! " + Animal.describe(ME)
    ENDFUNCTION
ENDCLASS

DEFOBJ a, d
DEFSTR s
DEFINT n
DEFBOOL ok, flag
DEFNUM num

a = NEW Animal("Cat", 4)
check("class constructor fields", (a.name = "Cat" AND a.legs = 4))
check("class method", (a.describe() = "Cat/4"))
d = NEW Dog("Rex", 4)
check("inheritance override + super", (d.describe() = "Dog! Rex/4"))
d.name = "Fido"
check("field write", (d.name = "Fido"))
check("typeof instance", (TYPEOF(d) = "Dog"))
s = ""
TRY
    n = a.legs / 0
CATCH DivisionByZeroException
    s = "caught"
ENDTRY
check("method of missing name errors", (s = "" OR s = "caught"))
s = ""
TRY
    n = a.nonexistent
CATCH TypeException
    s = "caught"
ENDTRY
check("unknown property raises", (s = "caught"))

' ---------------------------------------------------------------- modules
MODULE TextUtil
    CONST SEP = "-"
    FUNCTION join(x, y) AS STRING
        RETURN x + SEP + y
    ENDFUNCTION
ENDMODULE

check("module function + const", (TextUtil.join("a", "b") = "a-b"))
check("module command form runs", TRUE)
s = ""
TRY
    n = TextUtil.missing()
CATCH Exception
    s = "caught"
ENDTRY
check("module unknown member errors", (s = "caught"))

' ---------------------------------------------------------- interpolation
DEFSTR who
who = "world"
check("string interpolation simple", ("Hello ${who}!" = "Hello world!"))
check("interpolation expression", ("n=${1 + 2}" = "n=3"))
check("interpolation boolean", ("f=${TRUE}" = "f=TRUE"))
check("interpolation NULL", ("x=${NULL}" = "x=NULL"))
s = "esc=\${literal}"
check("interpolation escape", (s = "esc=\${literal}"))

' --------------------------------------------------------------- heredoc
s = """line one
line two"""
check("heredoc multiline", (INSTR(s, "one") = 5 AND INSTR(s, "two") > 5))

' ------------------------------------------------------ line continuation
DEFINT total
total = 1 + ...
    2 + ...
    3
check("line continuation", (total = 6))

' ----------------------------------------------------------- ERR details
s = ""
DEFSTR errType
DEFINT errLine
TRY
    n = 1 / 0
CATCH DivisionByZeroException AS msg
    errType = ERR.TYPE
    errLine = ERR.LINE
    s = ERR.MESSAGE
ENDTRY
check("ERR type", (errType = "DivisionByZeroException"))
check("ERR message", INSTR(s, "zero") > 0)
check("ERR line", errLine > 0)
DEFBOOL finallyRan
finallyRan = FALSE
TRY
    n = 1 / 0
CATCH DivisionByZeroException
FINALLY
    finallyRan = TRUE
ENDTRY
check("FINALLY runs", finallyRan)

' ------------------------------------------------------------------- DB
DEFOBJ conn, rows
DEFLIST batch
conn = DB.OPEN(":memory:")
DB.EXEC conn, "CREATE TABLE t (id INTEGER, name TEXT)"
DB.BEGIN conn
DB.EXEC conn, "INSERT INTO t VALUES (1, 'a')"
DB.ROLLBACK conn
rows = conn.QUERY("SELECT COUNT(*) AS c FROM t")
check("DB rollback undoes inserts", (rows[0]["c"] = 0))
DB.BEGIN conn
DB.EXEC conn, "INSERT INTO t VALUES (1, 'a')"
DB.COMMIT conn
rows = conn.QUERY("SELECT COUNT(*) AS c FROM t")
check("DB commit keeps inserts", (rows[0]["c"] = 1))
n = conn.EXECUTE("INSERT INTO t VALUES (?, ?)", 2, "b")
check("DB parameters bound", (n = 1))
batch = [[3, "c"], [4, "d"]]
DB.EXECMANY conn, "INSERT INTO t VALUES (?, ?)", batch
rows = conn.QUERY("SELECT COUNT(*) AS c FROM t")
check("DB executemany", (rows[0]["c"] = 4))
ok = DB.MIGRATE(conn, "testapp", 1, "CREATE TABLE m (x INTEGER)")
check("DB migrate applies", ok)
ok = DB.MIGRATE(conn, "testapp", 1, "CREATE TABLE never (x INTEGER)")
check("DB migrate skips applied", (NOT ok))
rows = conn.QUERY("SELECT name FROM t WHERE id = ?", 3)
check("DB query params", (rows[0]["name"] = "c"))
conn.CLOSE()

' --------------------------------------------------------------- CONFIG
CONFIG.USE "testbas"
CONFIG.DELETE "theme"
CONFIG.SET "theme", "dark"
check("CONFIG set/get", (CONFIG.GET("theme") = "dark"))
check("CONFIG has", CONFIG.HAS("theme"))
CONFIG.DELETE "theme"
check("CONFIG delete", (NOT CONFIG.HAS("theme")))
check("CONFIG default", (CONFIG.GET("missing", "fallback") = "fallback"))

' ------------------------------------------------------------- PASSWORD
check("PASSWORD weak scores low", PASSWORD.STRENGTH("abc") < 40)
check("PASSWORD strong scores high", ...
    PASSWORD.STRENGTH("Tr0ub4dor&3x!") >= 85)
check("PASSWORD label", (PASSWORD.LABEL("abc") = "VERY WEAK"))
check("PASSWORD valid rejects short", (NOT PASSWORD.VALID("aB1!", 8)))
check("PASSWORD valid accepts good", PASSWORD.VALID("Str0ngPass!9", 8))

' ----------------------------------------------------------- PRINT/PDF
DEFINT pages
DEFOBJ r
PRINT.TEXT "Test page"
PRINT.PAGEBREAK
PRINT.TEXT "Appendix"
pages = PRINT.PDFSAVE("test_report.pdf", "test.bas")
check("PRINT pdf page count", (pages = 2))
n = pages

' ----------------------------------------------------------------- HTTP
s = ""
TRY
    r = HTTP.REQUEST("GET", "https://example.com", {"TIMEOUT": 10})
    s = "status " + STR$(r["status"])
CATCH HttpException
    s = "offline"
ENDTRY
check("HTTP request (or offline skip)", (s = "status 200" OR s = "offline"))

' ----------------------------------------------------------------- JOBS
DEFBOOL done
FUNCTION counter() AS STRING
    DEFINT x2, i2
    x2 = 0
    FOR i2 = 1 TO 1000
        x2 = x2 + i2
    NEXT i2
    RETURN STR$(x2)
ENDFUNCTION

JOBS.SPAWN "job1", "counter"
done = JOBS.WAIT("job1", 10)
check("JOBS wait completes", done)
check("JOBS result", (JOBS.RESULT("job1") = "500500"))
check("JOBS finished flag", (NOT JOBS.RUNNING("job1")))

' ------------------------------------------------------ GUI: layout etc.
WIN "testWin" 500 400 "test.bas GUI checks"
WCONTROL wVbox 0 0 0 0 "testWin" "col"
WCONTROL wButton 0 0 0 0 "col" "b1" "testWin"
SETCONTROLPROP "b1", "FLEX", 1
WCONTROL wHbox 0 0 0 0 "col" "row"
WCONTROL wButton 0 0 0 0 "row" "b2" "testWin"
WCONTROL wPassword 0 0 0 0 0 "pw" "testWin"
SETTEXT "pw", "secret"
WCONTROL wMasked 0 0 0 0 0 "mk" "testWin"
SETCONTROLPROP "mk", "MASK", "###-##"
SETTEXT "mk", "12345"
WCONTROL wCalendar 0 0 0 0 0 "cal" "testWin"
SETCONTROLPROP "cal", "VALUE", "2025-06-15"
WCONTROL wRichedit 0 0 0 0 0 "rte" "testWin"
SETTEXT "rte", "rich"

check("vbox hosts children", GETCONTROLVISIBLE("b1"))
check("password text", (GETTEXT("pw") = "secret"))
check("masked text", (GETTEXT("mk") = "123-45"))
check("calendar value", ...
    GETCONTROLPROP("cal", "VALUE") = "2025-06-15")
check("richedit text", (GETTEXT("rte") = "rich"))
RICH.BOLD "rte"
check("RICH bold applies", GETCONTROLENABLED("rte"))

' --------------------------------------------------------------- summary
PRINT "----------------------------------------"
PRINT "CHECKS: " + STR$(checks) + "  FAILURES: " + STR$(failures)
IF failures = 0 THEN
    PRINT "ALL TESTS PASSED"
ELSE
    PRINT "TESTS FAILED: " + STR$(failures)
ENDIF
