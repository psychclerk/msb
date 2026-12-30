"""Command-line entry point for ABasic.

Usage:
    abasic program.bas [args...]          run a program
    abasic --check program.bas            compile: lex, parse, semantic check
    abasic --deps program.bas             list required stdlib modules
    abasic --jit program.bas              compile to a .py file and run it
        --jitout                           keep the generated .py (default)
    abasic --build program.bas            build a self-contained executable
        -o out.pyz                        output path (default: program.pyz)
        --debug                           debug build (full package + source)
        --release                         release build (dead code eliminated)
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
from . import report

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


def _preserve_import_path():
    """Keep the abasic package importable for child processes even after
    the cwd moves to the script's folder (PROCESS.START / editor Run)."""
    package_parent = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    existing = os.environ.get("PYTHONPATH")
    parts = [p for p in (existing or "").split(os.pathsep) if p]
    if package_parent not in parts:
        os.environ["PYTHONPATH"] = (
            package_parent + (os.pathsep + existing if existing else ""))


def run(path: str, user_args: list[str], out=None) -> int:
    global _script_dir
    try:
        with open(path, "r", encoding="utf-8") as handle:
            source = handle.read()
    except OSError as exc:
        print(f"abasic: cannot read {path}: {exc}", file=sys.stderr)
        return 1
    _script_dir = os.path.dirname(os.path.abspath(path))
    path = os.path.abspath(path)
    prev_cwd = os.getcwd()
    _preserve_import_path()
    os.chdir(_script_dir)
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
    finally:
        os.chdir(prev_cwd)
    return 0


def _jit_run(path: str, user_args: list[str], output_path=None) -> int:
    """--jit: compile the AST to a Python file, then execute that file."""
    import subprocess

    from .compiler import compile_to_python, semantic_check
    program = parse(_read_source(path))
    warnings = semantic_check(program)
    for warning in warnings:
        print(f"warning: {warning}")
    output = output_path or os.path.splitext(path)[0] + ".jit.py"
    compile_to_python(program, path, output)
    print(f"jit: compiled {path} -> {output}")
    completed = subprocess.run(
        [sys.executable, output] + user_args,
        cwd=os.path.dirname(os.path.abspath(path)) or None)
    return completed.returncode


def _read_source(path: str) -> str:
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def main(argv: list[str] | None = None) -> int:
    global _script_dir
    argv = list(sys.argv[1:] if argv is None else argv)
    mode = "run"
    path = None
    rest: list[str] = []
    output_path = None
    build_mode = "release"
    index = 0
    while index < len(argv):
        arg = argv[index]
        if arg in ("--check", "--tokens", "--ast", "--deps", "--build",
                   "--jit") and path is None:
            mode = arg[2:]
        elif arg == "-o" and index + 1 < len(argv):
            index += 1
            output_path = argv[index]
        elif arg in ("--debug", "--release"):
            build_mode = arg[2:]
        elif path is None:
            path = arg
        else:
            rest.append(arg)
        index += 1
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
    path = os.path.abspath(path)
    prev_cwd = os.getcwd()
    _preserve_import_path()
    os.chdir(_script_dir)
    try:
        if mode == "tokens":
            for token in tokenize(source):
                if token.type != "NEWLINE":
                    print(f"{token.line:4} {token.type:<10} {token.value!r}")
            return 0
        from .compiler import (build_executable, required_modules,
                               semantic_check)
        program = parse(source)
        if mode == "ast":
            for stmt in program.body:
                print(_pp(stmt))
            return 0
        if mode == "check":
            warnings = semantic_check(program)
            for warning in warnings:
                print(f"warning: {warning}")
            print(f"{path}: compile OK ({len(program.body)} statements, "
                  f"{len(warnings)} warning(s))")
            return 0
        if mode == "deps":
            modules = required_modules(program)
            print("\n".join(modules) if modules else "(no stdlib modules)")
            return 0
        if mode == "build":
            output = output_path or os.path.splitext(path)[0] + ".pyz"
            build_executable(path, output, mode=build_mode)
            return 0
        if mode == "jit":
            return _jit_run(path, rest, output_path)
        interpreter = Interpreter(program, script_path=path,
                                  program_args=[path] + rest)
        interpreter.run()
    except AbasicError as exc:
        report.print_report(exc, source, path)
        _error_beep()
        return 1
    except RecursionError as exc:
        report.print_report(exc, source, path)
        _error_beep()
        return 1
    except Exception as exc:
        # A Python-level error (from the implementation or an OS call):
        # report it on the CLI the same way instead of a raw traceback.
        report.print_report(exc, source, path)
        _error_beep()
        return 1
    finally:
        os.chdir(prev_cwd)
    return 0


def _error_beep() -> None:
    """Short terminal beep so a failing run is audible."""
    from . import console
    console.error_beep()


if __name__ == "__main__":
    raise SystemExit(main())
