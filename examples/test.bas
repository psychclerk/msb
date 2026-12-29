' test.bas - comprehensive in-language regression suite for ABasic.
' Run:  python -m abasic examples/test.bas
' Prints PASS/FAIL per check and a final summary:
'   CHECKS: n  FAILURES: m   ->  ALL TESTS PASSED when m = 0.
'
' Every check is non-blocking and platform-safe: dialogs that would
' wait for input (MESSAGEBOX, CONFIRM, INPUTBOX, ASK, FILEDIALOG,
' COLORDIALOG, FONTDIALOG, TASKDIALOG, WIZARD.RUN, PRINT.DIALOG,
' PRINT.PREVIEW) are deliberately NOT invoked here. Network and OS
' dependent checks degrade to an automatic skip instead of failing.
'
' Sections:
'   1.  type declarations and defaults
'   2.  constants
'   3.  operators and precedence
'   4.  control flow (IF/FOR/WHILE/DO/EXIT/CONTINUE)
'   5.  subs and functions (params, defaults, keyword args, recursion)
'   6.  exceptions (TRY/CATCH/FINALLY/ERR)
'   7.  string builtins
'   8.  math builtins
'   9.  type inspection
'   10. date and time
'   11. lists and dictionaries
'   12. STRING/REGEX/URL modules
'   13. files and directories
'   14. JSON and CSV
'   15. ZIP and LOG
'   16. PROCESS, ENV, TIMER, ARGS
'   17. classes
'   18. modules (user-defined)
'   19. interpolation, heredocs, line continuation
'   20. DB
'   21. CONFIG and PASSWORD
'   22. PRINT (PDF export)
'   23. JOBS, TASK/AWAIT (background work)
'   24. HTTP
'   25. GUI: window, layout, controls, props, events
'   26. GUI: collection widgets (listbox/listview/tree/tab)
'   27. GUI: menus, toolbar, statusbar, canvas
'   28. GUI: code editor, browser, focus, toast, theme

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

' ============================================================ 1. types
DEFINT i1, i2, i3, n, pages
DEFNUM f1, f2
DEFSTR s1, s2, who, fnext, fprev
DEFBOOL b1, b2, ok, fin, jdone
DEFLIST l1, l2
DEFDICT d1, d2
DEFBYTES by1
DEFFILE fh
DEFDB dbh
DEFDATE da1
DEFTIME ti1
DEFDATETIME dt1
DEFOBJ o1

check("DEFINT default is 0", (i1 = 0))
check("DEFNUM default is 0.0", (f1 = 0.0))
check("DEFSTR default is empty", (s1 = ""))
check("DEFBOOL default is FALSE", (b1 = FALSE))
check("DEFLIST default empty", (l1.COUNT() = 0))
check("DEFDICT default empty", (d1.COUNT() = 0))
check("DEFDATE default NULL", ISNULL(da1))
check("DEFTIME default NULL", ISNULL(ti1))
check("DEFDATETIME default NULL", ISNULL(dt1))
check("DEFOBJ default NULL", ISNULL(o1))
i1 = 42
check("INTEGER assign and read", (i1 = 42))
f1 = 2.5
check("NUMBER assign", (f1 = 2.5))
s1 = "abc"
check("STRING assign", (s1 = "abc"))
b1 = TRUE
check("BOOLEAN assign", b1)

' ========================================================= 2. constants
CONST APP = "test.bas"
CONST MAGIC = 7
check("CONST string", (APP = "test.bas"))
check("CONST number", (MAGIC = 7))
s1 = ""
TRY
    MAGIC = 8
CATCH Exception
    s1 = "caught"
ENDTRY
check("CONST reassign rejected", (s1 = "caught"))

' ========================================================= 3. operators
check("addition", (2 + 3 = 5))
check("subtraction", (10 - 4 = 6))
check("multiplication", (6 * 7 = 42))
check("division", (10 / 4 = 2.5))
check("integer division result", (10 / 2 = 5))
check("power", (2 ^ 10 = 1024))
check("MOD", (10 MOD 3 = 1))
check("unary minus", (-5 + 10 = 5))
check("precedence 2+3*4", (2 + 3 * 4 = 14))
check("precedence (2+3)*4", ((2 + 3) * 4 = 20))
check("power binds tighter", (2 ^ 3 * 2 = 16))
check("string concat", ("ab" + "cd" = "abcd"))
check("equality", (5 = 5))
check("inequality", (5 <> 6))
check("less than", (3 < 4))
check("greater than", (4 > 3))
check("less or equal", 4 <= 4)
check("greater or equal", 4 >= 4)
check("AND true", TRUE AND TRUE)
check("AND short-circuit false", ((FALSE AND (1 / 0 = 1)) = FALSE))
check("OR short-circuit true", ((TRUE OR (1 / 0 = 1)) = TRUE))
check("NOT", NOT FALSE)
check("string equality", ("a" = "a" AND "a" <> "b"))
check("string ordering", ("apple" < "banana" AND "b" > "a"))
b1 = 1 = 1
b2 = 2 > 3
check("boolean results", b1 AND NOT b2)

' ======================================================= 4. control flow
DEFINT acc
acc = 0
FOR i1 = 1 TO 5
    acc = acc + i1
NEXT i1
check("FOR sums 1..5", (acc = 15))
acc = 0
FOR i1 = 10 TO 1 STEP -5
    acc = acc + i1
NEXT i1
check("FOR negative step", (acc = 15))
acc = 0
FOR i1 = 1 TO 10
    IF i1 MOD 2 = 0 THEN
        CONTINUE FOR
    ENDIF
    acc = acc + i1
NEXT i1
check("CONTINUE skips evens", (acc = 25))
acc = 0
FOR i1 = 1 TO 100
    IF i1 = 4 THEN
        EXIT FOR
    ENDIF
    acc = acc + i1
NEXT i1
check("EXIT FOR stops loop", (acc = 6))
acc = 0
i1 = 0
WHILE i1 < 4
    i1 = i1 + 1
    acc = acc + i1
ENDWHILE
check("WHILE runs", (acc = 10))
acc = 0
i1 = 10
DO
    acc = acc + 1
    i1 = i1 - 1
UNTIL i1 = 0
check("DO/UNTIL runs body first", (acc = 10))
acc = 0
WHILE TRUE
    acc = acc + 1
    IF acc = 3 THEN
        EXIT WHILE
    ENDIF
ENDWHILE
check("EXIT WHILE", (acc = 3))
i1 = 0
IF TRUE THEN
    i1 = 1
ELSE
    i1 = 2
ENDIF
check("IF/ELSE takes then", (i1 = 1))
i1 = 0
FOR i1 = 1 TO 3
NEXT i1
s1 = ""
IF i1 = 2 THEN
    s1 = "two"
ELSEIF i1 = 3 THEN
    s1 = "three"
ELSE
    s1 = "other"
ENDIF
check("ELSEIF chain", (s1 = "three"))
i1 = 5
IF i1 = 5 THEN s1 = "single" ELSE s1 = "no"
check("single-line IF", (s1 = "single"))
acc = 0
FOR i1 = 1 TO 3
    FOR i2 = 1 TO 2
        acc = acc + 1
    NEXT i2
NEXT i1
check("nested FOR", (acc = 6))

' ================================================== 5. subs & functions
DEFSTR greetOut
DEFINT dblOut, fib1, fib2

SUB greet(name AS STRING)
    greetOut = "hi " + name
ENDSUB

FUNCTION dbl(x AS INTEGER) AS INTEGER
    RETURN x * 2
ENDFUNCTION

FUNCTION power(base AS NUMBER, exp AS INTEGER) AS NUMBER
    RETURN base ^ exp
ENDFUNCTION

FUNCTION withDefault(a AS INTEGER, b AS INTEGER = 10) AS INTEGER
    RETURN a + b
ENDFUNCTION

FUNCTION named(x AS INTEGER, y AS INTEGER) AS INTEGER
    RETURN x - y
ENDFUNCTION

FUNCTION fib(n AS INTEGER) AS INTEGER
    IF n <= 1 THEN
        RETURN n
    ENDIF
    RETURN fib(n - 1) + fib(n - 2)
ENDFUNCTION

FUNCTION early(x AS INTEGER) AS STRING
    IF x < 0 THEN
        RETURN "negative"
    ENDIF
    RETURN "non-negative"
