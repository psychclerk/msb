# ABasic — a simple typed BASIC with a built-in GUI

ABasic is a small programming language in the classic BASIC tradition,
modernized: explicit declarations, static types, structured loops, real
functions — and a **desktop GUI framework built into the language**, with
automatic **high-DPI scaling**.

It is made for beginners, hobbyists and anyone who wants to write a
program — including full windowed (GUI) programs, database tools and
developer tools — without fighting a toolchain.

ABasic is a pure-Python package (`abasic/`). If you have Python 3.10 or
newer you can run ABasic programs today. It compiles its programs into
self-contained executables too (see section 16) — no installer, no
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

That is it. Save the line in a file ending in `.bas` (or `.txt`) and run it.

A good first check that everything is installed correctly:

```
python -m abasic examples/hello.bas             # console tour of the language
python -m abasic examples/calculator.bas        # opens a working GUI calculator
python -m abasic --check examples/data.bas      # compiles: parse + semantic analysis
```

Want a window with a button?

```basic
WIN "mainWindow" 400 300 "My Application"

WCONTROL wButton 120 120 160 40 0 "helloBtn"
SETTEXT "helloBtn", "Say hello"

SUBID "helloBtn" ON CLICK
    MESSAGEBOX "Hello from the button!"
ENDSUB

WAIT
```

`WIN` creates the window (in logical pixels — ABasic scales everything
for your display automatically, see section 17), `WCONTROL` adds a
button, `SUBID ... ON CLICK` binds the event, and `WAIT` runs the
application until it exits.

---

## 2. The rules of the language

These few rules explain almost everything:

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
  at run time and flagged by the compiler (section 16).
- **Comments** start with a single quote:
  ```basic
  ' this whole line is a comment
  DEFINT x  ' so is this trailing part
  ```
- **Text (strings)** are written in `"double quotes"`. Escapes like `\n`
  work inside strings.
- **Several instructions on one line** are allowed, separated by
  semicolons (one per line is recommended):
  ```basic
  a = 10; b = 20; total = a + b
  ```
- **Constants** never change once defined:
  ```basic
  CONST APPNAME = "My Tool"
  ```

- **IMPORT** brings any Python module into the program. The imported
  name works like a constant: call its functions and read its
  properties with a dot.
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
`DATE`, `TIME`, `DATETIME`, `LIST`, `DICT`, `BYTES`, the handles `FILE`
and `DB`, and `MODULE` (a Python module bound by IMPORT).

---

## 3. Showing output

```
PRINT "Hello"                       ' print a line
PRINT "Total: " + STR$(total)       ' join strings with +
PRINT a, b, c                       ' several values on one line
PRINT                               ' empty line
```

`+` joins strings and adds numbers — it never mixes the two
(`"Total: " + 5` is a type error; convert first with `STR$(5)`).

---

## 4. Making decisions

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

---

## 5. Repeating things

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

Inside any loop:

- `EXIT FOR` / `EXIT WHILE` / `EXIT DO` — leave the loop
- `CONTINUE FOR` / `CONTINUE WHILE` / `CONTINUE DO` — next turn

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

## 6. Functions and SUBs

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
  lists and dictionaries are passed **by reference** — a SUB that adds
  to a list you passed really adds to your list.
- A `RETURN` inside a SUB simply ends it early.
- Functions and SUBs may be defined anywhere in the file — they are
  recognized from the top, so you can call before you define.

---

## 7. Lists and dictionaries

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

Build a list in one line: `DEFLIST marks` then `marks = [10, 20, 30]`.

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

---

## 8. Text helpers

```basic
STRLEN("hello")            ' 5
LEFT$("hello", 2)          ' "he"
RIGHT$("hello", 2)         ' "lo"
MID$("hello", 1, 3)        ' "ell" (start, how many)
INSTR("hello", "ll")       ' 2 (first match, -1 if absent)
UPPER$("abc")              ' "ABC"
LOWER$("ABC")              ' "abc"
TRIM$("  hi  ")            ' "hi"
REPLACE$("hi all", "all", "world")   ' "hi world"
SPLIT$("a,b,c", ",")       ' list ["a", "b", "c"]
JOIN$(SPLIT$("a,b", ","), "-")       ' "a-b" (inverse of SPLIT$)
CHR$(65)                   ' "A"
STR$(42)                   ' "42" (any value to text)
VAL("3.5")                 ' 3.5 (text to number, 0 if not numeric)
```

