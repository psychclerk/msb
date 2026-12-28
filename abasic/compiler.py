"""Compiler front-end for ABasic: semantic analysis, dead-code elimination,
dependency analysis, and packaging into a self-contained executable.

Pipeline (spec section 33):

    source (.bas/.txt)
        -> lexer/parser              (abasic.lexer, abasic.parser)
        -> semantic analysis         (this module: types, symbols, calls)
        -> dead-code elimination     (unused FUNCTIONs/SUBs, release only)
        -> dependency analysis       (required stdlib modules)
        -> artifact (zipapp .pyz)    (self-contained: program + runtime)
"""

from __future__ import annotations

import dataclasses
import json
import os
import shutil
import sys
import tempfile
import zipfile

from . import ast_nodes as ast
from .builtins import BUILTIN_NAMES
from .errors import CompileError
from .interpreter import GUI_FUNCTIONS, GUI_MODULE_PREFIXES
from .lexer import CONTROL_TYPES, tokenize
from .parser import Parser
from .stdlib import create_modules

SPECIAL_OBJECTS = {"EVENT", "MOUSE", "APP", "ERR", "ME"}

EVENT_NAMES = {
    "CLICK", "DOUBLECLICK", "CHANGE", "INPUT", "SELECT", "DESELECT",
    "FOCUS", "BLUR", "KEYDOWN", "KEYUP", "MOUSEDOWN", "MOUSEUP",
    "MOUSEMOVE", "SCROLL", "ENTER", "LEAVE", "CREATE", "CLOSE", "RESIZE",
    "MOVE", "TICK", "HOTKEY", "HEADERCLICK", "EXPAND", "COLLAPSE",
    "CHECK", "CURSORCHANGE", "SELECTIONCHANGE", "SAVE", "GOTFOCUS",
    "LOSTFOCUS", "NAVIGATE", "RIGHTCLICK",
}


class Scope:
    def __init__(self, parent=None):
        self.names: set[str] = set()
        self.parent = parent

    def declare(self, name):
        self.names.add(name)

    def declared(self, name):
        scope = self
        while scope is not None:
            if name in scope.names:
                return True
            scope = scope.parent
        return False


_EXPRESSION_NODES = {
    "NameExpr", "BinaryExpr", "UnaryExpr", "CallExpr", "MethodCall",
    "MemberExpr", "IndexExpr", "ListLit", "DictLit", "IntLit", "NumLit",
    "StrLit", "BoolLit", "NullLit", "Arg", "NewExpr", "InterpString",
}