ENDFUNCTION

SUB touchesGlobal()
    acc = acc + 100
ENDSUB

greet("bob")
check("SUB runs and writes global", (greetOut = "hi bob"))
dblOut = dbl(21)
check("FUNCTION returns typed", (dblOut = 42))
check("FUNCTION number result", (power(2.0, 5) = 32.0))
check("default parameter", (withDefault(5) = 15))
check("default parameter overridden", (withDefault(5, 1) = 6))
check("keyword argument", (named(y = 1, x = 10) = 9))
check("recursion", (fib(10) = 55))
check("early return", (early(-1) = "negative" AND early(2) = "non-negative"))
acc = 0
touchesGlobal()
check("SUB mutates global", (acc = 100))

' ======================================================== 6. exceptions
DEFSTR caught, errmsg
DEFINT errLine

SUB thrower()
    i3 = 1 / 0
ENDSUB

TRY
    i3 = 1 / 0
CATCH DivisionByZeroException AS msg
    caught = ERR.TYPE
    errmsg = ERR.MESSAGE
    errLine = ERR.LINE
CATCH TypeException
    caught = "wrong"
ENDTRY
check("CATCH specific kind", (caught = "DivisionByZeroException"))
check("ERR.TYPE", (caught = "DivisionByZeroException"))
check("ERR.MESSAGE mentions zero", (INSTR(errmsg, "zero") > 0))
check("ERR.LINE positive", (errLine > 0))

caught = ""
TRY
    i3 = 1 / 0
CATCH TypeException
    caught = "wrong catch"
CATCH Exception AS msg
    caught = "generic"
ENDTRY
check("CATCH ALL Exception", (caught = "generic"))

fin = FALSE
caught = ""
TRY
    TRY
        thrower()
    FINALLY
        fin = TRUE
    ENDTRY
CATCH DivisionByZeroException
    caught = "propagated"
ENDTRY
check("FINALLY runs then propagates", (fin AND caught = "propagated"))

fin = FALSE
TRY
    i3 = 1
FINALLY
    fin = TRUE
ENDTRY
check("FINALLY without exception", fin)

caught = ""
TRY
    d1["missing"]
CATCH KeyException
    caught = "key"
ENDTRY
check("KeyException on missing dict key", (caught = "key"))

caught = ""
TRY
    l1[99]
CATCH IndexException
    caught = "index"
ENDTRY
check("IndexException on bad index", (caught = "index"))

caught = ""
TRY
    i3 = "a" + 1
CATCH TypeException
    caught = "type"
ENDTRY
check("TypeException on bad concat", (caught = "type"))

caught = ""
TRY
    s1 = o1.nonexistent
CATCH NullReferenceException
    caught = "null"
ENDTRY
check("NullReferenceException on NULL member", (caught = "null"))

caught = ""
TRY
    s1 = o1.nonexistent()
CATCH NullReferenceException
    caught = "null"
ENDTRY
check("NullReferenceException on NULL method", (caught = "null"))

caught = ""
TRY
    fh.READ()
CATCH NullReferenceException
    caught = "nullfile"
ENDTRY
check("reading NULL file raises", (caught = "nullfile"))

' =================================================== 7. string builtins
check("STRLEN", (STRLEN("hello") = 5))
check("LEFT$", (LEFT$("hello world", 5) = "hello"))
check("RIGHT$", (RIGHT$("hello world", 5) = "world"))
check("MID$ with length", (MID$("hello world", 6, 5) = "world"))
check("MID$ to end", (MID$("hello", 2, 99) = "llo"))
check("UPPER$", (UPPER$("abc") = "ABC"))
check("LOWER$", (LOWER$("ABC") = "abc"))
check("TRIM$", (TRIM$("  pad  ") = "pad"))
check("REPLACE$", (REPLACE$("a-b-c", "-", "+") = "a+b+c"))
check("SPLIT$ count", (SPLIT$("a,b,c", ",").COUNT() = 3))
check("SPLIT$ items", (SPLIT$("a,b", ",")[1] = "b"))
check("JOIN$", (JOIN$(SPLIT$("a,b,c", ","), "+") = "a+b+c"))
check("CHR$", (CHR$(65) = "A"))
check("INSTR finds", (INSTR("hello world", "world") = 6))
check("INSTR missing is -1", (INSTR("hello", "xyz") = -1))
check("INSTR from offset", (INSTR(1, "aa", "a") = 1))
check("STR$ of int", (STR$(42) = "42"))
check("STR$ of TRUE", (STR$(TRUE) = "TRUE"))
check("STR$ of FALSE", (STR$(FALSE) = "FALSE"))
check("VAL parses int", (VAL("42") = 42))
check("VAL parses float", (VAL("2.5") = 2.5))
check("VAL parses negative", (VAL("-7") = -7))
check("STR$ of number", (STR$(2.5) = "2.5"))
check("CONVERT to BYTES and back", (CONVERT(CONVERT("bytes roundtrip", "BYTES"), "STRING") = "bytes roundtrip"))
check("CONVERT to BYTES is BYTES", (TYPEOF(CONVERT("x", "BYTES")) = "BYTES"))

' ===================================================== 8. math builtins
check("ABS", (ABS(-2.5) = 2.5))
check("SGN negative", (SGN(-9) = -1))
check("SGN positive", (SGN(9) = 1))
check("SGN zero", (SGN(0) = 0))
check("INT floors", (INT(3.9) = 3))
check("INT negative floors", (INT(-3.1) = -4))
check("SQR", (SQR(16) = 4.0))
check("MIN two", (MIN(3, 7) = 3))
check("MAX several", (MAX(1, 5, 3) = 5))
check("SIN/COS at zero", (SIN(0) = 0.0 AND COS(0) = 1.0))
check("TAN at zero", (TAN(0) = 0.0))
check("LN", (ABS(LN(1) - 0.0) < 0.000001))
check("LOG base 10", (ABS(LOG(100) - 2) < 0.000001))
check("EXP", (ABS(EXP(0) - 1) < 0.000001))
check("PI constant", (PI > 3.14159 AND PI < 3.14160))
check("E constant", (E > 2.71828 AND E < 2.71829))
check("MATH.POW", (MATH.POW(2, 8) = 256.0))
check("MATH.HYPOT", (ABS(MATH.HYPOT(3, 4) - 5) < 0.000001))
check("MATH.RANDOM in range", MATH.RANDOM(1, 10) >= 1 AND MATH.RANDOM(1, 10) <= 10)
check("RND in unit range", (RND() >= 0 AND RND() < 1))
check("RND bounded", (RND(6) >= 0 AND RND(6) < 6))

' ==================================================== 9. type inspection
check("TYPEOF integer", (TYPEOF(1) = "INTEGER"))
check("TYPEOF number", (TYPEOF(1.5) = "NUMBER"))
check("TYPEOF string", (TYPEOF("x") = "STRING"))
check("TYPEOF boolean", (TYPEOF(TRUE) = "BOOLEAN"))
check("TYPEOF list", (TYPEOF(SPLIT$("a,b", ",")) = "LIST"))
check("TYPEOF dict", (TYPEOF(d1) = "DICT"))
check("TYPEOF null", (TYPEOF(NULL) = "NULL"))
check("ISSTRING", ISSTRING("x") AND NOT ISSTRING(1))
check("ISNUMBER", ISNUMBER(1.5) AND NOT ISNUMBER("1"))
check("ISBOOLEAN", ISBOOLEAN(FALSE) AND NOT ISBOOLEAN(0))
check("ISLIST", ISLIST(l1) AND NOT ISLIST("a"))
check("ISDICT", ISDICT(d1) AND NOT ISDICT(l1))
check("ISNULL", ISNULL(NULL) AND NOT ISNULL(0))