## 9. Numbers, dates and time

```basic
SQR(144)         ' 12.0
ABS(-5)          ' 5
INT(3.9)         ' 3
SGN(-3)          ' -1
MIN(2, 7)        ' 2
MAX(2, 7)        ' 7
SIN(0);    COS(0);    TAN(0)
LN(1);     LOG(100);  EXP(0)
RND              ' random decimal 0..1
RND(6)           ' random whole number 0..5
PRINT 2 ^ 10     ' 1024 (power)
PRINT 7 MOD 3    ' 1 (remainder)

DEFDATE birthday
birthday = DATE(2026, 12, 26)
DEFDATETIME stamp
stamp = NOW()                        ' date and time right now
DEFDATE today
today = TODAY()

FORMATDATE(birthday, "%d/%m/%Y")     ' "26/12/2026"
DEFDATE later
later = DATEADD("days", 5, birthday) ' 31/12/2026 (also months, years, hours...)
DEFINT gap
gap = DATEDIFF("days", DATE(2026, 12, 26), DATE(2026, 12, 1))   ' 25
```

Conversions and checks:

```basic
CONVERT("3.5", "NUMBER")     ' 3.5
CONVERT(42, "STRING")        ' "42"
CONVERT("7", "INTEGER")      ' 7      CONVERT(1, "BOOLEAN")  ' TRUE
CONVERT("text", "BYTES")     ' UTF-8 bytes; CONVERT(bytes, "STRING") back
TYPEOF(42)                   ' "INTEGER"
ISNUMBER(2);  ISSTRING("x")
ISBOOLEAN(TRUE);  ISNULL(NULL)
```

NULL can be stored in any declared variable — useful when a function
may return NULL (dialog cancellations, missing selections):

```basic
DEFSTR fileName
fileName = INPUTBOX("Open which file?")
IF ISNULL(fileName) THEN
    PRINT "cancelled"
ENDIF
```

`TIMER.SECONDS` gives elapsed seconds (subtract two readings for a
duration); `TIMER.MILLIS` gives milliseconds.

---

## 10. Files and folders

Text files come in two styles — module functions for whole files, and a
typed handle `FILE` for line-by-line work:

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

Modes for `OPENFILE`: `"READ"`, `"WRITE"`, `"APPEND"`, `"READWRITE"`.

```basic
DEFFILE outFile
OPENFILE outFile, "log.txt", "WRITE"
WRITEFILE outFile, "written"         ' statement form of WRITE
outFile.CLOSE()
```

Binary files:

```basic
DEFBYTES imageData
imageData = FILE.READBYTES("image.png")
FILE.WRITEBYTES("copy.png", imageData)
```

The rest of the file API:

```basic
FILE.SIZE("a.txt")       ' bytes
FILE.NAME("/tmp/a.txt")  ' "a.txt"
FILE.EXTENSION("a.tar.gz")   ' "gz"
FILE.COPY("a.txt", "b.txt")
FILE.MOVE("b.txt", "c.txt")
FILE.DELETE("c.txt")
```

Folders:

```basic
DIR.CREATE("docs")
DIR.LIST(".")            ' list of names
DIR.EXISTS("docs")
DIR.CURRENT()
DIR.CHANGE("docs")
DIR.DELETE("docs")
```

Environment and command line:

```basic
PRINT ENV.OS
PRINT ENV.ARCH
PRINT ENV.HOME
PRINT ENV.APPDIR    ' the folder the program lives in
PRINT ENV.TEMP      PRINT ENV.USER

PRINT KWARGS.COUNT      ' arguments after the program file (zero-based)
PRINT KWARGS[0]
```

---

## 11. Databases (SQLite)

```basic
DEFDB database

database = DB.OPEN("app.db")

database.EXECUTE("CREATE TABLE IF NOT EXISTS users (id INTEGER, name TEXT, age INTEGER)")

' Parameterized queries are the recommended way to handle user values:
database.EXECUTE("INSERT INTO users VALUES (?, ?, ?)", 1, "Amit", 25)
database.EXECUTE("INSERT INTO users VALUES (?, ?, ?)", 2, "Neha", 30)

DEFLIST result
result = database.QUERY("SELECT * FROM users WHERE age > ? ORDER BY id", 18)

PRINT result[0]["name"]              ' records behave like dictionaries

' Transactions: group changes, or undo them all
database.BEGIN()
database.EXECUTE("UPDATE users SET age = 26 WHERE id = 1")
database.COMMIT()                    ' or database.ROLLBACK()

database.CLOSE()
```

