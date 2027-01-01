"""Tree-walking interpreter for ABasic.

Execution model:
- Declarations are hoisted (functions, subs, event handlers).
- Top-level statements run top to bottom.
- Scopes: function/sub bodies get a local scope; event handlers run in a
  child scope of the globals.
- Static typing is enforced on assignment, parameter binding and RETURN.
- Control flow (BREAK-like exits, continue, return) uses private signals.
"""

from __future__ import annotations

import os
import sys

import time as _time

from . import ast_nodes as ast
from .builtins import BUILTIN_CONSTANTS, call_builtin
from .errors import (AbasicError, CompileError, ExitProgram,
                     RuntimeAbasicError)
from .gui.backend import _NOT_HANDLED
from .lexer import tokenize
from .parser import Parser
from .stdlib import ArgsModule, create_modules
from .values import (AbasicDatabase, AbasicDict, AbasicFile, AbasicInstance,
                     AbasicList, AbasicObject, PyObjectValue, abasic_repr,
                     default_value, type_check, typeof)

GUI_MENU_COMMANDS = {
    "CREATEMENU", "ADDMENU", "ADDMENUITEM", "ADDMENUCHECK",
    "ADDMENUSEPARATOR", "SETMENU", "SETMENULABEL", "SETMENUCHECKED",
    "INSERTMENUITEM", "REMOVEMENUITEM",
}

GUI_WINDOW_COMMANDS = {
    "SETWINCAPTION", "SETWINSIZE", "SETWINPOSITION", "SHOWWIN", "HIDEWIN",
    "MAXIMIZEWIN", "MINIMIZEWIN", "RESTOREWIN", "CENTERWIN", "CLOSEWIN",
    "SETWINRESIZABLE", "SETWINONTOP", "SETWINICON",
    "SETWINMINIMIZE", "SETWINMAXIMIZE",
    "SETWINMINSIZE", "SETWINAUTORESIZE", "SETWINMODAL", "SETWINDROP",
}

GUI_CONTROL_COMMANDS = {
    "SETTEXT", "CLEARTEXT", "APPENDTEXT", "SHOWCONTROL", "HIDECONTROL",
    "ENABLECONTROL", "DISABLECONTROL", "SETCONTROLXY", "SETCONTROLSIZE",
    "SETFOCUS", "DESTROYCONTROL", "SETCONTROLPROP", "SETDOCK", "SETANCHOR",
    "SETCONTEXTMENU", "SETTOOLTIP", "HOTKEY",
}

GUI_MODULE_PREFIXES = {
    "CODE", "LISTVIEW", "TREE", "TAB", "STATUS", "TOOLBAR", "TIMER",
    "THEME", "LAYOUT", "MOUSE", "LISTBOX", "COMBO", "CANVAS", "MENU",
    "BROWSER", "FOCUS", "TOAST", "TRAY", "PROGRESS", "RICH", "WIZARD",
}

GUI_FUNCTIONS = {
    "GETTEXT", "GETCONTROLVISIBLE", "GETCONTROLENABLED",
    "GETCONTROLWIDTH", "GETCONTROLHEIGHT", "GETCONTROLPROP",
    "GETWINWIDTH", "GETWINHEIGHT", "GETWINCAPTION", "GETWINVISIBLE",
    "CONFIRM", "INPUTBOX", "KEYDOWN", "ASK", "TASKDIALOG", "AWAIT",
}

GUI_DIALOG_MODULES = {"FILEDIALOG", "COLORDIALOG", "FONTDIALOG"}

DRAWING_COMMANDS = {"PSET", "LINE", "RECT", "CIRCLE", "ELLIPSE", "FILLCOLOR",
                    "LOADIMAGE", "SHOWIMAGE", "SAVEBITMAP"}

APP_PROPERTIES = {"TITLE", "VERSION", "SETICON", "EXIT"}


class BreakSignal(Exception):
    def __init__(self, loop: str):
        super().__init__(loop)
        self.loop = loop


class ContinueSignal(Exception):
    def __init__(self, loop: str):
        super().__init__(loop)
        self.loop = loop


class ReturnSignal(Exception):
    def __init__(self, value):
        super().__init__()
        self.value = value


# Sentinel for "key absent" lookups that must distinguish a stored NULL.
_MISSING = object()


class Scope:
    __slots__ = ("vars", "types", "parent")

    def __init__(self, parent=None):
        self.vars: dict[str, object] = {}
        self.types: dict[str, str] = {}
        self.parent = parent

    def lookup_type(self, name):
        scope = self
        while scope is not None:
            if name in scope.types:
                return scope.types[name]
            scope = scope.parent
        return None

    def declared(self, name):
        scope = self
        while scope is not None:
            if name in scope.types:
                return scope
            scope = scope.parent
        return None


class EventObject(AbasicObject):
    def __init__(self, interp):
        self.interp = interp

    def abasic_type(self):
        return "EVENT"

    def member(self, name, line=None):
        event = self.interp.current_event
        if event is None:
            return None
        return event.get(name.upper())


class ErrObject(AbasicObject):
    """ERR: introspection of the exception a CATCH block is handling."""

    def __init__(self, interp):
        self.interp = interp

    def abasic_type(self):
        return "ERR"

    def member(self, name, line=None):
        error = self.interp.last_error
        if name == "TYPE":
            return getattr(error, "kind", "CompileError") \
                if error is not None else None
        if name == "MESSAGE":
            return error.message if error is not None else None
        if name == "LINE":
            return (error.line if error is not None
                    and error.line is not None else 0)
        if name == "COL":
            return (error.col if error is not None
                    and error.col is not None else 0)
        if name in ("STACK", "TRACE"):
            return AbasicList(list(error.stack or [])) \
                if error is not None else AbasicList([])
        return super().member(name, line)


class MouseObject(AbasicObject):
    def __init__(self, manager):
        self.manager = manager

    def abasic_type(self):
        return "MOUSE"

    def member(self, name, line=None):
        if name == "X":
            return self.manager.mouse_x()
        if name == "Y":
            return self.manager.mouse_y()
        if name == "LEFT":
            return self.manager.mouse_left()
        if name == "RIGHT":
            return self.manager.mouse_right()
        return super().member(name, line)