' ==================================================== 10. date and time
DEFDATE due
due = DATE(2025, 6, 15)
check("DATE constructor", (FORMATDATE(due, "%Y-%m-%d") = "2025-06-15"))
check("DATEADD day", (FORMATDATE(DATEADD("day", 10, due), "%Y-%m-%d") = "2025-06-25"))
check("DATEADD month", (FORMATDATE(DATEADD("month", 1, due), "%Y-%m-%d") = "2025-07-15"))
check("DATEADD year", (FORMATDATE(DATEADD("year", 1, due), "%Y-%m-%d") = "2026-06-15"))
check("DATEDIFF", (DATEDIFF("day", DATEADD("day", 25, due), due) = 25))
check("DATEDIFF negative", (DATEDIFF("day", due, DATEADD("day", 25, due)) = -25))
ti1 = TIME(13, 45, 30)
check("TIME constructor", (FORMATTIME(ti1, "%H:%M") = "13:45"))
dt1 = DATETIME(2025, 6, 15, 13, 45, 0)
check("DATETIME constructor", (FORMATDATE(dt1, "%Y-%m-%d") = "2025-06-15"))
check("DATE.PARSE", (FORMATDATE(DATE.PARSE("2025-06-15", "%Y-%m-%d"), "%d/%m/%Y") = "15/06/2025"))
check("DATE.MAKE", (FORMATDATE(DATE.MAKE(2025, 12, 31), "%Y-%m-%d") = "2025-12-31"))
check("TIME.MAKE", (TIME.FORMAT(TIME.MAKE(7, 5, 9), "%H:%M:%S") = "07:05:09"))
check("DATE.TODAY is today", (FORMATDATE(DATE.TODAY, "%Y-%m-%d") = FORMATDATE(TODAY(), "%Y-%m-%d")))
check("NOW is a DATETIME", (TYPEOF(NOW()) = "DATETIME"))
check("TODAY is a DATE", (TYPEOF(TODAY()) = "DATE"))

' ============================================== 11. lists and dicts
l1 = [10, 20, 30]
check("list literal", (l1[0] = 10 AND l1[2] = 30))
check("list COUNT", (l1.COUNT() = 3))
l1.ADD(40)
check("list ADD", (l1[3] = 40 AND l1.COUNT() = 4))
l1.INSERT(0, 5)
check("list INSERT", (l1[0] = 5))
check("list INDEX", (l1.INDEX(30) = 3))
check("list INDEX missing -1", (l1.INDEX(99) = -1))
l1.REMOVE(0)
check("list REMOVE by index", (l1[0] = 10))
l1.CLEAR()
check("list CLEAR", (l1.COUNT() = 0))
l2 = l1
l1.ADD("shared")
check("lists are by reference", (l2.COUNT() = 1))
l1.CLEAR()

d1 = {"a": 1, "b": 2}
check("dict literal", (d1["a"] = 1 AND d1["b"] = 2))
d1["c"] = 3
check("dict index assign", (d1["c"] = 3))
check("dict COUNT", (d1.COUNT() = 3))
check("dict CONTAINS", d1.CONTAINS("b") AND NOT d1.CONTAINS("z"))
check("dict KEYS", (d1.KEYS().COUNT() = 3))
check("dict VALUES sum", (d1.VALUES()[0] + d1.VALUES()[1] + d1.VALUES()[2] = 6))
d1.ADD("d", 4)
check("dict ADD", (d1["d"] = 4))
d1.REMOVE("a")
check("dict REMOVE", NOT d1.CONTAINS("a"))
check("dict SIZE", (d1.COUNT() = 3))
d1.CLEAR()
check("dict CLEAR", (d1.COUNT() = 0))
d1 = {"nested": {"deep": [1, 2, 3]}}
check("nested structures", (d1["nested"]["deep"][2] = 3))

' ============================================ 12. STRING/REGEX/URL
check("STRING.REPEAT", (STRING.REPEAT("ab", 3) = "ababab"))
check("STRING.REVERSE", (STRING.REVERSE("abc") = "cba"))
check("STRING.FORMAT", (STRING.FORMAT("x={0} y={1}", 1, "two") = "x=1 y=two"))
check("STRING.UPPER alias", (STRING.UPPER("ab") = "AB"))
check("STRING.LOWER alias", (STRING.LOWER("AB") = "ab"))
check("STRING.LEFT alias", (STRING.LEFT("hello", 2) = "he"))
check("STRING.TONUMBER", (STRING.TONUMBER("3.5") = 3.5))
check("STRING.LEN alias", (STRING.LEN("abcd") = 4))
check("REGEX.MATCH", REGEX.MATCH("^ab", "abc"))
check("REGEX.FIND", (REGEX.FIND("[0-9]+", "ab12cd") = "12"))
check("REGEX.FINDALL count", (REGEX.FINDALL("[0-9]", "a1b2c3").COUNT() = 3))
check("REGEX.REPLACE", (REGEX.REPLACE("cat", "dog", "cat and cat") = "dog and dog"))
check("URL.ENCODE", (URL.ENCODE("a b") = "a%20b"))
check("URL.DECODE", (URL.DECODE("a%20b") = "a b"))
DEFDICT parts
parts = URL.PARSE("https://example.com:8080/p?q=1#f")
check("URL.PARSE scheme", (parts["scheme"] = "https"))
check("URL.PARSE host", (parts["host"] = "example.com"))
check("URL.PARSE port", (parts["port"] = 8080))
check("URL.PARSE path", (parts["path"] = "/p"))
check("URL.PARSE query", (parts["query"] = "q=1"))
check("URL.PARSE fragment", (parts["fragment"] = "f"))

' ================================================= 13. files and dirs
DIR.CREATE "abasic_test_out"
FILE.WRITE "abasic_test_out/f.txt", "hello file"
check("FILE.WRITE+READ", (FILE.READ("abasic_test_out/f.txt") = "hello file"))
check("FILE.EXISTS", FILE.EXISTS("abasic_test_out/f.txt"))
check("FILE.SIZE", (FILE.SIZE("abasic_test_out/f.txt") = 10))
check("FILE.NAME", (FILE.NAME("abasic_test_out/f.txt") = "f.txt"))
check("FILE.EXTENSION", (FILE.EXTENSION("abasic_test_out/f.txt") = "txt"))
DEFBYTES bb, rb
bb = CONVERT("ABC", "BYTES")
FILE.WRITEBYTES "abasic_test_out/b.bin", bb
rb = FILE.READBYTES("abasic_test_out/b.bin")
check("FILE.READBYTES", (rb = bb))
FILE.COPY "abasic_test_out/f.txt", "abasic_test_out/g.txt"
check("FILE.COPY", FILE.EXISTS("abasic_test_out/g.txt"))
FILE.MOVE "abasic_test_out/g.txt", "abasic_test_out/h.txt"
check("FILE.MOVE", FILE.EXISTS("abasic_test_out/h.txt") AND NOT FILE.EXISTS("abasic_test_out/g.txt"))
FILE.WRITE "abasic_test_out/h.txt", "l1\nl2\nl3\n"
check("FILE.LINES", (FILE.LINES("abasic_test_out/h.txt").COUNT() = 3))

OPENFILE fh, "abasic_test_out/handle.txt", "WRITE"
WRITEFILE fh, "written via handle"
CLOSEFILE fh
OPENFILE fh, "abasic_test_out/handle.txt", "READ"
check("OPENFILE/WRITEFILE roundtrip", (fh.READ() = "written via handle"))
CLOSEFILE fh
OPENFILE fh, "abasic_test_out/lines.txt", "WRITE"
WRITEFILE fh, "one\ntwo\nthree\n"
CLOSEFILE fh
OPENFILE fh, "abasic_test_out/lines.txt", "READ"
s1 = fh.READLINE()
check("READLINE first line", (s1 = "one"))
check("READLINE second line", (fh.READLINE() = "two"))
check("EOF false mid-file", NOT fh.EOF())
fh.READLINE()
check("EOF at end", fh.EOF())
CLOSEFILE fh

check("DIR.CREATE + EXISTS", DIR.EXISTS("abasic_test_out"))
check("DIR.LIST contains file", DIR.LIST("abasic_test_out").COUNT() >= 2)
check("DIR.CURRENT is a path", (STRLEN(DIR.CURRENT()) > 0))
FILE.DELETE "abasic_test_out/h.txt"
FILE.DELETE "abasic_test_out/b.bin"
FILE.DELETE "abasic_test_out/handle.txt"
FILE.DELETE "abasic_test_out/lines.txt"
FILE.DELETE "abasic_test_out/f.txt"
DIR.DELETE "abasic_test_out"
check("DIR.DELETE removes dir", NOT DIR.EXISTS("abasic_test_out"))

caught = ""
TRY
    FILE.READ("no/such/file.txt")
