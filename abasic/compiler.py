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

    def check_InputStmt(self, stmt, scope, in_loop, in_callable, block):
        if stmt.prompt is not None:
            self.check_expr(stmt.prompt, scope, in_loop, in_callable)
        if not stmt.targets:
            raise CompileError("INPUT needs at least one variable", stmt.line)
        for target in stmt.targets:
            if isinstance(target, ast.NameExpr):
                if not scope.declared(target.name):
                    raise CompileError(
                        f"variable '{target.name}' is not declared",
                        stmt.line)
            elif isinstance(target, ast.IndexExpr):
                self.check_expr(target, scope, in_loop, in_callable)
            else:
                raise CompileError("invalid INPUT target", stmt.line)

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
        exprs = [stmt.x, stmt.y, stmt.w, stmt.h, stmt.name, stmt.parent]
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
        elif expr.callee.upper() in GUI_FUNCTIONS \
                or expr.callee.upper() in BUILTIN_NAMES:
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


# ===========================================================================
#  JIT: translate the AST into a Python source file
# ===========================================================================
#
# `abasic --jit program.bas` compiles the program to `<name>.jit.py` and
# runs it. Control flow, functions, classes and modules become native
# Python constructs; value-level operations (builtins, member access,
# commands, GUI dispatch) delegate to abasic.jitruntime.Runtime, which
# reuses the tree-walking interpreter's exact semantics.

_JIT_PSEUDOS = {"ENV", "ARGS", "KWARGS", "ERR", "ERROR", "MOUSE", "EVENT",
                "APP", "CODE", "FILEDIALOG", "COLORDIALOG", "FONTDIALOG"}

_JIT_LOOP_KINDS = {"FOR": "FOR", "WHILE": "WHILE", "DO": "DO"}

_JIT_DEFAULTS = {"INTEGER": "0", "NUMBER": "0.0", "STRING": '""',
                 "BOOLEAN": "False", "BYTES": 'b""', "LIST": "RT.list([])",
                 "DICT": "RT.dict([])", "FILE": "None", "DB": "None",
                 "DATE": "None", "TIME": "None", "DATETIME": "None",
                 "OBJECT": "None"}

