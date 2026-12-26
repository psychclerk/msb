"""Rust-style error reports for the ABasic CLI.

Every failure — syntax, semantic, runtime, GUI, and even unexpected
Python errors inside the implementation — is reported the same way:

    error[E2020]: TypeException: expected INTEGER, got STRING
      --> program.bas:12:3
       |
    12 |     DEFINT x = "hello"
       |     ^^^^^^^^^^^^^^^^^
       |
    help: declare the variable with the right type, or convert the value

    call stack:
      in FUNCTION apply (line 27)
      in handler CLICK of 'btnSave'

Colors follow Rust conventions: bold red header, blue `-->` and `>`
markers, dimmed line numbers, red caret. Colors turn off automatically
when the output is piped or `NO_COLOR` is set. Reports are also appended
to `errors.log` next to the program.
"""

from __future__ import annotations

import os
import sys
from datetime import datetime

LOG_FILE_NAME = "errors.log"

HINTS = {
    "E1000": "check the character or string at the marked position",
    "E1100": "check the statement against the manual; every block needs its "
             "closing keyword (ENDIF, NEXT, ENDWHILE, ...)",
    "E2000": "declare the variable with DEF before using it",
    "E2001": "check the spelling, or define the FUNCTION/SUB before use",
    "E2010": "check the divisor before dividing or using MOD",
    "E2011": "each name can be declared only once",
    "E2020": "declare the variable with the right type, or convert the value "
             "with STR$, VAL or CONVERT",
    "E2021": "match the number and names of the arguments to the definition",
    "E2100": "check the value and the index or key being used",
    "E2101": "check the path and mode, and close files before deleting them",
    "E2102": "check the SQL statement and that the connection is open",
    "E2103": "check the URL, the network connection and the timeout",
    "E3000": "make sure the window/control exists and the name is spelled "
             "exactly right",
    "E1999": "this is a bug in the ABasic implementation itself, not in your "
             "program - please report it",
}

_COLORS = {
    "header": "\033[1;31m",   # bold red
    "marker": "\033[34m",     # blue
    "dim": "\033[2m",
    "caret": "\033[31m",      # red
    "help": "\033[1m\033[34m",  # bold blue
    "reset": "\033[0m",
}


def use_color(stream=None) -> bool:
    if os.environ.get("NO_COLOR"):
        return False
    stream = stream or sys.stderr
    if os.name == "nt":
        os.system("")  # enable ANSI escape handling on Windows consoles
    return hasattr(stream, "isatty") and bool(stream.isatty())


def classify(error: BaseException) -> str:
    """Map an exception to a report code."""
    from .errors import AbasicError, LexerError, ParseError

    if isinstance(error, LexerError):
        return "E1000"
    if isinstance(error, ParseError):
        return "E1100"
    if isinstance(error, AbasicError):
        kind = getattr(error, "kind", "") or ""
        message = str(getattr(error, "message", error)).lower()
        if kind == "DivisionByZeroException":
            return "E2010"
        if kind in ("TypeException", "ArgumentException"):
            return "E2020"
        if kind in ("FileNotFoundException", "IOException"):
            return "E2101"
        if kind == "DatabaseException":
            return "E2102"
        if kind == "HttpException":
            return "E2103"
        if kind == "GuiException":
            return "E3000"
        if kind:
            return "E2100"
        if "not declared" in message:
            return "E2000"
        if "already declared" in message:
            return "E2011"
        if "unknown" in message or "no such" in message:
            return "E2001"
        if "argument" in message:
            return "E2021"
        return "E1100"
    return "E1999"


def render(code, title, source, filename, line=None, col=None,
           span=None, stack=None, colors=False):
    """Render a report. ``source`` is the whole program text."""
    c = _COLORS if colors else {key: "" for key in _COLORS}
    r = c["reset"]
    out = [f"{c['header']}error[{code}]{r}{c['header']}: {title}{r}"]

    if line is not None and source:
        lines = source.split("\n")
        if 1 <= line <= len(lines):
            width = max(2, len(str(len(lines))))
            gutter = " " * (width + 2)
            location = f"{filename}:{line}" + (f":{col}" if col else "")
            out.append(f"{c['marker']}  -->{r} {location}")
            out.append(gutter + c["marker"] + "|" + r)
            if line > 1:
                out.append(f"{c['dim']}{line - 1:>{width}}{r} "
                           f"{c['marker']}|{r} {lines[line - 2]}")
            text_line = lines[line - 1]
            out.append(f"{c['dim']}{line:>{width}}{r} "
                       f"{c['marker']}{r}{c['header']}>{r} "
                       f"{text_line}")
            if line < len(lines):
                out.append(f"{c['dim']}{line + 1:>{width}}{r} "
                           f"{c['marker']}|{r} {lines[line]}")
            if col is None and text_line.strip():
                col = len(text_line) - len(text_line.lstrip()) + 1
            if col:
                span = span if span and span > 0 else 1
                col4 = len(text_line[:col - 1].expandtabs(4)) + 1
                text_width = len(text_line.expandtabs(4))
                span = max(1, min(span, text_width - col4 + 1))
                out.append(gutter + c["marker"] + "|" + " "
                           + " " * (col4 - 1)
                           + c["caret"] + "^" * span + r)
            out.append(gutter + c["marker"] + "|" + r)

    if code in HINTS:
        out.append(f"{c['help']}help:{r} {HINTS[code]}")

    if stack:
        out.append("")
        out.append(f"{c['header']}call stack:{r}")
        for frame in reversed(stack):
            out.append(f"  in {frame}")

    return "\n".join(out)


def report_for(error: BaseException, source: str, filename: str,
               colors: bool = False) -> str:
    """Build the full report for an exception raised while running a
    program. ``stack`` comes from the interpreter (exc.stack)."""
    from .errors import AbasicError, RuntimeAbasicError

    code = classify(error)
    if code == "E1999":
        title = f"internal error: {type(error).__name__}: {error}"
        line = None
        col = None
        span = None
    elif isinstance(error, RuntimeAbasicError):
        title = f"{error.kind}: {error.message}"
        line = getattr(error, "line", None)
        col = getattr(error, "col", None)
        span = getattr(error, "span", None)
        if col is not None and span is None:
            span = 1
    elif isinstance(error, AbasicError):
        title = str(getattr(error, "message", error))
        line = getattr(error, "line", None)
        col = getattr(error, "col", None)
        span = getattr(error, "span", None)
        if col is not None and span is None:
            span = 1
    else:
        title = f"{type(error).__name__}: {error}"
        line = None
        col = None
        span = None

    stack = getattr(error, "stack", None)
    return render(code, title, source, filename, line, col, span, stack,
                  colors)


def write_log(text: str, log_dir: str | None = None) -> None:
    """Append a plain-text report to errors.log next to the program."""
    try:
        directory = log_dir if log_dir is not None else "."
        os.makedirs(directory, exist_ok=True)
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(os.path.join(directory, "errors.log"), "a",
                  encoding="utf-8") as handle:
            handle.write(f"[{stamp}]\n{text}\n\n")
    except OSError:
        pass


def print_report(error: BaseException, source: str, filename: str,
                 log_dir: str | None = None) -> None:
    """Render, print to stderr, and log a report for ``error``."""
    colors = use_color(sys.stderr)
    text = report_for(error, source, filename, colors=colors)
    print(text, file=sys.stderr)
    write_log(text, log_dir)