class Interpreter:
    def __init__(self, program: ast.Program, script_path: str | None = None,
                 out=None, program_args: list[str] | None = None,
                 stdin=None):
        self.program = program
        self.script_path = script_path
        self.out = out if out is not None else sys.stdout
        self.stdin = stdin
        self.globals: dict[str, object] = {}
        self.global_scope = Scope()
        self._eval_cache: dict = {}
        self._exec_cache: dict = {}
        self._method_cache: dict = {}
        self._chain_cache: dict = {}
        self.constants: set[str] = set()
        self.functions: dict[str, ast.FunctionDecl] = {}
        self.subs: dict[str, ast.SubDecl] = {}
        self.event_decls: dict[tuple[str, str], ast.EventDecl] = {}
        self.app_decls: dict[str, list[ast.AppEventDecl]] = {}
        self.modules = create_modules()
        self.args_module = self.modules["ARGS"]
        self.args_module.program_args = program_args or []
        self.kwargs_module = self.modules["KWARGS"]
        self.kwargs_module.program_args = (program_args or [])[1:] \
            if program_args else []
        self.classes: dict[str, ast.ClassDecl] = {}
        self.module_decls: dict[str, dict] = {}
        self.thread_targets: dict[str, object] = {}
        self.last_error: RuntimeAbasicError | None = None
        jobs_module = self.modules.get("JOBS")
        if jobs_module is not None:
            jobs_module.interp = self
        for wired in ("TASK", "WSOCKET", "HTTP"):
            module = self.modules.get(wired)
            if module is not None:
                module.interp = self
        self.gui = None
        self.call_stack: list[str] = []
        self.current_event: dict | None = None
        self.app_title: str | None = None
        self.app_icon: str | None = None
        self.app_version = "0.4.0"

    # ------------------------------------------------------------------ setup

    def hoist(self, body):
        if getattr(self, "_hoisted_body", None) is body:
            return
        self._hoisted_body = body
        for stmt in body:
            if isinstance(stmt, ast.FunctionDecl):
                if stmt.name in self.functions or stmt.name in self.subs:
                    raise CompileError(f"'{stmt.name}' is defined twice",
                                       stmt.line)
                self.functions[stmt.name] = stmt
            elif isinstance(stmt, ast.SubDecl):
                if stmt.name in self.functions or stmt.name in self.subs:
                    raise CompileError(f"'{stmt.name}' is defined twice",
                                       stmt.line)
                self.subs[stmt.name] = stmt
            elif isinstance(stmt, ast.EventDecl):
                self.event_decls[(stmt.target, stmt.event)] = stmt
            elif isinstance(stmt, ast.AppEventDecl):
                self.app_decls.setdefault(stmt.event, []).append(stmt)
            elif isinstance(stmt, ast.ClassDecl):
                if stmt.name in self.classes:
                    raise CompileError(f"class '{stmt.name}' is defined "
                                       "twice", stmt.line)
                base = stmt.extends
                if base is not None and base not in self.classes:
                    raise CompileError(
                        f"class '{stmt.name}' extends unknown class "
                        f"'{base}'", stmt.line)
                self.classes[stmt.name] = stmt
            elif isinstance(stmt, ast.ModuleDecl):
                if stmt.name in self.module_decls:
                    raise CompileError(f"module '{stmt.name}' is defined "
                                       "twice", stmt.line)
                self._hoist_module(stmt)

    def run(self):
        self.hoist(self.program.body)
        self.call_stack = []
        try:
            self.exec_block(self.program.body, self.global_scope)
        except ReturnSignal:
            raise CompileError("RETURN outside a FUNCTION or SUB") from None
        except (BreakSignal, ContinueSignal) as signal:
            kind = "EXIT" if isinstance(signal, BreakSignal) else "CONTINUE"
            raise CompileError(f"{kind} {signal.loop} outside a loop") \
                from None
        except ExitProgram:
            pass
        except AbasicError as exc:
            if exc.stack is None and self.call_stack:
                exc.stack = list(self.call_stack)
            raise
        finally:
            self.shutdown_gui()

    def shutdown_gui(self):
        if self.gui is not None:
            self.gui.shutdown()
            self.gui = None

    def ensure_gui(self, line=None):
        if self.gui is None:
            from .gui.backend import GuiManager, set_gui_manager
            self.gui = GuiManager(self)
            set_gui_manager(self.gui)
        return self.gui

    # ------------------------------------------------------------- statements

    def exec_block(self, body, scope: Scope):
        for stmt in body:
            self.exec_stmt(stmt, scope)

    def exec_stmt(self, stmt, scope: Scope):
        handler = self._exec_cache.get(type(stmt))
        if handler is None:
            handler = getattr(self, f"exec_{type(stmt).__name__}")
            self._exec_cache[type(stmt)] = handler
        handler(stmt, scope)

    def exec_VarDecl(self, stmt, scope):
        for name in stmt.names:
            if scope.declared(name) is not None or name in self.constants:
                raise CompileError(f"variable '{name}' is already declared",
                                   stmt.line)
            scope.vars[name] = default_value(stmt.vtype)
            scope.types[name] = stmt.vtype

    def exec_ConstDecl(self, stmt, scope):
        if stmt.name in scope.vars or stmt.name in self.constants:
            raise CompileError(f"constant '{stmt.name}' is already declared",
                               stmt.line)
        self.constants.add(stmt.name)
        self.globals[stmt.name] = self.eval(stmt.value, scope)

    def exec_ImportStmt(self, stmt, scope):
        import importlib
        from .values import PyObjectValue, TYPE_MODULE
        for dotted, alias in stmt.modules:
            name = alias or dotted.rsplit(".", 1)[-1]
            if scope.declared(name) is not None or name in self.constants:
                raise CompileError(f"'{name}' is already declared", stmt.line)
            try:
                module = importlib.import_module(dotted)
            except ImportError as exc:
                raise RuntimeAbasicError(
                    "ImportException",
                    f"cannot import module '{dotted}': {exc}", stmt.line) \
                    from None
            value = PyObjectValue(module)
            scope.vars[name] = value
            scope.types[name] = TYPE_MODULE
            if scope is self.global_scope:
                self.constants.add(name)

    def exec_Assign(self, stmt, scope):
        value = self.eval(stmt.value, scope)
        self.assign(stmt.target, value, scope, stmt.line)

    def assign(self, target, value, scope, line):
        if isinstance(target, ast.NameExpr):
            name = target.name
            is_const = name in self.constants
            s = scope
            owner = None
            while s is not None:
                if name in s.types:
                    owner = s
                    break
                s = s.parent
            if is_const and owner is None:
                raise CompileError(
                    f"constant '{name}' cannot be reassigned", line)
            if owner is None:
                raise CompileError(
                    f"variable '{name}' is not declared", line)
            if is_const and owner is self.global_scope:
                raise CompileError(
                    f"constant '{name}' cannot be reassigned", line)
            declared_type = owner.types[name]
            value = type_check(value, declared_type, name, line)
            if declared_type == "NUMBER" and isinstance(value, int) \
                    and not isinstance(value, bool):
                value = float(value)
            owner.vars[name] = value
            return
        if isinstance(target, ast.IndexExpr):
            container = self.eval(target.obj, scope)
            index = self.eval(target.index, scope)
            self.store_index(container, index, value, line)
            return
        if isinstance(target, ast.MemberExpr):
            obj_node = target.obj
            if isinstance(obj_node, ast.NameExpr) and obj_node.name == "EVENT":
                if self.current_event is None:
                    raise RuntimeAbasicError(
                        "GuiException", "EVENT is only valid in a handler",
                        line)
                if target.name.upper() != "CANCEL":
                    raise RuntimeAbasicError(
                        "GuiException", "only EVENT.CANCEL is assignable",
                        line)
                self.current_event["CANCEL"] = bool(value)
                return
            owner_obj = self.eval(obj_node, scope)
            if isinstance(owner_obj, AbasicInstance):
                owner_obj.fields[target.name] = value
                return
            if isinstance(owner_obj, AbasicObject) and \
                    not isinstance(owner_obj, (AbasicList, AbasicDict)):
                raise CompileError("cannot assign to this expression", line)
            if isinstance(obj_node, ast.NameExpr) and \
                    obj_node.name.upper() in self.module_decls:
                raise CompileError(
                    f"constant '{obj_node.name}.{target.name}' cannot be "
                    "reassigned", line)
            raise CompileError("cannot assign to this expression", line)
        raise CompileError("invalid assignment target", line)

    def store_index(self, container, index, value, line):
        if isinstance(container, AbasicList):
            if isinstance(index, bool) or not isinstance(index, int):
                raise RuntimeAbasicError(
                    "TypeException", "list index must be an INTEGER", line)
            if not (0 <= index < len(container.items)):
                raise RuntimeAbasicError(
                    "IndexException", f"list index {index} out of range",
                    line)
            container.items[index] = value
            return
        if isinstance(container, AbasicDict):
            if not isinstance(index, str):
                raise RuntimeAbasicError(
                    "TypeException", "dictionary index must be a STRING",
                    line)
            container.data[index] = value
            return
        raise RuntimeAbasicError(
            "TypeException",
            f"{typeof(container)} does not support index assignment", line)

    def exec_ExprStmt(self, stmt, scope):
        self.eval(stmt.expr, scope)

    def exec_PrintStmt(self, stmt, scope):
        parts = [abasic_repr(self.eval(arg, scope)) for arg in stmt.args]
        print(" ".join(parts), file=self.out)

    def exec_InputStmt(self, stmt, scope):
        prompt_text = ""
        if stmt.prompt is not None:
            prompt_text = self.eval(stmt.prompt, scope)
            if not isinstance(prompt_text, str):
                prompt_text = abasic_repr(prompt_text)
        types = [self._input_target_type(target, scope, stmt.line)
                 for target in stmt.targets]
        values = self._input_read(prompt_text, stmt.question, types,
                                  stmt.line)
        for target, value in zip(stmt.targets, values):
            self.assign(target, value, scope, stmt.line)

    def _input_target_type(self, target, scope, line):
        if isinstance(target, ast.NameExpr):
            owner = scope.declared(target.name)
            if owner is None:
                raise CompileError(
                    f"variable '{target.name}' is not declared", line)
            return owner.types[target.name]
        return None

    def _input_read(self, prompt_text, question, types, line):
        from .values import TYPE_INTEGER, TYPE_NUMBER, TYPE_STRING
        readable = (TYPE_STRING, TYPE_INTEGER, TYPE_NUMBER, "BOOLEAN")
        for vtype in types:
            if vtype is not None and vtype not in readable:
                raise RuntimeAbasicError(
                    "ArgumentException",
                    f"INPUT cannot read a value of type {vtype}", line)
        if prompt_text:
            text = prompt_text + ("? " if question else "")
        else:
            text = "? "
        while True:
            if text:
                self.out.write(text)
                self.out.flush()
            raw = self._read_line()
            if raw is None:
                raise RuntimeAbasicError(
                    "IOException", "INPUT: no more input", line)
            if len(types) == 1:
                parts = [raw]
            else:
                parts = [part.strip() for part in raw.split(",")]
            if len(parts) != len(types):
                self.out.write("? Redo from start\n")
                continue
            try:
                return [self._input_convert(part, vtype, line)
                        for part, vtype in zip(parts, types)]
            except RuntimeAbasicError:
                self.out.write("? Redo from start\n")
                continue

    def _read_line(self):
        stream = self.stdin if self.stdin is not None else sys.stdin
        raw = stream.readline()
        if raw == "":
            return None
        return raw.rstrip("\r\n")

    def _sleep_until_keypress(self, line):
        """Bare SLEEP: wait for a keypress, as in QBasic.

        Waits only when a keyboard is attached; with redirected or
        piped input no key can arrive, so it returns at once.
        """
        if self.stdin is not None:
            return
        try:
            if not sys.stdin.isatty():
                return
        except Exception:
            return
        from . import console
        while True:
            if console.inkey():
                return
            _time.sleep(0.01)

    def _input_convert(self, text, vtype, line):
        if vtype is None or vtype == "STRING":
            return text
        stripped = text.strip()
        if vtype == "INTEGER":
            try:
                return int(stripped)
            except ValueError:
                number = _try_number(stripped)
                if number is not None and float(number).is_integer():
                    return int(number)
                raise RuntimeAbasicError(
                    "TypeException",
                    f"INPUT: '{text}' is not a valid INTEGER", line) from None
        if vtype == "NUMBER":
            number = _try_number(stripped)
            if number is not None:
                return float(number)
            raise RuntimeAbasicError(
                "TypeException",
                f"INPUT: '{text}' is not a valid NUMBER", line) from None
        lowered = stripped.upper()
        if lowered in ("TRUE", "1"):
            return True
        if lowered in ("FALSE", "0"):
            return False
        raise RuntimeAbasicError(
            "TypeException",
            f"INPUT: '{text}' is not a valid BOOLEAN", line)

    def exec_IfStmt(self, stmt, scope):
        for cond, body in stmt.branches:
            if self.truthy(self.eval(cond, scope), cond.line):
                self.exec_block(body, Scope(scope))
                return
        if stmt.else_body:
            self.exec_block(stmt.else_body, Scope(scope))

    def exec_ForStmt(self, stmt, scope):
        owner = scope.declared(stmt.var)
        if owner is None:
            raise CompileError(
                f"FOR variable '{stmt.var}' is not declared", stmt.line)
        if owner.types[stmt.var] not in ("INTEGER", "NUMBER"):
            raise CompileError(
                f"FOR variable '{stmt.var}' must be INTEGER or NUMBER",
                stmt.line)
        start = self.eval(stmt.start, scope)
        stop = self.eval(stmt.stop, scope)
        step = self.eval(stmt.step, scope) if stmt.step is not None else 1
        for value in (start, stop, step):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise RuntimeAbasicError(
                    "TypeException", "FOR bounds must be numeric", stmt.line)
        numeric_step = step
        current = start
        if numeric_step == 0:
            raise RuntimeAbasicError("ValueException", "FOR STEP is 0",
                                    stmt.line)
        loop_scope = Scope(scope)
        loop_vars = loop_scope.vars
        loop_types = loop_scope.types
        while (numeric_step > 0 and current <= stop) or \
                (numeric_step < 0 and current >= stop):
            owner.vars[stmt.var] = current
            loop_vars.clear()
            loop_types.clear()
            try:
                self.exec_block(stmt.body, loop_scope)
            except BreakSignal as signal:
                if signal.loop == "FOR":
                    break
                raise
            except ContinueSignal as signal:
                if signal.loop != "FOR":
                    raise
            current = current + numeric_step

    def exec_WhileStmt(self, stmt, scope):
        while self.truthy(self.eval(stmt.cond, scope), stmt.cond.line):
            try:
                self.exec_block(stmt.body, Scope(scope))
            except BreakSignal as signal:
                if signal.loop == "WHILE":
                    break
                raise
            except ContinueSignal as signal:
                if signal.loop != "WHILE":
                    raise

    def exec_DoUntilStmt(self, stmt, scope):
        while True:
            try:
                self.exec_block(stmt.body, Scope(scope))
            except BreakSignal as signal:
                if signal.loop == "DO":
                    break
                raise
            except ContinueSignal as signal:
                if signal.loop != "DO":
                    raise
            if self.truthy(self.eval(stmt.cond, scope), stmt.cond.line):
                break

    def exec_ExitStmt(self, stmt, scope):
        raise BreakSignal(stmt.loop)

    def exec_ContinueStmt(self, stmt, scope):
        raise ContinueSignal(stmt.loop)

    def exec_ReturnStmt(self, stmt, scope):
        value = self.eval(stmt.value, scope) if stmt.value is not None else None
        raise ReturnSignal(value)

    def exec_FunctionDecl(self, stmt, scope):
        pass  # hoisted

    def exec_SubDecl(self, stmt, scope):
        pass  # hoisted

    def exec_ClassDecl(self, stmt, scope):
        pass  # hoisted

    def exec_ModuleDecl(self, stmt, scope):
        pass  # hoisted

    def exec_EventDecl(self, stmt, scope):
        pass  # registered by the GUI subsystem at fire time

    def exec_AppEventDecl(self, stmt, scope):
        pass

    def exec_TryStmt(self, stmt, scope):
        try:
            try:
                self.exec_block(stmt.body, Scope(scope))
            except ReturnSignal:
                raise
            except (RuntimeAbasicError, CompileError) as exc:
                kind = getattr(exc, "kind", "CompileError")
                self.last_error = exc
                for type_name, var, catch_body in stmt.catches:
                    if type_name == "Exception" or kind == type_name:
                        catch_scope = Scope(scope)
                        if var:
                            catch_scope.vars[var] = exc.message
                            catch_scope.types[var] = "STRING"
                        self.exec_block(catch_body, catch_scope)
                        break
                else:
                    raise
        finally:
            if stmt.finally_body is not None:
                self.exec_block(stmt.finally_body, Scope(scope))

    def exec_CommandStmt(self, stmt, scope):
        self.exec_command(stmt, scope)

    def exec_OpenFileStmt(self, stmt, scope):
        name = stmt.var
        owner = scope.declared(name)
        if owner is None:
            raise CompileError(f"file variable '{name}' is not declared",
                               stmt.line)
        if owner.types[name] != "FILE":
            raise CompileError(f"'{name}' must be declared DEFFILE", stmt.line)
        path = self.eval(stmt.path, scope)
        mode = self.eval(stmt.mode, scope)
        if not isinstance(path, str):
            raise RuntimeAbasicError("TypeException",
                                    "OPENFILE path must be a STRING",
                                    stmt.line)
        if not isinstance(mode, str):
            raise RuntimeAbasicError("TypeException",
                                    "OPENFILE mode must be a STRING",
                                    stmt.line)
        owner.vars[name] = AbasicFile(path, mode.upper(), stmt.line)

    def exec_CloseFileStmt(self, stmt, scope):
        owner = scope.declared(stmt.var)
        if owner is None:
            raise CompileError(f"file variable '{stmt.var}' is not declared",
                               stmt.line)
        handle = owner.vars.get(stmt.var)
        if isinstance(handle, AbasicFile):
            handle.call("CLOSE", [], stmt.line)
        owner.vars[stmt.var] = None

    def exec_WriteFileStmt(self, stmt, scope):
        owner = scope.declared(stmt.var)
        if owner is None:
            raise CompileError(f"file variable '{stmt.var}' is not declared",
                               stmt.line)
        handle = owner.vars.get(stmt.var)
        if not isinstance(handle, AbasicFile):
            raise RuntimeAbasicError("NullReferenceException",
                                    f"file '{stmt.var}' is not open",
                                    stmt.line)
        value = self.eval(stmt.value, scope)
        handle.call("WRITE", [value], stmt.line)

    def exec_WinStmt(self, stmt, scope):
        gui = self.ensure_gui(stmt.line)
        name = self.eval(stmt.name, scope)
        width = self.eval(stmt.width, scope)
        height = self.eval(stmt.height, scope)
        title = self.eval(stmt.title, scope)
        for value, what in ((width, "width"), (height, "height")):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise RuntimeAbasicError(
                    "TypeException", f"WIN {what} must be a number",
                    stmt.line)
        if not isinstance(name, str) or not isinstance(title, str):
            raise RuntimeAbasicError(
                "TypeException", "WIN name and title must be STRINGs",
                stmt.line)
        gui.create_window(name, width, height, title, stmt.line)
        if self.app_icon:
            try:
                gui.window_command("SETWINICON", [name, self.app_icon],
                                   stmt.line)
            except RuntimeAbasicError:
                pass

    def exec_WControlStmt(self, stmt, scope):
        gui = self.ensure_gui(stmt.line)
        ctype = stmt.ctype
        x = self.eval(stmt.x, scope)
        y = self.eval(stmt.y, scope)
        w = self.eval(stmt.w, scope)
        h = self.eval(stmt.h, scope)
        parent = self.eval(stmt.parent, scope)
        name = self.eval(stmt.name, scope)
        if isinstance(parent, int) and not isinstance(parent, bool):
            parent = str(parent)
        if not all(isinstance(v, (int, float)) and not isinstance(v, bool)
                   for v in (x, y, w, h)):
            raise RuntimeAbasicError(
                "TypeException", "WCONTROL geometry must be numeric",
                stmt.line)
        if not isinstance(name, str):
            raise RuntimeAbasicError(
                "TypeException", "WCONTROL name must be a STRING", stmt.line)
        if not (parent == 0 or isinstance(parent, str)):
            raise RuntimeAbasicError(
                "TypeException",
                "WCONTROL parent must be 0 or a STRING", stmt.line)
        gui.create_control(ctype, x, y, w, h, parent, name, stmt.line)

    def exec_WaitStmt(self, stmt, scope):
        if self.gui is None:
            return  # console program: nothing to wait for
        self.gui.run_event_loop()

    def exec_EndStmt(self, stmt, scope):
        if self.gui is not None:
            self.gui.end_program()
        raise ExitProgram()

    # ------------------------------------------------------------- commands

    def exec_command(self, stmt, scope):
        name = stmt.name
        args = [self.eval(arg, scope) for arg in stmt.args]
        line = stmt.line

        if name == "CLS":
            if args:
                raise RuntimeAbasicError(
                    "ArgumentException", "CLS takes no arguments", line)
            from . import console
            console.clear(self.out)
            return
        if name == "BEEP":
            if args:
                raise RuntimeAbasicError(
                    "ArgumentException", "BEEP takes no arguments", line)
            from . import console
            console.beep(self.out)
            return
        if name == "SOUND":
            from . import console
            if len(args) != 2:
                raise RuntimeAbasicError(
                    "ArgumentException",
                    "SOUND needs a frequency and a duration: "
                    "SOUND 440, 18", line)
            freq = _sound_number(args[0], "frequency", line)
            ticks = _sound_number(args[1], "duration", line)
            if freq < 37 or freq > 32767:
                raise RuntimeAbasicError(
                    "ArgumentException",
                    f"SOUND frequency must be 37-32767 Hz, got {freq}",
                    line)
            if ticks < 0:
                raise RuntimeAbasicError(
                    "ArgumentException",
                    "SOUND duration must not be negative", line)
            try:
                console.sound(self.out, int(freq), ticks)
            except ValueError as exc:
                raise RuntimeAbasicError(
                    "ArgumentException", str(exc), line) from None
            return
        if name == "COLOR":
            from . import console
            if len(args) > 2:
                raise RuntimeAbasicError(
                    "ArgumentException",
                    "COLOR takes at most 2 arguments (foreground, background)",
                    line)
            fg = _color_arg(args[0], "foreground", line) \
                if len(args) >= 1 else None
            bg = _color_arg(args[1], "background", line) \
                if len(args) >= 2 else None
            if fg is None and bg is None:
                console.reset(self.out)
            else:
                console.color(self.out, fg, bg)
            return
        if name == "SLEEP":
            if len(args) > 1:
                raise RuntimeAbasicError(
                    "ArgumentException",
                    "SLEEP takes at most one argument: SLEEP [seconds]",
                    line)
            if not args:
                self._sleep_until_keypress(line)
                return
            secs = _sleep_seconds(args[0], line)
            if secs > 0:
                _time.sleep(secs)
            return
        if name == "LOCATE":
            from . import console
            if len(args) > 3:
                raise RuntimeAbasicError(
                    "ArgumentException",
                    "LOCATE takes at most 3 arguments (row, column, cursor)",
                    line)
            row = _locate_arg(args[0], "row", line) if len(args) >= 1 else None
            col = _locate_arg(args[1], "column", line) \
                if len(args) >= 2 else None
            if row is None:
                raise RuntimeAbasicError(
                    "ArgumentException",
                    "LOCATE needs a row: LOCATE 10, 1", line)
            cursor = args[2] if len(args) >= 3 else None
            console.locate(self.out, row, col, cursor)
            return
        if name == "MESSAGEBOX":
            self.ensure_gui(line).messagebox(args, line)
            return
        if name in DRAWING_COMMANDS:
            self.ensure_gui(line).draw_command(name, args, line)
            return
        if name in GUI_WINDOW_COMMANDS:
            self.ensure_gui(line).window_command(name, args, line)
            return
        if name in GUI_MENU_COMMANDS:
            self.ensure_gui(line).menu_command(name, args, line)
            return
        if name in GUI_CONTROL_COMMANDS:
            if name == "HOTKEY":
                if len(args) < 2:
                    raise RuntimeAbasicError(
                        "ArgumentException",
                        'HOTKEY needs "KEYS" and "handlerName"', line)
                self.ensure_gui(line).hotkey(args[0], args[1], line)
                return
            self.ensure_gui(line).control_command(name, args, line)
            return
        if "." in name:
            module_name, _, cmd = name.partition(".")
            if self.user_module(module_name) is not None:
                members = self.user_module(module_name)
                if self.module_member(members, cmd) is not None:
                    self.call_module_function(module_name, cmd, [], line)
                    return
                raise CompileError(
                    f"unknown function '{module_name}.{cmd}'", line)
            if module_name == "TIMER" and cmd not in ("SETINTERVAL", "START",
                                                      "STOP"):
                self.modules["TIMER"].command(cmd, args, line)
                return
            if module_name in GUI_MODULE_PREFIXES:
                self._gui_module_command(module_name, cmd, args, line)
                return
            if module_name == "APP":
                self._app_command(cmd, args, line)
                return
            module = self.modules.get(module_name)
            if module is not None:
                module.command(cmd, args, line)
                return
        raise CompileError(f"unknown command '{name}'", line)

    def _gui_module_command(self, module_name, cmd, args, line):
        gui = self.ensure_gui(line)
        if module_name == "CODE":
            from .gui import codeeditor
            codeeditor.command(gui, cmd, args, line)
        elif module_name == "THEME" and cmd == "SET":
            gui.set_theme(str(args[0]), line)
        elif module_name == "LAYOUT":
            gui.layout_command(cmd, args, line)
        elif module_name == "TIMER":
            gui.timer_command(cmd, args, line)
        elif module_name == "MOUSE" and cmd == "SETPOSITION":
            gui.mouse_setposition(args, line)
        elif module_name == "MOUSE" and cmd == "SETCURSOR":
            gui.set_cursor(args, line)
        elif module_name == "MENU" and cmd == "SHORTCUT":
            gui.menu_command("SHORTCUT", args, line)
        else:
            if not gui.module_command(module_name, cmd, args, line):
                raise CompileError(
                    f"unknown command '{module_name}.{cmd}'", line)

    def _app_command(self, cmd, args, line):
        if cmd == "TITLE" and args:
            self.app_title = str(args[0])
            return
        if cmd == "SETICON" and args:
            self.app_icon = str(args[0])
            if self.gui is not None:
                main = next(iter(self.gui.windows), None)
                if main is not None:
                    self.gui.window_command("SETWINICON", [main, self.app_icon],
                                            line)
            return
        if cmd == "EXIT":
            if self.gui is not None:
                self.gui.request_exit()
            else:
                self.run_app_handlers("EXIT")
                raise ExitProgram()
            return
        raise CompileError(f"unknown APP.{cmd}", line)

    def run_app_handlers(self, event):
        for decl in self.app_decls.get(event, []):
            self.exec_block(decl.body, Scope(self.global_scope))

    # ---------------------------------------------------------------- calls

    def call_user(self, decl, args, caller_scope, line, kind):
        label = f"{kind.upper()} {decl.name}"
        if line:
            label += f" (called from line {line})"
        self.call_stack.append(label)
        try:
            return self._call_user_inner(decl, args, caller_scope, line,
                                         kind)
        except AbasicError as exc:
            if exc.stack is None:
                exc.stack = list(self.call_stack)
            raise
        finally:
            if self.call_stack:
                self.call_stack.pop()

    def _call_user_inner(self, decl, args, caller_scope, line, kind):
        local = Scope(self.global_scope)
        params = decl.params
        keyword = None
        for a in args:
            if a.name is not None:
                keyword = {x.name: x for x in args if x.name is not None}
                break
        positional = args if keyword is None else \
            [a for a in args if a.name is None]
        if len(positional) > len(params):
            raise RuntimeAbasicError(
                "ArgumentException",
                f"{decl.name} expects at most {len(params)} argument(s)",
                line)
        for index, param in enumerate(params):
            if index < len(positional):
                value = self.eval(positional[index].value, caller_scope)
            elif keyword is not None and param.name in keyword:
                value = self.eval(keyword[param.name].value, caller_scope)
            elif param.default is not None:
                value = self.eval(param.default, Scope(self.global_scope))
            else:
                raise RuntimeAbasicError(
                    "ArgumentException",
                    f"{decl.name}: missing argument '{param.name}'", line)
            if param.ptype is not None:
                value = type_check(value, param.ptype, param.name, line)
                if param.ptype == "NUMBER" and isinstance(value, int) \
                        and not isinstance(value, bool):
                    value = float(value)
            if param.name in local.vars:
                raise RuntimeAbasicError(
                    "ArgumentException",
                    f"{decl.name}: duplicate argument '{param.name}'", line)
            local.vars[param.name] = value
            local.types[param.name] = param.ptype or "OBJECT"
        try:
            self.exec_block(decl.body, local)
        except ReturnSignal as signal:
            value = signal.value
            if kind == "function" and decl.return_type is not None:
                value = type_check(value, decl.return_type,
                                   f"{decl.name} result", line)
            return value
        if kind == "function":
            return None
        return None

    def _hoist_module(self, stmt):
        members = {"funcs": {}, "subs": {}, "consts": {}, "cache": {}}
        for inner in stmt.body:
            if isinstance(inner, ast.FunctionDecl):
                if inner.name in members["funcs"] or \
                        inner.name in members["subs"]:
                    raise CompileError(
                        f"'{stmt.name}.{inner.name}' is defined twice",
                        inner.line)
                members["funcs"][inner.name] = inner
            elif isinstance(inner, ast.SubDecl):
                if inner.name in members["funcs"] or \
                        inner.name in members["subs"]:
                    raise CompileError(
                        f"'{stmt.name}.{inner.name}' is defined twice",
                        inner.line)
                members["subs"][inner.name] = inner
            elif isinstance(inner, ast.ConstDecl):
                if inner.name in members["consts"]:
                    raise CompileError(
                        f"'{stmt.name}.{inner.name}' is defined twice",
                        inner.line)
                members["consts"][inner.name] = inner.value
            elif isinstance(inner, (ast.VarDecl,)):
                raise CompileError(
                    "MODULE body cannot declare variables; use CONST",
                    inner.line)
        self.module_decls[stmt.name] = members

    def class_chain(self, cls_name: str) -> list[ast.ClassDecl]:
        """Class declarations from base to derived."""
        cached = self._chain_cache.get(cls_name)
        if cached is not None:
            return cached
        chain = []
        current = cls_name
        while current is not None:
            decl = self.class_decl(current)
            if decl is None:
                raise CompileError(f"unknown class '{current}'")
            chain.append(decl)
            current = decl.extends
        chain.reverse()
        self._chain_cache[cls_name] = chain
        return chain

    def class_decl(self, name: str):
        decl = self.classes.get(name)
        if decl is not None:
            return decl
        upper = name.upper()
        for key, value in self.classes.items():
            if key.upper() == upper:
                return value
        return None

    def user_module(self, name: str):
        members = self.module_decls.get(name)
        if members is not None:
            return members
        upper = name.upper()
        for key, value in self.module_decls.items():
            if key.upper() == upper:
                return value
        return None

    def class_has_method(self, cls_name: str, method: str) -> bool:
        for decl in self.class_chain(cls_name):
            for inner in decl.body:
                if isinstance(inner, (ast.SubDecl, ast.FunctionDecl)) \
                        and inner.name == method:
                    return True
        return False

    def class_method(self, cls_name: str, method: str, line=None):
        """Method declaration visible from cls_name (nearest in MRO)."""
        key = (cls_name, method)
        cached = self._method_cache.get(key)
        if cached is not None:
            return cached
        for decl in reversed(self.class_chain(cls_name)):
            for inner in decl.body:
                if isinstance(inner, (ast.SubDecl, ast.FunctionDecl)) \
                        and inner.name == method:
                    self._method_cache[key] = inner
                    return inner
        raise RuntimeAbasicError(
            "TypeException",
            f"{cls_name} has no method '{method}'", line)

    def _bind_params(self, decl, args, line, local: Scope, caller_scope):
        params = decl.params
        keyword = None
        for a in args:
            if a.name is not None:
                keyword = {x.name: x for x in args if x.name is not None}
                break
        positional = args if keyword is None else \
            [a for a in args if a.name is None]
        if len(positional) > len(params):
            raise RuntimeAbasicError(
                "ArgumentException",
                f"{decl.name} expects at most {len(params)} argument(s)",
                line)
        for index, param in enumerate(params):
            if index < len(positional):
                value = self.eval(positional[index].value, caller_scope)
            elif keyword is not None and param.name in keyword:
                value = self.eval(keyword[param.name].value, caller_scope)
            elif param.default is not None:
                value = self.eval(param.default, Scope(self.global_scope))
            else:
                raise RuntimeAbasicError(
                    "ArgumentException",
                    f"{decl.name}: missing argument '{param.name}'", line)
            if param.ptype is not None:
                value = type_check(value, param.ptype, param.name, line)
                if param.ptype == "NUMBER" and isinstance(value, int) \
                        and not isinstance(value, bool):
                    value = float(value)
            local.vars[param.name] = value
            local.types[param.name] = param.ptype or "OBJECT"

    def _bind_values(self, decl, values, line, local: Scope):
        params = decl.params
        if len(values) > len(params):
            raise RuntimeAbasicError(
                "ArgumentException",
                f"{decl.name} expects at most {len(params)} argument(s)",
                line)
        for index, param in enumerate(params):
            if index < len(values):
                value = values[index]
            elif param.default is not None:
                value = self.eval(param.default, Scope(self.global_scope))
            else:
                raise RuntimeAbasicError(
                    "ArgumentException",
                    f"{decl.name}: missing argument '{param.name}'", line)
            if param.ptype is not None:
                value = type_check(value, param.ptype, param.name, line)
                if param.ptype == "NUMBER" and isinstance(value, int) \
                        and not isinstance(value, bool):
                    value = float(value)
            local.vars[param.name] = value
            local.types[param.name] = param.ptype or "OBJECT"

    def call_instance_method(self, instance, name, args, line):
        decl = self.class_method(instance.cls_name, name, line)
        local = Scope(self.global_scope)
        local.vars["ME"] = instance
        local.types["ME"] = "OBJECT"
        self._bind_values(decl, args, line, local)
        self.call_stack.append(f"{instance.cls_name}.{name}")
        try:
            self.exec_block(decl.body, local)
        except ReturnSignal as signal:
            return signal.value
        except AbasicError as exc:
            if exc.stack is None:
                exc.stack = list(self.call_stack)
            raise
        finally:
            if self.call_stack:
                self.call_stack.pop()
        return None

    def call_module_function(self, module_name, member, args, line):
        members = self.user_module(module_name)
        decl = self.module_member(members, member)
        if decl is None:
            raise CompileError(
                f"unknown function '{module_name}.{member}'", line)
        kind = "function" if isinstance(decl, ast.FunctionDecl) else "sub"
        local = Scope(self.global_scope)
        self._bind_values(decl, [a for a in args], line, local)
        for const_name, const_value in members["consts"].items():
            if const_name not in local.vars:
                if const_name not in members["cache"]:
                    members["cache"][const_name] = self.eval(
                        const_value, self.global_scope)
                local.vars[const_name] = members["cache"][const_name]
                local.types[const_name] = "OBJECT"
        label = f"MODULE {module_name}.{member}"
        self.call_stack.append(label)
        try:
            self.exec_block(decl.body, local)
        except ReturnSignal as signal:
            value = signal.value
            if kind == "function" and decl.return_type is not None:
                value = type_check(value, decl.return_type,
                                   f"{module_name}.{member} result", line)
            return value
        except AbasicError as exc:
            if exc.stack is None:
                exc.stack = list(self.call_stack)
            raise
        finally:
            if self.call_stack:
                self.call_stack.pop()
        return None

    @staticmethod
    def module_member(members, member):
        for group in ("funcs", "subs"):
            table = members[group]
            if member in table:
                return table[member]
            upper = member.upper()
            for key, decl in table.items():
                if key.upper() == upper:
                    return decl
        return None

    def module_const(self, module_name, name, line=None):
        members = self.user_module(module_name)
        key = None
        for const_name in members["consts"]:
            if const_name == name or const_name.upper() == name.upper():
                key = const_name
                break
        if key is None:
            raise CompileError(
                f"unknown constant '{module_name}.{name}'", line)
        if key not in members["cache"]:
            members["cache"][key] = self.eval(
                members["consts"][key], self.global_scope)
        return members["cache"][key]

    def call_super_method(self, cls_name, method, instance, args, line):
        decl = self.class_method(cls_name, method, line)
        local = Scope(self.global_scope)
        local.vars["ME"] = instance
        local.types["ME"] = "OBJECT"
        self._bind_values(decl, args, line, local)
        self.call_stack.append(f"{cls_name}.{method}")
        try:
            self.exec_block(decl.body, local)
        except ReturnSignal as signal:
            return signal.value
        except AbasicError as exc:
            if exc.stack is None:
                exc.stack = list(self.call_stack)
            raise
        finally:
            if self.call_stack:
                self.call_stack.pop()
        return None

    def call_thread_target(self, target_name, args=None, line=None):
        """Run a SUB or FUNCTION on the current thread (worker threads
        of JOBS / TASK / HTTP.STREAM)."""
        decl = self.subs.get(target_name) or self.functions.get(target_name)
        if decl is None:
            raise CompileError(f"unknown SUB '{target_name}'", line)
        local = Scope(self.global_scope)
        self._bind_values(decl, list(args or []), line, local)
        try:
            self.exec_block(decl.body, local)
        except ReturnSignal as signal:
            return signal.value
        return None

    def call_function(self, name, args, line, scope):
        decl = self.functions.get(name)
        if decl is not None:
            return self.call_user(decl, args, scope, line, "function")
        if name in self.subs:
            return self.call_user(self.subs[name], args, scope, line, "sub")
        # Built-ins are matched case-insensitively, so `strlen` and
        # `STRLEN` are the same function; user names stay case-sensitive
        # and win first.
        upper = name.upper()
        if upper == "AWAIT":
            task_module = self.modules.get("TASK")
            values = [self.eval_arg(a, scope) for a in args]
            return task_module.call("AWAIT", values, line)
        if upper == "INKEY" or upper == "INKEY$":
            if args:
                raise RuntimeAbasicError(
                    "ArgumentException", "INKEY takes no arguments", line)
            from . import console
            return console.inkey(self.stdin)
        if upper in GUI_FUNCTIONS:
            return self.gui_function(upper, args, line, scope)
        try:
            return call_builtin(upper, [self.eval_arg(a, scope)
                                        for a in args], line)
        except RuntimeAbasicError as exc:
            if exc.kind == "CompileError":
                raise CompileError(exc.message, line) from None
            raise

    def call_sub(self, name, args, line, scope=None):
        decl = self.subs.get(name)
        if decl is not None:
            return self.call_user(decl, args, scope, line, "sub")
        if name in self.functions:
            self.call_function(name, args, line, scope)
            return
        raise CompileError(f"unknown SUB '{name}'", line)

    def gui_function(self, name, args, line, scope=None):
        gui = self.ensure_gui(line)
        upper = name.upper()
        values = [self.eval_arg(a, scope) for a in args]
        if upper == "CONFIRM":
            return gui.confirm(values, line)
        if upper == "ASK":
            return gui.ask(values, line)
        if upper == "INPUTBOX":
            return gui.inputbox(values, line)
        if upper == "KEYDOWN":
            return gui.keyboard_down(values[0] if values else "")
        if upper == "TASKDIALOG":
            return gui.taskdialog(values, line)
        result = gui.control_function(upper, values, line)
        if result is not _NOT_HANDLED:
            return result
        raise CompileError(f"unknown function '{name}'", line)

    # ---------------------------------------------------------------- events

    def fire_handler(self, target, event, value=None, index=None, key=None,
                     x=None, y=None):
        decl = self.event_decls.get((target, event))
        if decl is None:
            return None
        info = {
            "CONTROL": target, "TYPE": event, "VALUE": value,
            "INDEX": index, "KEY": key, "X": x, "Y": y, "CANCEL": None,
        }
        previous = self.current_event
        self.current_event = info
        self.call_stack.append(f"{event} handler of '{target}'")
        try:
            self.exec_block(decl.body, Scope(self.global_scope))
        except (ReturnSignal, BreakSignal, ContinueSignal):
            pass
        except ExitProgram:
            if self.gui is not None:
                self.gui.end_program()
        except AbasicError as exc:
            if exc.stack is None:
                exc.stack = list(self.call_stack)
            self.report_handler_error(exc)
        except Exception as exc:
            # non-ABasic runtime failures (e.g. wx "wrapped C/C++ object
            # has been deleted") get the same report instead of a raw
            # traceback that kills the handler
            wrapped = RuntimeAbasicError("GuiException",
                                         f"{type(exc).__name__}: {exc}",
                                         None)
            wrapped.stack = list(self.call_stack)
            self.report_handler_error(wrapped)
        finally:
            self.current_event = previous
            if self.call_stack:
                self.call_stack.pop()
        return info

    def report_handler_error(self, exc):
        """Report an error inside an event handler without stopping the
        GUI: print a rust-style report to stderr.
        """
        from . import report as report_module
        if exc.stack is None and self.call_stack:
            exc.stack = list(self.call_stack)
        source = ""
        if self.script_path:
            try:
                with open(self.script_path, "r", encoding="utf-8") as fh:
                    source = fh.read()
            except OSError:
                source = ""
        filename = os.path.basename(self.script_path or "program.bas")
        report_module.print_report(exc, source, filename)

    # ----------------------------------------------------------- expressions

    def eval(self, node, scope: Scope):
        # per-class dispatch cache: avoids f-string + getattr per node
        handler = self._eval_cache.get(type(node))
        if handler is None:
            handler = getattr(self, f"eval_{type(node).__name__}")
            self._eval_cache[type(node)] = handler
        return handler(node, scope)

    def truthy(self, value, line):
        if isinstance(value, bool):
            return value
        raise RuntimeAbasicError(
            "TypeException", f"condition must be BOOLEAN, got {typeof(value)}",
            line)

    def eval_IntLit(self, node, scope):
        return node.value

    def eval_NumLit(self, node, scope):
        return node.value

    def eval_StrLit(self, node, scope):
        return node.value

    def eval_BoolLit(self, node, scope):
        return node.value

    def eval_NullLit(self, node, scope):
        return None

    def eval_ListLit(self, node, scope):
        return AbasicList([self.eval(item, scope) for item in node.items])

    def eval_DictLit(self, node, scope):
        result = AbasicDict()
        for key, value in zip(node.keys, node.values):
            result.data[self.eval(key, scope)] = self.eval(value, scope)
        return result

    def eval_NameExpr(self, node, scope):
        name = node.name
        missing = _MISSING
        s = scope
        while s is not None:
            v = s.vars.get(name, missing)
            if v is not missing:
                return v
            s = s.parent
        if name in self.globals:
            return self.globals[name]
        upper = name.upper()
        if upper == "EVENT":
            return EventObject(self)
        if upper == "ERR":
            return ErrObject(self)
        if upper == "MOUSE":
            return MouseObject(self.ensure_gui(node.line))
        if upper == "PI" and "PI" not in self.globals:
            return BUILTIN_CONSTANTS["PI"]
        if upper == "E" and "E" not in self.globals:
            return BUILTIN_CONSTANTS["E"]
        module = self.modules.get(upper)
        if module is not None:
            return module
        raise CompileError(f"variable '{name}' is not declared", node.line)

    def eval_BinaryExpr(self, node, scope):
        op = node.op
        if op == "AND":
            left = self.eval(node.left, scope)
            if not self.truthy(left, node.line):
                return False
            return self.truthy(self.eval(node.right, scope), node.line)
        if op == "OR":
            left = self.eval(node.left, scope)
            if self.truthy(left, node.line):
                return True
            return self.truthy(self.eval(node.right, scope), node.line)
        left = node.left
        tl = type(left)
        if tl is ast.IntLit or tl is ast.NumLit or tl is ast.StrLit:
            left = left.value
            tl = type(left)
        else:
            left = self.eval(left, scope)
            tl = type(left)
        right = node.right
        tr = type(right)
        if tr is ast.IntLit or tr is ast.NumLit or tr is ast.StrLit:
            right = right.value
            tr = type(right)
        else:
            right = self.eval(right, scope)
            tr = type(right)
        if (tl is int or tl is float) and (tr is int or tr is float) \
                or (tl is str and tr is str):
            if op == "+":
                return left + right
            if op == "-":
                return left - right
            if op == "*":
                return left * right
            if op == "=":
                return left == right
            if op == "<":
                return left < right
            if op == ">":
                return left > right
            if op == "<=":
                return left <= right
            if op == ">=":
                return left >= right
            if op == "<>":
                return left != right
            if op == "/":
                if right == 0:
                    raise RuntimeAbasicError(
                        "DivisionByZeroException", "division by zero",
                        node.line)
                return left / right
        return self.binary(op, left, right, node.line)

    def binary(self, op, left, right, line):
        if op in ("=", "<>", ">", "<", ">=", "<="):
            return self.compare(op, left, right, line)
        if op == "+":
            if isinstance(left, str) or isinstance(right, str):
                if not (isinstance(left, str) and isinstance(right, str)):
                    raise RuntimeAbasicError(
                        "TypeException",
                        f"cannot join STRING and {typeof(right if isinstance(left, str) else left)}",
                        line)
                return left + right
            return self.arithmetic(op, left, right, line)
        return self.arithmetic(op, left, right, line)

    def compare(self, op, left, right, line):
        if op == "=":
            return self.equals(left, right, line)
        if op == "<>":
            return not self.equals(left, right, line)
        if left is None or right is None:
            raise RuntimeAbasicError(
                "TypeException", "ordering comparison with NULL", line)
        if isinstance(left, bool) != isinstance(right, bool):
            raise RuntimeAbasicError("TypeException",
                                    "cannot compare BOOLEAN with number",
                                    line)
        if isinstance(left, (int, float)) and isinstance(right, (int, float)):
            pass
        elif isinstance(left, str) and isinstance(right, str):
            pass
        else:
            raise RuntimeAbasicError(
                "TypeException",
                f"cannot compare {typeof(left)} with {typeof(right)}", line)
        if op == ">":
            return left > right
        if op == "<":
            return left < right
        if op == ">=":
            return left >= right
        return left <= right

    @staticmethod
    def equals(left, right, line):
        if left is None or right is None:
            return left is None and right is None
        if isinstance(left, bool) != isinstance(right, bool):
            return False
        if isinstance(left, (int, float)) and isinstance(right, (int, float)):
            return left == right
        if type(left) is not type(right):
            return False
        if isinstance(left, AbasicList):
            return left is right
        if isinstance(left, AbasicDict):
            return left is right
        return left == right

    def arithmetic(self, op, left, right, line):
        if isinstance(left, bool) or isinstance(right, bool):
            raise RuntimeAbasicError(
                "TypeException", "arithmetic on BOOLEAN values", line)
        if op == "MOD":
            if not (isinstance(left, (int, float))
                    and isinstance(right, (int, float))):
                raise RuntimeAbasicError("TypeException",
                                        "MOD needs numeric operands", line)
            if right == 0:
                raise RuntimeAbasicError("DivisionByZeroException",
                                        "MOD by zero", line)
            if isinstance(left, int) and isinstance(right, int):
                return left % right
            return _fmod_positive(left, right)
        if not (isinstance(left, (int, float))
                and isinstance(right, (int, float))):
            raise RuntimeAbasicError(
                "TypeException",
                f"arithmetic needs numbers, got {typeof(left)} "
                f"and {typeof(right)}", line)
        if op == "+":
            return left + right
        if op == "-":
            return left - right
        if op == "*":
            return left * right
        if op == "/":
            if right == 0:
                raise RuntimeAbasicError("DivisionByZeroException",
                                        "division by zero", line)
            return left / right
        if op == "^":
            try:
                result = left ** right
            except OverflowError:
                raise RuntimeAbasicError("ValueException",
                                        "power overflow", line) from None
            if isinstance(left, int) and isinstance(right, int) \
                    and right >= 0 and isinstance(result, int):
                return result
            return float(result)
        raise CompileError(f"unknown operator {op}", line)

    def eval_UnaryExpr(self, node, scope):
        value = self.eval(node.operand, scope)
        if node.op == "NOT":
            return not self.truthy(value, node.line)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise RuntimeAbasicError(
                "TypeException", f"cannot negate {typeof(value)}", node.line)
        return -value

    def eval_CallExpr(self, node, scope):
        return self.call_function(node.callee, node.args, node.line, scope)

    def eval_NewExpr(self, node, scope):
        decl = self.classes.get(node.class_name)
        if decl is None:
            raise CompileError(
                f"unknown class '{node.class_name}'", node.line)
        instance = AbasicInstance(node.class_name, interp=self)
        for class_decl in self.class_chain(node.class_name):
            for inner in class_decl.body:
                if isinstance(inner, ast.VarDecl):
                    for field in inner.names:
                        instance.fields[field] = default_value(inner.vtype)
                elif isinstance(inner, ast.ConstDecl):
                    instance.fields[inner.name] = self.eval(
                        inner.value, self.global_scope)
        init = None
        for class_decl in reversed(self.class_chain(node.class_name)):
            for inner in class_decl.body:
                if isinstance(inner, ast.SubDecl) and inner.name == "init":
                    init = inner
        if init is not None or node.args:
            if init is None:
                raise RuntimeAbasicError(
                    "ArgumentException",
                    f"{node.class_name} has no constructor but "
                    f"{len(node.args)} argument(s) were given", node.line)
            self.call_instance_method(
                instance, "init",
                [self.eval_arg(a, scope) for a in node.args], node.line)
        return instance

    def eval_InterpString(self, node, scope):
        out = []
        for kind, value in node.parts:
            if kind == "text":
                out.append(value)
            else:
                part = self.eval(value, scope)
                if isinstance(part, bool):
                    out.append("TRUE" if part else "FALSE")
                elif part is None:
                    out.append("NULL")
                elif isinstance(part, str):
                    out.append(part)
                else:
                    out.append(abasic_repr(part))
        return "".join(out)

    def eval_MemberExpr(self, node, scope):
        if isinstance(node.obj, ast.NameExpr):
            upper = node.obj.name.upper()
            if upper == "EVENT":
                return EventObject(self).member(node.name, node.line)
            if upper == "ERR" and node.obj.name.upper() == "ERR":
                return ErrObject(self).member(node.name, node.line)
            if upper == "MOUSE":
                return MouseObject(self.ensure_gui(node.line)).member(
                    node.name, node.line)
            if self.user_module(node.obj.name) is not None and \
                    scope.declared(node.obj.name) is None:
                return self.module_const(node.obj.name, node.name, node.line)
            module = self.modules.get(upper)
            if module is not None and scope.declared(node.obj.name) is None:
                return module.member(node.name.upper(), node.line)
            if upper == "APP" and scope.declared(node.obj.name) is None:
                return self.app_member(node.name.upper(), node.line)
        obj = self.eval(node.obj, scope)
        if obj is None:
            raise RuntimeAbasicError(
                "NullReferenceException",
                f"NULL used as an object (member '{node.name}')", node.line)
        upper = node.name.upper()
        if isinstance(obj, (AbasicList, AbasicDict)) and upper == "COUNT":
            return obj.count
        if isinstance(obj, AbasicObject):
            # Collection/file/db members are built-ins (case-insensitive);
            # class instances and IMPORTed Python objects keep
            # case-sensitive user names.
            if isinstance(obj, (AbasicInstance, PyObjectValue)):
                return obj.member(node.name, node.line)
            return obj.member(upper, node.line)
        raise RuntimeAbasicError(
            "TypeException",
            f"{typeof(obj)} has no property '{node.name}'", node.line)

    def app_member(self, name, line):
        if name == "TITLE":
            return self.app_title
        if name == "VERSION":
            return self.app_version
        if name == "EXIT":
            self._app_command("EXIT", [], line)
            return None
        raise CompileError(f"unknown APP.{name}", line)

    def eval_MethodCall(self, node, scope):
        if isinstance(node.obj, ast.NameExpr):
            upper = node.obj.name.upper()
            declared = scope.declared(node.obj.name) is not None or \
                node.obj.name in self.globals
            if not declared:
                if self.user_module(node.obj.name) is not None:
                    module_name = node.obj.name
                    return self.call_module_function(
                        module_name, node.name,
                        [self.eval_arg(a, scope) for a in node.args],
                        node.line)
                if self.class_decl(node.obj.name) is not None:
                    if not node.args:
                        raise RuntimeAbasicError(
                            "ArgumentException",
                            f"{node.obj.name}.{node.name} needs the "
                            "instance as first argument (use ME)", node.line)
                    args = [self.eval_arg(a, scope) for a in node.args]
                    target = args[0]
                    if not isinstance(target, AbasicInstance):
                        raise RuntimeAbasicError(
                            "TypeException",
                            f"{node.obj.name}.{node.name}: first argument "
                            "must be an instance (use ME)", node.line)
                    return self.call_super_method(
                        node.obj.name, node.name, target, args[1:],
                        node.line)
                if upper in self.modules:
                    module = self.modules[upper]
                    try:
                        return module.call(
                            node.name.upper(),
                            [self.eval_arg(a, scope) for a in node.args],
                            node.line)
                    except RuntimeAbasicError as exc:
                        if exc.kind == "CompileError":
                            raise CompileError(exc.message, node.line) from None
                        raise
                if upper in GUI_DIALOG_MODULES:
                    return self.dialog_function(upper, node.name.upper(),
                                                node.args, scope, node.line)
                if upper == "CODE":
                    gui = self.ensure_gui(node.line)
                    from .gui import codeeditor
                    result = codeeditor.function(
                        gui, node.name.upper(),
                        [self.eval_arg(a, scope) for a in node.args],
                        node.line)
                    return result
                if upper in GUI_MODULE_PREFIXES:
                    gui = self.ensure_gui(node.line)
                    result = gui.module_function(
                        upper, node.name.upper(),
                        [self.eval_arg(a, scope) for a in node.args],
                        node.line)
                    if result is not _NOT_HANDLED:
                        return result
                    raise CompileError(
                        f"unknown function '{upper}.{node.name}'", node.line)
        obj = self.eval(node.obj, scope)
        args = [self.eval_arg(a, scope) for a in node.args]
        if obj is None:
            raise RuntimeAbasicError(
                "NullReferenceException",
                f"NULL used as an object (method '{node.name}')", node.line)
        if isinstance(obj, (AbasicList, AbasicDict, AbasicObject)):
            # Class instances and IMPORTed Python objects keep
            # case-sensitive user names; the collection/file/db
            # methods are built-ins and match case-insensitively.
            call_name = node.name \
                if isinstance(obj, (AbasicInstance, PyObjectValue)) \
                else node.name.upper()
            try:
                return obj.call(call_name, args, node.line)
            except RuntimeAbasicError as exc:
                if exc.kind == "CompileError":
                    raise CompileError(exc.message, node.line) from None
                raise
        raise RuntimeAbasicError(
            "TypeException",
            f"{typeof(obj)} has no method '{node.name}'", node.line)

    def eval_IndexExpr(self, node, scope):
        if isinstance(node.obj, ast.NameExpr):
            upper = node.obj.name.upper()
            if upper in ("KWARGS", "ARGS") and scope.declared(node.obj.name) \
                    is None and node.obj.name not in self.globals:
                module = self.modules[upper]
                index = self.eval(node.index, scope)
                if isinstance(index, bool) or not isinstance(index, int):
                    raise RuntimeAbasicError(
                        "TypeException", "argument index must be INTEGER",
                        node.line)
                if not (0 <= index < len(module.program_args)):
                    raise RuntimeAbasicError(
                        "IndexException",
                        f"argument index {index} out of range", node.line)
                return module.program_args[index]
        obj = self.eval(node.obj, scope)
        index = self.eval(node.index, scope)
        if isinstance(obj, AbasicList):
            if isinstance(index, bool) or not isinstance(index, int):
                raise RuntimeAbasicError(
                    "TypeException", "list index must be an INTEGER",
                    node.line)
            if not (0 <= index < len(obj.items)):
                raise RuntimeAbasicError(
                    "IndexException", f"list index {index} out of range",
                    node.line)
            return obj.items[index]
        if isinstance(obj, AbasicDict):
            if not isinstance(index, str):
                raise RuntimeAbasicError(
                    "TypeException", "dictionary index must be a STRING",
                    node.line)
            if index not in obj.data:
                raise RuntimeAbasicError(
                    "KeyException", f"no key '{index}' in dictionary",
                    node.line)
            return obj.data[index]
        if isinstance(obj, str):
            if isinstance(index, bool) or not isinstance(index, int):
                raise RuntimeAbasicError(
                    "TypeException", "string index must be an INTEGER",
                    node.line)
            if not (0 <= index < len(obj)):
                raise RuntimeAbasicError(
                    "IndexException", f"string index {index} out of range",
                    node.line)
            return obj[index]
        if isinstance(obj, (bytes, bytearray)):
            if isinstance(index, bool) or not isinstance(index, int):
                raise RuntimeAbasicError(
                    "TypeException", "bytes index must be an INTEGER",
                    node.line)
            if not (0 <= index < len(obj)):
                raise RuntimeAbasicError(
                    "IndexException", f"bytes index {index} out of range",
                    node.line)
            return obj[index]
        raise RuntimeAbasicError(
            "TypeException", f"{typeof(obj)} is not indexable", node.line)

    def eval_arg(self, arg, scope):
        return self.eval(arg.value, scope)

    def dialog_function(self, module, func, args, scope, line):
        gui = self.ensure_gui(line)
        values = [self.eval_arg(a, scope) for a in args]
        if module == "FILEDIALOG":
            return gui.filedialog(func, values, line)
        if module == "COLORDIALOG" and func in ("OPEN", "CHOOSE"):
            return gui.colordialog(values, line)
        if module == "FONTDIALOG" and func in ("OPEN", "CHOOSE"):
            return gui.fontdialog(values, line)
        raise CompileError(f"unknown dialog {module}.{func}", line)


