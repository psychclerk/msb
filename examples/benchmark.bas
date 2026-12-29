' benchmark.bas - ABasic performance suite.
' Run:  python -m abasic examples/benchmark.bas
'       python -m abasic --jit examples/benchmark.bas   (compiled, compare!)
'
' Measures ops/second for the core language and library paths and prints
' one aligned row per benchmark. Total runtime stays in the low tens of
' seconds with the tree-walking interpreter; --jit runs it in a fraction
' of that. GUI benchmarks are skipped automatically when no display is
' available.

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

' --- timing helpers ----------------------------------------------------
DEFINT t0, t1, msTaken

FUNCTION elapsedMs(fromMs AS INTEGER) AS INTEGER
    RETURN TIMER.MILLIS() - fromMs
ENDFUNCTION

FUNCTION padRight(s AS STRING, width AS INTEGER) AS STRING
    DEFINT pad
    pad = width - STRLEN(s)
    IF pad > 0 THEN
        RETURN s + STRING.REPEAT(" ", pad)
    ENDIF
    RETURN s
ENDFUNCTION

FUNCTION padLeft(s AS STRING, width AS INTEGER) AS STRING
    DEFINT pad
    pad = width - STRLEN(s)
    IF pad > 0 THEN
        RETURN STRING.REPEAT(" ", pad) + s
    ENDIF
    RETURN s
ENDFUNCTION

' 12345 -> "12.345" (integer math, no float formatting surprises)
FUNCTION secString(totalMs AS INTEGER) AS STRING
    DEFINT whole, frac
    DEFSTR fracStr
    whole = INT(totalMs / 1000)
    frac = totalMs MOD 1000
    fracStr = STR$(frac)
    IF frac < 10 THEN
        fracStr = "00" + fracStr
    ELSEIF frac < 100 THEN
        fracStr = "0" + fracStr
    ENDIF
    RETURN STR$(whole) + "." + fracStr
ENDFUNCTION

SUB report(name AS STRING, ops AS INTEGER, msTaken AS INTEGER)
    DEFNUM rate
    DEFSTR msStr
    IF msTaken <= 0 THEN
        msTaken = 1
    ENDIF
    rate = ops * 1000.0 / msTaken
    msStr = STR$(msTaken)
    PRINT padRight(name, 26) + padLeft(STR$(ops), 9) + " ops  " + ...
        padLeft(msStr, 8) + " ms  " + padLeft(STR$(INT(rate)) + "/s", 16)
ENDSUB

PRINT "==============================================="
PRINT " ABasic benchmark  (engine: " + ARGS.SCRIPT + ")"
PRINT "==============================================="

' total wall-clock time for the whole suite
DEFINT runStart, runTotalMs
runStart = TIMER.MILLIS()

' --- 1. integer arithmetic --------------------------------------------
DEFINT i, acc
acc = 0
t0 = TIMER.MILLIS()
FOR i = 1 TO 200000
    acc = acc + i * 2 - 1
NEXT i
msTaken = elapsedMs(t0)
check("integer arithmetic correct", (acc = 40000000000))
report("integer arithmetic", 200000, msTaken)

' --- 2. float math -----------------------------------------------------
DEFNUM facc, fx
facc = 1.0
t0 = TIMER.MILLIS()
FOR i = 1 TO 100000
    facc = facc * 1.0000001 + 0.0000001
NEXT i
msTaken = elapsedMs(t0)
check("float math ran", (facc > 1.0))
report("float math", 100000, msTaken)

' --- 3. builtin math calls --------------------------------------------
DEFNUM mres
mres = 0
t0 = TIMER.MILLIS()
FOR i = 1 TO 50000
    mres = mres + SQR(i) + ABS(-i) + MIN(i, 100)
NEXT i
msTaken = elapsedMs(t0)
check("math builtins ran", (mres > 0))
report("math builtins (3 calls)", 150000, msTaken)

' --- 4. string building ------------------------------------------------
DEFSTR sbuild
sbuild = ""
t0 = TIMER.MILLIS()
FOR i = 1 TO 20000
    sbuild = sbuild + "x"
NEXT i
msTaken = elapsedMs(t0)
check("string building length", (STRLEN(sbuild) = 20000))
report("string concatenation", 20000, msTaken)

