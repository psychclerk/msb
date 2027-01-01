# ABasic — a simple typed BASIC with a built-in GUI

ABasic is a small programming language in the classic BASIC tradition,
modernized: explicit declarations, static types, structured loops, real
functions, classes and modules — and a **desktop GUI framework built into
the language**, with automatic **high-DPI scaling**.

It is made for beginners, hobbyists and anyone who wants to write a
program — including full windowed (GUI) programs, database tools,
reporting and developer tools — without fighting a toolchain.

ABasic is a pure-Python package (`abasic/`). If you have Python 3.10 or
newer you can run ABasic programs today. It compiles its programs into
self-contained executables too (section 18) — no installer, no
dependencies on the target machine.

---

## 1. Installation and quick start

### What you need

1. **Python 3.10 or newer** — get it from
   [python.org](https://www.python.org/downloads/) (on Windows, tick
   "Add Python to PATH" during setup).
2. **wxPython** for GUI programs (ABasic's GUI backend):
   ```
   pip install wxPython
   ```
   Console-only programs run without it; a GUI program without wxPython
   stops with a clear `error[E3000]` report telling you to install it.
3. *Optional:* an embedded web browser control for GUI programs:
   ```
   pip install abasic[browser]
   ```
   Without it the browser control falls back to a lightweight HTML view.

Everything else ABasic uses (SQLite databases, dates, JSON, CSV, files,
math, ...) is already built into Python.

### Get ABasic and run it

```
git clone https://github.com/psychclerk/msb.git
cd msb
```

Run a program:

```
python -m abasic examples/hello.bas
```

A hello world looks like this:

```basic
PRINT "Hello, world!"
```

Save it in a file ending in `.bas` (or `.txt`) and run it. A good first
check that everything is installed correctly:

```
python -m abasic examples/hello.bas             # console tour of the language
python -m abasic examples/calculator.bas        # opens a working GUI calculator
python -m abasic examples/test.bas              # in-language regression suite (413 checks)
python -m abasic examples/benchmark.bas         # performance suite
python -m abasic --check examples/data.bas      # compiles: parse + semantic analysis
```

Want a window with a button?

```basic
WIN "mainWindow" 400 300 "My Application"

WCONTROL wButton 120 120 160 40 "helloBtn" 0
SETTEXT "helloBtn", "Say hello"

SUBID "helloBtn" ON CLICK
    MESSAGEBOX "Hello from the button!"
ENDSUB

WAIT
```

`WIN` creates the window (in logical pixels — ABasic scales everything
for your display automatically, see section 19), `WCONTROL` adds a
button, `SUBID ... ON CLICK` binds the event, and `WAIT` runs the
application until it exits.

---

## 2. The rules of the language

- **Keywords are case-insensitive** (`PRINT`, `print`, `Print` all work);
  **variable names are case-sensitive** (`total` and `Total` are
  different variables). Use camelCase for names.
- **Every variable is declared before use**, with its type:
  ```basic
  DEFINT age
  DEFSTR userName
  ```
- **Static types.** A `DEFINT` variable holds whole numbers only; a
  `DEFSTR` holds text; assignments of the wrong type are errors, caught
  at run time and flagged by the compiler (section 18).
- **Comments** start with a single quote:
  ```basic
  ' this whole line is a comment
  DEFINT x  ' so is this trailing part
  ```
- **Text (strings)** are written in `"double quotes"`. Escapes like `\n`
  and `\t` work inside strings.
- **Several instructions on one line** are allowed, separated by
  semicolons (one per line is recommended):
  ```basic
  a = 10; b = 20; total = a + b
  ```
- **Constants** never change once defined:
  ```basic
  CONST APPNAME = "My Tool"
  ```

### Line continuation

A statement may continue on the following line by ending the first line
with `...`:

```basic
DEFNUM big
big = 2 + ...
    4
DEFSTR s
s = "con" + ...
    "cat"
```

This works inside command arguments too, so long GUI calls stay
readable.

### String interpolation

Inside any `"..."` string, `${...}` evaluates an ABasic expression and
inserts the result:

```basic
DEFSTR who
who = "world"
PRINT "Hello ${who}!"            ' Hello world!
PRINT "n=${1 + 2}"               ' n=3
PRINT "up=${UPPER$(who)}"        ' up=WORLD
```

Write `\${` when you want a literal `${` in the text. Any value
interpolates (numbers, booleans, `NULL`, object members, calls).

### Heredocs (triple-quoted strings)

Long text — SQL, HTML, templates — is easier with `"""..."""`, which
spans lines and keeps them verbatim:

```basic
DEFSTR query
query = """SELECT *
FROM users
WHERE active = 1"""
```

### Console screen: CLS and COLOR

Console programs can clear the screen and set text colors.

**CLS** clears the screen and moves the cursor home. It takes no
arguments and works on the terminal only (GUI windows are untouched):

```basic
PRINT "this will disappear"
CLS
PRINT "fresh screen"
```

**COLOR** sets the console colors used by later output:
`COLOR foreground[, background]`. Colors follow the classic BASIC
palette for 0-15; values 16-255 pick from the 256-color terminal
palette. Omitting an argument keeps the current color, and `COLOR`
with no arguments restores the terminal defaults:

```basic
COLOR 14                 ' yellow text
PRINT "warning in yellow"
COLOR 15, 1              ' white on blue
PRINT "status bar"
COLOR                    ' back to the terminal default
PRINT "plain again"
```

| Value | Color | Value | Color |
|-------|-------|-------|-------|
| 0     | black | 8     | dark gray |
| 1     | blue  | 9     | light blue |
| 2     | green | 10    | light green |
| 3     | cyan  | 11    | light cyan |
| 4     | red   | 12    | light red |
| 5     | magenta | 13  | light magenta |
| 6     | brown | 14    | yellow |
| 7     | light gray | 15 | white |

### Console cursor and keys: LOCATE and INKEY

**LOCATE** moves the console cursor to a 1-based position, as in QBasic:
`LOCATE row[, col[, cursor]]`. An omitted slot keeps the current
position, and the optional third argument hides (0) or shows (1) the
text cursor:

```basic
CLS
LOCATE 5, 10, 0            ' row 5, column 10, cursor hidden
PRINT "positioned"
LOCATE 20, 1               ' bottom area, cursor visibility unchanged
PRINT "press a key..."
LOCATE 20, 18, 1
```

**INKEY** (also written `INKEY$`, as in QBasic) reads one pending
keystroke from the console keyboard without waiting or echoing — the
empty string when no key was pressed. Arrow and function keys arrive
as extended codes: two characters on Windows, escape sequences
elsewhere. It never blocks, so it powers game loops:

```basic
DEFSTR k
PRINT "press Q to quit"
WHILE TRUE
    k = INKEY
    IF k = "q" OR k = "Q" THEN
        END
    ENDIF
    IF k <> "" THEN
        PRINT "you pressed " + k
    ENDIF
ENDWHILE
```

**SLEEP** pauses the program. `SLEEP seconds` waits that long
(fractions like `SLEEP 0.5` work); a bare `SLEEP` waits until a key is
pressed, as in QBasic — with redirected input it returns at once:

```basic
PRINT "3..."
SLEEP 1
PRINT "2..."
SLEEP 1
PRINT "1..."
SLEEP 1
PRINT "Go!"
SLEEP                       ' wait until a key is pressed
```

Note the different unit elsewhere: `TIMER.SLEEP ms` sleeps for
milliseconds as a module call.

### Sound: BEEP and SOUND

**BEEP** plays a short beep (the terminal bell), like QBasic:

```basic
IF x < 0 THEN
    BEEP
    PRINT "negative!"
ENDIF
```

**SOUND frequency, duration** plays a tone, as in QBasic. The
frequency is in Hz (37-32767) and the duration in clock ticks
(18.2 ticks per second, so 18.2 ≈ one second). On Windows the tone is
played through the sound card; other terminals fall back to the bell:

```basic
SOUND 440, 18.2         ' one second concert A
SOUND 880, 9.1          ' half second octave up
```

When a program ends with an error, the CLI plays a short beep along
with the error report.

### Console input: INPUT

**INPUT** reads a line from the keyboard in console runs, as in QBasic:

```basic
DEFSTR name
DEFINT age
INPUT "Name: ", name        ' prints the prompt as-is
INPUT "Age: "; age          ' ';' appends a question mark
PRINT "Hello " + name
```

Without a prompt, INPUT prints `? `. Values are converted to each
variable's declared type — STRING, INTEGER, NUMBER or BOOLEAN
(TRUE/FALSE/1/0); invalid or missing values re-prompt with
`? Redo from start`. Several variables read one line of
comma-separated values:

```basic
DEFINT width, height
INPUT "size (w,h): ", width, height
```

`INPUT` also assigns to list and dict elements (`INPUT xs[i]`).
Reading past end of input (Ctrl+Z then Enter on Windows, Ctrl+D on
Linux) raises an `IOException`.

### IMPORT

**IMPORT** brings any Python module into the program. The imported name
works like a constant: call its functions and read its properties with
a dot.

```basic
IMPORT math
IMPORT json AS j
IMPORT os.path AS p

DEFNUM root
DEFSTR encoded
root = math.sqrt(16)        ' 4.0
PRINT math.pi               ' 3.14159...
encoded = j.dumps(["a", "b"])   ' ABasic lists convert automatically
PRINT p.join("folder", "file.txt")
```

The data types: `INTEGER`, `NUMBER` (decimals), `STRING`, `BOOLEAN`,
`DATE`, `TIME`, `DATETIME`, `LIST`, `DICT`, `BYTES`, `OBJECT` (a class
instance, section 2.8), the handles `FILE` and `DB`, and `MODULE`
(a Python module bound by IMPORT).

---

## 3. Decisions and loops

```basic
IF age >= 18 THEN
    PRINT "You are an adult"
ELSEIF age >= 13 THEN
    PRINT "You are a teenager"
ELSE
    PRINT "You are a child"
ENDIF
```

One-line form:

```basic
IF score > 90 THEN PRINT "Grade A" ELSE PRINT "Try again"
```

Comparisons: `=` (equal), `<>` (not equal), `>`, `<`, `>=`, `<=`.
Logic words: `AND`, `OR`, `NOT` (short-circuit; conditions must be
`BOOLEAN`).

Loops:

```basic
DEFINT i

FOR i = 1 TO 10
    PRINT i
NEXT

FOR i = 10 TO 1 STEP -2
    PRINT i
NEXT

DEFINT count
count = 0
WHILE count < 10
    count = count + 1
ENDWHILE

DO
    count = count + 1
UNTIL count = 10
```

Inside any loop: `EXIT FOR` / `EXIT WHILE` / `EXIT DO` leave it,
`CONTINUE FOR` / `CONTINUE WHILE` / `CONTINUE DO` start the next turn.

```basic
DEFINT total
total = 0
FOR i = 1 TO 100
    IF i MOD 2 = 0 THEN
        CONTINUE FOR
    ENDIF
    IF total > 500 THEN
        EXIT FOR
    ENDIF
    total = total + i
NEXT
```

The loop variable must be declared (`DEFINT i`) and holds its value
after the loop ends.

---

## 4. Functions and SUBs

A `FUNCTION` returns a value; a `SUB` performs an action. Parameters can
carry types, defaults, and be passed by keyword:

```basic
FUNCTION addNumbers(a AS INTEGER, b AS INTEGER) AS INTEGER
    RETURN a + b
ENDFUNCTION

FUNCTION greet(name AS STRING, message AS STRING = "Hello") AS STRING
    RETURN message + " " + name
ENDFUNCTION

DEFINT result
result = addNumbers(10, 20)         ' 30
PRINT greet("Amit")                 ' Hello Amit
PRINT greet("Amit", "Hi")           ' Hi Amit

FUNCTION calculate(price AS NUMBER, tax AS NUMBER) AS NUMBER
    RETURN price * (100 + tax) / 100
ENDFUNCTION

DEFNUM bill
bill = calculate(price = 100, tax = 5)   ' keyword arguments work
```

```basic
SUB showMessage(message AS STRING)
    PRINT message
ENDSUB

showMessage("Hello")
```

Rules:

- Primitives (numbers, strings, booleans) are passed **by value**;
  lists, dictionaries and objects are passed **by reference** — a SUB
  that adds to a list you passed really adds to your list.
- A `RETURN` inside a SUB simply ends it early.
- Functions, SUBs, classes and modules may be defined anywhere in the
  file — they are recognized from the top, so you can call before you
  define.

---

## 5. Classes

`CLASS` defines a new object type with fields, constants and methods.
`ME` is the instance inside its methods; `NEW` creates an instance by
calling its `init` SUB (the constructor). Inheritance with `EXTENDS`
overrides methods; `Base.method(ME)` calls the inherited version.

```basic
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

DEFOBJ pet
pet = NEW Animal("Cat", 4)
PRINT pet.name                 ' Cat
PRINT pet.describe()           ' Cat/4
PRINT pet.SPECIES              ' generic

pet = NEW Dog("Rex", 4)
PRINT pet.describe()           ' Dog:Rex/4
PRINT pet.legs                 ' 4   (inherited field)
PRINT TYPEOF(pet)              ' Dog
```

Fields, `CONST`s and methods are all visible on the instance; a
missing member or a wrong constructor arity raises an error you can
catch (`ArgumentException` for arity). Objects are reference values:
assigning one to another variable shares the same instance.

---

## 6. Modules

`MODULE` groups constants and functions under a name — the built-in
standard library (section 8) and your own code work the same way:

```basic
MODULE Geometry
    CONST TAU = 6.283185

    FUNCTION circleCircumference(r AS NUMBER) AS NUMBER
        RETURN TAU * r
    ENDFUNCTION

    FUNCTION scale(x AS NUMBER, k AS NUMBER = 2.0) AS NUMBER
        RETURN x * k
    ENDFUNCTION

    SUB resetLog()
        PRINT "reset"
    ENDSUB
ENDMODULE

PRINT Geometry.TAU                       ' 6.283185
PRINT Geometry.circleCircumference(1)    ' 6.283185
PRINT Geometry.scale(3)                  ' 6.0
GEOMETRY.RESETLOG()                      ' SUBs also work in command form
```

Members are reached with `Module.member`; a module's own functions see
the module's constants. The standard modules (`FILE`, `DB`, `HTTP`,
...) are exactly this mechanism, provided by the runtime.

