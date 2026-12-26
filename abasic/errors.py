"""Error types for the ABasic implementation.

Compile-time errors (lexing, parsing, semantic analysis) and runtime errors
all carry the source line number where the problem was detected, so the
interpreter can report clear, location-accurate diagnostics.
"""

from __future__ import annotations


class AbasicError(Exception):
    """Base class for every error raised by the ABasic implementation."""

    def __init__(self, message: str, line: int | None = None):
        super().__init__(message)
        self.message = message
        self.line = line

    def __str__(self) -> str:
        if self.line is not None:
            return f"{self.message} (line {self.line})"
        return self.message


class LexerError(AbasicError):
    """Raised when the source text cannot be tokenized."""


class ParseError(AbasicError):
    """Raised when the token stream violates the grammar."""


class CompileError(AbasicError):
    """Raised by semantic analysis: undeclared names, bad signatures, ..."""


class RuntimeAbasicError(AbasicError):
    """Raised while executing a program.

    ``kind`` names the ABasic exception type visible to CATCH clauses,
    for example ``FileNotFoundException`` or ``DivisionByZeroException``.
    """

    def __init__(self, kind: str, message: str, line: int | None = None):
        super().__init__(f"{kind}: {message}", line)
        self.kind = kind

    def __str__(self) -> str:
        location = f" (line {self.line})" if self.line is not None else ""
        return f"{self.kind}: {self.message}{location}"


class ExitProgram(Exception):
    """Internal: raised by END / APP.EXIT to unwind the interpreter."""


# ---------------------------------------------------------------------------
# ABasic exception type vocabulary (usable in CATCH clauses)
# ---------------------------------------------------------------------------

EXCEPTION_TYPES = {
    "Exception": "any error",
    "TypeException": "a value has the wrong type",
    "ValueException": "a value is out of range or malformed",
    "IndexException": "a list index is out of range",
    "KeyException": "a dictionary key is missing",
    "NullReferenceException": "a NULL value was used as an object",
    "DivisionByZeroException": "division or MOD by zero",
    "FileNotFoundException": "a file or directory does not exist",
    "IOException": "a file operation failed",
    "DatabaseException": "a database operation failed",
    "HttpException": "an HTTP request failed",
    "ArgumentException": "a call received invalid arguments",
    "GuiException": "a GUI operation failed",
}


def runtime_error(kind: str, message: str, line: int | None = None) -> RuntimeAbasicError:
    return RuntimeAbasicError(kind, message, line)