class SemanticChecker:
    """Static analysis pass: raises CompileError on errors, collects
    warnings (unused callables, unreachable code) without stopping."""

    def __init__(self, program: ast.Program):
        self.program = program
        self.warnings: list[str] = []
        self.functions: dict[str, ast.FunctionDecl] = {}
        self.subs: dict[str, ast.SubDecl] = {}
        self.event_decls: dict[tuple[str, str], ast.EventDecl] = {}
        self.app_decls: dict[str, list[ast.AppEventDecl]] = {}
        self.classes: dict[str, ast.ClassDecl] = {}
        self.modules_user: dict[str, list] = {}
        self._class_upper: set[str] = set()
        self._module_upper: set[str] = set()

    def run(self) -> list[str]:
        self._hoist(self.program.body)
        gscope = Scope()
        self.gscope = gscope
        for name in self.functions:
            gscope.declare(name)
        for name in self.subs:
            gscope.declare(name)
        self._walk_block(self.program.body, gscope, in_loop=False,
                         in_callable=False, block=gscope)
        for name, decl in self.functions.items():
            fscope = Scope(gscope)
            for param in decl.params:
                fscope.declare(param.name)
            self._walk_block(decl.body, fscope, in_loop=False,
                             in_callable=True, block=fscope)
        for name, decl in self.subs.items():
            sscope = Scope(gscope)
            for param in decl.params:
                sscope.declare(param.name)
            self._walk_block(decl.body, sscope, in_loop=False,
                             in_callable=True, block=sscope)
        for (target, event), decl in self.event_decls.items():
            hscope = Scope(gscope)
            self._walk_block(decl.body, hscope, in_loop=False,
                             in_callable=True, block=hscope)
        for decls in self.app_decls.values():
            for decl in decls:
                hscope = Scope(gscope)
                self._walk_block(decl.body, hscope, in_loop=False,
                                 in_callable=True, block=hscope)
        for decl in self.classes.values():
            self._check_class(decl)
        for name, body in self.modules_user.items():
            self._check_module(name, body)
        self._check_unused()
        return self.warnings

    # hoisting

    def _hoist(self, body):
        self.functions = {}
        self.subs = {}
        self.event_decls = {}
        self.app_decls = {}
        self.classes = {}
        self.modules_user = {}
        self._class_upper = set()
        self._module_upper = set()
        for stmt in body:
            if isinstance(stmt, ast.FunctionDecl):
                self.functions[stmt.name] = stmt
            elif isinstance(stmt, ast.SubDecl):
                self.subs[stmt.name] = stmt
            elif isinstance(stmt, ast.EventDecl):
                self.event_decls[(stmt.target, stmt.event)] = stmt
            elif isinstance(stmt, ast.AppEventDecl):
                self.app_decls.setdefault(stmt.event, []).append(stmt)
            elif isinstance(stmt, ast.ClassDecl):
                if stmt.name in self.classes:
                    raise CompileError(
                        f"class '{stmt.name}' is defined twice", stmt.line)
                if stmt.extends is not None and \
                        stmt.extends not in self.classes:
                    raise CompileError(
                        f"class '{stmt.name}' extends unknown class "
                        f"'{stmt.extends}'", stmt.line)
                self.classes[stmt.name] = stmt
                self._class_upper.add(stmt.name.upper())
            elif isinstance(stmt, ast.ModuleDecl):
                if stmt.name in self.modules_user:
                    raise CompileError(
                        f"module '{stmt.name}' is defined twice", stmt.line)
                self.modules_user[stmt.name] = stmt.body
                self._module_upper.add(stmt.name.upper())

    def _check_class(self, decl):
        cscope = Scope()
        for inner in decl.body:
            if isinstance(inner, ast.VarDecl):
                for name in inner.names:
                    cscope.declare(name)
        for base in self._class_chain(decl):
            for inner in base.body:
                if isinstance(inner, ast.VarDecl):
                    for name in inner.names:
                        cscope.declare(name)
        for inner in decl.body:
            if isinstance(inner, (ast.FunctionDecl, ast.SubDecl)):
                self._check_callable(inner, cscope, self_name=decl.name)
            elif isinstance(inner, ast.ConstDecl):
                self.check_expr(inner.value, cscope, False, False)

    def _check_module(self, name, body):
        mscope = Scope(getattr(self, "gscope", None))
        for inner in body:
            if isinstance(inner, ast.ConstDecl):
                mscope.declare(inner.name)
        for inner in body:
            if isinstance(inner, (ast.FunctionDecl, ast.SubDecl)):
                self._check_callable(inner, mscope, self_name=name)
            elif isinstance(inner, ast.ConstDecl):
                self.check_expr(inner.value, mscope, False, False)

    def _check_callable(self, decl, outer_scope, self_name):
        fscope = Scope(outer_scope)
        fscope.declare("ME")
        for param in decl.params:
            fscope.declare(param.name)
        self._walk_block(decl.body, fscope, in_loop=False,
                         in_callable=True, block=fscope)

    def _class_chain(self, decl):
        chain = []
        current = decl
        while current is not None:
            chain.append(current)
            current = self.classes.get(current.extends) \
                if current.extends else None
        return list(reversed(chain))

    def _check_unused(self):
        referenced = set()
        self._collect_calls(self.program.body, referenced)
        for decl in self.functions.values():
            self._collect_calls(decl.body, referenced)
        for decl in self.subs.values():
            self._collect_calls(decl.body, referenced)
        for decl in self.event_decls.values():
            self._collect_calls(decl.body, referenced)
        for decls in self.app_decls.values():
            for decl in decls:
                self._collect_calls(decl.body, referenced)
        for name in sorted(self.functions):
            if name not in referenced and name.upper() not in referenced:
                self.warnings.append(
                    f"FUNCTION '{name}' is never called")
        for name in sorted(self.subs):
            if name not in referenced and name.upper() not in referenced:
                self.warnings.append(f"SUB '{name}' is never called")

    def _collect_calls(self, body, referenced):
        for stmt in body:
            self._collect_calls_stmt(stmt, referenced)

    def _collect_calls_stmt(self, stmt, referenced):
        if isinstance(stmt, ast.CallExpr):
            referenced.add(stmt.callee)
        if isinstance(stmt, ast.CommandStmt) and "." not in stmt.name:
            referenced.add(stmt.name.upper())
        if isinstance(stmt, ast.CommandStmt) and \
                stmt.name.upper() == "JOBS.SPAWN":
            for arg in stmt.args:
                if isinstance(arg, ast.StrLit):
                    referenced.add(arg.value)
        for field_value in vars(stmt).values():
            self._collect_calls_value(field_value, referenced)

    def _collect_calls_value(self, value, referenced):
        if isinstance(value, ast.Node):
            if isinstance(value, ast.CallExpr):
                referenced.add(value.callee)
            elif isinstance(value, ast.MethodCall):
                pass
            for field_value in vars(value).values():
                self._collect_calls_value(field_value, referenced)
        elif isinstance(value, (list, tuple)):
            for item in value:
                self._collect_calls_value(item, referenced)

    # walking

    def _walk_block(self, body, scope, in_loop, in_callable, block):
        for stmt in body:
            self._walk_stmt(stmt, scope, in_loop, in_callable, block)
        self._check_trailing_end(body)

    def _check_trailing_end(self, body):
        end_index = None
        for index, stmt in enumerate(body):
            if isinstance(stmt, ast.EndStmt):
                end_index = index
            elif isinstance(stmt, ast.CommandStmt) and stmt.name == "APP.EXIT":
                end_index = index
        if end_index is not None and end_index < len(body) - 1:
            skipped = body[end_index + 1]
            self.warnings.append(
                f"unreachable statement after END/APP.EXIT at line "
                f"{getattr(skipped, 'line', '?')}")

    def _walk_stmt(self, stmt, scope, in_loop, in_callable, block):
        method = getattr(self, f"check_{type(stmt).__name__}", None)
        if method is not None:
            method(stmt, scope, in_loop, in_callable, block)
            return
        if type(stmt).__name__ in _EXPRESSION_NODES:
            self.check_expr(stmt, scope, in_loop, in_callable)
            return
        for field_value in vars(stmt).values():
            self._walk_value(field_value, scope, in_loop, in_callable, block)

    def _walk_value(self, value, scope, in_loop, in_callable, block):
        if isinstance(value, ast.Node):
            if type(value).__name__ in _EXPRESSION_NODES:
                self.check_expr(value, scope, in_loop, in_callable)
            else:
                self._walk_stmt(value, scope, in_loop, in_callable, block)
        elif isinstance(value, (list, tuple)):
            for item in value:
                self._walk_value(item, scope, in_loop, in_callable, block)

    # statement-specific checks

    def check_VarDecl(self, stmt, scope, in_loop, in_callable, block):
        for name in stmt.names:
            if scope.declared(name):
                raise CompileError(f"variable '{name}' is already declared",
                                   stmt.line)
            scope.declare(name)

    def check_ConstDecl(self, stmt, scope, in_loop, in_callable, block):
        if scope.declared(stmt.name):
            raise CompileError(f"constant '{stmt.name}' is already declared",
                               stmt.line)
        scope.declare(stmt.name)
        self.check_expr(stmt.value, scope, in_loop, in_callable)

    def check_ImportStmt(self, stmt, scope, in_loop, in_callable, block):
        for dotted, alias in stmt.modules:
            name = alias or dotted.rsplit(".", 1)[-1]
            if scope.declared(name):
                raise CompileError(f"'{name}' is already declared", stmt.line)
            scope.declare(name)

    def check_Assign(self, stmt, scope, in_loop, in_callable, block):
        if isinstance(stmt.target, ast.NameExpr):
            if not scope.declared(stmt.target.name):
                raise CompileError(
                    f"variable '{stmt.target.name}' is not declared",
                    stmt.line)
        elif isinstance(stmt.target, (ast.IndexExpr, ast.MemberExpr)):
            self.check_expr(stmt.target, scope, in_loop, in_callable)
        else:
            raise CompileError("invalid assignment target", stmt.line)
        self.check_expr(stmt.value, scope, in_loop, in_callable)

    def check_IfStmt(self, stmt, scope, in_loop, in_callable, block):
        for cond, body in stmt.branches:
            self.check_expr(cond, scope, in_loop, in_callable)
            self._walk_block(body, Scope(scope), in_loop, in_callable, block)
        if stmt.else_body:
            self._walk_block(stmt.else_body, Scope(scope), in_loop,
                             in_callable, block)

    def check_ForStmt(self, stmt, scope, in_loop, in_callable, block):
        if not scope.declared(stmt.var):
            raise CompileError(
                f"FOR variable '{stmt.var}' is not declared", stmt.line)
        self.check_expr(stmt.start, scope, in_loop, in_callable)
        self.check_expr(stmt.stop, scope, in_loop, in_callable)
        if stmt.step is not None:
            self.check_expr(stmt.step, scope, in_loop, in_callable)
        self._walk_block(stmt.body, Scope(scope), True, in_callable, block)

    def check_WhileStmt(self, stmt, scope, in_loop, in_callable, block):
        self.check_expr(stmt.cond, scope, in_loop, in_callable)
        self._walk_block(stmt.body, Scope(scope), True, in_callable, block)

    def check_DoUntilStmt(self, stmt, scope, in_loop, in_callable, block):
        self._walk_block(stmt.body, Scope(scope), True, in_callable, block)
        self.check_expr(stmt.cond, scope, in_loop, in_callable)

    def check_ExitStmt(self, stmt, scope, in_loop, in_callable, block):
        if not in_loop:
            raise CompileError(f"EXIT {stmt.loop} outside a loop", stmt.line)

    def check_ContinueStmt(self, stmt, scope, in_loop, in_callable, block):
        if not in_loop:
            raise CompileError(f"CONTINUE {stmt.loop} outside a loop",
                               stmt.line)

    def check_ReturnStmt(self, stmt, scope, in_loop, in_callable, block):
        if not in_callable:
            raise CompileError("RETURN outside a FUNCTION or SUB", stmt.line)
        if stmt.value is not None:
            self.check_expr(stmt.value, scope, in_loop, in_callable)

    def check_TryStmt(self, stmt, scope, in_loop, in_callable, block):
        self._walk_block(stmt.body, Scope(scope), in_loop, in_callable, block)
        for type_name, var, catch_body in stmt.catches:
            catch_scope = Scope(scope)
            if var:
                catch_scope.declare(var)
            self._walk_block(catch_body, catch_scope, in_loop, in_callable,
                             block)

    def check_FunctionDecl(self, stmt, scope, in_loop, in_callable, block):
        pass  # hoisted; body checked in run()

    check_SubDecl = check_FunctionDecl
    check_EventDecl = check_FunctionDecl
    check_AppEventDecl = check_FunctionDecl

    def check_ClassDecl(self, stmt, scope, in_loop, in_callable, block):
        pass  # members are checked by _check_class

    def check_ModuleDecl(self, stmt, scope, in_loop, in_callable, block):
        pass  # members are checked by _check_module

    def check_WControlStmt(self, stmt, scope, in_loop, in_callable, block):
        if stmt.ctype not in CONTROL_TYPES:
            raise CompileError(f"unknown control type '{stmt.ctype}'",
                               stmt.line)
        exprs = [stmt.x, stmt.y, stmt.w, stmt.h, stmt.parent, stmt.name]
        if stmt.owner is not None:
            exprs.append(stmt.owner)
        for expr in exprs:
            self.check_expr(expr, scope, in_loop, in_callable)

    def check_OpenFileStmt(self, stmt, scope, in_loop, in_callable, block):
        if not scope.declared(stmt.var):
            raise CompileError(f"file variable '{stmt.var}' is not declared",
                               stmt.line)
        self.check_expr(stmt.path, scope, in_loop, in_callable)
        self.check_expr(stmt.mode, scope, in_loop, in_callable)

    def check_CloseFileStmt(self, stmt, scope, in_loop, in_callable, block):
        if not scope.declared(stmt.var):
            raise CompileError(f"file variable '{stmt.var}' is not declared",
                               stmt.line)

    def check_WriteFileStmt(self, stmt, scope, in_loop, in_callable, block):
        self.check_CloseFileStmt(stmt, scope, in_loop, in_callable, block)
        self.check_expr(stmt.value, scope, in_loop, in_callable)

    def check_CommandStmt(self, stmt, scope, in_loop, in_callable, block):
        if "." in stmt.name:
            module_name = stmt.name.split(".")[0]
            if module_name not in GUI_MODULE_PREFIXES and module_name != "APP" \
                    and module_name.upper() not in self._module_upper:
                known = create_module_names()
                if module_name not in known:
                    raise CompileError(f"unknown module '{module_name}'",
                                       stmt.line)
        for arg in stmt.args:
            if isinstance(arg, ast.Arg):
                self.check_expr(arg.value, scope, in_loop, in_callable)
            else:
                self.check_expr(arg, scope, in_loop, in_callable)

    # expressions

    _COMPOSITE_EXPR = {"BinaryExpr", "UnaryExpr", "MethodCall",
                       "MemberExpr", "IndexExpr", "ListLit", "DictLit"}

    def check_expr(self, expr, scope, in_loop, in_callable):
        method = getattr(self, f"check_expr_{type(expr).__name__}", None)
        if method is not None:
            method(expr, scope, in_loop, in_callable)
            return
        if type(expr).__name__ in self._COMPOSITE_EXPR:
            for value in vars(expr).values():
                self._check_child_expr(value, scope, in_loop, in_callable)

    def _check_child_expr(self, value, scope, in_loop, in_callable):
        if isinstance(value, ast.Node):
            if type(value).__name__ in _EXPRESSION_NODES:
                self.check_expr(value, scope, in_loop, in_callable)
            else:
                self._walk_stmt(value, scope, in_loop, in_callable, scope)
        elif isinstance(value, (list, tuple)):
            for item in value:
                self._check_child_expr(item, scope, in_loop, in_callable)

    def check_expr_CallExpr(self, expr, scope, in_loop, in_callable):
        if expr.callee in self.functions:
            self._check_arity(self.functions[expr.callee], expr,
                              allow_keywords=True)
        elif expr.callee in self.subs:
            self._check_arity(self.subs[expr.callee], expr,
                              allow_keywords=True)
        elif expr.callee in GUI_FUNCTIONS or expr.callee in BUILTIN_NAMES:
            pass
        else:
            raise CompileError(f"unknown function '{expr.callee}'",
                               expr.line)
        for arg in expr.args:
            self.check_expr(arg.value, scope, in_loop, in_callable)

    def check_expr_MethodCall(self, expr, scope, in_loop, in_callable):
        if isinstance(expr.obj, ast.NameExpr):
            name = expr.obj.name
            upper = name.upper()
            declared = scope.declared(name)
            if not declared and upper not in create_module_names() and \
                    upper not in GUI_MODULE_PREFIXES and \
                    upper not in self._module_upper and \
                    upper not in self._class_upper and upper not in (
                        "FILEDIALOG", "COLORDIALOG", "FONTDIALOG"):
                raise CompileError(f"unknown module '{name}'", expr.line)
        self.check_expr(expr.obj, scope, in_loop, in_callable)
        for arg in expr.args:
            self.check_expr(arg.value, scope, in_loop, in_callable)

    def check_expr_NameExpr(self, expr, scope, in_loop, in_callable):
        name = expr.name
        if scope.declared(name):
            return
        upper = name.upper()
        if upper in SPECIAL_OBJECTS or upper in create_module_names() or \
                upper in GUI_MODULE_PREFIXES \
                or upper in self._module_upper \
                or upper in self._class_upper or upper in (
                    "FILEDIALOG", "COLORDIALOG", "FONTDIALOG", "PI", "E"):
            return
        raise CompileError(f"variable '{name}' is not declared", expr.line)

    def _check_arity(self, decl, expr, allow_keywords):
        positional = [a for a in expr.args if a.name is None]
        keywords = [a for a in expr.args if a.name is not None]
        if len(positional) > len(decl.params):
            raise CompileError(
                f"'{decl.name}' expects at most {len(decl.params)} "
                f"argument(s), got {len(positional)}", expr.line)
        param_names = {p.name for p in decl.params}
        for arg in keywords:
            if arg.name not in param_names:
                raise CompileError(
                    f"'{decl.name}' has no parameter '{arg.name}'",
                    expr.line)
        covered = len(positional) + len(keywords)
        required = [p for p in decl.params if p.default is None]
        if covered < len(required):
            raise CompileError(
                f"'{decl.name}' is missing {len(required) - covered} "
                f"required argument(s)", expr.line)