---

## 7. Errors: TRY, CATCH, FINALLY, ERR

```basic
TRY
    OPENFILE dataFile, "data.txt", "READ"
    PRINT dataFile.READ()
CATCH FileNotFoundException
    PRINT "File not found"
CATCH IOException
    PRINT "File operation failed"
CATCH Exception
    PRINT "Unexpected error"
FINALLY
    dataFile.CLOSE()
ENDTRY
```

- `CATCH Exception` catches everything; put it **last** — the first
  matching clause wins.
- `CATCH SomeType AS info` binds the error message to a variable.
- `FINALLY` always runs, even when an error was caught or the block
  returned. Compile errors inside `TRY` (an unknown command, for
  example) are caught at run time too.
- Error types include: `Exception`, `TypeException`, `ValueException`,
  `IndexException`, `KeyException`, `NullReferenceException`,
  `DivisionByZeroException`, `FileNotFoundException`, `IOException`,
  `DatabaseException`, `HttpException`, `ArgumentException`,
  `GuiException`.

The **ERR object** (also `ERROR`) describes the last caught error:

```basic
TRY
    DEFNUM bad
    bad = 1 / 0
CATCH DivisionByZeroException
    PRINT ERR.TYPE             ' DivisionByZeroException
    PRINT ERR.MESSAGE          ' division by zero
    PRINT ERR.LINE             ' the line of the failing statement
    PRINT ERR.COL
    PRINT JOIN$(ERR.STACK, CHR$(10))   ' call stack; ERR.TRACE is a synonym
ENDTRY
```

Outside a `CATCH`, `ERR.TYPE` and `ERR.MESSAGE` are `NULL` and
`ERR.LINE`/`ERR.COL` are `0`.

### Errors on the command line

When a program stops with an uncaught error, ABasic prints a rust-style
report on the CLI instead of a Python traceback:

```
error[E2010]: DivisionByZeroException: division by zero
  --> hello.bas:12
help: check the divisor before dividing or using MOD

call stack:
  in FUNCTION average (called from line 20)
```

- The `E`-code identifies the kind of problem: `E1000` bad character,
  `E1100` syntax, `E2000` undeclared variable, `E2001` unknown name,
  `E2010` division by zero, `E2011` duplicate declaration, `E2020`
  wrong type, `E2021` wrong arguments, `E2100` bad index/key/value,
  `E2101` file/IO, `E2102` database, `E2103` HTTP, `E3000` GUI,
  `E1999` an internal bug in ABasic itself (please report those).
- Colors follow rust conventions and turn off automatically when the
  output is piped or `NO_COLOR` is set.
- Errors inside event handlers are reported the same way without
  stopping the program.

---

## 8. Built-in functions

Every name here is callable anywhere (GUI-only ones are marked and
explained in section 12).

