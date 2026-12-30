This is a Blood package (`package.blood` + `.blood` files).
Run `blood guide` for syntax/laws, `blood guide std` for typed stdlib signatures, and `blood guide list` for all topics.
Run `blood check` and `blood test` after edits (both auto-sync disk).

## What this is

A from-scratch port of the ABasic interpreter core to the Blood language
(https://github.com/anomalyco/blood). It mirrors the Python implementation's
semantics for the language core; it does not wrap the Python package.

## Layout

- `lexer.blood` — tokenizer: `'` comments, strings with escapes, `"""`
  heredocs, `...` continuations, `$`-suffixed identifiers (LEFT$,
  SPLIT$...), `<` `<=` `>` `>=` `<>` operators, numbers, newlines.
  `lex_with_lines` also returns each token's source line (1-based).
- `parser.blood` — AST (`Stmt`/`Expr`) + recursive-descent parser: DEF*
  declarations (incl. DEFBYTES/DEFFILE/DEFDB), CONST, IF/ELSEIF/ELSE
  (single and multi line), FOR/STEP, WHILE, DO/UNTIL, EXIT/CONTINUE,
  RETURN, SUB, FUNCTION (defaults, keyword args, AS types), WIN/WCONTROL
  (fixed arg counts), OPENFILE/WRITEFILE/CLOSEFILE, SUBID/SUBAPP event
  declarations, TRY/CATCH/FINALLY, command statements, list/dict
  literals, string interpolation (`$name`, `${expr}`, `$$`).
  `parse_with_lines` pairs each statement with its source line.
- `value.blood` — dynamic `Value` (Int/Num/Str/Bool/Null/ListId/DictId),
  equality, PRINT rendering.
- `err.blood` — `Err` failure enum; `kind()` maps to ABasic exception names
  (DivisionByZeroException, TypeException, ...).
- `runtime.blood` — tree-walking interpreter: scope stack (globals at 0),
  list/dict arenas with reference semantics, ~60 builtin functions
  (string/math/type predicates/STRING./MATH.), FOR..NEXT, SUB/FUNCTION
  calls with per-call scopes.
- `main.blood` — entry: `blood run . -- script.bas` runs a `.bas` file;
  reports runtime errors Rust-style (`error[code]: Kind: msg` +
  `--> file:line` + `help:`), mirroring Python `report.py` headless.
- `modules.blood` — the full stdlib module dispatch (ENV, ARGS, KWARGS,
  TIMER, MATH, STRING, JSON, CSV, URL, REGEX, LOG, PROCESS, ZIP, CONFIG,
  PASSWORD, PRINT, DB, TASK/JOBS, FILE/DIR, DATE/TIME) plus fs/db/pdf/csv
  helpers and `call_date_builtin`.
- `dates.blood` — DATE/TIME/DATETIME values, DATEADD/DATEDIFF/FORMATDATE,
  DATE.PARSE/DATE.MAKE/TIME.MAKE (UTC; no local timezone).
- `vendor/` — vendored Blood packages (csv, regex/pcre, zip, pdf, bsqlite,
  verify) referenced by `package.blood` deps and the workspace members.
- `blood-lint.json` (repo root and here) — allows intentional
  silent-catch/clone-in-loop patterns.
- `smoke.bas` — an in-language smoke suite over the full-spec surface
  (`blood run blood -- blood/smoke.bas` prints `CHECKS: n FAILURES: 0`).

## Ported beyond the core

Classes (NEW/ME, DEF* fields, CONST, EXTENDS override incl. consts),
MODULE (consts + members), heredocs (`"""`), `...` line continuation,
files (FILE/DIR/OPENFILE), DB (bsqlite-backed), JSON/CSV/ZIP/PDF, REGEX
(literal replacement, no backrefs), LOG (file only, no stderr echo),
TASK/JOBS (synchronous: run inline at AWAIT/DONE/RESULT), CONFIG,
PASSWORD, PROCESS.OUTPUT, ENV (SETVAR is an interpreter overlay; CWD is
"."; no DIR.CHANGE).

## Not ported

GUI (WIN/WCONTROL/controls/dialogs raise E3000 GuiException with the
wxPython message, matching headless Python), HTTP/WSOCKET/CLIPBOARD
(real network is unavailable: HTTP raises HttpException on REQUEST/STREAM
and ValueException for an unknown STREAM handler; WSOCKET.OPEN always
fails with ConnectionException while SEND/RECV/CLOSE/ON on unknown
sockets raise ValueException, mirroring the Python error paths), print
dialogs/preview, IMPORT of other .bas files, local-timezone dates (all
dates are UTC).

## ABasic semantics worth remembering

- Variables must be declared (DEF*/params) before assignment; assignment to
  an undeclared name is a CompileError, as in the Python implementation.
- INTEGER rejects floats; NUMBER widens INTEGER; NULL is assignable to any
  declared type and fails at the point of use.
- FOR loop variables must be declared too.
- `/` always yields a NUMBER; `MOD` on two INTEGERs stays INTEGER.
- PRINT joins arguments with one space, rendering via `abasic_repr` rules
  (integral floats print as e.g. `8.0`).
- CATCH matches the exception kind name; `CATCH ALL` and `CATCH
  Exception` catch every error, CompileError included.
- A handled TRY/CATCH error sets ERR.KIND/ERR.MESSAGE/ERR.LINE (last error
  stays visible after ENDTRY); it does not abort the program.
- Concordance gate: `blood run . -- /path/to/abasic/examples/test.bas`
  reproduces the Python headless run byte-for-byte (318 PASS lines on
  stdout, then E3000 GuiException on stderr, exit 1).
