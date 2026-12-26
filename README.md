# ABasic — implementation in Python

**ABasic** is a structured, statically typed BASIC language with a built-in,
**DPI-aware** desktop GUI framework, standard library, SQLite, and HTTP —
all in pure Python on top of Tkinter.

```
ABasic source (.bas or .txt — programs are plain text)
        │
   lexer  →  tokens          abasic/lexer.py
        │
   parser →  AST             abasic/parser.py, abasic/ast_nodes.py
        │
interpreter (types, scopes, events)   abasic/interpreter.py
        │
runtime: values, stdlib, GUI backend  abasic/values.py, abasic/stdlib.py,
                                      abasic/gui/backend.py
```

## Run

```bash
pip install .                       # or just run from the checkout
python -m abasic program.bas       # run a program (KWARGS = args after it)
python -m abasic --check program.bas   # syntax check
python -m abasic --tokens program.bas  # token dump
python -m abasic --ast program.bas     # AST dump```

Examples:

```bash
python -m abasic examples/hello.bas        # console tour of the language
python -m abasic examples/calculator.bas   # DPI-aware GUI calculator
python -m abasic examples/data.bas         # JSON, CSV, SQLite, HTTP
```

## What is implemented

### Language (spec sections 1–7, 31)

- All 9 `DEF*` declaration kinds plus `DEFDATE`/`DEFTIME`/`DEFDATETIME`
  (the type table lists DATE/TIME/DATETIME but no DEF keywords; these are
  the natural completion), declaration groups, `CONST`.
- Static typing: assignment, parameter binding, and RETURN are type-checked;
  `NUMBER` promotes `INTEGER`, `FILE`/`DB` default to `NULL`.
- `IF/ELSEIF/ELSE/ENDIF` (block and single-line), `FOR/TO/STEP/NEXT`,
  `WHILE/ENDWHILE`, `DO/UNTIL`, `EXIT/CONTINUE FOR|WHILE|DO`.
- `FUNCTION` with typed parameters, default arguments and keyword
  arguments; `SUB`; hoisted declarations; primitives by value, lists and
  dicts by reference.
- Typed exceptions: `TRY/CATCH Type/FINALLY/ENDTRY`, first matching CATCH,
  FINALLY always runs.
- Full operator set incl. `MOD`, `^`, string `+`, short-circuit
  `AND`/`OR`/`NOT`.
- Lists and dictionaries with the specified method sets, zero-based
  indexing, dict literal `[...]` / `{"k": v}`.

### Standard library (sections 8–12)

`ENV`, `ARGS`, `KWARGS`, `FILE`, `DIR`, `DATE`, `TIME`, `TIMER`, `MATH`,
`STRING`, `JSON`, `CSV`, `URL`, `DB` (SQLite with parameterized queries,
transactions, BLOBs), `HTTP` (GET/POST/PUT/PATCH/DELETE, headers, status,
timeout; `HTTP.REQUEST` returns status+headers+body), `REGEX`, `LOG`,
`PROCESS`, `ZIP`, `CONFIG`, `CLIPBOARD`.

### GUI (sections 13–32) — DPI-aware

The backend is Tkinter. **Every coordinate and size in a program is a
logical pixel on a 96-dpi grid.** On startup the backend:

1. enables OS DPI awareness *before* creating the window
   (`SetProcessDpiAwareness(2)` per-monitor-v2 on Windows; Xft on Linux,
   Retina on macOS are automatic);
2. reads the real display DPI from Tk (`winfo_fpixels('1i')`);
3. scales all geometry by `dpi / 96` and maps point-based font sizes
   through Tk, so windows declared `WIN "w" 800 600 ...` look identical at
   100 %, 125 %, 150 % and 200 % scaling and stay crisp (no bitmap
   stretching).