`database.LASTINSERTID()` returns the id of the row the last statement
inserted.

A failed statement raises a `DatabaseException`, so you can catch it:

```basic
TRY
    database.EXECUTE("SELECT nope FROM missing_table")
CATCH DatabaseException
    PRINT "The query failed"
ENDTRY
```

---

## 12. HTTP and networking

```basic
DEFSTR response
response = HTTP.GET("https://example.com")
PRINT response
```

All verbs work: `HTTP.GET`, `HTTP.POST`, `HTTP.PUT`, `HTTP.PATCH`,
`HTTP.DELETE`. Calls take an optional body, headers and timeout:

```basic
DEFDICT headers
headers.ADD("Authorization", "Bearer TOKEN")
DEFSTR body
body = HTTP.POST("https://api.example.com/items", "{\"name\": \"x\"}", headers, 10)
```

When you need more than the body — status code and response headers —
use `HTTP.REQUEST`:

```basic
DEFDICT result
result = HTTP.REQUEST("GET", "https://example.com")
DEFINT status
status = result["status"]
DEFDICT responseHeaders
responseHeaders = result["headers"]
PRINT result["body"]
```

`HTTP.DOWNLOAD("https://.../file.zip", "file.zip")` saves a file.
Errors raise `HttpException` — wrap calls in `TRY` when the network may
be down.

More modules: `JSON.PARSE`/`JSON.STRINGIFY`, `CSV.READ`/`CSV.READDICT`/
`CSV.WRITE`, `URL.PARSE`, `REGEX.MATCH`/`FIND`/`FINDALL`/`REPLACE`,
`LOG.INFO`/`WARN`/`ERROR` (with `LOG.SETFILE`), `PROCESS.OUTPUT`/`RUN`
(`OUTPUT` returns the command's stdout, plus its stderr when the
command fails),
`ZIP.CREATE`/`ADD`/`EXTRACT`/`LIST`, `CONFIG.SET`/`GET` (a JSON file
next to your program), and `CLIPBOARD.SETTEXT`/`GETTEXT`/`CLEAR` in GUI
programs.

---

## 13. Errors: TRY, CATCH, FINALLY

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
- `FINALLY` always runs, even when an error was caught or the block
  returned.
- Error types include: `Exception`, `TypeException`, `ValueException`,
  `IndexException`, `KeyException`, `NullReferenceException`,
  `DivisionByZeroException`, `FileNotFoundException`, `IOException`,
  `DatabaseException`, `HttpException`, `ArgumentException`,
  `GuiException`.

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

## 14. GUI programs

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
WCONTROL wButton 20 20 120 32 0 "btnGo"
WCONTROL wEditbox 20 70 200 30 0 "txtName"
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

' Auto-resize: by default, controls without dock/anchor keep their
' proportions when the window is resized. Turn it off to pin them:
SETWINAUTORESIZE "mainWindow", "NONE"    ' or "PROPORTIONAL" (default)

' Smallest window size the user can drag down to (DPI-aware):
SETWINMINSIZE "mainWindow", 600, 400
```

### Controls

```basic
WIN "mainWindow" 800 600 "Widgets"

' type, x, y, width, height, parent (0 = the window), unique name
WCONTROL wStatic       20  20 200  30 0 "lblTitle"
WCONTROL wEditbox      20  60 250  30 0 "txtName"
WCONTROL wEditarea     20 100 250  90 0 "txtNotes"
WCONTROL wButton      20 200 120  35 0 "btnSave"
WCONTROL wCheckbox    20 245 150  25 0 "chkAgree"
WCONTROL wRadiobutton 20 275 150  25 0 "rbOne"
WCONTROL wCombobox   200 245 150  30 0 "cboFruit"
WCONTROL wListbox    200 285 150 100 0 "lbColors"
WCONTROL wProgressbar 20 320 250  20 0 "pbWork"
WCONTROL wSlider      20 350 250  30 0 "sldVolume"
WCONTROL wImage       20 390 100  60 0 "imgLogo"
WCONTROL wPanel      300  20 200 200 0 "panelSide"
WCONTROL wCanvas     300 240 200 150 0 "drawingArea"
WCONTROL wTimer        0   0   0   0 0 "tmClock"
```

Data and advanced controls: `wListview` (tables), `wTreeview`
(hierarchies), `wTabcontrol` (tabs), `wStaticbox` (group boxes),
`wSplitter`, `wToolbar`, `wStatusbar`, `wDatepicker`, `wCodeEditor`,
`wBrowser`.

Every control is addressed **by name**, never by a numeric id. The
parent can be `0` (the most recent window) or the name of a window,
panel or tab (`"tc.tab0"` is the first tab of a tab control).

### Reading and changing controls

```basic
SETTEXT "txtName", "type here"
DEFSTR name
name = GETTEXT("txtName")