_module_names_cache = None


def create_module_names() -> set:
    global _module_names_cache
    if _module_names_cache is None:
        _module_names_cache = set(create_modules().keys())
    return _module_names_cache


def semantic_check(program: ast.Program) -> list[str]:
    return SemanticChecker(program).run()


# ---------------------------------------------------------------------------
# Dead-code elimination
# ---------------------------------------------------------------------------

def remove_dead_code(program: ast.Program) -> list[str]:
    """Drop FUNCTIONs/SUBs that are never referenced anywhere."""
    checker = SemanticChecker(program)
    checker._hoist(program.body)
    referenced = set()
    walker = SemanticChecker.__new__(SemanticChecker)
    walker._collect_calls(program.body, referenced)
    for decl in program.body:
        if isinstance(decl, (ast.EventDecl, ast.AppEventDecl)):
            walker._collect_calls(decl.body, referenced)
    removed = []
    kept = []
    for stmt in program.body:
        if isinstance(stmt, ast.FunctionDecl) and stmt.name not in referenced:
            removed.append(f"FUNCTION {stmt.name}")
            continue
        if isinstance(stmt, ast.SubDecl) and stmt.name not in referenced:
            removed.append(f"SUB {stmt.name}")
            continue
        kept.append(stmt)
    program.body = kept
    return removed