| Function | Returns |
|---|---|
| `STR$(v)` | any value as text (`TRUE`/`FALSE` render uppercase) |
| `VAL(s)` | text to number (0 when not numeric) |
| `STRLEN(s)` | length in characters |
| `LEFT$(s, n)` / `RIGHT$(s, n)` | first / last `n` characters |
| `MID$(s, start, n)` | `n` characters from `start` |
| `INSTR(hay, needle)` | 0-based position of `needle` (-1 if absent) |
| `INSTR(start, hay, needle)` | search from `start` |
| `UPPER$(s)` / `LOWER$(s)` / `TRIM$(s)` | case and whitespace |
| `REPLACE$(s, old, new)` | replace every `old` |
| `SPLIT$(s, sep)` | LIST of parts |
| `JOIN$(list, sep)` | inverse of `SPLIT$` |
| `CHR$(code)` / `ASC(s)` | character from code / code of first char |
| `CONVERT(v, "TYPE")` | explicit conversion: `NUMBER`, `INTEGER`, `STRING`, `BOOLEAN`, `DATE`, `DATETIME`, `TIME`, `BYTES` |
| `TYPEOF(v)` | the value's type name |
| `ISNUMBER(v)` `ISSTRING(v)` `ISBOOLEAN(v)` `ISLIST(v)` `ISDICT(v)` `ISNULL(v)` | type checks |
| `SQR(x)` `ABS(x)` `INT(x)` `SGN(x)` | math |
| `MIN(a, b)` / `MAX(a, b)` | extremes |
| `SIN(x)` `COS(x)` `TAN(x)` `LN(x)` `LOG(x)` `EXP(x)` | math |
| `RND` / `RND(n)` | random 0..1 / random whole 0..n-1 |
| `DATE(y, m, d)` / `TIME(h, m, s)` / `DATETIME(y, m, d, h, mi, s)` | build values |
| `TODAY()` / `NOW()` | current date / date-time |
| `FORMATDATE(d, fmt)` / `FORMATTIME(t, fmt)` | format (`%d/%m/%Y` style) |
| `DATEADD("days", n, date)` | shifted date (also months, years, hours, minutes, seconds) |
| `DATEDIFF("days", later, earlier)` | difference in the named unit |

`+` joins strings and adds numbers — it never mixes the two
(`"Total: " + 5` is a type error; convert first with `STR$(5)`).

---

## 9. Lists and dictionaries

Lists (zero-based):

```basic
DEFLIST colors

colors.ADD("Red")
colors.ADD("Green")
colors.ADD("Blue")

PRINT colors[0]              ' Red
colors[0] = "Yellow"         ' replace an item
PRINT colors.COUNT           ' 3
colors.INSERT(1, "Pink")     ' insert at position
PRINT colors.INDEX("Blue")   ' position of a value (-1 if absent)
colors.REMOVE(2)             ' remove by position, returns the item
colors.CLEAR()               ' empty the list
```

Build a list in one line: `marks = [10, 20, 30]`.

Dictionaries (keys are unique; read and write with `["key"]`):

```basic
DEFDICT user

user["name"] = "Amit"
user["age"] = 25

PRINT user["name"]               ' Amit
PRINT user.COUNT                 ' 2
PRINT user.CONTAINS("age")       ' TRUE
user.ADD("city", "Pune")         ' error if the key already exists
DEFDICT user2
user2 = {"name": "Amit", "age": 25}      ' dictionary literal
DEFSTR names
names = JOIN$(user2.KEYS(), ",")         ' KEYS() and VALUES() give lists
user2.REMOVE("city")
user2.CLEAR()
```

`NULL` can be stored in any declared variable — useful when a function
may return `NULL` (dialog cancellations, missing selections). Reading
a member or calling a method on `NULL` raises `NullReferenceException`.

---

## 10. Standard modules

The standard library lives in modules reached with a dot. Every module
accepts both forms: `FILE.READ("a.txt")` (function form, returns a
value) and the command form `FILE.WRITE "a.txt", "hi"` for actions.

### Files, folders and the console

```basic
FILE.WRITE("note.txt", "hello")
PRINT FILE.READ("note.txt")          ' hello
PRINT FILE.EXISTS("note.txt")        ' TRUE
FILE.APPEND("note.txt", CHR$(10) + "more")

DEFFILE dataFile
OPENFILE dataFile, "note.txt", "READ"
DEFSTR line
line = dataFile.READLINE()           ' one line without its newline
PRINT line
dataFile.CLOSE()
```

Modes for `OPENFILE`: `"READ"`, `"WRITE"`, `"APPEND"`, `"READWRITE"`;
`WRITEFILE outFile, text` is the statement form of writing.

```basic
DEFBYTES imageData
imageData = FILE.READBYTES("image.png")     ' BYTES in, BYTES out
FILE.WRITEBYTES("copy.png", imageData)
```

The rest of the file API: `FILE.SIZE("a.txt")` (bytes),
`FILE.NAME("/tmp/a.txt")` (no path), `FILE.EXTENSION("a.tar.gz")`
(`"gz"`, without the dot), `FILE.LINES("a.txt")` (list of lines),
`FILE.COPY`, `FILE.MOVE`, `FILE.DELETE`.

Folders:

```basic
DIR.CREATE("docs")
DIR.LIST(".")            ' list of names
DIR.EXISTS("docs")
DIR.CURRENT()
DIR.CHANGE("docs")
DIR.DELETE("docs")
```

### ENV, ARGS, KWARGS

```basic
PRINT ENV.OS             ' also ENV.ARCH, ENV.HOME, ENV.APPDIR,
                         ' ENV.EXEDIR, ENV.TEMP, ENV.USER, ENV.CWD
ENV.SETVAR("EDITOR", "notepad")
PRINT ENV.GETVAR("EDITOR")

PRINT ARGS.COUNT         ' all arguments, including the program file
PRINT KWARGS.COUNT       ' arguments after the program file
PRINT KWARGS.GET(0)      ' also KWARGS[0]
```

### Dates, time and math modules

```basic
DEFDATE birthday
birthday = DATE.MAKE(2026, 12, 26)
DEFDATE parsed
parsed = DATE.PARSE("26/12/2026", "%d/%m/%Y")
PRINT DATE.NOW

DEFTIME alarm
alarm = TIME.MAKE(8, 30, 0)
PRINT TIME.FORMAT(alarm, "%H:%M")
PRINT TIME.NOW

PRINT TIMER.MILLIS           ' property: ms since program start
PRINT TIMER.SECONDS          ' property: seconds since program start
TIMER.RESET()                ' also TIMER.MILLIS() / TIMER.SECONDS()
TIMER.SLEEP(0.5)             ' pause half a second (console code)

PRINT MATH.POW(2, 10)        ' 1024.0
PRINT MATH.HYPOT(3, 4)       ' 5.0
PRINT MATH.ATAN2(1, 1)
PRINT MATH.RANDOM(1, 6)      ' whole number in range
```

### STRING, JSON, CSV, URL, REGEX

```basic
PRINT STRING.REPEAT("ab", 3)     ' ababab
PRINT STRING.REVERSE("abc")      ' cba
PRINT STRING.FORMAT("Hi {0}, you are {1}", "Ann", 22)   ' Hi Ann, you are 22

DEFDICT obj
obj = JSON.PARSE("{\"a\": 1}")
PRINT JSON.STRINGIFY(obj)        ' also JSON.TOSTRING

CSV.WRITE("t.csv", [["a", 1], ["b", 2]])
DEFINT n
n = CSV.READ("t.csv").COUNT
DEFDICT row
row = CSV.READDICT("t.csv")[0]   ' first row as key/value using the header

PRINT URL.ENCODE("a b")          ' a%20b
PRINT URL.DECODE("a%20b")
DEFDICT parts
parts = URL.PARSE("https://host/p?q=1")   ' scheme, host, path, query...

PRINT REGEX.MATCH("abc123", "^[a-z]+")     ' TRUE
PRINT REGEX.FIND("abc123", "[0-9]+")       ' first match or NULL
PRINT REGEX.FINDALL("a1b2", "[0-9]").COUNT ' list of all matches
PRINT REGEX.REPLACE("a1b2", "[0-9]", "#")  ' a#b#
```

### LOG and PROCESS

```basic
LOG.SETFILE("app.log")
LOG.SETLEVEL("DEBUG")        ' DEBUG, INFO, WARN, ERROR
LOG.INFO "started"           ' also LOG.DEBUG, LOG.WARN, LOG.ERROR
LOG.WARN("disk almost full") ' each line: [timestamp] [LEVEL] message
```

```basic
DEFSTR out
out = PROCESS.OUTPUT("python3", "-c", "print('hi')")   ' "hi" (stdout)
PROCESS.RUN("notepad", "notes.txt")                    ' run and wait

DEFSTR handle
handle = PROCESS.START("longjob.bat")    ' start without waiting
WHILE NOT PROCESS.DONE(handle)
    TIMER.SLEEP(0.1)
ENDWHILE
PRINT PROCESS.RESULT(handle)
```

### ZIP

```basic
ZIP.CREATE("bundle.zip")
ZIP.ADD("bundle.zip", "note.txt")
DEFINT n
n = ZIP.LIST("bundle.zip").COUNT
ZIP.EXTRACT("bundle.zip", "out")
```

### CONFIG — per-user settings

`CONFIG` persists application settings as JSON. Without setup it uses
`abasic_config.json` next to the program; `CONFIG.USE "appname"`
switches to a per-user file (`%APPDATA%\abasic\appname.config.json` on
Windows, `~/.config/abasic/...` on Linux, `~/Library/Application
Support/abasic/...` on macOS). Values keep their ABasic type (numbers,
booleans, lists, dicts).

```basic
CONFIG.USE "myapp"
CONFIG.SET("volume", 80)
DEFNUM vol
vol = CONFIG.GET("volume")           ' 80
vol = CONFIG.GET("volume", 50)       ' second argument = default when absent
IF CONFIG.HAS("volume") THEN
    CONFIG.DELETE("volume")
ENDIF
```

### CLIPBOARD (GUI programs)

```basic
CLIPBOARD.SETTEXT "copied!"
DEFSTR clip
clip = CLIPBOARD.GETTEXT()
CLIPBOARD.CLEAR()
```