SETCONTROLPROP "btnSave", "BGCOLOR", "#3366CC"
SETCONTROLPROP "btnSave", "FGCOLOR", "#FFFFFF"
SETCONTROLPROP "btnSave", "FONT", "Arial,10"
DEFSTR color
color = GETCONTROLPROP("btnSave", "BGCOLOR")

SETCONTROLPROP "chkAgree", "CHECKED", TRUE
DEFBOOL agreed
agreed = GETCONTROLPROP("chkAgree", "CHECKED")

SETCONTROLPROP "pbWork", "VALUE", 40       ' progress bar / slider
SETCONTROLPROP "sldVolume", "MAX", 100
SETCONTROLPROP "cboFruit", "ITEMS", ["Apple", "Banana", "Cherry"]
SETCONTROLPROP "lbColors", "ITEMS", ["Red", "Green", "Blue"]
SETCONTROLPROP "imgLogo", "IMAGE", "logo.png"

SETCONTROLXY "txtName", 20, 70
SETCONTROLSIZE "txtName", 250, 30
SETFOCUS "txtName"
SHOWCONTROL "txtName";    HIDECONTROL "txtName"
ENABLECONTROL "btnSave";  DISABLECONTROL "btnSave"
DESTROYCONTROL "txtName"

DEFBOOL visible
visible = GETCONTROLVISIBLE("txtName")
DEFINT controlWidth
controlWidth = GETCONTROLWIDTH("txtName")
```

### Lists, tables and trees

```basic
WCONTROL wListview 20 20 600 300 0 "lvUsers"
LISTVIEW.ADDCOLUMN "lvUsers", "Name", 200
LISTVIEW.ADDCOLUMN "lvUsers", "Age", 80
LISTVIEW.ADDROW "lvUsers", ["Amit", 25]
LISTVIEW.ADDROW "lvUsers", ["Neha", 30]

LISTVIEW.SELECTMODE "lvUsers", "MULTI"    ' or SINGLE, EXTENDED, NONE
LISTVIEW.STRIPES "lvUsers", TRUE          ' alternating row colours
LISTVIEW.CHECKBOXES "lvUsers", TRUE       ' click the row's left edge
LISTVIEW.SELECTROW "lvUsers", 1
DEFINT rowCount
rowCount = LISTVIEW.ROWCOUNT("lvUsers")
DEFSTR cell
cell = LISTVIEW.GETCELL("lvUsers", 0, 0)
LISTVIEW.SETCELL "lvUsers", 0, 1, "26"
LISTVIEW.SORT "lvUsers", 0, "ASC"         ' or "DESC"
LISTVIEW.DELETEROW "lvUsers", 1
LISTVIEW.CLEAR "lvUsers"
```

```basic
WCONTROL wTreeview 20 20 300 300 0 "tvFiles"
TREE.ADD "tvFiles", "NULL", "nodeRoot", "project"     ' parent, node name, text
TREE.ADD "tvFiles", "nodeRoot", "nodeSrc", "src"
TREE.SETCHECKED "tvFiles", "nodeRoot", TRUE
DEFBOOL checkedNow
checkedNow = TREE.GETCHECKED("tvFiles", "nodeRoot")
TREE.EXPAND "tvFiles", "nodeRoot"      ' also COLLAPSE, DELETE, CLEAR
DEFSTR picked
picked = TREE.GETSELECTED("tvFiles")
```

```basic
WCONTROL wTabcontrol 20 20 400 300 0 "tcMain"
TAB.ADD "tcMain", "General"          ' tab frames are named tcMain.tab0 ...
TAB.ADD "tcMain", "Advanced"
WCONTROL wButton 10 10 100 30 "tcMain.tab0" "btnTabbed"
TAB.SELECT "tcMain", 1
DEFINT tabCount
tabCount = TAB.COUNT("tcMain")
```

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

WCONTROL wToolbar 0 0 800 34 0 "mainToolbar"
TOOLBAR.ADDBUTTON "mainToolbar", "btnNew", "New"
TOOLBAR.ADDBUTTON "mainToolbar", "btnSave", "Save", "", "Save the document"
TOOLBAR.ADDSEPARATOR "mainToolbar"

STATUS.SETTEXT "mainWindow", "Ready"
STATUS.ADDPANEL "mainWindow", 150
STATUS.SETPANELTEXT "mainWindow", 0, "Saved"
```