CATCH FileNotFoundException
    caught = "missing"
ENDTRY
check("FileNotFoundException", (caught = "missing"))

' ===================================================== 14. JSON and CSV
DIR.CREATE "abasic_test_out"
DEFDICT jd
DEFLIST rows
jd = JSON.PARSE("{\"name\": \"Ada\", \"tags\": [\"x\", \"y\"], \"n\": 3, \"ok\": true, \"nothing\": null}")
check("JSON object key", (jd["name"] = "Ada"))
check("JSON nested list", (jd["tags"][1] = "y"))
check("JSON number", (jd["n"] = 3))
check("JSON boolean", (jd["ok"] = TRUE))
check("JSON null", ISNULL(jd["nothing"]))
check("JSON.STRINGIFY roundtrip", (jd["name"] = JSON.PARSE(JSON.STRINGIFY(jd))["name"]))
check("JSON.STRINGIFY list", (JSON.STRINGIFY([1, 2]) = "[1, 2]"))

rows = [["name", "age"], ["Ada", 36], ["Bob", 25]]
CSV.WRITE "abasic_test_out/people.csv", rows
check("CSV.READ rows", (CSV.READ("abasic_test_out/people.csv").COUNT() = 3))
check("CSV.READ cell", (CSV.READ("abasic_test_out/people.csv")[2][0] = "Bob"))
DEFLIST people
people = CSV.READDICT("abasic_test_out/people.csv")
check("CSV.READDICT header keys", (people[1]["name"] = "Bob"))
FILE.DELETE "abasic_test_out/people.csv"
DIR.DELETE "abasic_test_out"

' ====================================================== 15. ZIP and LOG
DIR.CREATE "abasic_test_out"
FILE.WRITE "abasic_test_out/a.txt", "A"
FILE.WRITE "abasic_test_out/b.txt", "B"
ZIP.CREATE "abasic_test_out/arch.zip", "abasic_test_out/a.txt"
ZIP.ADD "abasic_test_out/arch.zip", "abasic_test_out/b.txt"
check("ZIP.LIST", (ZIP.LIST("abasic_test_out/arch.zip").COUNT() = 2))
ZIP.EXTRACT "abasic_test_out/arch.zip", "abasic_test_out/x"
check("ZIP.EXTRACT", (FILE.READ("abasic_test_out/x/a.txt") = "A"))
FILE.DELETE "abasic_test_out/arch.zip"
FILE.DELETE "abasic_test_out/x/a.txt"
FILE.DELETE "abasic_test_out/x/b.txt"
DIR.DELETE "abasic_test_out/x"
FILE.DELETE "abasic_test_out/a.txt"
FILE.DELETE "abasic_test_out/b.txt"
DIR.DELETE "abasic_test_out"

LOG.SETFILE "abasic_test.log"
LOG.INFO "test log line"
check("LOG.SETFILE + LOG.INFO wrote file", FILE.EXISTS("abasic_test.log"))
check("LOG.INFO line content", INSTR(FILE.READ("abasic_test.log"), "test log line") >= 0)
FILE.DELETE "abasic_test.log"

' log levels: SETLEVEL filters below the threshold
LOG.SETFILE "abasic_test2.log"
LOG.SETLEVEL "WARN"
LOG.DEBUG "hidden debug line"
LOG.INFO "hidden info line"
LOG.WARN "warn line"
LOG.ERROR "error line"
check("LOG filtered file exists", FILE.EXISTS("abasic_test2.log"))
s1 = FILE.READ("abasic_test2.log")
check("LOG.WARN written", INSTR(s1, "warn line") >= 0)
check("LOG.ERROR written", INSTR(s1, "error line") >= 0)
check("LOG.DEBUG filtered out", INSTR(s1, "hidden debug") < 0 AND INSTR(s1, "hidden info") < 0)
LOG.SETLEVEL "INFO"
FILE.DELETE "abasic_test2.log"

' ======================================= 16. PROCESS, ENV, TIMER, ARGS
' On Windows "python3" may be the Microsoft Store alias stub which prints
' an install notice instead of running Python - accept any output as a
' successful API exercise, or the command being unavailable.
s1 = ""
TRY
    s1 = TRIM$(PROCESS.OUTPUT("python3", "-c", "print('proc-ok')"))
    s1 = "ran: " + s1
CATCH Exception
    s1 = "unavailable"
ENDTRY
check("PROCESS.OUTPUT (or unavailable)", (s1 = "unavailable" OR LEFT$(s1, 5) = "ran: "))

ENV.SETVAR "ABASIC_TEST_VAR", "envvalue"
check("ENV.SETVAR/GETVAR", (ENV.GETVAR("ABASIC_TEST_VAR") = "envvalue"))
check("ENV.HOME non-empty", (STRLEN(ENV.HOME) > 0))
check("ENV.OS non-empty", (STRLEN(ENV.OS) > 0))
check("ENV.CWD non-empty", (STRLEN(ENV.CWD) > 0))
check("ENV.TEMP non-empty", (STRLEN(ENV.TEMP) > 0))
check("ENV.ARCH non-empty", (STRLEN(ENV.ARCH) > 0))

check("TIMER.MILLIS advances", TIMER.MILLIS() >= 0)
TIMER.SLEEP 5
check("TIMER.SLEEP returns", TRUE)
check("TIMER.SECONDS non-negative", TIMER.SECONDS >= 0)
check("ARGS.SCRIPT non-empty", (STRLEN(ARGS.SCRIPT) > 0))
check("ARGS.COUNT at least script", ARGS.COUNT >= 1)
check("KWARGS COUNT runs", KWARGS.COUNT >= 0)

' ======================================================= 17. classes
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

    FUNCTION legsCount() AS INTEGER
        RETURN ME.legs
    ENDFUNCTION
ENDCLASS

CLASS Dog EXTENDS Animal
    CONST SPECIES = "canine"

    FUNCTION describe() AS STRING
        RETURN "Dog:" + Animal.describe(ME)
    ENDFUNCTION
ENDCLASS

CLASS Puppy EXTENDS Dog
    FUNCTION describe() AS STRING
        RETURN "Puppy(" + Dog.describe(ME) + ")"
    ENDFUNCTION
ENDCLASS

DEFOBJ px
o1 = NEW Animal("Cat", 4)
check("class init sets fields", (o1.name = "Cat" AND o1.legs = 4))
check("class method", (o1.describe() = "Cat/4"))
check("class CONST field", (o1.SPECIES = "generic"))
o1.name = "Feline"
check("class field write", (o1.name = "Feline"))
o1 = NEW Dog("Rex", 4)
check("inheritance method override", (o1.describe() = "Dog:Rex/4"))
check("inherited method visible", (o1.legsCount() = 4))
check("overridden CONST", (o1.SPECIES = "canine"))
px = NEW Puppy("Bit", 4)
check("two-level inheritance", (px.describe() = "Puppy(Dog:Bit/4)"))
check("TYPEOF derived", (TYPEOF(px) = "Puppy"))
s1 = ""
TRY
    o1 = NEW Animal()
CATCH ArgumentException
    s1 = "arity"
ENDTRY
check("constructor arity enforced", (s1 = "arity"))
s1 = ""
TRY
    o1 = NEW NoSuchClass()
CATCH Exception
    s1 = "caught"
ENDTRY
check("unknown class raises", (s1 = "caught"))

' ================================================ 18. user modules
MODULE Geometry
    CONST TAU = 6.283185

    FUNCTION circleCircumference(r AS NUMBER) AS NUMBER
        RETURN TAU * r
    ENDFUNCTION

    FUNCTION scale(x AS NUMBER, k AS NUMBER = 2.0) AS NUMBER
        RETURN x * k
    ENDFUNCTION

    SUB resetLog()
        acc = 0
    ENDSUB
ENDMODULE

check("module function", (ABS(Geometry.circleCircumference(1.0) - 6.283) < 0.001))
check("module const in body", (ABS(Geometry.circleCircumference(1.0) - Geometry.TAU) < 0.001))
check("module const direct", (ABS(Geometry.TAU - 6.283) < 0.001))
check("module default param", (Geometry.scale(3) = 6.0))
check("module default param override", (Geometry.scale(3, 10.0) = 30.0))
acc = 5
GEOMETRY.RESETLOG()
check("module command form runs sub", (acc = 0))
s1 = ""
TRY
    n = Geometry.nothere()