### PASSWORD — strength checking

```basic
DEFINT score
score = PASSWORD.STRENGTH("Str0ng!pass")     ' 0..100 (PASSWORD.SCORE works too)
PRINT PASSWORD.LABEL("abc")                  ' VERY WEAK / WEAK / FAIR /
                                             ' STRONG / VERY STRONG
IF PASSWORD.VALID("abc", 8) = FALSE THEN     ' minimum length + score >= 45
    PRINT "choose a stronger password"
ENDIF
```

### DB — SQLite databases

Open a database and use the handle; `DB.*` commands accept the handle
as first argument and mirror the handle methods.

```basic
DEFDB database

database = DB.OPEN("app.db")

database.EXECUTE("CREATE TABLE IF NOT EXISTS users (id INTEGER, name TEXT, age INTEGER)")

' Parameterized statements are the recommended way to handle user
' values — they cannot be used for SQL injection:
database.EXECUTE("INSERT INTO users VALUES (?, ?, ?)", 1, "Amit", 25)
database.EXECUTE("INSERT INTO users VALUES (?, ?, ?)", 2, "Neha", 30)

DEFLIST result
result = database.QUERY("SELECT * FROM users WHERE age > ? ORDER BY id", 18)

PRINT result[0]["name"]              ' records behave like dictionaries
```

Transactions — group changes, or undo them all — in either form:

```basic
database.BEGIN()                     ' same as: DB.BEGIN database
database.EXECUTE("UPDATE users SET age = 26 WHERE id = 1")
database.COMMIT()                    ' or database.ROLLBACK() / DB.ROLLBACK database
```

`database.LASTINSERTID()` (or `DB.LASTID database`) returns the id of
the row the last statement inserted. `DB.EXECMANY database, sql, rows`
runs one statement for every row in a list of lists:

```basic
DEFLIST rows
rows = [[3, "Kim", 28], [4, "Lee", 31]]
DB.EXECMANY database, "INSERT INTO users VALUES (?, ?, ?)", rows
```

Schema migrations are versioned per application name; `DB.MIGRATE`
applies a version once and skips already-applied ones:

```basic
DEFBOOL applied
applied = DB.MIGRATE(database, "myapp", 1, ...
    "CREATE TABLE IF NOT EXISTS meta (k TEXT, v TEXT)")
applied = DB.MIGRATE(database, "myapp", 2, "ALTER TABLE meta ADD n INTEGER")
```

`database.PATH` gives the file the handle opened. A failed statement
raises a `DatabaseException`, so you can catch it. Always
`database.CLOSE()` when done — a `FINALLY` block is a good place.

### HTTP

```basic
DEFSTR response
response = HTTP.GET("https://example.com")
PRINT response
```

All verbs work: `HTTP.GET`, `HTTP.POST`, `HTTP.PUT`, `HTTP.PATCH`,
`HTTP.DELETE` — each takes `(url)` or `(url, body, headers, timeout)`.
Modern style passes an options dictionary as the last argument:

```basic
DEFDICT headers
headers.ADD("Authorization", "Bearer TOKEN")
DEFSTR body
body = HTTP.POST("https://api.example.com/items", "{\"name\": \"x\"}", ...
                 {"HEADERS": headers, "TIMEOUT": 10})
```

When you need more than the body — status code, response headers,
cookies, the final URL — use `HTTP.REQUEST(method, url, options)`:

```basic
DEFDICT result
result = HTTP.REQUEST("GET", "https://example.com", {"TIMEOUT": 10})
PRINT result["status"]         ' 200
PRINT result["body"]           ' response text
PRINT result["url"]            ' final URL after redirects
DEFDICT responseHeaders
responseHeaders = result["headers"]
DEFDICT cookies
cookies = result["cookies"]    ' Set-Cookie values, name -> value
```

`HTTP.DOWNLOAD("https://.../file.zip", "file.zip")` saves a file to
disk and returns the number of bytes written. For very large responses
`HTTP.STREAM(url, "chunkHandler", options)` calls your SUB once per
64 KiB chunk with `(chunk, bytesSoFar, totalBytes)` (totalBytes is 0
when the server sends no Content-Length) and returns the total — run
it inside a `TASK` so the UI stays responsive:

```basic
DEFLIST parts
SUB onChunk(chunk AS STRING, soFar AS INTEGER, total AS INTEGER)
    parts.ADD(chunk)
ENDSUB
```

Errors raise `HttpException` — wrap calls in `TRY` when the
network may be down. A non-2xx answer (a 404, for example) is also an
`HttpException`.

### TASK / AWAIT — background tasks

`TASK.RUN` executes one of your SUBs or FUNCTIONs on a worker thread
with arguments, so long-running work (HTTP, DB, file scans) never
freezes the GUI. `AWAIT(taskId)` blocks until the task finishes and
returns its result; task errors surface as `JobException`.

```basic
DEFDB database
database = DB.OPEN("app.db")
DEFSTR summary
FUNCTION fetchTotal(userId AS INTEGER) AS STRING
    TASK.YIELD                       ' cooperative point (also sees cancel)
    DEFDICT rows
    rows = database.QUERY("SELECT total FROM orders WHERE user = ?", userId)
    RETURN STR$(rows.COUNT())
ENDFUNCTION

TASK.RUN "fetch", "fetchTotal", 7    ' task name, SUB name, arguments
summary = AWAIT("fetch")             ' blocks, returns "…", raises on error
```

Poll-style API for console programs:

```basic
TASK.RUN "scan", "scanFolder"
WHILE TASK.RUNNING("scan")
    TIMER.SLEEP(0.1)
ENDWHILE
PRINT TASK.RESULT("scan")            ' error text if the task failed
PRINT TASK.DONE("scan"); TASK.ERROR("scan"); TASK.COUNT()
```

Completion can also arrive as events — bind handlers with the task
name and they fire on the main thread, so touching the GUI inside them
is safe:

```basic
SUBID "fetch" ON DONE
    SETTEXT "lblStatus", "done: " + EVENT.VALUE
ENDSUB
SUBID "fetch" ON ERROR
    SETTEXT "lblStatus", "failed: " + EVENT.VALUE
ENDSUB
```

Long computations should call `TASK.YIELD` regularly; it is the
cooperative checkpoint where a `TASK.CANCEL "scan"` request takes
effect (the task then stops with a `JobException`).
`TASK.CANCELLED("scan")` reports the flag without raising it.

**The one rule:** worker threads must not touch the GUI. Collect data
in the task and update widgets in an `ON DONE` handler or after
`AWAIT` — a GUI call from inside a task raises `GuiException` instead
of crashing.

`JOBS.SPAWN` remains as a compact alias for the parameterless case
(`JOBS.SPAWN "name", "sub"`, `JOBS.WAIT`, `JOBS.RESULT`, `JOBS.ERROR`,
`JOBS.RUNNING`, `JOBS.COUNT`).

### WSOCKET — WebSockets

`WSOCKET` is a client for `ws://` and `wss://` endpoints (RFC 6455,
no extra packages needed). Sockets are named; each can be driven by
polling (`RECV`) or by events (`ON`).

```basic
WSOCKET.OPEN "chat", "wss://chat.example.com/room1"
WSOCKET.SEND "chat", "hello"
DEFSTR message
message = WSOCKET.RECV("chat", 5)    ' blocks up to 5s; NULL on timeout
IF WSOCKET.OPENED("chat") THEN
    WSOCKET.CLOSE "chat"
ENDIF
```

- `WSOCKET.OPEN name, url` — connect (`ws://` or `wss://`); raises
  `ConnectionException` when the handshake fails
- `WSOCKET.SEND name, text` — send a text message
- `WSOCKET.RECV(name [, timeoutSecs])` — next text message as a STRING,
  `NULL` when nothing arrives in time; raises `ConnectionException`
  when the connection closes or errors
- `WSOCKET.OPENED(name)` — TRUE while the connection is up
- `WSOCKET.CLOSE name` — closing handshake, then the socket is forgotten
- `WSOCKET.COUNT()` — open sockets

Event-driven style (recommended in GUI programs): a background reader
delivers `MESSAGE`, `CLOSED` and `ERROR` events on the main thread —
the handlers may update the GUI directly:

```basic
SUBID "chat" ON MESSAGE
    LISTBOX.ADD "lbLog", EVENT.VALUE
ENDSUB
SUBID "chat" ON CLOSED
    SETTEXT "lblState", "disconnected"
ENDSUB

WSOCKET.OPEN "chat", "ws://127.0.0.1:8080/feed"
WSOCKET.ON "chat", "reader"          ' requires the MESSAGE handler above
WSOCKET.SEND "chat", "subscribe"
```

### PRINT — printing and PDF export

`PRINT.TEXT` accumulates lines on a report page, `PRINT.PAGEBREAK`
starts a new page; the buffer can be saved as a PDF or handed to the
platform's printing system (`PRINT.DIALOG`, `PRINT.PREVIEW` and
`PRINT.SETUP` need a GUI and show a dialog).