### Events — `SUBID ... ON ...`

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
columns), `EXPAND`/`COLLAPSE` (trees).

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

Keyboard shortcuts:

```basic
HOTKEY "CTRL+S", "saveShortcut"
SUBID "saveShortcut" ON HOTKEY
    PRINT "Saving..."
ENDSUB
```

### Timers

```basic
WCONTROL wTimer 0 0 0 0 0 "tmClock"
TIMER.SETINTERVAL "tmClock", 1000
TIMER.START "tmClock"

SUBID "tmClock" ON TICK
    STATUS.SETTEXT "mainWindow", TIME.NOW()
ENDSUB
```

Timers run on the GUI event loop and never block the window.
`TIMER.STOP "tmClock"` pauses.

### Drawing on a canvas

```basic
WCONTROL wCanvas 10 10 500 300 0 "drawingArea"

FILLCOLOR "drawingArea", "#3366CC"
PSET   "drawingArea", 10, 10
LINE   "drawingArea", 10, 10, 100, 100
RECT   "drawingArea", 20, 20, 100, 80
CIRCLE "drawingArea", 100, 100, 50
ELLIPSE "drawingArea", 100, 100, 80, 40
LOADIMAGE "drawingArea", "logo.png"
SHOWIMAGE "drawingArea", 200, 10
SAVEBITMAP "drawingArea", "out.ps"
```

### Dialogs

```basic
MESSAGEBOX "Saved successfully"

DEFBOOL confirmed
confirmed = CONFIRM("Do you want to delete this record?")

DEFSTR userName
userName = INPUTBOX("Enter your name")        ' NULL when cancelled

DEFSTR fileName
fileName = FILEDIALOG.OPEN()                  ' also FILEDIALOG.SAVE(),
                                              ' FILEDIALOG.FOLDER
DEFSTR pickedColor
pickedColor = COLORDIALOG.OPEN()
DEFSTR pickedFont
pickedFont = FONTDIALOG.OPEN()
```

Cancellation always returns `NULL`.

### The code editor widget

```basic
WCONTROL wCodeEditor 10 10 780 560 0 "txtCode"

SETTEXT "txtCode", "PRINT Hello"
CODE.SETLANGUAGE "txtCode", "ABASIC"   ' also BASIC, PYTHON, JSON, SQL,
                                       ' C, CPP, RUST, JAVASCRIPT, HTML,
                                       ' XML, CSS, MARKDOWN, NONE
CODE.SETTHEME "txtCode", "DARK"        ' or LIGHT
CODE.SETFONT "txtCode", "Consolas,10"  ' editor font, size in points
CODE.SETLINENUMBERS "txtCode", TRUE
CODE.SETWORDWRAP "txtCode", FALSE
CODE.SETREADONLY "txtCode", FALSE

DEFINT cursorLine
cursorLine = CODE.GETLINE("txtCode")            ' zero-based
DEFSTR selectedText
selectedText = CODE.GETSELECTED("txtCode")
CODE.SETCURSOR "txtCode", 10, 5
CODE.SELECT "txtCode", 0, 0, 0, 20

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
DEFBOOL dirty
dirty = CODE.ISMODIFIED("txtCode")

SUBID "txtCode" ON CHANGE
    PRINT "Code changed"
ENDSUB
```

Editor events: `CHANGE`, `CURSORCHANGE`, `SELECTIONCHANGE`, `SCROLL`,
`SAVE` (Ctrl+S), `GOTFOCUS`, `LOSTFOCUS`, `KEYDOWN`, `KEYUP`.

### The web browser widget

```basic
WCONTROL wBrowser 10 10 780 560 0 "wbHome"
SETCONTROLPROP "wbHome", "URL", "https://example.com"
DEFSTR currentUrl
currentUrl = GETCONTROLPROP("wbHome", "URL")
```

