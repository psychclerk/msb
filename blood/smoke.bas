' full-spec smoke test for the Blood port
DEFINT checks, failures, cont, pages, x
DEFSTR doc, s
DEFOBJ a, d
DEFDICT j, u
DEFDATE dt, dt2
DEFLIST back, r
DEFDB db

SUB CHECK(name, cond)
    IF cond THEN
        checks = checks + 1
        PRINT "PASS " + name
    ELSE
        failures = failures + 1
        PRINT "FAIL " + name
    ENDIF
ENDSUB

' heredoc
doc = """
line one
line two
"""
CHECK("heredoc", (doc = "\nline one\nline two\n"))

' line continuation
cont = 1 + ...
    2 + 3
CHECK("continuation", (cont = 6))

' classes
CLASS Animal
    DEFSTR name
    DEFINT legs
    CONST KIND = "animal"

    SUB INIT(n, l)
        ME.name = n
        ME.legs = l
    ENDSUB

    FUNCTION describe() AS STRING
        RETURN ME.name + " has " + STR$(ME.legs) + " legs"
    ENDFUNCTION
ENDCLASS

CLASS Dog EXTENDS Animal
    FUNCTION describe() AS STRING
        RETURN ME.name + " the dog"
    ENDFUNCTION
ENDCLASS

a = NEW Animal("Cat", 4)
CHECK("class field", (a.name = "Cat"))
CHECK("class const", (a.KIND = "animal"))
CHECK("class method", (a.describe() = "Cat has 4 legs"))
d = NEW Dog("Rex", 4)
CHECK("override", (d.describe() = "Rex the dog"))
CHECK("inherited field", (d.legs = 4))

' modules
MODULE Greets
    CONST TAG = "g:"
    FUNCTION hello(n)
        RETURN "hello " + n
    ENDFUNCTION
ENDMODULE

CHECK("module fn", (Greets.hello("x") = "hello x"))
CHECK("module const", (Greets.TAG = "g:"))

' JSON
j = JSON.PARSE("{\"a\": 1, \"b\": [1, 2, 3]}")
CHECK("json parse", (j["a"] = 1))
CHECK("json list", (j["b"][2] = 3))
s = JSON.STRINGIFY(j)
CHECK("json stringify", (JSON.PARSE(s)["b"][0] = 1))

' URL
u = URL.PARSE("https://example.com:8080/p?q=1#frag")
CHECK("url scheme", (u["scheme"] = "https"))
CHECK("url host", (u["host"] = "example.com"))
CHECK("url path", (u["path"] = "/p"))
CHECK("url encode", (URL.ENCODE("a b/c") = "a%20b%2Fc"))
CHECK("url decode", (URL.DECODE("a%20b") = "a b"))

' REGEX
CHECK("regex match", (REGEX.MATCH("[0-9]+", "abc123")))
CHECK("regex find", (REGEX.FIND("[0-9]+", "abc123def") = "123"))
CHECK("regex replace", (REGEX.REPLACE("o", "0", "foo") = "f00"))

' PASSWORD
CHECK("password weak", (PASSWORD.SCORE("abc") < 45))
CHECK("password strong", (PASSWORD.SCORE("Str0ng!Pass!") >= 65))
CHECK("password label", (PASSWORD.LABEL("abc") = "VERY WEAK"))
CHECK("password valid", (PASSWORD.VALID("Str0ng!Pass!", 8)))
CHECK("password invalid", (NOT PASSWORD.VALID("abc", 8)))

' DATES
dt = DATE(2024, 3, 15)
CHECK("date make", (TYPEOF(dt) = "DATE"))
dt2 = DATEADD("day", 1, dt)
CHECK("date add", (FORMATDATE(dt2, "%Y-%m-%d") = "2024-03-16"))
CHECK("date diff", (DATEDIFF("day", dt, dt2) = -1))
CHECK("date parse", (FORMATDATE(DATE.PARSE("2024-03-15", "%Y-%m-%d"), "%Y-%m-%d") = "2024-03-15"))
CHECK("today", (TYPEOF(TODAY()) = "DATE"))

' CONVERT
CHECK("convert int", (CONVERT("42", "INTEGER") = 42))
CHECK("convert num", (CONVERT("3.5", "NUMBER") = 3.5))
CHECK("convert str", (CONVERT(7, "STRING") = "7"))
CHECK("convert bool", (CONVERT("TRUE", "BOOLEAN") = TRUE))

' STRING extras
CHECK("string repeat", (STRING.REPEAT("ab", 3) = "ababab"))
CHECK("string reverse", (STRING.REVERSE("abc") = "cba"))

' ENV / ARGS
CHECK("env os", (ENV.OS <> ""))
CHECK("env home", (ENV.HOME <> ""))
ENV.SETVAR "SMOKE_X", "yes"
CHECK("env setvar", (ENV.GETVAR("SMOKE_X") = "yes"))

' TIMER
TIMER.RESET
TIMER.SLEEP 5
CHECK("timer millis", (TIMER.MILLIS >= 5))