```basic
PRINT.TEXT "Quarterly report"
PRINT.TEXT "----------------"
PRINT.PAGEBREAK
PRINT.TEXT "Appendix"

DEFINT pages
pages = PRINT.PDFSAVE("report.pdf", "Quarterly report")   ' returns page count
PRINT.CLEAR
```

---

## 11. GUI programs

ABasic ships with a full desktop GUI (wxPython, **DPI-aware**). Run GUI
programs the same way as console programs:
`python -m abasic myapp.bas`. The window is created immediately by
`WIN`; `WAIT` keeps the app open until it exits.

### GUI-first layout

You can declare every window, control, menu, toolbar and event handler
at the top of the file and put the SUBs and FUNCTIONs they call later —
calls are resolved by name (hoisting), never by position. This keeps the
whole user interface in one place:

```basic
' --- the interface -----------------------------------------------
WIN "mainWindow" 600 400 "GUI First"
WCONTROL wButton 20 20 120 32 "btnGo" 0
WCONTROL wEditbox 20 70 200 30 "txtName" 0
SETTEXT "txtName", "Amit"
STATUS.SETTEXT "mainWindow", "Ready"
SUBID "btnGo" ON CLICK
    doWork(EVENT.VALUE)
ENDSUB
SUBAPP ON START
    boot()
ENDSUB
WAIT

' --- the logic ----------------------------------------------------
SUB boot()
    SETTEXT "txtName", "Ready to go"
    APP.EXIT                     ' ends the app from the START handler
ENDSUB

SUB doWork(msg AS STRING)
    PRINT msg + ":" + GETTEXT("txtName")
ENDSUB
```

The one rule that is *not* relaxed: variables must still be declared
(`DEF*`/`CONST`) before the statements that use them.

### Windows

```basic
WIN "mainWindow" 800 600 "My Application"    ' name, width, height, title

SETWINCAPTION "mainWindow", "New Title"
SETWINSIZE "mainWindow", 1024, 768
SETWINPOSITION "mainWindow", 100, 100
CENTERWIN "mainWindow"
MAXIMIZEWIN "mainWindow"        ' also: MINIMIZEWIN, RESTOREWIN,
                                ' SETWINMINIMIZE, SETWINMAXIMIZE
HIDEWIN "mainWindow"            ' SHOWWIN brings it back
CLOSEWIN "mainWindow"

DEFINT width
width = GETWINWIDTH("mainWindow")       ' also GETWINHEIGHT,
                                        ' GETWINCAPTION, GETWINVISIBLE
SETWINRESIZABLE "mainWindow", FALSE
SETWINONTOP "mainWindow", TRUE
SETWINICON "mainWindow", "app.png"
SETWINMINSIZE "mainWindow", 600, 400
SETWINMODAL "mainWindow", TRUE      ' dialog behaviour: other windows
                                    ' of the app are disabled meanwhile
SETWINDROP "mainWindow", TRUE       ' accept file drag-and-drop
                                    ' (SUBID "mainWindow" ON DROP)

' Auto-resize: by default, controls without dock/anchor keep their
' proportions when the window is resized. Turn it off to pin them:
SETWINAUTORESIZE "mainWindow", "NONE"    ' or "PROPORTIONAL" (default)
```

### Control types

```
type              widget
----------------  ---------------------------------------------------
wButton           push button
wStatic           label
wEditbox          single-line text field
wEditarea         multi-line text field
wRichedit         rich text editor (RICH.* formatting commands)
wPassword         password field (characters masked)
wMasked           masked input (set the pattern with prop MASK)
wCheckbox         check box
wRadiobutton      radio button
wToggle           toggle button
wCombobox         drop-down list with editable text
wListbox          list of items
wListview         table with columns (LISTVIEW.*)
wTreeview         hierarchy (TREE.*)
wTabcontrol       notebook (TAB.*)
wProgressbar      progress bar
wSlider           slider
wSpinner          numeric spin control
wDatepicker       date picker
wTimepicker       time picker
wCalendar         month calendar
wColorPicker      colour chooser button
wFilePicker       file chooser button
wHyperlink        clickable URL label
wImage            picture
wMarkdown         rendered Markdown text
wStaticbox        group box with a frame
wPanel            container (supports layout managers)
wHbox             horizontal layout container
wVbox             vertical layout container
wSplitter         two-pane splitter
wToolbar          toolbar (TOOLBAR.*)
wStatusbar        status bar (or use STATUS.* on the window)
wCodeEditor       syntax-highlighted code editor (CODE.*)
wCanvas           drawing surface (section 12)
wBrowser          embedded web browser (BROWSER.*)
wTimer            timer (TIMER.*)
```

### Creating and addressing controls

```basic
' type, x, y, width, height, name, parent (0 = the most recent window)
WCONTROL wStatic 20 20 200 30 "lblTitle" 0
WCONTROL wEditbox 20 60 250 30 "txtName" 0
WCONTROL wButton 20 200 120 35 "btnSave" 0
```

Every control is addressed **by name**, never by a numeric id. The
argument order after the geometry is fixed: the **widget's unique name
comes first**, then the **parent**, which is also the owner — `0`
means the most recent window, or name a window, panel, splitter pane,
layout container or tab (`"tc.tab0"` is the first tab of a tab
control) to place the control in:

```basic
WCONTROL wToolbar 0 0 0 34 "tbMain" "mainWindow"
WCONTROL wListbox 0 0 0 0 "lbOutline" "navPanel"
```

In the second line `"lbOutline"` is the widget name and `"navPanel"`
the parent (owner). Naming the parent explicitly pins the control to
that window even when other windows exist; use `0` only when the most
recent window is the right one.

### Control properties

`SETCONTROLPROP` / `GETCONTROLPROP` cover the common properties; the
per-widget sections after this list the specialized commands.

| Property | Meaning |
|---|---|
| `TEXT` | label or text content |
| `BGCOLOR` / `BG` | background colour, `"#RRGGBB"` |
| `FGCOLOR` / `FG` | foreground colour |
| `FONT` | `"Arial,10"` (points, DPI-scaled) |
| `CHECKED` | checkbox, radio, toggle |
| `VALUE` | progressbar, slider, spinner |
| `MIN` / `MAX` | range of progressbar, slider, spinner |
| `ITEMS` | list of a combobox / listbox (a LIST) |
| `IMAGE` | image file for `wImage` |
| `URL` | address for `wBrowser`, `wHyperlink` |
| `PLACEHOLDER` | hint text for edit fields |
| `READONLY` | read-only editors |
| `MASK` | input mask for `wMasked` |
| `FORMAT` | date format for `wDatepicker`: `YYYY`, `MM`, `DD` once each with `-` `/` `.` or space separators (default `YYYY-MM-DD`) |
| `FLEX` | `1` lets the control stretch with dock/anchor/layout sizing |
| `SPACING` | spacing of a layout container |
| `PULSE` | `1` puts a progressbar in busy-pulse mode |

```basic
SETCONTROLPROP "btnSave", "BGCOLOR", "#3366CC"
SETCONTROLPROP "chkAgree", "CHECKED", TRUE
SETCONTROLPROP "pbWork", "VALUE", 40
SETCONTROLPROP "cboFruit", "ITEMS", ["Apple", "Banana", "Cherry"]
SETCONTROLPROP "txtName", "PLACEHOLDER", "type here"
```

### Generic control commands and functions

```basic
SETTEXT "txtName", "type here"
DEFSTR name
name = GETTEXT("txtName")

SETCONTROLXY "txtName", 20, 70
SETCONTROLSIZE "txtName", 250, 30
SETFOCUS "txtName"
SETTOOLTIP "btnSave", "Saves the record"
SHOWCONTROL "txtName";    HIDECONTROL "txtName"
ENABLECONTROL "btnSave";  DISABLECONTROL "btnSave"
DESTROYCONTROL "txtName"

DEFBOOL visible
visible = GETCONTROLVISIBLE("txtName")
DEFBOOL enabled
enabled = GETCONTROLENABLED("btnSave")
DEFINT controlWidth
controlWidth = GETCONTROLWIDTH("txtName")    ' also GETCONTROLHEIGHT
DEFSTR prop
prop = GETCONTROLPROP("btnSave", "BGCOLOR")
```

`APPENDTEXT "txtNotes", "more"` appends text without replacing,
`CLEARTEXT "txtNotes"` empties it, `KEYDOWN("CTRL", "S")` reports
whether a key combination is pressed right now.

### Layout managers: wHbox, wVbox and LAYOUT

Absolute x/y positioning is the default, but containers can lay their
children out automatically:

```basic
WIN "mainWindow" 600 400 "Layout"

WCONTROL wVbox 0 0 600 400 "col" 0
LAYOUT.SET "col", "VERTICAL"          ' also HORIZONTAL, GRID
LAYOUT.SPACING "col", 8

WCONTROL wStatic 0 0 0 0 "lblTop" "col"
SETTEXT "lblTop", "Name:"
WCONTROL wEditbox 0 0 0 0 "txtName" "col"
WCONTROL wButton 0 0 0 0 "btnSave" "col"
SETTEXT "btnSave", "Save"
```