With `wx.html2.WebView` available (WebKit/Edge) this renders real web
pages; otherwise the control falls back to a lightweight HTML view.

### Arranging things: dock, anchor, layout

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

```basic
LAYOUT.SET "panelSide", "VERTICAL"   ' or HORIZONTAL, GRID
LAYOUT.SPACING "panelSide", 6
' controls created with the panel as parent are packed automatically
```

### Clipboard, mouse and cursor

```basic
CLIPBOARD.SETTEXT "copied!"
DEFSTR clip
clip = CLIPBOARD.GETTEXT()
CLIPBOARD.CLEAR()

DEFINT mouseX
mouseX = MOUSE.X            ' also MOUSE.Y, MOUSE.LEFT, MOUSE.RIGHT

SETCURSOR "btnSave", "WAIT"  ' ARROW, CROSS, HAND, IBEAM...
```

### Themes

```basic
THEME.SET "DARK"       ' or "LIGHT", "SYSTEM"
```

With the default `SYSTEM` theme, windows use the classic light gray
(`SYS_COLOUR_BTNFACE`) rather than the wx/GTK default; `LIGHT` and `DARK`
recolor windows and controls explicitly.

---

## 15. Application lifecycle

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

The application stays active until every window is closed (or
`APP.EXIT` / `END` is reached). `APP.EXIT` performs a graceful shutdown
and triggers the exit lifecycle; `END` terminates immediately.

---

## 16. Compiling: checks, dependencies, executables

```
python -m abasic program.bas              ' run
python -m abasic --check program.bas      ' full compile: parse + semantic analysis
python -m abasic --deps program.bas       ' required standard-library modules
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
  window — use timers to chunk work.
- File handles and databases are plain values: `CLOSEFILE` and
  `database.CLOSE()` release them; a `CLOSE` in a `FINALLY` block is a
  good habit.
- The working folder of a program is the folder the program file lives
  in (`ENV.APPDIR`), so files and databases are created beside it.

---

## 18. The programs in this repository

| File | What it is |
|---|---|
| `abasic/` | The whole language: lexer, parser, interpreter, compiler, GUI |
| `examples/hello.bas` | Console tour of the core language |
| `examples/calculator.bas` | A working GUI calculator (buttons, keyboard, confirm-on-close) |
| `examples/data.bas` | JSON, CSV, SQLite transactions, parameterized queries, HTTP |
| `examples/editor.bas` | A code editor IDE written in ABasic: multi-tab editing, menus, icon toolbar, Find/Replace dialog, SUB.FN.ID / GUI / VARS navigation panel |
| `tests/` | 185 automated checks covering the language, stdlib, compiler, GUI and the editor |

Try the calculator — it is a real application built with ABasic:

```
python -m abasic examples/calculator.bas
```

Or the editor — the ABasic IDE, written in ABasic itself: multiple
open files in tabs, a toolbar with icons, a built-in Find/Replace
dialog, and a navigation panel that lists every SUB, FUNCTION and
SUBID (with its event) — plus the GUI elements and the variables of
the current file — and jumps to the one you click:

```
python -m abasic examples/editor.bas examples/hello.bas
```

---

## 19. Fill-in-the-blanks templates

Copy a template, replace every `___` with your own words, and it runs.
Each line below is one instruction.

### The basics

```basic
PRINT ___
PRINT ___ + ___                          ' strings join with +
___ = ___                                ' put a value into a variable
DEFINT ___ , ___                         ' whole numbers (also: DEFNUM, DEFSTR,
                                         ' DEFBOOL, DEFLIST, DEFDICT, DEFBYTES,
                                         ' DEFFILE, DEFDB, DEFDATE, DEFTIME,
                                         ' DEFDATETIME)
CONST ___ = ___                          ' a constant that never changes
___ = STR$(___)                          ' any value to text
___ = VAL("___")                         ' numeric text to a number
___ = CONVERT(___, "NUMBER")             ' target: NUMBER, INTEGER, STRING,
                                         ' BOOLEAN, DATE, DATETIME, TIME
TYPEOF(___)                              ' the name of a value's type
```

### Decisions and loops

```basic
IF ___ THEN
      ___
ENDIF
IF ___ THEN
      ___
ELSE
      ___
ENDIF
IF ___ THEN
      ___
ELSEIF ___ THEN
      ___