class _Jit:
    def __init__(self, program, source_path):
        self.program = program
        self.source_path = source_path
        self.out: list[str] = []
        self.nest = 0
        self.tmp = 0
        self.user_funcs: set[str] = set()
        self.user_modules: set[str] = set()
        self.user_classes: set[str] = set()
        self.global_types: dict[str, str] = {}
        self.global_consts: set[str] = set()
        self.local_types: dict[str, str] = {}
        self.current_return_type = None
        self.module_consts: set[str] = set()
        self.in_class = False
        for stmt in program.body:
            if isinstance(stmt, ast.VarDecl):
                for name in stmt.names:
                    self.global_types[name] = stmt.vtype
            elif isinstance(stmt, ast.ConstDecl):
                self.global_consts.add(stmt.name)
        self._collect_decls(program.body)

    def _collect_decls(self, body):
        for stmt in body:
            if isinstance(stmt, (ast.FunctionDecl, ast.SubDecl)):
                self.user_funcs.add(stmt.name)
            elif isinstance(stmt, ast.ModuleDecl):
                self.user_modules.add(stmt.name.upper())
            elif isinstance(stmt, ast.ClassDecl):
                self.user_classes.add(stmt.name.upper())

    # ----------------------------------------------------------- emission
    def line(self, text):
        self.out.append("    " * self.nest + text)

    def fresh(self, base):
        self.tmp += 1
        return f"_{base}{self.tmp}"

    def compile(self) -> str:
        program = self.program
        self.line("# Generated by `abasic --jit` from "
                  f"{os.path.basename(self.source_path)}.")
        self.line("# Editing this file is pointless; edit the .bas and "
                  "recompile.")
        self.line("import os")
        self.line("import sys")
        self.line("")
        self.line("import abasic")
        self.line("from abasic.errors import AbasicError, ExitProgram")
        self.line("from abasic.jitruntime import JObject, Runtime, "
                  "_Break, _Continue")
        self.line("")
        self.line("RT = Runtime(_SOURCE, _SCRIPT_PATH,")
        self.line("                  program_args=[_SCRIPT_PATH] "
                  "+ sys.argv[1:])")
        self.line("")
        seen_imports = set()
        for stmt in program.body:
            if isinstance(stmt, ast.ImportStmt):
                for dotted, alias in stmt.modules:
                    key = (dotted, alias)
                    if key in seen_imports:
                        continue
                    seen_imports.add(key)
                    if alias:
                        self.line(f"import {dotted} as {alias}")
                    else:
                        self.line(f"import {dotted}")
        for stmt in program.body:
            if isinstance(stmt, ast.ClassDecl):
                self.class_decl(stmt)
        for stmt in program.body:
            if isinstance(stmt, ast.ModuleDecl):
                self.module_decl(stmt)
        for stmt in program.body:
            if isinstance(stmt, (ast.FunctionDecl, ast.SubDecl)):
                self.function_decl(stmt)
        for stmt in program.body:
            if isinstance(stmt, ast.EventDecl):
                handler = self.fresh("evt")
                self.emit_body_block(handler, stmt.body)
                self.line(f"RT.on({stmt.target!r}, {stmt.event!r}, "
                          f"{handler})")
            elif isinstance(stmt, ast.AppEventDecl):
                handler = self.fresh("evt")
                self.emit_body_block(handler, stmt.body)
                self.line(f"RT.onapp({stmt.event!r}, {handler})")
        self.line("")
        self.line("def main():")
        self.nest += 1
        try:
            top_names = [name for stmt in program.body
                         if isinstance(stmt, (ast.VarDecl, ast.ConstDecl))
                         for name in (stmt.names if isinstance(
                             stmt, ast.VarDecl) else [stmt.name])]
            if top_names:
                self.line("global " + ", ".join(top_names))
            for stmt in program.body:
                if isinstance(stmt, ast.VarDecl):
                    for name in stmt.names:
                        self.line(f"{name} = "
                                  f"{_JIT_DEFAULTS.get(stmt.vtype, 'None')}")
            for stmt in program.body:
                if isinstance(stmt, (ast.FunctionDecl, ast.SubDecl,
                                     ast.ClassDecl, ast.ModuleDecl,
                                     ast.EventDecl, ast.AppEventDecl,
                                     ast.ImportStmt, ast.VarDecl)):
                    continue
                self.statement(stmt)
        finally:
            self.nest -= 1
        self.line("")
        self.line("if __name__ == '__main__':")
        self.nest += 1
        try:
            self.line("try:")
            self.nest += 1
            self.line("main()")
            self.nest -= 1
            self.line("except ExitProgram:")
            self.nest += 1
            self.line("RT.shutdown()")
            self.nest -= 1
            self.line("except AbasicError:")
            self.nest += 1
            self.line("RT.shutdown()")
            self.line("raise")
            self.nest -= 1
            self.line("RT.shutdown()")
        finally:
            self.nest -= 1
        return "\n".join(self.out) + "\n"

    def emit_body_block(self, name, body):
        self.line(f"def {name}(_scope=None):")
        self.nest += 1
        previous_locals = self.local_types
        try:
            self.local_types = self._body_locals(body)
            self.uses_globals = set()
            self._scan_body(body)
            if self.uses_globals:
                self.line("global " + ", ".join(sorted(self.uses_globals)))
            for var, vtype in self.local_types.items():
                if var in self.uses_globals:
                    continue
                self.line(f"{var} = {_JIT_DEFAULTS.get(vtype, 'None')}")
            if not body:
                self.line("pass")
            for stmt in body:
                self.statement(stmt)
        finally:
            self.local_types = previous_locals
            self.nest -= 1
        self.line("")

    # ------------------------------------------------------ declarations
    def function_decl(self, stmt):
        params = []
        for param in stmt.params:
            if param.default is not None:
                params.append(f"{param.name}={self.expr(param.default)}")
            else:
                params.append(param.name)
        self.line(f"def {stmt.name}({', '.join(params)}):")
        self.nest += 1
        previous_locals = self.local_types
        previous_return = self.current_return_type
        try:
            self.local_types = self._body_locals(stmt.body)
            self.current_return_type = getattr(stmt, "return_type", None)
            self.uses_globals = set()
            self._scan_body(stmt.body)
            self.uses_globals -= {p.name for p in stmt.params}
            if self.uses_globals:
                self.line("global " + ", ".join(
                    sorted(self.uses_globals)))
            for param in stmt.params:
                ptype = param.ptype
                if ptype is not None:
                    self.line(f"{param.name} = RT.cast({param.name}, "
                              f"{ptype!r}, {param.name!r}, {stmt.line})")
            for var, vtype in self.local_types.items():
                if var in self.uses_globals or \
                        any(p.name == var for p in stmt.params):
                    continue
                self.line(f"{var} = {_JIT_DEFAULTS.get(vtype, 'None')}")
            if not stmt.body:
                self.line("pass")
            for inner in stmt.body:
                self.statement(inner)
        finally:
            self.local_types = previous_locals
            self.current_return_type = previous_return
            self.nest -= 1
        self.line(f"RT.fn({stmt.name!r}, {stmt.name})")
        self.line("")

    def class_decl(self, stmt):
        chain = self._class_chain(stmt)
        fields: dict[str, str] = {}
        consts: list[tuple[str, object]] = []
        for decl in chain:
            for inner in decl.body:
                if isinstance(inner, ast.VarDecl):
                    for name in inner.names:
                        fields.setdefault(name, inner.vtype)
                elif isinstance(inner, ast.ConstDecl):
                    consts.append((inner.name, inner.value))
        base = (f"(_c_{stmt.extends.upper()},)" if stmt.extends
                else "(JObject,)")
        self.line(f"class _c_{stmt.name.upper()}{base}:")
        self.nest += 1
        try:
            for name, value in consts:
                self.line(f"{name} = {self.expr(value)}")
            self.line(f"def __init__(self, *args):")
            self.nest += 1
            try:
                self.line("self.setup("
                          f"{stmt.name!r}, {{")
                for name, vtype in fields.items():
                    self.line(f"    {name!r}: RT.dflt({vtype!r}),")
                self.line("})")
                self.line("RT.run_init(self, args)")
            finally:
                self.nest -= 1
            for inner in stmt.body:
                if isinstance(inner, (ast.SubDecl, ast.FunctionDecl)):
                    self.method_decl(inner)
        finally:
            self.nest -= 1
        self.line(f"RT.py_classes[{stmt.name.upper()!r}] = "
                  f"_c_{stmt.name.upper()}")
        self.line("")

    def method_decl(self, stmt):
        params = ["self"]
        for param in stmt.params:
            if param.default is not None:
                params.append(f"{param.name}={self.expr(param.default)}")
            else:
                params.append(param.name)
        self.line(f"def {stmt.name}({', '.join(params)}):")
        self.nest += 1
        previous_locals = self.local_types
        previous_return = self.current_return_type
        try:
            self.line("ME = self")
            self.local_types = self._body_locals(stmt.body)
            self.current_return_type = None
            self.uses_globals = set()
            self._scan_body(stmt.body)
            self.uses_globals -= {p.name for p in stmt.params}
            if self.uses_globals:
                self.line("global " + ", ".join(
                    sorted(self.uses_globals)))
            for var, vtype in self.local_types.items():
                if var in self.uses_globals or \
                        any(p.name == var for p in stmt.params):
                    continue
                self.line(f"{var} = {_JIT_DEFAULTS.get(vtype, 'None')}")
            if not stmt.body:
                self.line("pass")
            for inner in stmt.body:
                self.statement(inner)
        finally:
            self.local_types = previous_locals
            self.current_return_type = previous_return
            self.nest -= 1
        self.line("")

    def module_decl(self, stmt):
        self.line(f"class _Mc_{stmt.name}:")
        self.nest += 1
        try:
            has_body = False
            previous_consts = self.module_consts
            self.module_consts = {
                inner.name for inner in stmt.body
                if isinstance(inner, ast.ConstDecl)}
            for inner in stmt.body:
                if isinstance(inner, ast.ConstDecl):
                    has_body = True
                    self.line(f"{inner.name} = {self.expr(inner.value)}")
            for inner in stmt.body:
                if isinstance(inner, (ast.FunctionDecl, ast.SubDecl)):
                    has_body = True
                    params = ["self"]
                    for param in inner.params:
                        if param.default is not None:
                            params.append(
                                f"{param.name}={self.expr(param.default)}")
                        else:
                            params.append(param.name)
                    self.line(f"def {inner.name}({', '.join(params)}):")
                    self.nest += 1
                    previous_locals = self.local_types
                    previous_return = self.current_return_type
                    try:
                        self.local_types = self._body_locals(inner.body)
                        self.current_return_type = getattr(
                            inner, "return_type", None)
                        self.uses_globals = set()
                        self._scan_body(inner.body)
                        if self.uses_globals:
                            self.line("global " + ", ".join(
                                sorted(self.uses_globals)))
                        for var, vtype in self.local_types.items():
                            if var in self.uses_globals or \
                                    any(p.name == var
                                        for p in inner.params):
                                continue
                            self.line(
                                f"{var} = "
                                f"{_JIT_DEFAULTS.get(vtype, 'None')}")
                        if not inner.body:
                            self.line("pass")
                        for sub in inner.body:
                            self.statement(sub)
                    finally:
                        self.local_types = previous_locals
                        self.current_return_type = previous_return
                        self.nest -= 1
            if not has_body:
                self.line("pass")
            self.module_consts = previous_consts
        finally:
            self.nest -= 1
        self.line("")
        self.line(f"_m_{stmt.name.upper()} = _Mc_{stmt.name}()")
        self.line(f"_m_{stmt.name.upper()}.module_name = {stmt.name!r}")
        self.line(f"RT.mod({stmt.name!r}, _m_{stmt.name.upper()})")
        self.line("")

    # ------------------------------------------------------------ helpers
    def _module_member(self, module_upper: str, member: str) -> str:
        """The actual case of a module member (ABasic members are
        case-insensitive; the parser upper-cases command names)."""
        for stmt in self.program.body:
            if isinstance(stmt, ast.ModuleDecl) \
                    and stmt.name.upper() == module_upper:
                for inner in stmt.body:
                    if isinstance(inner, (ast.FunctionDecl, ast.SubDecl,
                                          ast.ConstDecl)) \
                            and inner.name.upper() == member.upper():
                        return inner.name
        return member

    def _class_chain(self, stmt):
        classes = {decl.name: decl for decl in self.program.body
                   if isinstance(decl, ast.ClassDecl)}
        chain = []
        current = stmt
        while current is not None:
            chain.append(current)
            base = current.extends
            current = classes.get(base) if base else None
        return list(reversed(chain))

    def _scan_body(self, body):
        """Collect names this function assigns that are global variables."""
        for stmt in body:
            self._scan_stmt(stmt)

    def _scan_stmt(self, stmt):
        if isinstance(stmt, ast.Assign):
            target = stmt.target
            if isinstance(target, ast.NameExpr) \
                    and target.name in self.global_types \
                    and target.name not in self._local_names_cache:
                self.uses_globals.add(target.name)
        elif isinstance(stmt, ast.ForStmt):
            if stmt.var in self.global_types \
                    and stmt.var not in self._local_names_cache:
                self.uses_globals.add(stmt.var)
            self._scan_body(stmt.body)
        elif isinstance(stmt, ast.WhileStmt):
            self._scan_body(stmt.body)
        elif isinstance(stmt, ast.DoUntilStmt):
            self._scan_body(stmt.body)
        elif isinstance(stmt, ast.IfStmt):
            for _cond, body in stmt.branches:
                self._scan_body(body)
            if stmt.else_body:
                self._scan_body(stmt.else_body)
        elif isinstance(stmt, ast.TryStmt):
            self._scan_body(stmt.body)
            for _type, _var, catch_body in stmt.catches:
                self._scan_body(catch_body)
            if stmt.finally_body:
                self._scan_body(stmt.finally_body)

    def _body_locals(self, body):
        """VarDecls declared anywhere in this body (not nested defs)."""
        locals_: dict[str, str] = {}
        self._local_names_cache = set()
        self._collect_locals(body, locals_)
        self._local_names_cache = set(locals_)
        return locals_

    def _collect_locals(self, body, locals_):
        for stmt in body:
            if isinstance(stmt, ast.VarDecl):
                for name in stmt.names:
                    locals_[name] = stmt.vtype
                    self._local_names_cache.add(name)
            elif isinstance(stmt, ast.ForStmt):
                self._collect_locals(stmt.body, locals_)
            elif isinstance(stmt, ast.WhileStmt):
                self._collect_locals(stmt.body, locals_)
            elif isinstance(stmt, ast.DoUntilStmt):
                self._collect_locals(stmt.body, locals_)
            elif isinstance(stmt, ast.IfStmt):
                for _cond, inner in stmt.branches:
                    self._collect_locals(inner, locals_)
                if stmt.else_body:
                    self._collect_locals(stmt.else_body, locals_)
            elif isinstance(stmt, ast.TryStmt):
                self._collect_locals(stmt.body, locals_)
                for _type, _var, catch_body in stmt.catches:
                    self._collect_locals(catch_body, locals_)
                if stmt.finally_body:
                    self._collect_locals(stmt.finally_body, locals_)

    # --------------------------------------------------------- statements
    def statement(self, stmt):
        if isinstance(stmt, ast.VarDecl):
            return
        if isinstance(stmt, ast.ConstDecl):
            self.line(f"{stmt.name} = {self.expr(stmt.value)}")
            return
        if isinstance(stmt, ast.ImportStmt):
            return
        if isinstance(stmt, ast.PrintStmt):
            args = ", ".join(self.expr(arg) for arg in stmt.args)
            self.line(f"RT.print([{args}], {stmt.line})")
            return
        if isinstance(stmt, ast.InputStmt):
            self.input_stmt(stmt)
            return
        if isinstance(stmt, ast.Assign):
            self.assign(stmt)
            return
        if isinstance(stmt, ast.ExprStmt):
            self.line(self.expr(stmt.expr))
            return
        if isinstance(stmt, ast.IfStmt):
            first = True
            for cond, body in stmt.branches:
                keyword = "if" if first else "elif"
                first = False
                self.line(f"{keyword} RT.truthy({self.expr(cond)}, "
                          f"{cond.line}):")
                self.nested_block(body)
            if stmt.else_body:
                self.line("else:")
                self.nested_block(stmt.else_body)
            return
        if isinstance(stmt, ast.WhileStmt):
            self.line(f"while RT.truthy({self.expr(stmt.cond)}, "
                      f"{stmt.cond.line}):")
            self.loop_block(stmt.body, "WHILE")
            return
        if isinstance(stmt, ast.DoUntilStmt):
            self.line("while True:")
            self.loop_block(stmt.body, "DO")
            self.line(f"    if RT.truthy({self.expr(stmt.cond)}, "
                      f"{stmt.cond.line}):")
            self.line("        break")
            return
        if isinstance(stmt, ast.ForStmt):
            self.for_stmt(stmt)
            return
        if isinstance(stmt, ast.ExitStmt):
            self.line(f"raise _Break({stmt.loop!r})")
            return
        if isinstance(stmt, ast.ContinueStmt):
            self.line(f"raise _Continue({stmt.loop!r})")
            return
        if isinstance(stmt, ast.ReturnStmt):
            if stmt.value is None:
                self.line("return None")
                return
            value = self.expr(stmt.value)
            if self.current_return_type:
                value = (f"RT.cast({value}, "
                         f"{self.current_return_type!r}, 'RETURN', "
                         f"{stmt.line})")
            self.line(f"return {value}")
            return
        if isinstance(stmt, ast.TryStmt):
            self.try_stmt(stmt)
            return
        if isinstance(stmt, ast.CommandStmt):
            self.command_stmt(stmt)
            return
        if isinstance(stmt, ast.OpenFileStmt):
            self.line(f"{stmt.var} = RT.openfile({self.expr(stmt.path)}, "
                      f"{self.expr(stmt.mode)}, {stmt.line})")
            return
        if isinstance(stmt, ast.CloseFileStmt):
            self.line(f"RT.closefile({stmt.var}, {stmt.line})")
            return
        if isinstance(stmt, ast.WriteFileStmt):
            self.line(f"RT.writefile({stmt.var}, {self.expr(stmt.value)}, "
                      f"{stmt.line})")
            return
        if isinstance(stmt, ast.WinStmt):
            self.line(f"RT.win({self.expr(stmt.name)}, "
                      f"{self.expr(stmt.width)}, {self.expr(stmt.height)}, "
                      f"{self.expr(stmt.title)}, {stmt.line})")
            return
        if isinstance(stmt, ast.WControlStmt):
            self.line(f"RT.wcontrol({stmt.ctype!r}, {self.expr(stmt.x)}, "
                      f"{self.expr(stmt.y)}, {self.expr(stmt.w)}, "
                      f"{self.expr(stmt.h)}, {self.expr(stmt.name)}, "
                      f"{self.expr(stmt.parent)}, {stmt.line})")
            return
        if isinstance(stmt, ast.WaitStmt):
            self.line("RT.wait()")
            return
        if isinstance(stmt, ast.EndStmt):
            self.line("RT.end()")
            return
        raise CompileError(f"JIT: unsupported statement "
                           f"{type(stmt).__name__}", stmt.line)

    def nested_block(self, body):
        self.nest += 1
        try:
            if not body:
                self.line("pass")
            for stmt in body:
                self.statement(stmt)
        finally:
            self.nest -= 1

    def loop_block(self, body, kind, advance=None):
        self.nest += 1
        try:
            if not body:
                self.line("pass")
            self.line("try:")
            self.nest += 1
            try:
                if not body:
                    self.line("pass")
                for stmt in body:
                    self.statement(stmt)
            finally:
                self.nest -= 1
            self.line(f"except _Break as _signal:")
            self.nest += 1
            try:
                self.line(f"if _signal.loop == {kind!r}:")
                self.nest += 1
                self.line("break")
                self.nest -= 1
                self.line("raise")
            finally:
                self.nest -= 1
            self.line("except _Continue as _signal:")
            self.nest += 1
            try:
                self.line(f"if _signal.loop != {kind!r}:")
                self.nest += 1
                self.line("raise")
                self.nest -= 1
                if advance is not None:
                    # fall through so the counter still advances
                    self.line("pass")
                else:
                    self.line("continue")
            finally:
                self.nest -= 1
            if advance is not None:
                self.line(f"{advance.split(' + ')[0]} = {advance}")
        finally:
            self.nest -= 1

    def for_stmt(self, stmt):
        start = self.fresh("start")
        stop = self.fresh("stop")
        step = self.fresh("step")
        counter = self.fresh("counter")
        self.line(f"{start} = {self.expr(stmt.start)}")
        self.line(f"{stop} = {self.expr(stmt.stop)}")
        if stmt.step is not None:
            self.line(f"{step} = {self.expr(stmt.step)}")
        else:
            self.line(f"{step} = 1")
        vtype = self.local_types.get(stmt.var) \
            or self.global_types.get(stmt.var) or "INTEGER"
        self.line(f"{counter} = RT.cast({start}, {vtype!r}, "
                  f"{stmt.var!r}, {stmt.line})")
        self.line(f"while ({step} > 0 and {counter} <= {stop}) or "
                  f"({step} < 0 and {counter} >= {stop}):")
        # the ABasic loop variable keeps its last body value after the
        # loop, so the hidden counter does the advancing
        self.nest += 1
        self.line(f"{stmt.var} = {counter}")
        self.nest -= 1
        self.loop_block(stmt.body, "FOR", advance=f"{counter} + {step}")

    def try_stmt(self, stmt):
        self.line("try:")
        self.nested_block(stmt.body)
        self.line("except AbasicError as _error:")
        self.nest += 1
        try:
            self.line("RT.last_error(_error)")
            first = True
            has_catchall = False
            for type_name, var, catch_body in stmt.catches:
                if type_name == "Exception":
                    has_catchall = True
                keyword = "if" if first else "elif"
                first = False
                self.line(f"{keyword} RT.matches(_error, "
                          f"{type_name!r}):")
                self.nest += 1
                try:
                    if var:
                        self.line(f"{var} = RT.exc_message(_error)")
                    if not catch_body:
                        self.line("pass")
                    for inner in catch_body:
                        self.statement(inner)
                finally:
                    self.nest -= 1
            if not first:
                self.line("else:")
                self.nest += 1
                self.line("raise")
                self.nest -= 1
            elif not has_catchall:
                self.line("raise")
        finally:
            self.nest -= 1
        if stmt.finally_body is not None:
            self.line("finally:")
            self.nested_block(stmt.finally_body)

    def input_stmt(self, stmt):
        prompt = self.expr(stmt.prompt) if stmt.prompt is not None \
            else "None"
        types = [self._input_target_type(t) for t in stmt.targets]
        values = self.fresh("iv")
        self.line(f"{values} = RT.input_raw({prompt}, {stmt.question!r}, "
                  f"{types!r}, {stmt.line})")
        for index, target in enumerate(stmt.targets):
            if isinstance(target, ast.NameExpr):
                self.line(f"{self.name(target)} = {values}[{index}]")
            else:
                obj = self.fresh("ivobj")
                idx = self.fresh("ividx")
                self.line(f"{obj} = {self.expr(target.obj)}")
                self.line(f"{idx} = {self.expr(target.index)}")
                self.line(f"RT.aset({obj}, {idx}, {values}[{index}], "
                          f"{stmt.line})")

    def _input_target_type(self, target):
        if isinstance(target, ast.NameExpr):
            return (self.local_types.get(target.name)
                    or self.global_types.get(target.name))
        return None

    def command_stmt(self, stmt):
        args = ", ".join(self.expr(arg) for arg in stmt.args)
        if "." in stmt.name:
            module, _, rest = stmt.name.partition(".")
            if module in self.user_modules:
                self.line(f"RT.modcmd({module!r}, {rest!r}, {stmt.line})")
                return
        if stmt.name in self.user_funcs:
            if args:
                self.line(f"RT.callsub({stmt.name!r}, [{args}], "
                          f"{stmt.line})")
            else:
                self.line(f"RT.callsub({stmt.name!r}, [], {stmt.line})")
            return
        self.line(f"RT.cmd({stmt.name!r}, [{args}], {stmt.line})")

    def assign(self, stmt):
        target = stmt.target
        if isinstance(target, ast.NameExpr):
            name = target.name
            if name in self.global_consts:
                self.line(f"RT.const_assign({name!r}, "
                          f"{self.expr(stmt.value)}, {stmt.line})")
                return
            vtype = self.local_types.get(name) \
                or self.global_types.get(name)
            value = self.expr(stmt.value)
            if vtype is not None and vtype not in ("FILE", "DB",
                                                   "OBJECT", "DATE",
                                                   "TIME", "DATETIME"):
                value = (f"RT.cast({value}, {vtype!r}, {name!r}, "
                         f"{stmt.line})")
            self.line(f"{name} = {value}")
            return
        if isinstance(target, ast.IndexExpr):
            self.line(f"RT.aset({self.expr(target.obj)}, "
                      f"{self.expr(target.index)}, "
                      f"{self.expr(stmt.value)}, {stmt.line})")
            return
        if isinstance(target, ast.MemberExpr):
            if isinstance(target.obj, ast.NameExpr) \
                    and target.obj.name.upper() == "EVENT":
                self.line(f"RT.event_cancel({self.expr(stmt.value)}, "
                          f"{stmt.line})")
                return
            self.line(f"RT.mset({self.expr(target.obj)}, "
                      f"{target.name!r}, {self.expr(stmt.value)})")
            return
        raise CompileError("invalid assignment target", stmt.line)

    # -------------------------------------------------------- expressions
    def expr(self, node) -> str:
        if isinstance(node, ast.IntLit):
            return repr(node.value)
        if isinstance(node, ast.NumLit):
            return repr(node.value)
        if isinstance(node, ast.StrLit):
            return repr(node.value)
        if isinstance(node, ast.BoolLit):
            return "True" if node.value else "False"
        if isinstance(node, ast.NullLit):
            return "None"
        if isinstance(node, ast.ListLit):
            items = ", ".join(self.expr(item) for item in node.items)
            return f"RT.list([{items}], {node.line})"
        if isinstance(node, ast.DictLit):
            pairs = ", ".join(
                f"({self.expr(key)}, {self.expr(value)})"
                for key, value in zip(node.keys, node.values))
            return f"RT.dict([{pairs}], {node.line})"
        if isinstance(node, ast.InterpString):
            parts = []
            for kind, value in node.parts:
                if kind == "text":
                    parts.append(repr(value))
                else:
                    parts.append(self.expr(value))
            return f"RT.interp_str([{', '.join(parts)}], {node.line})"
        if isinstance(node, ast.NameExpr):
            return self.name(node)
        if isinstance(node, ast.UnaryExpr):
            if node.op == "NOT":
                return (f"RT.not_({self.expr(node.operand)}, "
                        f"{node.line})")
            return f"(-{self.expr(node.operand)})"
        if isinstance(node, ast.BinaryExpr):
            if node.op in ("AND", "OR"):
                connector = "and" if node.op == "AND" else "or"
                return (f"(RT.truthy({self.expr(node.left)}, "
                        f"{node.line}) {connector} RT.truthy("
                        f"{self.expr(node.right)}, {node.line}))")
            return (f"RT.binop({node.op!r}, {self.expr(node.left)}, "
                    f"{self.expr(node.right)}, {node.line})")
        if isinstance(node, ast.CallExpr):
            args = []
            for arg in node.args:
                if arg.name is not None:
                    args.append(f"{arg.name}={self.expr(arg.value)}")
                else:
                    args.append(self.expr(arg.value))
            callee = node.callee
            if callee in self.user_funcs:
                return f"{callee}({', '.join(args)})"
            return (f"RT.func({callee!r}, [{', '.join(args)}], "
                    f"{node.line})")
        if isinstance(node, ast.NewExpr):
            args = ", ".join(self.expr(arg.value) if arg.name is None
                             else f"{arg.name}={self.expr(arg.value)}"
                             for arg in node.args)
            return (f"RT.anew(RT.py_class({node.class_name.upper()!r}), "
                    f"[{args}], {node.line})")
        if isinstance(node, ast.MemberExpr):
            return self.member(node)
        if isinstance(node, ast.MethodCall):
            return self.method_call(node)
        if isinstance(node, ast.IndexExpr):
            obj = self.index_target(node.obj)
            if obj is not None:
                return f"RT.argat({obj!r}, {self.expr(node.index)}, " \
                       f"{node.line})"
            return (f"RT.aget({self.expr(node.obj)}, "
                    f"{self.expr(node.index)}, {node.line})")
        raise CompileError(f"JIT: unsupported expression "
                           f"{type(node).__name__}", node.line)

    def name(self, node) -> str:
        name = node.name
        upper = name.upper()
        if self.in_class and name == "ME":
            return "ME"
        if name in self.local_types or name in self.global_types \
                or name in self.global_consts:
            return name
        if name in self.module_consts:
            return f"self.{name}"
        if upper in self.user_modules:
            return f"_m_{upper}"
        if upper in self.user_classes:
            return f"_c_{upper}"
        if upper in ("PI", "E"):
            return f"RT.const({upper!r})"
        if upper in _JIT_PSEUDOS \
                or upper in ("TIME", "DATE", "FILE", "DIR", "JSON",
                             "CSV", "URL", "REGEX", "LOG", "PROCESS",
                             "ZIP", "CONFIG", "CLIPBOARD", "JOBS", "TASK",
                             "WSOCKET", "PASSWORD", "PRINT", "DB", "HTTP",
                             "MATH", "STRING", "TIMER"):
            return f"RT.pseudo({upper!r})"
        return name

    def index_target(self, obj):
        if isinstance(obj, ast.NameExpr):
            upper = obj.name.upper()
            if upper in ("ARGS", "KWARGS") \
                    and obj.name not in self.local_types \
                    and obj.name not in self.global_types:
                return upper
        return None

    def member(self, node) -> str:
        obj = node.obj
        if isinstance(obj, ast.NameExpr):
            name = obj.name
            upper = name.upper()
            if self.in_class and name == "ME":
                return f"RT.mprop(ME, {node.name!r}, {node.line})"
            if name in self.local_types or name in self.global_types:
                return (f"RT.mprop({name}, {node.name!r}, {node.line})")
            if upper in self.user_modules:
                return (f"RT.modprop(_m_{upper}, {node.name!r}, "
                        f"line={node.line})")
            if upper in self.user_classes:
                return f"_c_{upper}.{node.name}"
            if upper in _JIT_PSEUDOS or upper in _JIT_MODULE_NAMES \
                    or upper in GUI_MODULE_PREFIXES:
                return (f"RT.mprop(RT.pseudo({upper!r}), {node.name!r}, "
                        f"{node.line})")
            return (f"RT.mprop({self.expr(obj)}, {node.name!r}, "
                    f"{node.line})")
        return f"RT.mprop({self.expr(obj)}, {node.name!r}, {node.line})"

    def method_call(self, node) -> str:
        obj = node.obj
        args = []
        for arg in node.args:
            if arg.name is not None:
                args.append(f"{arg.name}={self.expr(arg.value)}")
            else:
                args.append(self.expr(arg.value))
        joined = ", ".join(args)
        if isinstance(obj, ast.NameExpr):
            name = obj.name
            upper = name.upper()
            if upper in self.user_modules:
                return (f"RT.modcall(_m_{upper}, {node.name!r}, "
                        f"[{joined}], {node.line})")
            if upper in self.user_classes:
                return f"_c_{upper}.{node.name}({joined})"
            if upper in _JIT_PSEUDOS or upper in _JIT_MODULE_NAMES \
                    or upper in GUI_MODULE_PREFIXES:
                return (f"RT.mcall(RT.pseudo({upper!r}), {node.name!r}, "
                        f"[{joined}], {node.line})")
            return (f"RT.mcall({self.expr(obj)}, {node.name!r}, "
                    f"[{joined}], {node.line})")
        return (f"RT.mcall({self.expr(obj)}, {node.name!r}, [{joined}], "
                f"{node.line})")


_JIT_MODULE_NAMES = {
    "ENV", "ARGS", "KWARGS", "FILE", "DIR", "DATE", "TIME", "TIMER",
    "MATH", "STRING", "JSON", "CSV", "URL", "DB", "HTTP", "REGEX",
    "LOG", "PROCESS", "ZIP", "CONFIG", "CLIPBOARD", "JOBS", "TASK",
    "WSOCKET", "PASSWORD", "PRINT",
}


def compile_to_python(program, source_path: str, out_path: str) -> str:
    """Translate a parsed ABasic program into a runnable Python file."""
    with open(source_path, "r", encoding="utf-8") as handle:
        source = handle.read()
    emitter = _Jit(program, source_path)
    emitter.local_types = {}
    code = emitter.compile()
    package_parent = os.path.dirname(
        os.path.dirname(os.path.abspath(__file__)))
    header = (
        "import sys\n\n"
        f"_SOURCE = {source!r}\n"
        f"_SCRIPT_PATH = {os.path.abspath(source_path)!r}\n"
        f"if {package_parent!r} not in sys.path:\n"
        f"    sys.path.insert(0, {package_parent!r})\n\n")
    with open(out_path, "w", encoding="utf-8") as handle:
        handle.write(header + code)
    return out_path