Children of a managed container are packed in creation order and
stretch to the container's width (VERTICAL) or height (HORIZONTAL);
`GRID` packs them two per row. `LAYOUT.SPACING` sets the gap. A
`wHbox`/`wVbox` container is the same mechanism in control form —
create it, set its layout (HORIZONTAL for `wHbox`, VERTICAL for
`wVbox` by default), and add children with it as parent.

### Docking and anchoring

```basic
SETDOCK "panelSide", "RIGHT"     ' NONE, TOP, BOTTOM, LEFT, RIGHT, FILL
SETANCHOR "btnSave", "RIGHT", "BOTTOM"   ' keeps its distance on resize
SETANCHOR "edCode", "LEFT", "RIGHT", "TOP", "BOTTOM"   ' stretches both ways
```

Docking allocates the window's client area in creation order: each
`LEFT`/`RIGHT` dock takes a full-height strip (the control keeps its
width), each `TOP`/`BOTTOM` dock takes a full-width strip (the control
keeps its height), and `FILL` takes whatever remains. Docked panels
follow the window on every resize; put your controls inside a docked
`wPanel` and anchor them to the panel to stretch with it.

Anchoring a control to opposite edges stretches it: `LEFT+RIGHT` resizes
the width with its parent, `TOP+BOTTOM` the height. Anchored children of
a container follow the container when it is anchored and resized.

### Lists, tables and trees

```basic
WCONTROL wListview 20 20 600 300 "lvUsers" 0
LISTVIEW.ADDCOLUMN "lvUsers", "Name", 200
LISTVIEW.ADDCOLUMN "lvUsers", "Age", 80
LISTVIEW.ADDROW "lvUsers", ["Amit", 25]
LISTVIEW.ADDROW "lvUsers", ["Neha", 30]

LISTVIEW.SELECTMODE "lvUsers", "MULTI"    ' or SINGLE, EXTENDED, NONE
LISTVIEW.STRIPES "lvUsers", TRUE          ' alternating row colours
LISTVIEW.CHECKBOXES "lvUsers", TRUE       ' click the row's left edge
LISTVIEW.GRID "lvUsers", TRUE             ' cell grid lines (Windows)
LISTVIEW.SELECTROW "lvUsers", 1
LISTVIEW.SETCELL "lvUsers", 0, 1, "26"
LISTVIEW.SETCOLUMNWIDTH "lvUsers", 0, 120
LISTVIEW.SORT "lvUsers", 0, "ASC"         ' or "DESC"
LISTVIEW.DELETEROW "lvUsers", 1
LISTVIEW.CLEAR "lvUsers"

DEFINT rowCount
rowCount = LISTVIEW.ROWCOUNT("lvUsers")
DEFINT colCount
colCount = LISTVIEW.COLUMNCOUNT("lvUsers")
DEFSTR cell
cell = LISTVIEW.GETCELL("lvUsers", 0, 0)
DEFINT colWidth
colWidth = LISTVIEW.GETCOLUMNWIDTH("lvUsers", 0)
DEFINT picked
picked = LISTVIEW.GETSELECTEDROW("lvUsers")       ' -1 when nothing
DEFLIST pickedRows
pickedRows = LISTVIEW.GETSELECTEDROWS("lvUsers")  ' MULTI/EXTENDED
```

```basic
WCONTROL wTreeview 20 20 300 300 "tvFiles" 0
TREE.ADD "tvFiles", "NULL", "nodeRoot", "project"   ' parent, node name, text
TREE.ADD "tvFiles", "nodeRoot", "nodeSrc", "src"
TREE.SETCHECKED "tvFiles", "nodeRoot", TRUE
TREE.EXPAND "tvFiles", "nodeRoot"      ' also COLLAPSE, DELETE, CLEAR
DEFBOOL checkedNow
checkedNow = TREE.GETCHECKED("tvFiles", "nodeRoot")
DEFSTR nodePicked
nodePicked = TREE.GETSELECTED("tvFiles")
```

```basic
WCONTROL wTabcontrol 20 20 400 300 "tcMain" 0
TAB.ADD "tcMain", "General"          ' tab frames are named tcMain.tab0 ...
TAB.ADD "tcMain", "Advanced"
WCONTROL wButton 10 10 100 30 "btnTabbed" "tcMain.tab0"
TAB.SELECT "tcMain", 1
TAB.SETTITLE "tcMain", 1, "Expert"
DEFINT tabCount
tabCount = TAB.COUNT("tcMain")
DEFINT tabIndex
tabIndex = TAB.GETSELECTED("tcMain")
DEFSTR tabName
tabName = TAB.GETNAME("tcMain", 0)   ' the page frame: "tcMain.tab0"
TAB.DELETE "tcMain", 1
```

### Listboxes and comboboxes

```basic
WCONTROL wListbox 20 20 200 150 "lbColors" 0
LISTBOX.ADD "lbColors", "Red"
LISTBOX.INSERT "lbColors", 1, "Green"
LISTBOX.SELECT "lbColors", 0
LISTBOX.REMOVE "lbColors", 0
LISTBOX.CLEAR "lbColors"
DEFINT itemPicked
itemPicked = LISTBOX.GETSELECTED("lbColors")

WCONTROL wCombobox 240 20 200 30 "cboFruit" 0
COMBO.ADD "cboFruit", "Apple"
COMBO.ADD "cboFruit", "Banana"
COMBO.SELECT "cboFruit", 1
COMBO.CLEAR "cboFruit"
```

### Date, time and calendar pickers

`wDatepicker` is the native drop-down date picker, `wTimepicker` the
native time picker, `wCalendar` a permanently visible month calendar.
All speak strings: dates as `YYYY-MM-DD`, times as `HH:MM` or
`HH:MM:SS`; invalid values are rejected, and `CHANGE` fires with the
new value in `EVENT.VALUE`.

The datepicker's string format is configurable — `FORMAT` takes
`YYYY`, `MM` and `DD` once each, separated by `-`, `/`, `.` or a
space:

```basic
WCONTROL wDatepicker 0 0 0 0 "dpDue" 0
SETCONTROLPROP "dpDue", "FORMAT", "DD-MM-YYYY"
SETTEXT "dpDue", "25-12-2025"        ' set in the configured format
DEFSTR due
due = GETCONTROLPROP("dpDue", "VALUE")  ' "25-12-2025"
GETCONTROLPROP "dpDue", "FORMAT"     ' reads back "DD-MM-YYYY"
```

The default format is `YYYY-MM-DD`. The date shown inside the native
control itself follows the operating system's locale; `FORMAT` governs
the strings your program reads and writes.

### Menus, toolbar, statusbar

```basic
CREATEMENU "mainMenu"
ADDMENU "mainMenu", "File"
ADDMENUITEM "mainMenu", "File", "Save", "menuSave"
ADDMENUCHECK "mainMenu", "File", "Auto-save", "menuAuto"
ADDMENUSEPARATOR "mainMenu", "File"
SETMENU "mainWindow", "mainMenu"
MENU.SHORTCUT "menuSave", "CTRL+S"
MENU.DISABLE "menuSave"                ' MENU.ENABLE brings it back
MENU.SETLABEL "menuSave", "Save all"
MENU.SETCHECKED "menuAuto", TRUE
MENU.SETICON "menuSave", "save.png"
INSERTMENUITEM "mainMenu.File", 0, "Open", "menuOpen"  ' by position
REMOVEMENUITEM "menuOpen"

WCONTROL wToolbar 0 0 800 34 "mainToolbar" 0
TOOLBAR.ADDBUTTON "mainToolbar", "btnNew", "New"
TOOLBAR.ADDBUTTON "mainToolbar", "btnSave", "Save", "", "Save the document"
TOOLBAR.ADDSEPARATOR "mainToolbar"

STATUS.SETTEXT "mainWindow", "Ready"       ' panel 0; accepts the window
                                           ' name or the wStatusbar's name
STATUS.ADDPANEL "mainWindow", 150
STATUS.SETPANELTEXT "mainWindow", 1, "Saved"
```

### Timers

```basic
WCONTROL wTimer 0 0 0 0 "tmClock" 0
TIMER.SETINTERVAL "tmClock", 1000
TIMER.START "tmClock"

SUBID "tmClock" ON TICK
    STATUS.SETTEXT "mainWindow", TIME.FORMAT(TIME.NOW, "%H:%M:%S")
ENDSUB
```

Timers run on the GUI event loop and never block the window.
`TIMER.STOP "tmClock"` pauses.

### Drawing on a canvas

```basic
WCONTROL wCanvas 10 10 500 300 "drawingArea" 0

FILLCOLOR "drawingArea", "#3366CC"
PSET   "drawingArea", 10, 10
LINE   "drawingArea", 10, 10, 100, 100
RECT   "drawingArea", 20, 20, 100, 80
CIRCLE "drawingArea", 100, 100, 50
ELLIPSE "drawingArea", 100, 100, 80, 40
LOADIMAGE "drawingArea", "logo.png"
SHOWIMAGE "drawingArea", 200, 10
SAVEBITMAP "drawingArea", "out.png"
```

### The code editor widget