ENDIF

FOR ___ = ___ TO ___
      ___
NEXT
FOR ___ = ___ TO ___ STEP ___
      ___
NEXT

WHILE ___
      ___
ENDWHILE

DO
      ___
UNTIL ___

EXIT FOR                                 ' also EXIT WHILE, EXIT DO
CONTINUE FOR                             ' also CONTINUE WHILE, CONTINUE DO
```

### Functions and SUBs

```basic
FUNCTION ___( ___ AS INTEGER ) AS INTEGER
      RETURN ___
ENDFUNCTION

FUNCTION ___( ___ AS STRING, ___ AS STRING = "___" ) AS STRING
      RETURN ___
ENDFUNCTION

___ = ___( ___ )                         ' call and use the result
___ = ___( ___ = ___ )                   ' call with keyword arguments

SUB ___( ___ AS STRING )
      ___
ENDSUB

___( "___" )                             ' call a SUB
```

### Lists and dictionaries

```basic
DEFLIST ___
___.ADD(___)
___.INSERT(___, ___)
___.REMOVE(___)
___ = ___[___]                           ' read item number ___ (starts at 0)
___[___] = ___                           ' change item number ___
PRINT ___.COUNT
___ = ___.INDEX(___)                     ' position or -1
___.CLEAR()

DEFDICT ___
___["___"] = ___
___ = ___["___"]                         ' read a value by key
___.ADD("___", ___)                      ' error if the key exists
___ = ___.CONTAINS("___")                ' TRUE / FALSE
___.REMOVE("___")
___ = ___.KEYS()                         ' list of keys (also VALUES())
___ = { "___": ___, "___": ___ }         ' dictionary literal
```

### Text, numbers and time

```basic
___ = STRLEN(___)                        ' also LEFT$, RIGHT$, MID$, INSTR,
                                         ' UPPER$, LOWER$, TRIM$, REPLACE$,
                                         ' CHR$, SPLIT$, JOIN$
___ = SQR(___)                           ' also SIN, COS, TAN, INT, LN, LOG,
                                         ' EXP, ABS, SGN
___ = MIN(___, ___)                      ' also MAX
___ = RND                                ' random decimal; RND(n) gives 0..n-1
___ = DATE(___, ___, ___)                ' year, month, day
___ = NOW()                              ' also TODAY(), TIME(h, m, s)
___ = FORMATDATE(___, "%d/%m/%Y")
___ = DATEADD("days", ___, ___)          ' also months, years, hours...
___ = DATEDIFF("days", ___, ___)
```

### Errors

```basic
TRY
      ___
CATCH FileNotFoundException
      ___
CATCH Exception
      ___
FINALLY
      ___
ENDTRY
```

### Files, folders and the console

```basic
FILE.WRITE(___, ___)
___ = FILE.READ(___)
IF FILE.EXISTS(___) THEN
      ___
ENDIF
FILE.COPY(___, ___)
FILE.MOVE(___, ___)
FILE.DELETE(___)
___ = FILE.SIZE(___)
___ = FILE.NAME(___)
___ = FILE.EXTENSION(___)

DEFFILE ___
OPENFILE ___, ___, "READ"                ' modes: READ, WRITE, APPEND, READWRITE
___ = ___.READLINE()
WRITEFILE ___, ___
___.CLOSE()

DEFBYTES ___
___ = FILE.READBYTES(___)
FILE.WRITEBYTES(___, ___)

DIR.CREATE(___)
___ = DIR.LIST(___)
DIR.DELETE(___)

PRINT ENV.OS                             ' also ENV.HOME, ENV.APPDIR, ENV.TEMP,
                                         ' ENV.USER, ENV.ARCH
PRINT KWARGS[___]                        ' command-line arguments
```

### Databases

```basic
DEFDB ___
___ = DB.OPEN("___")
___.EXECUTE("CREATE TABLE IF NOT EXISTS ___ (___)")
___.EXECUTE("INSERT INTO ___ VALUES (?, ?)", ___, ___)     ' parameterized
___ = ___.QUERY("SELECT * FROM ___ WHERE ___ > ?", ___)    ' list of records
PRINT ___[0]["___"]

___.BEGIN()
___.EXECUTE("___")
___.COMMIT()                             ' or ___.ROLLBACK()
___.CLOSE()
```

### Windows and controls

```basic
WIN "___" ___ ___ "___"                  ' name, width, height, title