# ---------------------------------------------------------------------------
# Dependency analysis
# ---------------------------------------------------------------------------

def required_modules(program: ast.Program) -> list[str]:
    """Stdlib module names referenced anywhere in the program."""
    used: set[str] = set()
    known = create_module_names()

    def visit(value):
        if isinstance(value, ast.NameExpr):
            upper = value.name.upper()
            if upper in known:
                used.add(upper)
        elif isinstance(value, (ast.CallExpr, ast.MethodCall)):
            if isinstance(value, ast.MethodCall) and \
                    isinstance(value.obj, ast.NameExpr):
                upper = value.obj.name.upper()
                if upper in known and not getattr(value.obj, "_shadowed",
                                                  False):
                    used.add(upper)
        elif isinstance(value, ast.CommandStmt) and "." in value.name:
            used.add(value.name.split(".")[0])
        if isinstance(value, ast.Node):
            for field_value in vars(value).values():
                visit_value(field_value)
        elif isinstance(value, (list, tuple)):
            for item in value:
                visit_value(item)

    def visit_value(value):
        if isinstance(value, ast.Node) or isinstance(value, (list, tuple)):
            visit(value)

    visit(program.body)
    return sorted(used)


# ---------------------------------------------------------------------------
# AST serialization (the compiled artifact format)
# ---------------------------------------------------------------------------