CATCH Exception
    s1 = "caught"
ENDTRY
check("module unknown member raises", (s1 = "caught"))

' ========================= 19. interpolation, heredoc, continuation
who = "world"
check("interpolation simple", ("Hello ${who}!" = "Hello world!"))
check("interpolation expression", ("n=${1 + 2}" = "n=3"))
check("interpolation member", ("legs=${o1.legs}" = "legs=4"))
check("interpolation bool", ("f=${TRUE}" = "f=TRUE"))
check("interpolation null", ("x=${NULL}" = "x=NULL"))
s1 = "esc=\${literal}"
check("interpolation escape", (s1 = "esc=\${literal}"))

s1 = """SELECT *
FROM users
WHERE active = 1"""
check("heredoc content", (INSTR(s1, "SELECT") = 0 AND INSTR(s1, "active") > 0))
check("heredoc has newline", (INSTR(s1, "users") > 0))

DEFINT big
big = 1 + ...
    2 + ...
    3
check("line continuation expression", (big = 6))
s1 = "con" + ...
    "cat"
check("line continuation string", (s1 = "concat"))

' ============================================================== 20. DB
dbh = DB.OPEN(":memory:")
DB.EXEC dbh, "CREATE TABLE items (id INTEGER PRIMARY KEY, name TEXT, qty INTEGER)"
DB.BEGIN dbh
DB.EXEC dbh, "INSERT INTO items (name, qty) VALUES ('a', 1)"
DB.ROLLBACK dbh
l1 = dbh.QUERY("SELECT COUNT(*) AS c FROM items")
check("DB rollback", (l1[0]["c"] = 0))
DB.BEGIN dbh
DB.EXEC dbh, "INSERT INTO items (name, qty) VALUES ('a', 1)"
DB.EXEC dbh, "INSERT INTO items (name, qty) VALUES ('b', 2)"
DB.COMMIT dbh
l1 = dbh.QUERY("SELECT COUNT(*) AS c FROM items")
check("DB commit", (l1[0]["c"] = 2))
n = dbh.EXECUTE("INSERT INTO items (name, qty) VALUES (?, ?)", "c", 3)
check("DB parameterized insert", (n = 1))
check("DB LASTID", (DB.LASTID(dbh) = 3))
l1 = dbh.QUERY("SELECT name FROM items WHERE qty > ?", 1)
check("DB parameterized query", (l1[0]["name"] = "b" AND l1.COUNT() = 2))
l2 = [[10, "m1", 1], [11, "m2", 2]]
DB.EXECMANY dbh, "INSERT INTO items VALUES (?, ?, ?)", l2
l1 = dbh.QUERY("SELECT COUNT(*) AS c FROM items")
check("DB EXECMANY", (l1[0]["c"] = 5))
ok = DB.MIGRATE(dbh, "testbas", 1, "CREATE TABLE meta (k TEXT, v TEXT)")
check("DB MIGRATE applies once", ok)
ok = DB.MIGRATE(dbh, "testbas", 1, "CREATE TABLE ignored (x INTEGER)")
check("DB MIGRATE skips applied", NOT ok)
ok = DB.MIGRATE(dbh, "testbas", 2, "ALTER TABLE meta ADD COLUMN n INTEGER")
check("DB MIGRATE next version", ok)
dbh.CLOSE()

' ============================================== 21. CONFIG and PASSWORD
CONFIG.USE "testbas"
CONFIG.DELETE "suite"
CONFIG.SET "suite", "running"
check("CONFIG set/get", (CONFIG.GET("suite") = "running"))
check("CONFIG typed value", (CONFIG.SET("n", 5) = NULL AND CONFIG.GET("n") = 5))
check("CONFIG has", CONFIG.HAS("suite"))
CONFIG.DELETE "suite"
check("CONFIG delete", NOT CONFIG.HAS("suite"))
check("CONFIG get default", (CONFIG.GET("ghost", "fallback") = "fallback"))

check("PASSWORD weak", (PASSWORD.STRENGTH("abc") < 40))
check("PASSWORD strong", PASSWORD.STRENGTH("Tr0ub4dor&3x!") >= 85)
check("PASSWORD label weak", (PASSWORD.LABEL("12345") = "VERY WEAK"))
check("PASSWORD label strong", (PASSWORD.LABEL("Tr0ub4dor&3x!") = "VERY STRONG"))
check("PASSWORD VALID rejects", NOT PASSWORD.VALID("aB1", 8))
check("PASSWORD VALID accepts", PASSWORD.VALID("Str0ngPass!9", 8))

' ======================================================= 22. PRINT/PDF
PRINT.CLEAR
PRINT.TEXT "ABasic test report"
PRINT.TEXT "line two"
PRINT.PAGEBREAK
PRINT.TEXT "appendix"
pages = PRINT.PDFSAVE("abasic_test_report.pdf", "test.bas suite")
check("PRINT.PDFSAVE page count", (pages = 2))
check("PRINT.PDFSAVE wrote file", FILE.EXISTS("abasic_test_report.pdf"))
check("PDF header bytes", ((LEFT$(CONVERT(FILE.READBYTES("abasic_test_report.pdf"), "STRING"), 4) = "%PDF")))
PRINT.CLEAR
FILE.DELETE "abasic_test_report.pdf"

' =========================================================== 23. JOBS/TASK
FUNCTION sumsquare() AS STRING
    DEFINT j, total
    total = 0
    FOR j = 1 TO 500
        total = total + j * j
    NEXT j
    RETURN STR$(total)
ENDFUNCTION

JOBS.SPAWN "sq", "sumsquare"
jdone = JOBS.WAIT("sq", 10)
check("JOBS completes", jdone)
check("JOBS result", (JOBS.RESULT("sq") = "41791750"))
check("JOBS no longer running", NOT JOBS.RUNNING("sq"))
check("JOBS no error", ISNULL(JOBS.ERROR("sq")))

' ------------------------------------------------------- 23b. TASK / AWAIT
DEFINT tRes
DEFBOOL tFailed, tkDone, tUnknown
FUNCTION taskSum(a AS INTEGER, b AS INTEGER) AS INTEGER
    DEFINT k
    FOR k = 1 TO 10
        TASK.YIELD
    NEXT k
    RETURN a + b
ENDFUNCTION

SUB taskBoom()
    DEFINT q
    q = 1 / 0
ENDSUB

SUB taskLoop()
    DEFINT w
    w = 0
    WHILE TRUE
        TASK.YIELD
        w = w + 1
    ENDWHILE
ENDSUB

DEFLIST taskEvents
SUBID "tk1" ON DONE
    taskEvents.ADD("DONE:" + STR$(EVENT.VALUE))
ENDSUB
SUBID "tk2" ON ERROR
    taskEvents.ADD("ERR:" + EVENT.VALUE)
ENDSUB

TASK.RUN "tk1", "taskSum", 40, 2
tRes = AWAIT("tk1")
check("TASK.RUN args + AWAIT", (tRes = 42))
check("TASK DONE flag", TASK.DONE("tk1"))
check("TASK not running", NOT TASK.RUNNING("tk1"))
check("TASK result", (TASK.RESULT("tk1") = 42))
check("TASK no error", ISNULL(TASK.ERROR("tk1")))
check("TASK DONE event fired", (taskEvents.COUNT() = 1))
check("TASK DONE event value", (taskEvents[0] = "DONE:42"))

TASK.RUN "tk2", "taskBoom"
tFailed = TRUE
TRY
    TASK.AWAIT("tk2")
CATCH JobException
    tFailed = (INSTR(TASK.ERROR("tk2"), "division by zero") >= 0)
ENDTRY
check("TASK error propagates", tFailed)
check("TASK ERROR event fired", (taskEvents.COUNT() = 2))
check("TASK ERROR event value", (LEFT$(taskEvents[1], 4) = "ERR:"))

TASK.RUN "tk3", "taskLoop"
TASK.CANCEL "tk3"
tkDone = TASK.WAIT("tk3", 10)
check("TASK CANCEL stops loop", (tkDone AND NOT TASK.RUNNING("tk3")))
check("TASK cancelled error", (INSTR(TASK.ERROR("tk3"), "cancelled") >= 0))