```basic
WCONTROL wCodeEditor 10 10 780 560 "txtCode" 0

SETTEXT "txtCode", "PRINT Hello"
CODE.SETLANGUAGE "txtCode", "ABASIC"   ' also BASIC, PYTHON, JSON, SQL,
                                       ' C, CPP, RUST, JAVASCRIPT, HTML,
                                       ' XML, CSS, MARKDOWN, NONE
CODE.SETTHEME "txtCode", "DARK"        ' or LIGHT
CODE.SETFONT "txtCode", "Consolas,10"  ' editor font, size in points
CODE.SETLINENUMBERS "txtCode", TRUE
CODE.SETWORDWRAP "txtCode", FALSE
CODE.SETREADONLY "txtCode", FALSE
CODE.SETTABS "txtCode", 4              ' spaces per tab
CODE.SETWHITESPACE "txtCode", TRUE     ' show whitespace
CODE.SETAUTINDENT "txtCode", TRUE      ' indent new lines like the last
CODE.SETAUTOPAIR "txtCode", TRUE       ' auto-close brackets and quotes
CODE.SETBRACKETMATCH "txtCode", TRUE   ' highlight the matching bracket
CODE.SETMINIMAP "txtCode", TRUE        ' minimap overview column
CODE.SETFOLDING "txtCode", TRUE        ' code-folding margin
CODE.SETCARET "txtCode", "BLOCK"       ' or LINE, INVISIBLE

CODE.SETCURSOR "txtCode", 10, 5        ' line, column
CODE.SELECT "txtCode", 0, 0, 0, 20     ' start line/col, end line/col
CODE.SELECTALL "txtCode"

DEFINT cursorLine
cursorLine = CODE.GETLINE("txtCode")            ' zero-based
DEFINT cursorCol
cursorCol = CODE.GETCOLUMN("txtCode")
DEFSTR selectedText
selectedText = CODE.GETSELECTED("txtCode")
DEFBOOL hasSel
hasSel = CODE.HASSELECTED("txtCode")

DEFINT lineCount
lineCount = CODE.LINECOUNT("txtCode")
DEFSTR lineText
lineText = CODE.GETLINECONTENT("txtCode", 5)
CODE.SETLINECONTENT "txtCode", 5, "PRINT Hello"
CODE.INSERTLINE "txtCode", 6, "PRINT World"
CODE.DELETELINE "txtCode", 6

CODE.FIND "txtCode", "PRINT"                  ' with options:
CODE.FIND "txtCode", "print", FALSE           ' case-insensitive
CODE.FIND "txtCode", "print", TRUE, TRUE      ' whole word
CODE.FIND "txtCode", "P\\w+", TRUE, FALSE, TRUE   ' regex
CODE.REPLACE "txtCode", "PRINT", "WRITE"
CODE.REPLACEALL "txtCode", "PRINT", "WRITE"

CODE.UNDO "txtCode";     CODE.REDO "txtCode"
CODE.CUT "txtCode";      CODE.COPY "txtCode";  CODE.PASTE "txtCode"
CODE.DELETESELECTION "txtCode"
CODE.SETSAVEPOINT "txtCode"          ' mark the save position
CODE.CLEARMARKS "txtCode"
CODE.FOLD "txtCode", 5;   CODE.UNFOLD "txtCode", 5
CODE.FOLDALL "txtCode";  CODE.UNFOLDALL "txtCode"
DEFBOOL dirty
dirty = CODE.ISMODIFIED("txtCode")

SUBID "txtCode" ON CHANGE
    PRINT "Code changed"
ENDSUB
```

The editor uses Scintilla's native caret (blinking, BLOCK or LINE via
`CODE.SETCARET`), so typing stays fast. The caret line gets a subtle
background tint from the active theme.

Editor events: `CHANGE`, `CURSORCHANGE`, `SELECTIONCHANGE`, `SCROLL`,
`SAVE` (Ctrl+S), `GOTFOCUS`, `LOSTFOCUS`, `KEYDOWN`, `KEYUP`.

### Rich text

`wRichedit` is a formatted editor; the `RICH.*` commands apply
formatting to the current selection:

```basic
WCONTROL wRichedit 10 10 400 300 "rteNotes" 0
SETTEXT "rteNotes", "Hello rich world"
RICH.BOLD "rteNotes"
RICH.ITALIC "rteNotes"
RICH.UNDERLINE "rteNotes"
RICH.FONTSIZE "rteNotes", 16
```

### Markdown

`wMarkdown` renders Markdown source as HTML in place:

```basic
WCONTROL wMarkdown 10 10 400 300 "mdHelp" 0
SETTEXT "mdHelp", "# Title\nSome **bold** text"
DEFSTR source
source = GETTEXT("mdHelp")      ' returns the Markdown source
```

### The web browser widget

```basic
WCONTROL wBrowser 10 10 780 560 "wbHome" 0
SETCONTROLPROP "wbHome", "URL", "https://example.com"
DEFSTR currentUrl
currentUrl = GETCONTROLPROP("wbHome", "URL")
```

With `wx.html2.WebView` available (WebKit/Edge) this renders real web
pages and runs JavaScript; otherwise the control falls back to a
lightweight HTML view. Navigation commands and JavaScript round-trips:

```basic
BROWSER.BACK "wbHome"       ' also FORWARD, RELOAD, STOP
BROWSER.EVALJS "wbHome", "document.title = 'set by abasic'"
BROWSER.CALLJS "wbHome", "myFunction", "arg1", 2   ' JSON-encoded arguments
BROWSER.ONNAVIGATE "wbHome", "onNav"
SUBID "onNav" ON NAVIGATE
    PRINT EVENT.VALUE       ' the URL being loaded
    EVENT.CANCEL = TRUE     ' veto (optional)
ENDSUB
BROWSER.SETHTML "wbHome", "<h1>local</h1>"   ' render a local HTML string
```

### Focus chain

Professional forms need keyboard navigation; `FOCUS.NEXT`/`FOCUS.PREV`
move the focus in creation order across containers, `FOCUS.SET` jumps
directly:

```basic
FOCUS.SET "txtName"
FOCUS.NEXT                    ' moves to the next control
FOCUS.PREV
```

`SETFOCUS "txtName"` is the per-control form. Tab order is creation
order.

### Toasts, tray icon, progress and wizards

```basic
TOAST.SHOW "Saved", 3, "My App"     ' message, seconds, title (non-blocking)

TRAY.CREATE "trayMain", "My App", "app.png"     ' name, tooltip, icon
TRAY.NOTIFY "trayMain", "Backup done", "info"   ' balloon notification
TRAY.REMOVE "trayMain"

PROGRESS.OPEN "dl", "Downloading", "Please wait", 100
PROGRESS.UPDATE "dl", 42
PROGRESS.CLOSE "dl"
```

A wizard walks the user through pages; each page is a `wPanel` you can
fill with controls. `WIZARD.RUN` shows the dialog and returns TRUE when
the user pressed Finish:

```basic
WIZARD.START "Setup"
WIZARD.PAGE "wizWelcome", "Welcome"
WCONTROL wStatic 20 20 300 60 "wizText" "wizWelcome"
SETTEXT "wizText", "This wizard installs the app."
WIZARD.PAGE "wizOptions", "Options"
DEFBOOL finished
finished = WIZARD.RUN
```

### Mouse and cursor

```basic
DEFINT mouseX
mouseX = MOUSE.X            ' also MOUSE.Y, MOUSE.LEFT, MOUSE.RIGHT
MOUSE.SETPOSITION 200, 150
SETCURSOR "btnSave", "WAIT"  ' ARROW, CROSS, HAND, IBEAM...
```

### Themes

```basic
THEME.SET "DARK"       ' or "LIGHT", "SYSTEM"
```

With the default `SYSTEM` theme, windows use the classic light gray
(`SYS_COLOUR_BTNFACE`) rather than the wx/GTK default; `LIGHT` and `DARK`
recolor windows and controls explicitly. The code editor picks up the
theme for its syntax colours, caret and caret-line tint.

### Keyboard shortcuts

```basic
HOTKEY "CTRL+S", "saveShortcut"
SUBID "saveShortcut" ON HOTKEY
    PRINT "Saving..."
ENDSUB
```

`MENU.SHORTCUT "menuSave", "CTRL+S"` binds a shortcut to a menu item's
`CLICK` event.

---

## 12. Events — `SUBID ... ON ...`

```basic
SUBID "btnSave" ON CLICK
    MESSAGEBOX "Saved"
ENDSUB

SUBID "txtName" ON CHANGE
    PRINT GETTEXT("txtName")
ENDSUB

SUBID "lbColors" ON SELECT
    PRINT EVENT.INDEX                  ' the position clicked
ENDSUB
```

The event vocabulary, consistent across controls: `CLICK`,
`DOUBLECLICK`, `CHANGE`, `INPUT` (every keystroke), `SELECT`,
`DESELECT`, `FOCUS`, `BLUR`, `KEYDOWN`, `KEYUP`, `MOUSEDOWN`,
`MOUSEUP`, `MOUSEMOVE`, `SCROLL`, `ENTER`, `LEAVE`, `TICK` (timers),
`CHECK` (checkbox rows and tree nodes), `HEADERCLICK` (list view
columns), `EXPAND`/`COLLAPSE` (trees), `NAVIGATE` (browser), `DROP`
(file drag-and-drop on a window), `SAVE` (code editor).

