"""Runtime for JIT-compiled ABasic programs.

`abasic --jit program.bas` translates the program's AST into a Python
file (see compiler.compile_to_python). The generated file imports this
module and delegates value-level operations (builtins, member access,
commands, GUI dispatch) back to a real Interpreter, while control flow,
functions, classes and modules run as native Python code.
"""

from __future__ import annotations

import os

from . import ast_nodes as ast
from .errors import (AbasicError, CompileError, ExitProgram,
                     RuntimeAbasicError)
from .interpreter import Interpreter
from .builtins import call_builtin
from .interpreter import _NOT_HANDLED, GUI_FUNCTIONS, GUI_MODULE_PREFIXES
from .values import AbasicDict, AbasicList, AbasicObject, type_check

# Fast operator table for numeric/string operands; division is handled
# separately (zero check). Falls back to Interpreter.binary for the rest.
import operator as _operator

_NUM_OPS = {
    "+": _operator.add, "-": _operator.sub, "*": _operator.mul,
    "=": _operator.eq, "<>": _operator.ne, "<": _operator.lt,
    ">": _operator.gt, "<=": _operator.le, ">=": _operator.ge,
}


class RawLit:
    """Literal node evaluating to an already-computed value."""

    def __init__(self, value):
        self.value = value
        self.line = 0


def _eval_rawlit(self, node, scope):
    return node.value


Interpreter.eval_RawLit = _eval_rawlit


class _Break(Exception):
    def __init__(self, loop):
        super().__init__(loop)
        self.loop = loop


class _Continue(Exception):
    def __init__(self, loop):
        super().__init__(loop)
        self.loop = loop


class PyCallStmt:
    """A statement node that calls back into compiled Python code."""

    def __init__(self, func):
        self.func = func
        self.line = 0


class PyCallFnStmt(PyCallStmt):
    """Like PyCallStmt, but propagates the Python return value the way
    a FUNCTION body does (used for JOBS workers)."""


def _exec_pycall(self, stmt, scope):
    stmt.func(scope)


def _exec_pycallfn(self, stmt, scope):
    from .interpreter import ReturnSignal
    raise ReturnSignal(stmt.func(scope))


Interpreter.exec_PyCallStmt = _exec_pycall
Interpreter.exec_PyCallFnStmt = _exec_pycallfn


class _AppPseudo:
    pass


class _DialogPseudo:
    def __init__(self, name):
        self.name = name


class _CodePseudo:
    pass


class _GuiPseudo:
    def __init__(self, name):
        self.name = name


class JObject(AbasicObject):
    """Base of compiled classes: fields dict + class attributes."""

    def abasic_type(self) -> str:
        return getattr(self, "class_name", "OBJECT")

    def setup(self, class_name, fields):
        self.class_name = class_name
        self.fields = fields

    def member(self, name, line=None):
        if name in self.fields:
            return self.fields[name]
        attr = getattr(type(self), name, None)
        if attr is not None and not callable(attr):
            return attr
        raise RuntimeAbasicError(
            "TypeException",
            f"{self.class_name} has no property '{name}'", line)

    def call(self, name, args, line=None):
        method = getattr(type(self), name, None)
        if method is None or not callable(method):
            raise RuntimeAbasicError(
                "TypeException",
                f"{self.class_name} has no method '{name}'", line)
        try:
            return method(self, *args)
        except TypeError as exc:
            message = str(exc)
            if "positional argument" in message or \
                    "argument" in message and "missing" in message:
                raise RuntimeAbasicError(
                    "ArgumentException",
                    f"{self.class_name}.{name}: {message}", line) from None
            raise