WCONTROL wButton ___ ___ ___ ___ 0 "___"
WCONTROL wStatic ___ ___ ___ ___ 0 "___"
WCONTROL wEditbox ___ ___ ___ ___ 0 "___"
WCONTROL wEditarea ___ ___ ___ ___ 0 "___"
WCONTROL wCheckbox ___ ___ ___ ___ 0 "___"
WCONTROL wCombobox ___ ___ ___ ___ 0 "___"
WCONTROL wListbox ___ ___ ___ ___ 0 "___"
WCONTROL wListview ___ ___ ___ ___ 0 "___"
WCONTROL wTreeview ___ ___ ___ ___ 0 "___"
WCONTROL wTabcontrol ___ ___ ___ ___ 0 "___"
WCONTROL wCanvas ___ ___ ___ ___ 0 "___"
WCONTROL wCodeEditor ___ ___ ___ ___ 0 "___"
WCONTROL wTimer 0 0 0 0 0 "___"

SETTEXT "___", "___"
___ = GETTEXT("___")
SETCONTROLPROP "___", "BGCOLOR", "___"   ' also FGCOLOR, FONT, CHECKED,
                                         ' VALUE, MAX, ITEMS, IMAGE, URL
___ = GETCONTROLPROP("___", "CHECKED")
SETCONTROLXY "___", ___, ___
SETCONTROLSIZE "___", ___, ___
SETFOCUS "___"
SHOWCONTROL "___"                        ' also HIDECONTROL, ENABLECONTROL,
                                         ' DISABLECONTROL, DESTROYCONTROL
```

### Events

```basic
SUBID "___" ON CLICK
      ___
ENDSUB
SUBID "___" ON CHANGE
      ___
ENDSUB
SUBID "___" ON SELECT
      PRINT EVENT.INDEX
ENDSUB
SUBID "___" ON KEYDOWN
      PRINT EVENT.KEY
ENDSUB
SUBID "___" ON TICK                      ' wTimer controls
      ___
ENDSUB
SUBID "___" ON CLOSE                     ' windows; cancellable:
      EVENT.CANCEL = TRUE
ENDSUB

HOTKEY "CTRL+S", "___"
SUBID "___" ON HOTKEY
      ___
ENDSUB
```

### Tables, trees and tabs

```basic
LISTVIEW.ADDCOLUMN "___", "___", ___
LISTVIEW.ADDROW "___", [ ___, ___ ]
LISTVIEW.SELECTMODE "___", "MULTI"
LISTVIEW.STRIPES "___", TRUE
LISTVIEW.CHECKBOXES "___", TRUE
___ = LISTVIEW.ROWCOUNT("___")
LISTVIEW.SORT "___", ___, "ASC"

TREE.ADD "___", "NULL", "___", "___"     ' parent node, node name, text
TREE.ADD "___", "___", "___", "___"
TREE.SETCHECKED "___", "___", TRUE
___ = TREE.GETSELECTED("___")

TAB.ADD "___", "___"
TAB.SELECT "___", ___
```

### Menus, toolbar, statusbar, dialogs

```basic
CREATEMENU "___"
ADDMENU "___", "___"
ADDMENUITEM "___", "___", "___", "___"
ADDMENUCHECK "___", "___", "___", "___"
ADDMENUSEPARATOR "___", "___"
SETMENU "___", "___"
MENU.SHORTCUT "___", "CTRL+___"
MENU.DISABLE "___"                       ' MENU.ENABLE brings it back

WCONTROL wToolbar 0 0 ___ ___ 0 "___"
TOOLBAR.ADDBUTTON "___", "___", "___", "", "tooltip text"
TOOLBAR.ADDSEPARATOR "___"

STATUS.SETTEXT "___", "___"
STATUS.ADDPANEL "___", ___

MESSAGEBOX "___"
___ = CONFIRM("___")                     ' TRUE / FALSE
___ = INPUTBOX("___")                    ' NULL when cancelled
___ = FILEDIALOG.OPEN()                  ' also SAVE, FOLDER
```

### Starting and stopping

```basic
SUBAPP ON START
      ___
ENDSUB
SUBAPP ON EXIT
      ___
ENDSUB
APP.TITLE "___"
APP.EXIT                                 ' graceful shutdown
WAIT                                     ' runs the GUI event loop
END                                      ' stop right here
```

Happy coding!

## Running the test suite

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
