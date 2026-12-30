"""AST node definitions for ABasic."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


class Node:
    line: int


# --------------------------------------------------------------------------
# Expressions
# --------------------------------------------------------------------------

@dataclass
class IntLit(Node):
    value: int
    line: int


@dataclass
class NumLit(Node):
    value: float
    line: int


@dataclass
class StrLit(Node):
    value: str
    line: int


@dataclass
class BoolLit(Node):
    value: bool
    line: int


@dataclass
class NullLit(Node):
    line: int


@dataclass
class ListLit(Node):
    items: list
    line: int


@dataclass
class DictLit(Node):
    keys: list
    values: list
    line: int


@dataclass
class NameExpr(Node):
    name: str
    line: int


@dataclass
class BinaryExpr(Node):
    op: str
    left: Any
    right: Any
    line: int


@dataclass
class UnaryExpr(Node):
    op: str          # '-' or 'NOT'
    operand: Any
    line: int


@dataclass
class CallExpr(Node):
    callee: str      # plain function name
    args: list       # list of Arg
    line: int


@dataclass
class MemberExpr(Node):
    obj: Any         # expression (usually NameExpr)
    name: str        # member name, exact case
    line: int


@dataclass
class MethodCall(Node):
    obj: Any
    name: str
    args: list
    line: int


@dataclass
class IndexExpr(Node):
    obj: Any
    index: Any
    line: int


@dataclass
class Arg(Node):
    name: str | None  # keyword name or None for positional
    value: Any


# --------------------------------------------------------------------------
# Statements
# --------------------------------------------------------------------------

@dataclass
class Program(Node):
    body: list


@dataclass
class VarDecl(Node):
    vtype: str          # INTEGER, NUMBER, STRING, BOOLEAN, LIST, DICT, BYTES, FILE, DB
    names: list[str]
    line: int


@dataclass
class ConstDecl(Node):
    name: str
    value: Any
    line: int


@dataclass
class ImportStmt(Node):
    modules: list       # (dotted_name, alias_or_None) pairs
    line: int


@dataclass
class Assign(Node):
    target: Any         # NameExpr | IndexExpr
    value: Any
    line: int


@dataclass
class ExprStmt(Node):
    expr: Any
    line: int


@dataclass
class PrintStmt(Node):
    args: list
    line: int


@dataclass
class InputStmt(Node):
    prompt: Any         # string expression or None
    question: bool      # prompt was followed by ';' (append '? ')
    targets: list       # NameExpr | IndexExpr, in input order
    line: int


@dataclass
class IfStmt(Node):
    branches: list      # list of (condition, body)
    else_body: list | None
    line: int


@dataclass
class ForStmt(Node):
    var: str
    start: Any
    stop: Any
    step: Any | None
    body: list
    line: int


@dataclass
class WhileStmt(Node):
    cond: Any
    body: list
    line: int


@dataclass
class DoUntilStmt(Node):
    body: list
    cond: Any
    line: int


@dataclass
class ExitStmt(Node):
    loop: str           # 'FOR' | 'WHILE' | 'DO'
    line: int


@dataclass
class ContinueStmt(Node):
    loop: str
    line: int


@dataclass
class ReturnStmt(Node):
    value: Any | None
    line: int


@dataclass
class Param(Node):
    name: str
    ptype: str | None
    default: Any | None  # expression or None


@dataclass
class FunctionDecl(Node):
    name: str
    params: list
    return_type: str | None
    body: list
    line: int


@dataclass
class SubDecl(Node):
    name: str
    params: list
    body: list
    line: int


@dataclass
class EventDecl(Node):
    """SUBID "ctrl" ON EVENT ... ENDSUB"""
    target: str         # control name (string literal)
    event: str          # event name
    body: list
    line: int


@dataclass
class AppEventDecl(Node):
    """SUBAPP ON START|EXIT ... ENDSUB"""
    event: str
    body: list
    line: int


@dataclass
class TryStmt(Node):
    body: list
    catches: list       # list of (type_name, var_name | None, body)
    finally_body: list | None
    line: int


@dataclass
class CommandStmt(Node):
    """A bare command: PRINT-like statements, GUI operations, module commands.

    ``name`` is the upper-cased command path, e.g. 'SETTEXT' or 'CODE.SETLANGUAGE'.
    ``args`` is the list of argument expressions.
    """
    name: str
    args: list
    line: int


@dataclass
class OpenFileStmt(Node):
    var: str
    path: Any
    mode: Any
    line: int


@dataclass
class CloseFileStmt(Node):
    var: str
    line: int


@dataclass
class WriteFileStmt(Node):
    var: str
    value: Any
    line: int


@dataclass
class WinStmt(Node):
    name: Any
    width: Any
    height: Any
    title: Any
    line: int


@dataclass
class WControlStmt(Node):
    ctype: str
    x: Any
    y: Any
    w: Any
    h: Any
    name: Any
    parent: Any
    line: int


@dataclass
class WaitStmt(Node):
    line: int


@dataclass
class EndStmt(Node):
    line: int


@dataclass
class ClassDecl(Node):
    """CLASS Name [EXTENDS Base] ... ENDCLASS.

    The body holds field declarations (DEF...), CONSTs, SUBs and
    FUNCTIONs. ``init`` is the constructor, ``ME`` the instance.
    """
    name: str
    extends: str | None
    body: list
    line: int


@dataclass
class ModuleDecl(Node):
    """MODULE Name ... ENDMODULE.

    Groups SUBs, FUNCTIONs and CONSTs under a namespace: members are
    reached as ``Name.member`` and ``Name.member(args)``.
    """
    name: str
    body: list
    line: int


@dataclass
class NewExpr(Node):
    """NEW ClassName(args...) — creates an instance and runs init."""
    class_name: str
    args: list
    line: int


@dataclass
class InterpString(Node):
    """Interpolated string: parts are ("text", str) or ("expr", node)."""
    parts: list
    line: int