Windows take: `CREATE`, `CLOSE` (cancellable), `RESIZE`, `MOVE`,
`FOCUS`, `BLUR`, `MINIMIZE`, `MAXIMIZE`, `RESTORE`, `KEYDOWN`, `KEYUP`.

```basic
SUBID "mainWindow" ON RESIZE
    PRINT EVENT.X                      ' new width
ENDSUB

SUBID "mainWindow" ON KEYDOWN
    PRINT EVENT.KEY                    ' the key name
ENDSUB
```

The `EVENT` object describes the current event: `EVENT.CONTROL`,
`EVENT.TYPE`, `EVENT.VALUE`, `EVENT.INDEX`, `EVENT.KEY`, `EVENT.X`,
`EVENT.Y` — properties that do not apply give `NULL`. In a `CLOSE`
handler, setting `EVENT.CANCEL = TRUE` keeps the window open:

```basic
SUBID "mainWindow" ON CLOSE
    IF CONFIRM("Really quit?") = FALSE THEN
        EVENT.CANCEL = TRUE
    ENDIF
ENDSUB
```

---

## 13. Dialogs

```basic
MESSAGEBOX "Saved successfully"

DEFBOOL confirmed
confirmed = CONFIRM("Do you want to delete this record?")

DEFSTR userName
userName = INPUTBOX("Enter your name")        ' NULL when cancelled

DEFSTR answer
answer = ASK("Delete record", "This cannot be undone.", ...
             "YESNOCANCEL", "WARNING")        ' returns "OK", "CANCEL",
                                              ' "YES" or "NO"
DEFSTR pick
pick = TASKDIALOG("Delete?", "Remove this record permanently?", ...
                  "The record stays in the recycle bin for 30 days.", ...
                  ["Delete", "Keep"], "QUESTION")   ' expanding detail,
                                                    ' returns the label
DEFSTR fileName
fileName = FILEDIALOG.OPEN("*.*")             ' also FILEDIALOG.SAVE(),
                                              ' FILEDIALOG.FOLDER
DEFLIST fileNames
fileNames = FILEDIALOG.OPENMULTI("*.bas")     ' list of paths
DEFSTR pickedColor
pickedColor = COLORDIALOG.OPEN()
DEFSTR pickedFont
pickedFont = FONTDIALOG.OPEN()
```

Cancellation always returns `NULL` (`FILEDIALOG.OPENMULTI` returns an
empty list). Dialogs are modal: they need a running GUI and block until
answered, so never call them from a timer `TICK` handler.

---

## 14. Application lifecycle

```basic
SUBAPP ON START
    PRINT "Application started"
ENDSUB

SUBAPP ON EXIT
    PRINT "Application closing"
ENDSUB

APP.TITLE "My Application"
PRINT APP.VERSION
APP.SETICON "app.png"

WAIT                    ' starts the GUI event loop
```

`APP.TITLE` (read it back as a value), `APP.VERSION` and `APP.SETICON`
describe the program; `APP.EXIT` ends it gracefully — it triggers the
exit lifecycle handlers, or terminates a console program. `END`
terminates immediately.

---

## 15. The programs in this repository

| File | What it is |
|---|---|
| `abasic/` | The whole language: lexer, parser, interpreter, compiler, GUI |
| `examples/hello.bas` | Console tour of the core language |
| `examples/calculator.bas` | A working GUI calculator (buttons, keyboard, confirm-on-close) |
| `examples/data.bas` | JSON, CSV, SQLite transactions, parameterized queries, HTTP |
| `examples/prodemo.bas` | Tour of the professional-grade additions: classes, layout, printing, JOBS, CONFIG |
| `examples/editor.bas` | A code editor IDE written in ABasic: multi-tab editing, menus, icon toolbar, Find/Replace dialog, navigation panel |
| `examples/editor1.bas` | The same editor written without one absolute coordinate: docking (TOP/LEFT/FILL), wVbox/wHbox sizers and the FLEX property place everything |
| `examples/demogui.bas` | Six-tab tour of the GUI toolkit: every widget, dialogs, browser, canvas, themes |
| `examples/test.bas` | In-language regression suite: 413 checks over every API — language, stdlib modules, GUI |
| `examples/benchmark.bas` | Performance suite: ops/second for the core paths, runnable under the tree-walker and `--jit` for comparison |
| `tests/` | Pytest suite covering the language, stdlib, compiler, GUI and the editor |

Try the calculator — it is a real application built with ABasic:

```
python -m abasic examples/calculator.bas
```

Or the editor — the ABasic IDE, written in ABasic itself:

```
python -m abasic examples/editor.bas examples/hello.bas
```

`examples/editor1.bas` is the same IDE laid out purely with docking and
sizers — compare the two to see both layout styles:
`python -m abasic examples/editor1.bas`.

Run the in-language test suite (prints `PASS`/`FAIL` per check and ends
with `CHECKS: n  FAILURES: m`):

```
python -m abasic examples/test.bas
```

---

## 16. Running the test suite

ABasic ships with a full pytest suite covering the language, standard library, GUI
backend, and resize behaviour. Run everything, including the GUI tests, with:

```
python -m pytest tests -v
```

Or use the bundled harness, which prints the environment (OS, Python, wxPython,
pytest versions), runs the whole suite verbosely, syntax-checks every example,
and wraps the result in `=== BEGIN REPORT ===` / `=== END REPORT ===` markers
that you can copy and paste back into an issue or chat:

```
python tools/test_harness.py
```

The harness works in the plain Windows console and writes nothing to disk.

---

## 17. Good to know (small print)

- **High-DPI is automatic.** All `WIN`/`WCONTROL` coordinates are
  logical pixels on a 96-dpi grid; ABasic scales them by the real
  display scaling (100%, 125%, 150%, 200%...), so windows look the same
  and stay sharp on every display. Fonts given as `"Arial,10"` are
  points and scale by themselves.
- Lists are **zero-based**; `LIST.INDEX` gives `-1` when a value is
  not found.
- `NUMBER` variables holding whole numbers print as `3.0` — declare
  `DEFINT` when you want `3`.
- `+` never mixes text and numbers; convert explicitly with `STR$`/`VAL`.
- GUI events run on the GUI thread; long work in a handler freezes the
  window — use `TASK.RUN` for background work or timers to chunk it.
- Blocking dialogs (`MESSAGEBOX`, `CONFIRM`, `INPUTBOX`, `ASK`,
  `TASKDIALOG`, `FILEDIALOG.*`, `WIZARD.RUN`, `PRINT.DIALOG`,
  `PRINT.PREVIEW`, `PRINT.SETUP`) must not be called from event
  handlers that the GUI expects to stay responsive — call them from
  click handlers and lifecyle handlers.
- File handles and databases are plain values: `CLOSEFILE` and
  `database.CLOSE()` release them; a `CLOSE` in a `FINALLY` block is a
  good habit.
- The working folder of a program is the folder the program file lives
  in (`ENV.APPDIR`), so files and databases are created beside it.
  `CONFIG` without `CONFIG.USE` writes its JSON next to the program;
  with it, into the user's profile.

---

## 18. Compiling: checks, dependencies, executables

```
python -m abasic program.bas              ' run
python -m abasic --check program.bas      ' full compile: parse + semantic analysis
python -m abasic --deps program.bas       ' required standard-library modules
python -m abasic --jit program.bas        ' compile to a .py file and run it
python -m abasic --build program.bas      ' build a self-contained executable
python -m abasic --tokens program.bas     ' inspect the token stream
python -m abasic --ast program.bas        ' inspect the syntax tree
```

`--check` reports real compile errors before you run: undeclared
variables, unknown functions and modules, wrong number of arguments,
bad keyword-argument names, invalid control types, `RETURN` outside a
function, loop control outside loops — and warnings for functions that
are never called and statements that can never run:

```
warning: FUNCTION 'orphan' is never called
program.bas: compile OK (41 statements, 1 warning(s))
```

`--build` produces **one file** that runs anywhere Python runs — no
source file, no pip packages:

```
python -m abasic --build program.bas
python program.pyz                        ' run the built application
python program.pyz argument1 argument2    ' KWARGS carries the arguments
```

Build modes:

- `--release` (default): dead code eliminated, the runtime trimmed to
  the modules the program actually uses, program stored pre-compiled.
- `--debug`: the full runtime plus your original source embedded for
  inspection.

### --jit: run compiled

`--jit` translates the program's AST into a real Python file next to the
source (`program.jit.py`) and runs it:

```
python -m abasic --jit program.bas
jit: compiled program.bas -> program.jit.py
```

The generated file is plain Python: control flow, loops, FUNCTIONs,
SUBs, classes and modules become native Python constructs, while
builtins, the standard modules, GUI commands and events delegate to the
same runtime the interpreter uses — so behaviour is identical (the
in-language test suite passes under both). The `.jit.py` file is kept:
run it directly with `python program.jit.py` (arguments after it reach
`KWARGS`). `--jit` first runs the same semantic check as `--check` and
refuses to compile a program that does not.


---

Happy coding!