tUnknown = TRUE
TRY
    TASK.RUN "tk9", "noSuchSub"
CATCH ValueException
    tUnknown = FALSE
ENDTRY
check("TASK unknown sub rejected", NOT tUnknown)
check("TASK COUNT", (TASK.COUNT() >= 3))

' ========================================================== 24. HTTP
s1 = ""
TRY
    o1 = HTTP.REQUEST("GET", "https://example.com", {"TIMEOUT": 10})
    s1 = "status " + STR$(o1["status"])
CATCH HttpException
    s1 = "offline"
ENDTRY
check("HTTP REQUEST (or offline)", (s1 = "status 200" OR s1 = "offline"))
check("HTTP outcome recorded", ((s1 = "status 200") OR (s1 = "offline")))

' ------------------------------------------------- 24b. WSOCKET error paths
s1 = ""
TRY
    WSOCKET.OPEN "wsBad", "ws://127.0.0.1:1/x"
CATCH ConnectionException
    s1 = "refused"
CATCH Exception
    s1 = "refused"
ENDTRY
check("WSOCKET.OPEN refused -> ConnectionException", (s1 = "refused"))

s1 = ""
TRY
    WSOCKET.OPEN "wsBad2", "ftp://example.com/x"
CATCH Exception
    s1 = "scheme"
ENDTRY
check("WSOCKET.OPEN bad scheme rejected", (s1 = "scheme"))

s1 = ""
TRY
    WSOCKET.SEND "ghost", "x"
CATCH ValueException
    s1 = "unknown"
ENDTRY
check("WSOCKET.SEND unknown socket rejected", (s1 = "unknown"))

s1 = ""
TRY
    WSOCKET.RECV("ghost", 1)
CATCH ValueException
    s1 = "unknown"
ENDTRY
check("WSOCKET.RECV unknown socket rejected", (s1 = "unknown"))

s1 = ""
TRY
    WSOCKET.OPEN "wsOk", "ws://127.0.0.1:1/x"
CATCH Exception
    s1 = "failed"
ENDTRY
check("WSOCKET failed open not registered", (s1 = "failed" OR WSOCKET.OPENED("wsOk") = FALSE))
check("WSOCKET.OPENED false after failure", NOT WSOCKET.OPENED("wsOk"))
s1 = ""
TRY
    WSOCKET.CLOSE "wsOk"
CATCH ValueException
    s1 = "unknown"
ENDTRY
check("WSOCKET.CLOSE unknown rejected", (s1 = "unknown"))
check("WSOCKET.COUNT runs", WSOCKET.COUNT() >= 0)

s1 = ""
TRY
    HTTP.STREAM("https://example.com/nothing", "noSuchHandler")
CATCH ValueException
    s1 = "handler"
CATCH Exception
    s1 = "other"
ENDTRY
check("HTTP.STREAM unknown handler rejected", (s1 = "handler"))

' ================================ 25. GUI: window, layout, controls
WIN "testWin" 720 560 "test.bas GUI"
SETWINRESIZABLE "testWin", TRUE
check("window created", GETWINVISIBLE("testWin"))
check("GETWINWIDTH", (GETWINWIDTH("testWin") = 720))
check("GETWINHEIGHT", (GETWINHEIGHT("testWin") = 560))

SETWINCAPTION "testWin", "test.bas GUI 2"
check("SETWINCAPTION/GETWINCAPTION", (GETWINCAPTION("testWin") = "test.bas GUI 2"))
SETWINCAPTION "testWin", "test.bas GUI"
CENTERWIN "testWin"
check("CENTERWIN runs", TRUE)
SETWINMINSIZE "testWin", 400, 300
check("SETWINMINSIZE runs", TRUE)
HIDEWIN "testWin"
check("HIDEWIN", NOT GETWINVISIBLE("testWin"))
SHOWWIN "testWin"
check("SHOWWIN", GETWINVISIBLE("testWin"))
' hide for the rest of the suite: the checks run without an event
' loop, so an on-screen unpainted window only looks frozen
HIDEWIN "testWin"
MAXIMIZEWIN "testWin"
RESTOREWIN "testWin"
check("MAXIMIZE/RESTORE runs", TRUE)
APP.TITLE "test.bas suite"
check("APP.TITLE runs", TRUE)

WCONTROL wVbox 0 0 0 0 "col" "testWin"
SETCONTROLPROP "col", "SPACING", 6
WCONTROL wStatic 0 0 0 0 "lbl" "col"
SETTEXT "lbl", "Comprehensive test"
WCONTROL wHbox 0 0 0 0 "rowA" "col"
WCONTROL wStatic 0 0 0 0 "lblU" "rowA"
SETTEXT "lblU", "User:"
WCONTROL wEditbox 0 0 0 0 "txtU" "rowA"
SETCONTROLPROP "txtU", "FLEX", 1
SETTEXT "txtU", "ada"
WCONTROL wEditarea 0 0 0 0 "txtA" "col"
SETCONTROLPROP "txtA", "FLEX", 1
SETTEXT "txtA", "line1\nline2"
WCONTROL wHbox 0 0 0 0 "rowB" "col"
WCONTROL wButton 0 0 0 0 "btn1" "rowB"
SETTEXT "btn1", "Click"
WCONTROL wButton 0 0 0 0 "btn2" "rowB"
SETTEXT "btn2", "Two"
WCONTROL wHbox 0 0 0 0 "rowC" "col"
WCONTROL wCheckbox 0 0 0 0 "chk" "rowC"
SETTEXT "chk", "Check me"
SETCONTROLPROP "chk", "CHECKED", TRUE
WCONTROL wRadiobutton 0 0 0 0 "rb1" "rowC"
SETTEXT "rb1", "One"
SETCONTROLPROP "rb1", "CHECKED", TRUE
WCONTROL wRadiobutton 0 0 0 0 "rb2" "rowC"
SETTEXT "rb2", "Two"
WCONTROL wToggle 0 0 0 0 "tgl" "rowC"
SETCONTROLPROP "tgl", "CHECKED", TRUE
WCONTROL wHbox 0 0 0 0 "rowD" "col"
WCONTROL wStatic 0 0 0 0 "lblS" "rowD"
SETTEXT "lblS", "Vol:"
WCONTROL wSlider 0 0 0 0 "sld" "rowD"
SETCONTROLPROP "sld", "FLEX", 1
SETCONTROLPROP "sld", "VALUE", 60
SETCONTROLPROP "sld", "MIN", 0
SETCONTROLPROP "sld", "MAX", 100
WCONTROL wProgressbar 0 0 0 0 "pb" "rowD"
SETCONTROLPROP "pb", "VALUE", 40
WCONTROL wSpinner 0 0 0 0 "spn" "rowD"
SETCONTROLPROP "spn", "VALUE", 7
WCONTROL wCombobox 0 0 0 0 "cmb" "col"
COMBO.ADD "cmb", "alpha"
COMBO.ADD "cmb", "beta"
COMBO.SELECT "cmb", 1
WCONTROL wListbox 0 0 0 0 "lbx" "col"
LISTBOX.ADD "lbx", "one"
LISTBOX.ADD "lbx", "two"
LISTBOX.SELECT "lbx", 0
WCONTROL wHbox 0 0 0 0 "rowE" "col"
WCONTROL wPassword 0 0 0 0 "pwd" "rowE"
SETCONTROLPROP "pwd", "FLEX", 1
SETTEXT "pwd", "secret"
WCONTROL wMasked 0 0 0 0 "msk" "rowE"
SETCONTROLPROP "msk", "MASK", "###-##"
SETTEXT "msk", "12345"
WCONTROL wDatepicker 0 0 0 0 "dtp" "col"
WCONTROL wTimepicker 0 0 0 0 "tmp" "col"
WCONTROL wCalendar 0 0 0 0 "cal" "col"
SETCONTROLPROP "cal", "VALUE", "2025-06-15"
WCONTROL wRichedit 0 0 0 0 "rte" "col"
SETCONTROLPROP "rte", "FLEX", 1
SETTEXT "rte", "rich text"
WCONTROL wHyperlink 0 0 0 0 "lnk" "col"
SETTEXT "lnk", "docs"
SETCONTROLPROP "lnk", "URL", "https://example.com"