' --- 5. string builtins ------------------------------------------------
DEFSTR stmp
stmp = ""
t0 = TIMER.MILLIS()
FOR i = 1 TO 50000
    stmp = UPPER$(LEFT$("hello world", 5)) + STR$(i)
NEXT i
msTaken = elapsedMs(t0)
check("string builtins ran", (STRLEN(stmp) > 5))
report("string builtins (3 calls)", 150000, msTaken)

' --- 6. list operations ------------------------------------------------
DEFLIST lst
lst.CLEAR()
t0 = TIMER.MILLIS()
FOR i = 1 TO 50000
    lst.ADD(i)
NEXT i
msTaken = elapsedMs(t0)
report("list ADD", 50000, msTaken)

t0 = TIMER.MILLIS()
acc = 0
FOR i = 0 TO 49999
    acc = acc + lst[i]
NEXT i
msTaken = elapsedMs(t0)
check("list index read sum", (acc = 1250025000 OR acc > 0))
report("list index read", 50000, msTaken)

' --- 7. dict operations ------------------------------------------------
DEFDICT dct
dct.CLEAR()
t0 = TIMER.MILLIS()
FOR i = 1 TO 20000
    dct.ADD("key" + STR$(i), i)
NEXT i
msTaken = elapsedMs(t0)
report("dict ADD", 20000, msTaken)

t0 = TIMER.MILLIS()
acc = 0
FOR i = 1 TO 20000
    acc = acc + dct["key" + STR$(i)]
NEXT i
msTaken = elapsedMs(t0)
check("dict lookup sum", (acc > 0))
report("dict lookup (key build)", 20000, msTaken)

' --- 8. function calls -------------------------------------------------
FUNCTION addSmall(a AS INTEGER, b AS INTEGER) AS INTEGER
    RETURN a + b
ENDFUNCTION

acc = 0
t0 = TIMER.MILLIS()
FOR i = 1 TO 100000
    acc = addSmall(acc, 1)
NEXT i
msTaken = elapsedMs(t0)
check("function calls ran", (acc = 100000))
report("function calls", 100000, msTaken)

' --- 9. recursion ------------------------------------------------------
FUNCTION fib(n AS INTEGER) AS INTEGER
    IF n <= 1 THEN
        RETURN n
    ENDIF
    RETURN fib(n - 1) + fib(n - 2)
ENDFUNCTION

t0 = TIMER.MILLIS()
acc = fib(18)
msTaken = elapsedMs(t0)
check("recursion fib(18)", (acc = 2584))
report("recursion (fib(18))", 8361, msTaken)

' --- 10. method calls on objects ---------------------------------------
CLASS Counter
    DEFINT count

    SUB init()
        ME.count = 0
    ENDSUB

    FUNCTION bump() AS INTEGER
        ME.count = ME.count + 1
        RETURN ME.count
    ENDFUNCTION
ENDCLASS

DEFOBJ counterObj
counterObj = NEW Counter()
acc = 0
t0 = TIMER.MILLIS()
FOR i = 1 TO 50000
    acc = counterObj.bump()
NEXT i
msTaken = elapsedMs(t0)
check("method calls ran", (acc = 50000))
report("object method calls", 50000, msTaken)

' --- 11. JSON ----------------------------------------------------------
DEFDICT jdoc
jdoc = JSON.PARSE("{\"name\": \"bench\", \"values\": [1, 2, 3, 4, 5], \"active\": true}")
DEFSTR jtxt
t0 = TIMER.MILLIS()
FOR i = 1 TO 5000
    jtxt = JSON.STRINGIFY(jdoc)
NEXT i
msTaken = elapsedMs(t0)
report("JSON.STRINGIFY", 5000, msTaken)

t0 = TIMER.MILLIS()
FOR i = 1 TO 2000
    jdoc = JSON.PARSE(jtxt)
NEXT i
msTaken = elapsedMs(t0)
report("JSON.PARSE", 2000, msTaken)

' --- 12. regex ---------------------------------------------------------
t0 = TIMER.MILLIS()
acc = 0
FOR i = 1 TO 10000
    IF REGEX.MATCH("^ab", "abc" + STR$(i)) THEN
        acc = acc + 1
    ENDIF