def _sound_number(value, what: str, line) -> float:
    """Validate one SOUND argument: a positive number."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise RuntimeAbasicError(
            "TypeException",
            f"SOUND {what} must be a NUMBER", line)
    return float(value)


def _color_arg(value, what: str, line) -> int | None:
    """Validate one COLOR argument: an integer palette index 0-255.

    None (an omitted slot like ``COLOR , 4``) keeps the current color.
    """
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        if isinstance(value, float) and value.is_integer():
            value = int(value)
        else:
            raise RuntimeAbasicError(
                "TypeException",
                f"COLOR {what} must be an INTEGER (0-255)", line)
    if not 0 <= value <= 255:
        raise RuntimeAbasicError(
            "ArgumentException",
            f"COLOR {what} must be between 0 and 255, got {value}", line)
    return value


def _locate_arg(value, what: str, line) -> int | None:
    """Validate one LOCATE argument: a 1-based screen position."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        if isinstance(value, float) and value.is_integer():
            value = int(value)
        else:
            raise RuntimeAbasicError(
                "TypeException",
                f"LOCATE {what} must be an INTEGER", line)
    if value < 1:
        raise RuntimeAbasicError(
            "ArgumentException",
            f"LOCATE {what} must be at least 1, got {value}", line)
    return value


def _sleep_seconds(value, line) -> float:
    """Validate the SLEEP argument: a number of seconds, 0 or more."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise RuntimeAbasicError(
            "TypeException", "SLEEP seconds must be a NUMBER", line)
    secs = float(value)
    if secs < 0:
        raise RuntimeAbasicError(
            "ArgumentException",
            f"SLEEP seconds must not be negative, got {value}", line)
    return secs


def _fmod_positive(left, right):
    import math
    result = math.fmod(left, right)
    if result != 0 and (result < 0) != (right < 0):
        result += right
    return result


def _try_number(text):
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        return None


def run_source(source: str, script_path: str | None = None, out=None,
               program_args: list[str] | None = None,
               stdin=None) -> Interpreter:
    program = Parser(tokenize(source)).parse_program()
    interp = Interpreter(program, script_path, out=out,
                         program_args=program_args, stdin=stdin)
    interp.run()
    return interp
