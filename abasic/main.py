"""Command-line entry point for ABasic (the ABasic implementation).

Usage:
    abasic program.bas [args...]          run a program
    abasic --check program.bas            compile (lex, parse) only
    abasic --tokens program.bas           dump the token stream
    abasic --ast program.bas              dump the AST
"""

from __future__ import annotations

import os
import sys

from .errors import AbasicError
from .interpreter import Interpreter
from .lexer import tokenize
from .parser import parse

_script_dir = "."


def current_script_dir() -> str:
    return _script_dir


def _pp(node, indent=0) -> str:
    from . import ast_nodes as ast
    pad = "  " * indent
    if not hasattr(node, "line"):
        return f"{pad}{node!r}"
    name = type(node).__name__
    fields = []
    for key, value in vars(node).items():
        if key == "line":
            continue
        if isinstance(value, list):
            fields.append(f"{key}=[{len(value)} items]")
        elif hasattr(value, "line"):
            fields.append(f"{key}={type(value).__name__}")
        else:
            fields.append(f"{key}={value!r}")
    return f"{pad}{name}({', '.join(fields)}) @ line {node.line}"


def run(path: str, user_args: list[str], out=None) -> int:
    global _script_dir
    try:
        with open(path, "r", encoding="utf-8") as handle:
            source = handle.read()
    except OSError as exc:
        print(f"abasic: cannot read {path}: {exc}", file=sys.stderr)
        return 1
    _script_dir = os.path.dirname(os.path.abspath(path))
    try:
        program = parse(source)
        interpreter = Interpreter(program, script_path=path, out=out,
                                  program_args=[path] + user_args)
        interpreter.run()
    except AbasicError as exc:
        print(f"abasic: {exc}", file=sys.stderr)
        return 1
    except RecursionError:
        print("abasic: recursion too deep", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    mode = "run"
    path = None
    rest: list[str] = []
    for index, arg in enumerate(argv):
        if arg in ("--check", "--tokens", "--ast") and path is None:
            mode = arg[2:]
            continue
        if path is None:
            path = arg
        else:
            rest.append(arg)
    if path is None:
        print(__doc__)
        return 2
    try:
        with open(path, "r", encoding="utf-8") as handle:
            source = handle.read()
    except OSError as exc:
        print(f"abasic: cannot read {path}: {exc}", file=sys.stderr)
        return 1
    _script_dir = os.path.dirname(os.path.abspath(path))
    try:
        if mode == "tokens":
            for token in tokenize(source):
                if token.type != "NEWLINE":
                    print(f"{token.line:4} {token.type:<10} {token.value!r}")
            return 0
        program = parse(source)
        if mode == "ast":
            for stmt in program.body:
                print(_pp(stmt))
            return 0
        if mode == "check":
            print(f"{path}: syntax OK ({len(program.body)} statements)")
            return 0
        interpreter = Interpreter(program, script_path=path,
                                  program_args=[path] + rest)
        interpreter.run()
    except AbasicError as exc:
        print(f"abasic: {exc}", file=sys.stderr)
        return 1
    except RecursionError:
        print("abasic: recursion too deep", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