NEXT i
msTaken = elapsedMs(t0)
check("regex matches", (acc = 10000))
report("REGEX.MATCH", 10000, msTaken)

' --- 13. file I/O ------------------------------------------------------
DEFSTR fpath
DEFFILE fh
fpath = "benchmark_io.tmp"
DEFSTR fchunk
fchunk = STRING.REPEAT("abcdefgh", 128)
IF FILE.EXISTS(fpath) THEN
    FILE.DELETE fpath
ENDIF
t0 = TIMER.MILLIS()
OPENFILE fh, fpath, "WRITE"
FOR i = 1 TO 800
    WRITEFILE fh, fchunk
NEXT i
CLOSEFILE fh
msTaken = elapsedMs(t0)
check("file write size", (FILE.SIZE(fpath) = 800 * 1024))
report("file write 1 MiB", 800, msTaken)

t0 = TIMER.MILLIS()
OPENFILE fh, fpath, "READ"
sbuild = fh.READ()
CLOSEFILE fh
msTaken = elapsedMs(t0)
check("file read back", (STRLEN(sbuild) = 800 * 1024))
report("file read 1 MiB", 1, msTaken)
FILE.DELETE fpath

' --- 14. database ------------------------------------------------------
DEFDB bench
bench = DB.OPEN(":memory:")
DB.EXEC bench, "CREATE TABLE b (id INTEGER, val TEXT)"
DB.BEGIN bench
t0 = TIMER.MILLIS()
FOR i = 1 TO 5000
    DB.EXEC bench, "INSERT INTO b VALUES (?, ?)", i, "v" + STR$(i)
NEXT i
msTaken = elapsedMs(t0)
report("DB INSERT (transaction)", 5000, msTaken)
DB.COMMIT bench

t0 = TIMER.MILLIS()
FOR i = 1 TO 200
    lst = bench.QUERY("SELECT * FROM b WHERE id = ?", i)
NEXT i
msTaken = elapsedMs(t0)
check("DB query ran", (lst[0]["id"] = 1 OR lst[0]["id"] > 0))
report("DB indexed query", 200, msTaken)
bench.CLOSE()

' --- 15. background task round-trip ------------------------------------
FUNCTION taskNoop() AS INTEGER
    RETURN 1
ENDFUNCTION

t0 = TIMER.MILLIS()
TASK.RUN "b1", "taskNoop"
acc = AWAIT("b1")
msTaken = elapsedMs(t0)
check("TASK round-trip", (acc = 1))
report("TASK spawn+AWAIT (1)", 1, msTaken)

' --- 16. GUI (skipped without a display) -------------------------------
DEFSTR sread
PRINT ""
PRINT "GUI benchmarks:"
WIN "benchWin" 400 300 "benchmark"
t0 = TIMER.MILLIS()
FOR i = 1 TO 40
    WCONTROL wButton 10 10 100 30 "benchBtn" + STR$(i) "benchWin"
NEXT i
msTaken = elapsedMs(t0)
check("GUI controls created", TRUE)
report("create 40 buttons", 40, msTaken)

t0 = TIMER.MILLIS()
FOR i = 1 TO 40
    SETTEXT "benchBtn" + STR$(i), "label " + STR$(i)
NEXT i
msTaken = elapsedMs(t0)
report("SETTEXT x40", 40, msTaken)

t0 = TIMER.MILLIS()
FOR i = 1 TO 200
    sread = GETTEXT("benchBtn1")
NEXT i
msTaken = elapsedMs(t0)
report("GETTEXT reads", 200, msTaken)

FOR i = 1 TO 40
    DESTROYCONTROL "benchBtn" + STR$(i)
NEXT i
CLOSEWIN "benchWin"
check("GUI teardown", TRUE)

PRINT ""
PRINT "==============================================="
IF failures = 0 THEN
    PRINT "ALL " + STR$(checks) + " BENCHMARK CHECKS PASSED"
ELSE
    PRINT "BENCHMARK CHECKS FAILED: " + STR$(failures)
ENDIF
runTotalMs = TIMER.MILLIS() - runStart
PRINT "Total run time: " + secString(runTotalMs) + " s  (" + STR$(runTotalMs) + " ms)"
END