def ast_to_dict(node):
    if isinstance(node, ast.Node):
        result = {"__node__": type(node).__name__}
        for key, value in vars(node).items():
            result[key] = _to_jsonable(value)
        return result
    raise TypeError(f"not a node: {node!r}")


def _to_jsonable(value):
    if isinstance(value, ast.Node):
        return ast_to_dict(value)
    if isinstance(value, tuple):
        return {"__tuple__": [_to_jsonable(item) for item in value]}
    if isinstance(value, list):
        return [_to_jsonable(item) for item in value]
    return value


def _iter_nodes():
    for name in dir(ast):
        obj = getattr(ast, name)
        if dataclasses.is_dataclass(obj) and isinstance(obj, type):
            yield obj


_NODE_CLASSES = {cls.__name__: cls for cls in _iter_nodes()}


def _to_jsonable_forward(value):  # pragma: no cover - naming helper only
    return _to_jsonable(value)


def ast_from_dict(data):
    if isinstance(data, dict):
        if "__node__" in data:
            cls = _NODE_CLASSES[data["__node__"]]
            fields = {f.name for f in dataclasses.fields(cls)}
            kwargs = {key: _from_jsonable(value) for key, value in
                      data.items() if key in fields}
            return cls(**kwargs)
        if "__tuple__" in data:
            return tuple(_from_jsonable(item) for item in data["__tuple__"])
        raise ValueError(f"bad serialized node: {list(data)}")
    if isinstance(data, list):
        return [ast_from_dict(item) for item in data]
    return data