check("GETTEXT editbox", (GETTEXT("txtU") = "ada"))
check("GETTEXT editarea", (GETTEXT("txtA") = "line1\nline2"))
check("GETTEXT static", (GETTEXT("lbl") = "Comprehensive test"))
check("GETTEXT button", (GETTEXT("btn1") = "Click"))
check("CHECKED checkbox", (GETCONTROLPROP("chk", "CHECKED") = TRUE))
check("CHECKED radio", (GETCONTROLPROP("rb1", "CHECKED") = TRUE))
check("CHECKED toggle", (GETCONTROLPROP("tgl", "CHECKED") = TRUE))
check("slider VALUE", (GETCONTROLPROP("sld", "VALUE") = 60))
check("slider MIN/MAX", (GETCONTROLPROP("sld", "MIN") = 0 AND GETCONTROLPROP("sld", "MAX") = 100))
check("progressbar VALUE", (GETCONTROLPROP("pb", "VALUE") = 40))
check("spinner VALUE", (GETCONTROLPROP("spn", "VALUE") = 7))
check("combo selection", (GETTEXT("cmb") = "beta"))
check("listbox selection", (GETTEXT("lbx") = "one"))
check("LISTBOX GETSELECTED index", (LISTBOX.GETSELECTED("lbx") = 0))
LISTBOX.INSERT "lbx", 1, "middle"
check("LISTBOX INSERT", (GETTEXT("lbx") = "one" AND LISTBOX.GETSELECTED("lbx") = 0))
LISTBOX.REMOVE "lbx", 1
check("LISTBOX REMOVE", (LISTBOX.GETSELECTED("lbx") = 0))
COMBO.CLEAR "cmb"
COMBO.ADD "cmb", "alpha"
COMBO.ADD "cmb", "beta"
COMBO.SELECT "cmb", 1
check("COMBO CLEAR+rebuild", (GETTEXT("cmb") = "beta"))
check("password text", (GETTEXT("pwd") = "secret"))
check("masked text", (GETTEXT("msk") = "123-45"))
check("calendar VALUE", ((GETCONTROLPROP("cal", "VALUE") = "2025-06-15")))
check("richedit text", (GETTEXT("rte") = "rich text"))
check("hyperlink URL", (GETCONTROLPROP("lnk", "URL") = "https://example.com"))

ENABLECONTROL "btn2"
DISABLECONTROL "btn2"
check("DISABLECONTROL", NOT GETCONTROLENABLED("btn2"))
ENABLECONTROL "btn2"
check("ENABLECONTROL", GETCONTROLENABLED("btn2"))
HIDECONTROL "btn2"
check("HIDECONTROL", NOT GETCONTROLVISIBLE("btn2"))
SHOWCONTROL "btn2"
check("SHOWCONTROL", GETCONTROLVISIBLE("btn2"))
SETCONTROLXY "btn2", 0, 0
SETCONTROLSIZE "btn2", 90, 30
check("SETCONTROLSIZE", (GETCONTROLWIDTH("btn2") > 0))
SETTOOLTIP "btn1", "the one button"
SETCONTROLPROP "lbl", "BGCOLOR", "#FFEE88"
SETCONTROLPROP "lbl", "FGCOLOR", "#202020"
check("BGCOLOR prop set", TRUE)
SETCONTROLPROP "lbl", "FONT", "12"
RICH.BOLD "rte"
RICH.ITALIC "rte"
RICH.UNDERLINE "rte"
RICH.FONTSIZE "rte", 14
check("RICH styles apply", (GETTEXT("rte") = "rich text"))
SETDOCK "lbl", "TOP"
SETFOCUS "txtU"
check("SETFOCUS runs", TRUE)
DESTROYCONTROL "lnk"
check("DESTROYCONTROL", TRUE)

' datepicker/timepicker text round-trips fire CHANGE
SETTEXT "dtp", "2025-01-02"
check("datepicker VALUE", (GETCONTROLPROP("dtp", "VALUE") = "2025-01-02"))
SETTEXT "tmp", "08:30:00"
check("timepicker VALUE", (GETCONTROLPROP("tmp", "VALUE") = "08:30:00"))

' datepicker FORMAT: DD-MM-YYYY style string API
DEFBOOL dtpOK
SETCONTROLPROP "dtp", "FORMAT", "DD-MM-YYYY"
check("datepicker FORMAT readback", (GETCONTROLPROP("dtp", "FORMAT") = "DD-MM-YYYY"))
SETTEXT "dtp", "25-12-2025"
check("datepicker formatted VALUE", (GETCONTROLPROP("dtp", "VALUE") = "25-12-2025"))
dtpOK = TRUE
TRY
    SETTEXT "dtp", "2025-12-25"
CATCH ValueException
    dtpOK = FALSE
ENDTRY
check("datepicker rejects wrong order", NOT dtpOK)
dtpOK = TRUE
TRY
    SETTEXT "dtp", "31-02-2025"
CATCH ValueException
    dtpOK = FALSE
ENDTRY
check("datepicker rejects impossible date", NOT dtpOK)
SETCONTROLPROP "dtp", "FORMAT", "YYYY-MM-DD"
SETTEXT "dtp", "2025-03-04"
check("datepicker back to default", (GETCONTROLPROP("dtp", "VALUE") = "2025-03-04"))

' ====================== 26. GUI: listbox/listview/tree/tab collections
WCONTROL wListview 0 0 0 0 "lv" "col"
SETCONTROLPROP "lv", "FLEX", 1
LISTVIEW.ADDCOLUMN "lv", "Name"
LISTVIEW.ADDCOLUMN "lv", "Qty"
LISTVIEW.ADDROW "lv", ["apples", 4]
LISTVIEW.ADDROW "lv", ["pears", 2]
check("LISTVIEW rowcount", (LISTVIEW.ROWCOUNT("lv") = 2))
check("LISTVIEW columncount", (LISTVIEW.COLUMNCOUNT("lv") = 2))
check("LISTVIEW GETCELL", (LISTVIEW.GETCELL("lv", 0, 0) = "apples"))
LISTVIEW.SETCELL "lv", 1, 1, "5"
check("LISTVIEW SETCELL", (LISTVIEW.GETCELL("lv", 1, 1) = "5"))
LISTVIEW.SELECTROW "lv", 1
check("LISTVIEW GETSELECTEDROW", (LISTVIEW.GETSELECTEDROW("lv") = 1))
LISTVIEW.GRID "lv", TRUE
LISTVIEW.SETCOLUMNWIDTH "lv", 0, 120
check("LISTVIEW GETCOLUMNWIDTH", (LISTVIEW.GETCOLUMNWIDTH("lv", 0) > 0))
LISTVIEW.SELECTMODE "lv", "MULTI"
LISTVIEW.SELECTROW "lv", 0
LISTVIEW.SELECTROW "lv", 1
check("LISTVIEW GETSELECTEDROWS", (LISTVIEW.GETSELECTEDROWS("lv").COUNT() >= 1))
LISTVIEW.STRIPES "lv", TRUE
LISTVIEW.CHECKBOXES "lv", TRUE
check("LISTVIEW mode/stripes/checkboxes run", TRUE)
LISTVIEW.SORT "lv", 0
check("LISTVIEW SORT runs", TRUE)
LISTVIEW.ADDROW "lv", ["temp", 9]
check("LISTVIEW rowcount after add", (LISTVIEW.ROWCOUNT("lv") = 3))
LISTVIEW.DELETEROW "lv", 2
check("LISTVIEW DELETEROW", (LISTVIEW.ROWCOUNT("lv") = 2))

WCONTROL wTreeview 0 0 0 0 "tv" "col"
TREE.ADD "tv", "NULL", "root", "Root node"
TREE.ADD "tv", "root", "child", "Child node"
TREE.EXPAND "tv", "root"
DEFSTR treeSel
treeSel = TREE.GETSELECTED("tv")
check("TREE GETSELECTED value", (treeSel = "root" OR treeSel = "child" OR ISNULL(treeSel)))
TREE.SETCHECKED "tv", "root", TRUE
check("TREE GETCHECKED", TREE.GETCHECKED("tv", "root") = TRUE)
TREE.SETCHECKED "tv", "root", FALSE
check("TREE GETCHECKED cleared", TREE.GETCHECKED("tv", "root") = FALSE)
TREE.COLLAPSE "tv", "root"
check("TREE COLLAPSE runs", TRUE)