class Runtime:
    def __init__(self, source, script_path, out=None, program_args=None):
        from .parser import parse
        self.interp = Interpreter(parse(source), script_path=script_path,
                                  out=out, program_args=program_args)
        self.py_funcs: dict = {}
        self.py_modules: dict = {}
        self.py_classes: dict = {}
        self.py_subs: set = set()
        self._prev_cwd = os.getcwd()
        script_dir = os.path.dirname(os.path.abspath(script_path))
        if script_dir:
            os.chdir(script_dir)

    # ------------------------------------------------------------- registry
    def fn(self, name, func):
        self.py_funcs[name] = func
        self.py_subs.add(name)

    def mod(self, name, instance):
        self.py_modules[name] = instance

    # --------------------------------------------------------------- events
    def on(self, target, event, func):
        self.interp.event_decls[(target, event)] = ast.EventDecl(
            target=target, event=event, body=[PyCallStmt(func)], line=0)

    def onapp(self, event, func):
        self.interp.app_decls.setdefault(event, []).append(
            ast.AppEventDecl(event=event, body=[PyCallStmt(func)], line=0))

    # ------------------------------------------------------------- commands
    def cmd(self, name, args, line=0):
        if "." in name:
            module, _, rest = name.partition(".")
            pymod = self.py_modules.get(module)
            if pymod is not None:
                member = getattr(pymod, rest, None)
                if member is None or not callable(member):
                    raise RuntimeAbasicError(
                        "GuiException",
                        f"unknown function '{module}.{rest}'", line)
                member()
                return
        if name == "JOBS.SPAWN":
            self.spawn(args[0], args[1] if len(args) > 1 else args[0],
                       line)
            return
        if name == "TASK.RUN" and len(args) >= 2:
            self.task_spawn(args[0], args[1], list(args[2:]), line)
            return
        if name in self.py_subs:
            self.py_funcs[name](*args)
            return
        self.interp.exec_command(
            ast.CommandStmt(name=name, args=[_lit(v) for v in args],
                            line=line),
            self.interp.global_scope)

    def callsub(self, name, args, line=0):
        self.py_funcs[name](*args)

    def modcall(self, pymod, member, args=(), line=0):
        module_name = getattr(pymod, "module_name", "?")
        attr = getattr(pymod, member, None)
        if attr is None:
            for candidate in dir(pymod):
                if candidate.upper() == member.upper():
                    attr = getattr(pymod, candidate)
                    break
        if attr is None:
            raise CompileError(
                f"unknown function '{module_name}.{member}'", line)
        try:
            result = attr(*args)
        except TypeError as exc:
            message = str(exc)
            if "positional argument" in message or \
                    "missing" in message and "argument" in message:
                raise RuntimeAbasicError(
                    "ArgumentException",
                    f"{module_name}.{member}: {message}", line) from None
            raise
        return result

    def modprop(self, pymod, member, line=0):
        module_name = getattr(pymod, "module_name", "?")
        attr = getattr(pymod, member, None)
        if attr is None:
            for candidate in dir(pymod):
                if candidate.upper() == member.upper():
                    attr = getattr(pymod, candidate)
                    break
        if attr is None or callable(attr):
            raise CompileError(
                f"unknown function '{module_name}.{member}'", line)
        return attr

    def modcmd(self, module, member, line=0):
        pymod = self.py_modules[module]
        attr = getattr(pymod, member, None)
        if attr is None:
            for candidate in dir(pymod):
                if candidate.upper() == member.upper():
                    attr = getattr(pymod, candidate)
                    break
        if attr is None or not callable(attr):
            raise RuntimeAbasicError(
                "GuiException", f"unknown function '{module}.{member}'",
                line)
        attr()

    def spawn(self, name, target, line=0):
        func = self.py_funcs.get(target)
        if func is not None and target not in self.interp.subs:
            from .interpreter import ReturnSignal
            self.interp.subs[target] = ast.SubDecl(
                name=target, params=[],
                body=[PyCallFnStmt(lambda scope: func())], line=0)
        self.interp.modules["JOBS"].command("SPAWN", [name, target], line)

    def task_spawn(self, name, target, args, line=0):
        """TASK.RUN under JIT: bridge the compiled worker into the
        interpreter registry so TASK state management is shared."""
        func = self.py_funcs.get(target)
        if func is not None and target not in self.interp.thread_targets and \
                target not in self.interp.subs and \
                target not in self.interp.functions:
            self.interp.thread_targets[target] = \
                lambda call_args, func=func: func(*call_args)
        self.interp.modules["TASK"].command(
            "RUN", [name, target] + list(args), line)

    # ------------------------------------------------------------ functions
    def func(self, name, args, line=0):
        upper = name.upper()
        if upper in GUI_FUNCTIONS or upper == "INKEY":
            wrapped = [ast.Arg(name=None, value=_lit(v)) for v in args]
            return self.interp.call_function(upper, wrapped, line,
                                             self.interp.global_scope)
        try:
            return call_builtin(upper, args, line)
        except RuntimeAbasicError as exc:
            if exc.kind == "CompileError":
                raise CompileError(exc.message, line) from None
            raise

    def mcall(self, obj, name, args, line=0):
        if isinstance(obj, _AppPseudo):
            raise RuntimeAbasicError(
                "GuiException", f"unknown APP.{name}", line)
        if isinstance(obj, _DialogPseudo):
            return self.interp.dialog_function(
                obj.name, name.upper(),
                [ast.Arg(name=None, value=_lit(v)) for v in args],
                self.interp.global_scope, line)
        if isinstance(obj, _CodePseudo):
            gui = self.interp.ensure_gui(line)
            return _code_function(gui, name, args, line)
        if isinstance(obj, _GuiPseudo):
            gui = self.interp.ensure_gui(line)
            result = gui.module_function(obj.name, name.upper(), args, line)
            if result is _NOT_HANDLED:
                raise CompileError(
                    f"unknown function '{obj.name}.{name}'", line)
            return result
        if hasattr(obj, "call") and not isinstance(obj, (str, bytes)):
            from .values import AbasicInstance, PyObjectValue
            call_name = name \
                if isinstance(obj, (AbasicInstance, PyObjectValue, JObject)) \
                else name.upper()
            try:
                return obj.call(call_name, args, line)
            except RuntimeAbasicError as exc:
                if exc.kind == "CompileError":
                    raise CompileError(exc.message, line) from None
                raise
        if obj is None:
            raise RuntimeAbasicError(
                "NullReferenceException",
                f"NULL used as an object (method '{name}')", line)
        raise RuntimeAbasicError(
            "TypeException", f"value has no method '{name}'", line)

    def mprop(self, obj, name, line=0):
        if isinstance(obj, _AppPseudo):
            return self.interp.app_member(name, line)
        if obj is None:
            raise RuntimeAbasicError(
                "NullReferenceException",
                f"NULL used as an object (member '{name}')", line)
        if isinstance(obj, AbasicList) and name.upper() == "COUNT":
            return obj.count
        if isinstance(obj, AbasicDict) and name == "COUNT":
            return obj.count
        if isinstance(obj, _GuiPseudo):
            gui = self.interp.ensure_gui(line)
            result = gui.module_function(obj.name, name, [], line)
            if result is _NOT_HANDLED:
                raise CompileError(
                    f"unknown function '{obj.name}.{name}'", line)
            return result
        if isinstance(obj, AbasicObject):
            return obj.member(name, line)
        if hasattr(obj, "member"):
            return obj.member(name, line)
        raise RuntimeAbasicError(
            "TypeException", f"value has no property '{name}'", line)

    def pseudo(self, name):
        interp = self.interp
        if name == "ERR" or name == "ERROR":
            from .interpreter import ErrObject
            return ErrObject(interp)
        if name == "EVENT":
            from .interpreter import EventObject
            return EventObject(interp)
        if name == "MOUSE":
            from .interpreter import MouseObject
            return MouseObject(interp.ensure_gui(0))
        if name == "APP":
            return _AppPseudo()
        if name == "CODE":
            return _CodePseudo()
        if name in ("FILEDIALOG", "COLORDIALOG", "FONTDIALOG"):
            return _DialogPseudo(name)
        module = interp.modules.get(name)
        if module is not None:
            return _PseudoModule(module)
        if name in GUI_MODULE_PREFIXES:
            return _GuiPseudo(name)
        raise CompileError(f"unknown module '{name}'", 0)

    def argat(self, which, index, line=0):
        module = self.interp.modules[which]
        if isinstance(index, bool) or not isinstance(index, int):
            raise RuntimeAbasicError(
                "TypeException", "argument index must be INTEGER", line)
        if not (0 <= index < len(module.program_args)):
            raise RuntimeAbasicError(
                "IndexException", f"argument index {index} out of range",
                line)
        return module.program_args[index]

    def event_cancel(self, value, line=0):
        self.interp.assign(
            ast.MemberExpr(ast.NameExpr("EVENT", line), "CANCEL", line),
            value, self.interp.global_scope, line)

    # ----------------------------------------------------------- value ops
    def binop(self, op, left, right, line=0):
        fn = _NUM_OPS.get(op)
        if fn is not None:
            tl = type(left)
            if tl is int or tl is float:
                tr = type(right)
                if tr is int or tr is float:
                    return fn(left, right)
            if tl is str and type(right) is str:
                return fn(left, right)
        elif op == "/":
            tl = type(left)
            if tl is int or tl is float:
                tr = type(right)
                if tr is int or tr is float:
                    if right == 0:
                        raise RuntimeAbasicError(
                            "DivisionByZeroException", "division by zero",
                            line)
                    return left / right
        return self.interp.binary(op, left, right, line)

    def truthy(self, value, line=0):
        if value is True:
            return True
        if value is False:
            return False
        return self.interp.truthy(value, line)

    def not_(self, value, line=0):
        if value is True:
            return False
        if value is False:
            return True
        return not self.interp.truthy(value, line)

    def aget(self, obj, index, line=0):
        from .values import typeof
        if isinstance(obj, AbasicList):
            if isinstance(index, bool) or not isinstance(index, int):
                raise RuntimeAbasicError(
                    "TypeException", "list index must be an INTEGER", line)
            if not (0 <= index < len(obj.items)):
                raise RuntimeAbasicError(
                    "IndexException", f"list index {index} out of range",
                    line)
            return obj.items[index]
        if isinstance(obj, AbasicDict):
            if not isinstance(index, str):
                raise RuntimeAbasicError(
                    "TypeException", "dictionary index must be a STRING",
                    line)
            if index not in obj.data:
                raise RuntimeAbasicError(
                    "KeyException", f"no key '{index}' in dictionary",
                    line)
            return obj.data[index]
        if isinstance(obj, str):
            if isinstance(index, bool) or not isinstance(index, int):
                raise RuntimeAbasicError(
                    "TypeException", "string index must be an INTEGER",
                    line)
            if not (0 <= index < len(obj)):
                raise RuntimeAbasicError(
                    "IndexException", f"string index {index} out of range",
                    line)
            return obj[index]
        if isinstance(obj, (bytes, bytearray)):
            if isinstance(index, bool) or not isinstance(index, int):
                raise RuntimeAbasicError(
                    "TypeException", "bytes index must be an INTEGER", line)
            if not (0 <= index < len(obj)):
                raise RuntimeAbasicError(
                    "IndexException", f"bytes index {index} out of range",
                    line)
            return obj[index]
        raise RuntimeAbasicError(
            "TypeException", f"{typeof(obj)} is not indexable", line)

    def aset(self, obj, index, value, line=0):
        self.interp.store_index(obj, index, value, line)

    def cast(self, value, vtype, what="variable", line=0):
        if vtype == "INTEGER":
            if type(value) is int:
                return value
        elif vtype == "NUMBER":
            if type(value) is float or type(value) is int:
                return float(value)
        elif vtype == "STRING":
            if type(value) is str:
                return value
        elif vtype == "BOOLEAN":
            if type(value) is bool:
                return value
        elif vtype in ("FILE", "DB", "OBJECT", "DATE", "TIME", "DATETIME"):
            return value
        value = type_check(value, vtype, what, line)
        if vtype == "NUMBER" and isinstance(value, int) \
                and not isinstance(value, bool):
            value = float(value)
        return value

    def dflt(self, vtype):
        from .values import default_value
        return default_value(vtype)

    def list(self, items, line=0):
        return AbasicList(list(items))

    def dict(self, pairs, line=0):
        result = AbasicDict()
        for key, value in pairs:
            result.data[key] = value
        return result

    def interp_str(self, parts, line=0):
        out = []
        for part in parts:
            if isinstance(part, str):
                out.append(part)
            elif isinstance(part, bool):
                out.append("TRUE" if part else "FALSE")
            elif part is None:
                out.append("NULL")
            else:
                from .values import abasic_repr
                out.append(abasic_repr(part))
        return "".join(out)

    def print(self, args, line=0):
        from .values import abasic_repr
        print(" ".join(abasic_repr(v) for v in args),
              file=self.interp.out)

    def input_raw(self, prompt, question, types, line=0):
        return self.interp._input_read(prompt or "", question, types, line)

    # ---------------------------------------------------------- statements
    def win(self, name, width, height, title, line=0):
        gui = self.interp.ensure_gui(line)
        gui.create_window(str(name), width, height, str(title), line)

    def wcontrol(self, ctype, x, y, w, h, name, parent, line=0):
        gui = self.interp.ensure_gui(line)
        if isinstance(parent, int) and not isinstance(parent, bool):
            parent = str(parent)
        gui.create_control(ctype, x, y, w, h, parent, str(name), line)

    def openfile(self, path, mode, line=0):
        from .values import AbasicFile
        return AbasicFile(str(path), str(mode).upper(), line)

    def closefile(self, handle, line=0):
        if handle is not None:
            handle.call("CLOSE", [], line)

    def writefile(self, handle, value, line=0):
        if handle is None:
            raise RuntimeAbasicError(
                "NullReferenceException", "NULL file handle", line)
        handle.call("WRITE", [value], line)

    def wait(self, line=0):
        self.interp.exec_stmt(ast.WaitStmt(line=line),
                              self.interp.global_scope)

    def end(self, line=0):
        if self.interp.gui is not None:
            self.interp.gui.end_program()
        raise ExitProgram()

    def run_init(self, instance, args, line=0):
        if not args and getattr(type(instance), "init", None) is None:
            return
        init = getattr(type(instance), "init", None)
        if init is None:
            raise RuntimeAbasicError(
                "ArgumentException",
                f"{instance.class_name} has no constructor but "
                f"{len(args)} argument(s) were given", line)
        try:
            init(instance, *args)
        except TypeError as exc:
            message = str(exc)
            if "positional argument" in message or \
                    "missing" in message and "argument" in message:
                raise RuntimeAbasicError(
                    "ArgumentException",
                    f"{instance.class_name}: {message}", line) from None
            raise

    def py_class(self, name, line=0):
        cls = self.py_classes.get(name)
        if cls is None:
            raise CompileError(f"unknown class '{name}'", line)
        return cls

    def const(self, name):
        from .builtins import BUILTIN_CONSTANTS
        return BUILTIN_CONSTANTS[name]

    def const_assign(self, name, value, line=0):
        raise CompileError(f"constant '{name}' cannot be reassigned", line)

    def mset(self, obj, name, value, line=0):
        if obj is None:
            raise RuntimeAbasicError(
                "NullReferenceException",
                f"NULL used as an object (member '{name}')", line)
        if hasattr(obj, "fields"):
            obj.fields[name] = value
            return
        raise RuntimeAbasicError(
            "GuiException", "cannot assign to this expression", line)

    def anew(self, cls, args, line=0):
        try:
            return cls(*args)
        except RuntimeAbasicError:
            raise
        except TypeError as exc:
            raise RuntimeAbasicError(
                "ArgumentException",
                f"NEW {getattr(cls, 'name', cls).__name__ if isinstance(cls, type) else cls}: {exc}",
                line) from None

    def last_error(self, exc):
        self.interp.last_error = exc

    def matches(self, exc, type_name):
        kind = getattr(exc, "kind", "CompileError")
        return type_name == "Exception" or kind == type_name

    def exc_message(self, exc):
        return getattr(exc, "message", str(exc))

    def shutdown(self):
        self.interp.shutdown_gui()
        os.chdir(self._prev_cwd)


class _PseudoModule:
    """Wraps a stdlib module object for member/method dispatch."""

    def __init__(self, module):
        self.module = module

    def member(self, name, line=None):
        return self.module.member(name, line)

    def call(self, name, args, line=None):
        return self.module.call(name, args, line)


def _code_function(gui, name, args, line):
    from .gui import codeeditor
    return codeeditor.function(gui, name, args, line)


def _lit(value):
    """Wrap an evaluated value into a literal AST node."""
    if value is None:
        return ast.NullLit(line=0)
    if isinstance(value, bool):
        return ast.BoolLit(value=value, line=0)
    if isinstance(value, int):
        return ast.IntLit(value=value, line=0)
    if isinstance(value, float):
        return ast.NumLit(value=value, line=0)
    if isinstance(value, str):
        return ast.StrLit(value=value, line=0)
    if isinstance(value, AbasicList):
        return ast.ListLit(items=[_lit(v) for v in value.items], line=0)
    if isinstance(value, AbasicDict):
        return ast.DictLit(keys=[_lit(k) for k in value.data],
                           values=[_lit(v) for v in value.data.values()],
                           line=0)
    return RawLit(value)