def _from_jsonable(value):
    if isinstance(value, dict):
        return ast_from_dict(value)
    if isinstance(value, list):
        return [ast_from_dict(item) for item in value]
    return value


def serialize_program(program: ast.Program) -> str:
    return json.dumps(ast_to_dict(program))


def deserialize_program(text: str) -> ast.Program:
    return ast_from_dict(json.loads(text))


# ---------------------------------------------------------------------------
# Packaging: self-contained zipapp executable
# ---------------------------------------------------------------------------

MAIN_TEMPLATE = '''\
"""Self-contained ABasic application (generated by abasic --build)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from abasic.packaging import run_packaged

run_packaged(os.path.dirname(os.path.abspath(__file__)))
'''


def build_executable(source_path: str, output: str, mode: str = "release",
                     quiet: bool = False) -> dict:
    """Compile an ABasic program into a self-contained .pyz executable.

    release: dead code eliminated, only required stdlib modules active,
             program stored as a serialized AST (no parse step at startup).
    debug:   full AST, all stdlib modules, source embedded for inspection.
    """
    if mode not in ("debug", "release"):
        raise CompileError(f"unknown build mode '{mode}'")
    with open(source_path, "r", encoding="utf-8") as handle:
        source = handle.read()
    program = Parser(tokenize(source)).parse_program()
    warnings = semantic_check(program)
    for warning in warnings:
        print(f"warning: {warning}", file=sys.stderr)
    removed = []
    if mode == "release":
        removed = remove_dead_code(program)
        for name in removed:
            print(f"dead code removed: {name}", file=sys.stderr)
    modules = required_modules(program)

    staging = tempfile.mkdtemp(prefix="abasic-build-")
    try:
        package_dir = os.path.join(staging, "abasic")
        shutil.copytree(os.path.dirname(os.path.abspath(__file__)),
                        package_dir,
                        ignore=shutil.ignore_patterns("__pycache__",
                                                      "*.pyc"))
        os.remove(os.path.join(package_dir, "__main__.py"))
        with open(os.path.join(staging, "program.ast.json"), "w",
                  encoding="utf-8") as handle:
            handle.write(serialize_program(program))
        manifest = {"mode": mode, "modules": modules,
                    "program": os.path.basename(source_path)}
        if mode == "debug":
            with open(os.path.join(staging, "program.bas"), "w",
                      encoding="utf-8") as handle:
                handle.write(source)
        with open(os.path.join(staging, "manifest.json"), "w",
                  encoding="utf-8") as handle:
            json.dump(manifest, handle, indent=2)
        with open(os.path.join(staging, "__main__.py"), "w",
                  encoding="utf-8") as handle:
            handle.write(MAIN_TEMPLATE)
        _make_zipapp(staging, output)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    if not quiet:
        size = os.path.getsize(output)
        print(f"built {output} ({mode}, {size} bytes, "
              f"modules: {', '.join(modules) if modules else 'none'})")
    return {"output": output, "mode": mode, "modules": modules,
            "dead_code_removed": removed, "warnings": warnings}


def _make_zipapp(staging: str, output: str) -> None:
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for root, _dirs, files in os.walk(staging):
            for file_name in sorted(files):
                full = os.path.join(root, file_name)
                relative = os.path.relpath(full, staging)
                archive.write(full, relative)
    os.chmod(output, 0o755)