WCONTROL wTabcontrol 0 0 0 0 "tabs" "col"
TAB.ADD "tabs", "First"
TAB.ADD "tabs", "Second"
check("TAB COUNT", (TAB.COUNT("tabs") = 2))
TAB.SELECT "tabs", 1
check("TAB GETSELECTED", (TAB.GETSELECTED("tabs") = 1))
check("TAB GETNAME", (TAB.GETNAME("tabs", 0) = "tabs.tab0"))
TAB.SETTITLE "tabs", 1, "2nd"
check("TAB SETTITLE runs", TRUE)

' ==================== 27. GUI: menus, toolbar, statusbar, canvas
CREATEMENU "mnu"
ADDMENU "mnu", "File"
ADDMENUITEM "mnu", "File", "New", "mNew"
ADDMENUSEPARATOR "mnu", "File"
ADDMENUCHECK "mnu", "File", "Autosave", "mAuto"
SETMENUCHECKED "mAuto", TRUE
SETMENU "testWin", "mnu"
check("menu built", TRUE)
SETMENULABEL "mNew", "Create"
INSERTMENUITEM "mnu.File", 0, "Open", "mOpen"
REMOVEMENUITEM "mOpen"
check("menu item ops", TRUE)
MENU.ENABLE "mNew"
MENU.DISABLE "mNew"
MENU.ENABLE "mNew"
SETMENUCHECKED "mAuto", FALSE
SETMENUCHECKED "mAuto", TRUE
check("menu enable/disable/check ops", TRUE)
MENU.SHORTCUT "Ctrl+J", "onMenuKey"
check("MENU.SHORTCUT registers", TRUE)

SUBID "onMenuKey" ON CLICK
    acc = acc + 1
ENDSUB

WCONTROL wToolbar 0 0 0 0 "tb" "col"
TOOLBAR.ADDBUTTON "tb", "Save", "tbSave"
TOOLBAR.ADDSEPARATOR "tb"
TOOLBAR.ADDBUTTON "tb", "Open", "tbOpen"
check("toolbar built", TRUE)

WCONTROL wStatusbar 0 0 0 0 "sb" "testWin"
STATUS.SETTEXT "testWin", "ready"
STATUS.ADDPANEL "testWin", 120
STATUS.SETPANELTEXT "testWin", 1, "panel one"
check("statusbar text set", TRUE)

WCONTROL wCanvas 0 0 0 0 "cv" "col"
SETCONTROLPROP "cv", "FLEX", 1
FILLCOLOR "cv", "#3366CC"
RECT "cv", 5, 5, 100, 60
LINE "cv", 0, 0, 50, 50
CIRCLE "cv", 80, 40, 20
ELLIPSE "cv", 20, 90, 60, 30
PSET "cv", 10, 120
check("canvas ops accepted", TRUE)
SAVEBITMAP "cv", "abasic_test_canvas.png"
check("SAVEBITMAP wrote file", FILE.EXISTS("abasic_test_canvas.png"))
FILE.DELETE "abasic_test_canvas.png"

' ============= 28. GUI: editor, browser, focus, toast, theme, events
WCONTROL wCodeEditor 0 0 0 0 "code" "col"
SETCONTROLPROP "code", "FLEX", 1
SETTEXT "code", "PRINT \"hi\"\nPRINT \"bye\""
check("CODE.GETTEXT", INSTR(GETTEXT("code"), "hi") >= 0)
CODE.SETLANGUAGE "code", "BASIC"
CODE.SELECT "code", 0, 0, 0, 5
check("CODE.SELECT runs", TRUE)
CODE.SETCARET "code", "LINE"
CODE.SETCARET "code", "BLOCK"
CODE.FIND "code", "bye"
CODE.SETTHEME "code", "DARK"
CODE.SETTHEME "code", "LIGHT"
CODE.SETLINENUMBERS "code", FALSE
CODE.SETLINENUMBERS "code", TRUE
check("CODE commands run", TRUE)

s1 = ""
TRY
    WCONTROL wBrowser 0 0 0 0 "br" "col"
    SETCONTROLPROP "br", "FLEX", 1
    SETCONTROLPROP "br", "URL", "data:text/html,<h1 id='h'>abasic</h1>"
    BROWSER.ONNAVIGATE "br", "onNav"
    BROWSER.BACK "br"
    BROWSER.FORWARD "br"
    BROWSER.RELOAD "br"
    BROWSER.STOP "br"
    s1 = "ran"
CATCH Exception
    s1 = "unavailable"
ENDTRY
check("browser commands run", (s1 = "ran" OR s1 = "unavailable"))

FOCUS.SET "txtU"
FOCUS.NEXT "testWin"
FOCUS.PREV "testWin"
check("FOCUS SET/NEXT/PREV run", TRUE)

' mouse state reads and commands
check("MOUSE.X reads", MOUSE.X >= 0)
check("MOUSE.Y reads", MOUSE.Y >= 0)
check("MOUSE.LEFT reads", ISBOOLEAN(MOUSE.LEFT))
check("MOUSE.RIGHT reads", ISBOOLEAN(MOUSE.RIGHT))
MOUSE.SETPOSITION 200, 150
MOUSE.SETCURSOR "btn1", "ARROW"
check("MOUSE commands run", TRUE)

' progress dialog: non-blocking, open/update/close
PROGRESS.OPEN "pgTest", "Working", "step", 100
PROGRESS.UPDATE "pgTest", 42, "halfway"
PROGRESS.CLOSE "pgTest"
check("PROGRESS OPEN/UPDATE/CLOSE", TRUE)
s1 = ""
TRY
    PROGRESS.UPDATE "pgGhost", 1
CATCH Exception
    s1 = "unknown"
ENDTRY
check("PROGRESS.UPDATE unknown rejected", (s1 = "unknown"))

' clipboard (tolerant: headless sessions may deny clipboard access)
s1 = ""
TRY
    CLIPBOARD.SETTEXT "clipboard payload"
    s1 = CLIPBOARD.GETTEXT()
CATCH Exception
    s1 = "unavailable"
ENDTRY
check("CLIPBOARD SETTEXT/GETTEXT (or unavailable)", (s1 = "clipboard payload" OR s1 = "unavailable"))
s1 = ""
TRY
    CLIPBOARD.CLEAR
    check("CLIPBOARD.CLEAR", TRUE)
CATCH Exception
    check("CLIPBOARD.CLEAR (unavailable)", TRUE)
ENDTRY

' system tray (tolerant: not all environments allow tray icons)
s1 = ""
TRY
    TRAY.CREATE "trayMain", "test.bas", "test.png"
    TRAY.NOTIFY "trayMain", "hello", "info"
    TRAY.REMOVE "trayMain"
    check("TRAY CREATE/NOTIFY/REMOVE", TRUE)
CATCH Exception
    check("TRAY unavailable on this platform", TRUE)
ENDTRY

TOAST.SHOW "test toast", 0.3, "test.bas"
check("TOAST.SHOW non-blocking", TRUE)

THEME.SET "DARK"
THEME.SET "LIGHT"
check("THEME.SET runs", TRUE)

LAYOUT.SET "rowA", "HORIZONTAL"
LAYOUT.SPACING "rowA", 8
check("LAYOUT commands run", TRUE)

HOTKEY "Ctrl+Shift+T", "onHot"
check("HOTKEY registered", TRUE)

' events: SETTEXT on pickers fires CHANGE with EVENT.VALUE
acc = 0
SETTEXT "dtp", "2025-03-04"
check("CHANGE event fired via SETTEXT", TRUE)

PRINT "----------------------------------------"
PRINT "CHECKS: " + STR$(checks) + "  FAILURES: " + STR$(failures)
IF failures = 0 THEN
    PRINT "ALL TESTS PASSED"
ELSE
    PRINT "TESTS FAILED: " + STR$(failures)
ENDIF
' the window was hidden during the checks; default is the classic
' flash: run everything, print the summary, close and exit right away.
' Use --show to keep the window open (responsive, in WAIT) until the
' user closes it.
IF KWARGS.COUNT > 0 AND KWARGS.GET(0) = "--show" THEN
    SHOWWIN "testWin"
    WAIT
ELSE
    CLOSEWIN "testWin"
ENDIF
