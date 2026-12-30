This is a Blood package (`package.blood` + `.blood` files).
Run `blood guide` for syntax/laws, `blood guide std` for typed stdlib signatures, and `blood guide list` for all topics.
Run `blood check` and `blood test` after edits (both auto-sync disk).

## What this is

A from-scratch port of the ABasic interpreter core to the Blood language
(https://github.com/anomalyco/blood). It mirrors the Python implementation's
semantics for the language core; it does not wrap the Python package.

## Layout

- `lexer.blood` — tokenizer: `'` comments, strings with escapes, `...`
  continuations are NOT handled yet, `$`-suffixed identifiers (LEFT$,
  SPLIT$...), `<` `<=` `>` `>=` `<>` operators, numbers, newlines.
- `parser.blood` — AST (`Stmt`/`Expr`) + recursive-descent parser: DEF*
  declarations, CONST, IF/ELSEIF/ELSE (single and multi line), FOR/STEP,
  WHILE, DO/UNTIL, EXIT/CONTINUE, RETURN, SUB, FUNCTION (defaults, keyword
  args, AS types), TRY/CATCH/FINALLY, command statements, list/dict
  literals, string interpolation (`$name`, `${expr}`, `$$`).
- `value.blood` — dynamic `Value` (Int/Num/Str/Bool/Null/ListId/DictId),
  equality, PRINT rendering.
- `err.blood` — `Err` failure enum; `kind()` maps to ABasic exception names
  (DivisionByZeroException, TypeException, ...).
- `runtime.blood` — tree-walking interpreter: scope stack (globals at 0),
  list/dict arenas with reference semantics, ~60 builtin functions
  (string/math/type predicates/STRING./MATH.), FOR..NEXT, SUB/FUNCTION
  calls with per-call scopes.
- `main.blood` — entry: `blood run . -- script.bas` runs a `.bas` file.
- `tests.blood` — 29 `blood test` cases over parse+run output.

## Not ported (yet)

Classes (NEW/ME/METHOD), MODULE/IMPORT, heredocs (`"""`), files, DB, HTTP,
sockets, GUI, TIMER/RND services (RND uses a deterministic xorshift seed),
date/time values (DEFDATE etc. default to NULL).

## ABasic semantics worth remembering

- Variables must be declared (DEF*/params) before assignment; assignment to
  an undeclared name is a CompileError, as in the Python implementation.
- INTEGER rejects floats; NUMBER widens INTEGER; NULL is assignable to any
  declared type and fails at the point of use.
- FOR loop variables must be declared too.
- `/` always yields a NUMBER; `MOD` on two INTEGERs stays INTEGER.
- PRINT joins arguments with one space, rendering via `abasic_repr` rules
  (integral floats print as e.g. `8.0`).
- CATCH matches the exception kind name; `CATCH ALL` catches everything.