' FILES
FILE.WRITE "/tmp/abasic_smoke.txt", "one\ntwo\nthree"
CHECK("file exists", (FILE.EXISTS("/tmp/abasic_smoke.txt")))
CHECK("file read", (FILE.READ("/tmp/abasic_smoke.txt") = "one\ntwo\nthree"))
CHECK("file lines", (COUNT(FILE.LINES("/tmp/abasic_smoke.txt")) = 3))
CHECK("file size", (FILE.SIZE("/tmp/abasic_smoke.txt") > 0))
CHECK("file name", (FILE.NAME("/tmp/a/b/c.txt") = "c.txt"))
FILE.COPY "/tmp/abasic_smoke.txt", "/tmp/abasic_smoke2.txt"
CHECK("file copy", (FILE.EXISTS("/tmp/abasic_smoke2.txt")))
FILE.MOVE "/tmp/abasic_smoke2.txt", "/tmp/abasic_smoke3.txt"
CHECK("file move", (FILE.EXISTS("/tmp/abasic_smoke3.txt")))
FILE.DELETE "/tmp/abasic_smoke3.txt"
CHECK("file delete", (NOT FILE.EXISTS("/tmp/abasic_smoke3.txt")))

' OPENFILE round trip
DEFFILE f, g
OPENFILE f, "/tmp/abasic_of.txt", "WRITE"
WRITEFILE f, "written via OPENFILE"
CLOSEFILE f
CHECK("openfile write", (FILE.READ("/tmp/abasic_of.txt") = "written via OPENFILE"))
OPENFILE g, "/tmp/abasic_of.txt", "READ"
CHECK("openfile read", (g.READLINE() = "written via OPENFILE"))
CHECK("openfile eof", (g.EOF()))
g.CLOSE()

' DIR
DIR.CREATE "/tmp/abasic_dir"
CHECK("dir exists", (DIR.EXISTS("/tmp/abasic_dir")))
CHECK("dir list", (COUNT(DIR.LIST("/tmp/abasic_dir")) >= 0))
DIR.DELETE "/tmp/abasic_dir"
CHECK("dir deleted", (NOT DIR.EXISTS("/tmp/abasic_dir")))

' CSV
CSV.WRITE "/tmp/abasic_smoke.csv", [["name", "age"], ["ann", "4"]]
back = CSV.READ("/tmp/abasic_smoke.csv")
CHECK("csv read", (back[1][0] = "ann"))

' ZIP
FILE.WRITE "/tmp/z1.txt", "hello zip"
ZIP.CREATE "/tmp/abasic_smoke.zip", "/tmp/z1.txt"
CHECK("zip list", (COUNT(ZIP.LIST("/tmp/abasic_smoke.zip")) = 1))
ZIP.EXTRACT "/tmp/abasic_smoke.zip", "/tmp/abasic_zout"
CHECK("zip extract", (FILE.EXISTS("/tmp/abasic_zout/z1.txt")))

' DB
db = DB.OPEN("/tmp/abasic_smoke.db")
DB.EXEC db, "CREATE TABLE IF NOT EXISTS t (id INTEGER PRIMARY KEY, v TEXT)"
DB.EXEC db, "DELETE FROM t"
DB.EXEC db, "INSERT INTO t (v) VALUES (?)", "hello"
CHECK("db lastid", (DB.LASTID(db) >= 1))
r = DB.QUERY(db, "SELECT v FROM t WHERE v = ?", "hello")
CHECK("db query", (COUNT(r) = 1))
CHECK("db cell", (r[0][0] = "hello"))
db.CLOSE()

' CONFIG
CONFIG.SET "k", "v1"
CHECK("config get", (CONFIG.GET("k") = "v1"))
CHECK("config has", (CONFIG.HAS("k")))
CONFIG.REMOVE "k"
CHECK("config removed", (NOT CONFIG.HAS("k")))

' LOG
LOG.SETFILE "/tmp/abasic_smoke.log"
LOG.INFO "smoke line"
CHECK("log file", (FILE.EXISTS("/tmp/abasic_smoke.log")))
CHECK("log content", (INSTR(FILE.READ("/tmp/abasic_smoke.log"), "smoke line") > 0))

' PDF
PRINT.TEXT "page one"
PRINT.PAGEBREAK
PRINT.TEXT "page two"
pages = PRINT.PDFSAVE("/tmp/abasic_smoke.pdf", "Smoke")
CHECK("pdf pages", (pages = 2))

' error kinds
TRY
    x = 1 / 0
CATCH DivisionByZeroException
    CHECK("err type", ERR.TYPE = "DivisionByZeroException")
    CHECK("err message", ERR.MESSAGE <> "")
ENDTRY

PRINT "----------------------------------------"
PRINT "CHECKS: " + STR$(checks) + "  FAILURES: " + STR$(failures)
IF failures = 0 THEN
    PRINT "ALL SMOKE TESTS PASSED"
ELSE
    PRINT "SMOKE TESTS FAILED: " + STR$(failures)
ENDIF