Implemented: `WIN`, all 24 `WCONTROL` control types (including `wBrowser`),
named controls and `SUBID ... ON ...` handlers, the generic control API
(`SETTEXT`, `GETTEXT`, `SETCONTROLPROP`, `SETDOCK`, `SETANCHOR`, ...),
the full window API (`SETWINCAPTION`, `MAXIMIZEWIN`, `SETWINMINIMIZE`,
`SETWINMAXIMIZE`, ...) with cancellable `CLOSE` and window events
(`CREATE`, `RESIZE`, `MOVE`, `FOCUS`, `BLUR`, `MINIMIZE`, `MAXIMIZE`,
`RESTORE`, `KEYDOWN`, `KEYUP`), the standard event vocabulary on controls
(`CLICK`, `DOUBLECLICK`, `CHANGE`, `INPUT`, `SELECT`, `DESELECT`, `FOCUS`,
`BLUR`, `KEYDOWN`, `KEYUP`, `MOUSEDOWN`, `MOUSEUP`, `MOUSEMOVE`, `SCROLL`,
`ENTER`, `LEAVE`, `TICK`, `CHECK`, `HEADERCLICK`, ...), menus with
checkable items, shortcuts, enable/disable states and icons, dialogs
(`MESSAGEBOX`, `CONFIRM`, `INPUTBOX`, `FILEDIALOG`, `COLORDIALOG`,
`FONTDIALOG`), ListView (multi-select, sort, stripes, optional checkboxes,
`CHANGE`/`HEADERCLICK` events), TreeView (named nodes, optional checkbox
glyphs with `TREE.SETCHECKED`/`GETCHECKED` and the `CHECK` event),
TabControl, StatusBar, Toolbar (icons and hover tooltips), non-blocking
`wTimer` (`TIMER.SETINTERVAL/START/STOP`, `TICK`), canvas drawing
(`PSET/LINE/RECT/CIRCLE/ELLIPSE/FILLCOLOR/...`), clipboard, `HOTKEY`,
`THEME.SET`, layout managers
(`LAYOUT.SET "panel", "VERTICAL|HORIZONTAL|GRID"`, `LAYOUT.SPACING`),
`WAIT`, `SUBAPP ON START/EXIT`, `END`, `APP.TITLE/VERSION/EXIT/SETICON`,
and `EVENT.*` (with `EVENT.CANCEL` for cancellable events).

`wBrowser` renders web pages through the optional
[`tkinterweb`](https://pypi.org/project/tkinterweb/) engine
(`pip install abasic[browser]`); without it, a built-in fallback pane loads
URLs and shows the page text. Navigate with
`SETCONTROLPROP "wb", "URL", "https://..."` and read it back with
`GETCONTROLPROP`.

`wCodeEditor` ships with line numbers, syntax highlighting for all 14
language modes, light/dark themes, bracket matching, auto-pair brackets,
auto-indent, cursor/selection/line APIs, `FIND`/`REPLACE`/`REPLACEALL`
with case, whole-word and regex options, and the editor events `CHANGE`,
`CURSORCHANGE`, `SELECTIONCHANGE`, `SCROLL`, `SAVE`, `GOTFOCUS`,
`LOSTFOCUS`, `KEYDOWN`, `KEYUP`. The ABasic API is independent of the
editing widget.

### Compiler and packaging (section 33)

`abasic --check` runs the full static pipeline: parse, **semantic
analysis** (undeclared variables, unknown functions/SUBs/modules, call
arity, keyword-argument names, control types, `RETURN`/loop-control
placement) plus warnings for unused callables and unreachable statements.

`abasic --deps program.bas` lists the standard-library modules a program
requires (dependency analysis).

`abasic --build program.bas [-o app.pyz] [--release|--debug]` produces a
**self-contained executable** (a zipapp): the runtime package, the
compiled program, and a manifest in one file, launched with
`python app.pyz [args]` (or `./app.pyz` on Unix). `--release` applies
**dead-code elimination** (unreferenced FUNCTIONs/SUBs are removed) and
restricts the packaged runtime to the analyzed module dependencies;
`--debug` keeps the full package and embeds the original source.

## Deviations from the spec (documented decisions)

| Spec point | Decision here |
| --- | --- |
| §11 example uses `DEFDB result` for a QUERY result | `QUERY` returns a `LIST` of `DICT`s, so the result variable is declared `DEFLIST` — otherwise static typing would be violated. |
| §13 retains numeric parent `0` | `0` means “the most recently created window”; named parents (`"mainWindow"`, tab frames `\"tc.tab0\"`) are also accepted. |
| §20 error propagation from handlers | Handler errors are reported on stderr and do not crash the GUI loop (open decision in §35). |
| §21 folding/minimap | `CODE.FOLD*`/`SETMINIMAP` are accepted no-ops in the Tk backend (Scintilla would provide them). |
| §22/§23 checkboxes | Rendered as `☑`/`☐` glyphs in the row text with click-to-toggle in the left gutter of the control. |
| `wBrowser` engine | Optional `tkinterweb` (Tkhtml); falls back to a text-extraction pane when it is not installed. |
| Source extension | Programs are plain text saved as `.bas` or `.txt`. |

## Tests

```bash
pip install pytest
python -m pytest tests -q                    # core: no display needed
xvfb-run -a python -m pytest tests -q        # full suite incl. GUI backend
```

151 tests cover the lexer, parser, type system, control flow, functions,
collections, exceptions, standard library, SQLite, the semantic checker,
dead-code elimination, dependency analysis, packaged executables, and —
under a display — the DPI-aware GUI backend (controls, events, menus,
timers, listview, tree, tabs, canvas, code editor, browser, dialogs).
