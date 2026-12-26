"""ABasic - a structured, statically typed BASIC with a built-in
DPI-aware GUI framework.

Public API:
    from abasic import run_source, parse, tokenize
"""

from .errors import (AbasicError, CompileError, LexerError, ParseError,
                     RuntimeAbasicError)
from .lexer import tokenize
from .parser import parse
from .interpreter import Interpreter, run_source

__version__ = "0.4.0"

__all__ = [
    "AbasicError", "CompileError", "LexerError", "ParseError",
    "RuntimeAbasicError", "Interpreter", "parse", "tokenize", "run_source",
    "__version__",
]
