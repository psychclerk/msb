"""Runtime value model for ABasic.

ABasic values map onto Python values:

    INTEGER  -> int        NUMBER   -> float     STRING  -> str
    BOOLEAN  -> bool       NULL     -> None      BYTES   -> bytes
    DATE     -> datetime.date (wrapped in AbasicDate where time matters)
    TIME     -> datetime.time  DATETIME -> datetime.datetime
    LIST     -> AbasicList  DICT     -> AbasicDict
    FILE     -> AbasicFile  DB       -> AbasicDatabase

Wrapper classes exist so ABasic methods (``colors.ADD``) and reference
semantics (lists/dicts pass by reference) behave exactly as specified.
"""

from __future__ import annotations

import datetime as _dt
import sqlite3 as _sqlite3

from .errors import RuntimeAbasicError

TYPE_INTEGER = "INTEGER"
TYPE_NUMBER = "NUMBER"
TYPE_STRING = "STRING"
TYPE_BOOLEAN = "BOOLEAN"
TYPE_DATE = "DATE"
TYPE_TIME = "TIME"
TYPE_DATETIME = "DATETIME"
TYPE_LIST = "LIST"
TYPE_DICT = "DICT"
TYPE_BYTES = "BYTES"
TYPE_FILE = "FILE"
TYPE_DB = "DB"
TYPE_MODULE = "MODULE"
TYPE_NULL = "NULL"


def typeof(value) -> str:
    if value is None:
        return TYPE_NULL
    if isinstance(value, bool):
        return TYPE_BOOLEAN
    if isinstance(value, int):
        return TYPE_INTEGER
    if isinstance(value, float):
        return TYPE_NUMBER
    if isinstance(value, str):
        return TYPE_STRING
    if isinstance(value, AbasicList):
        return TYPE_LIST
    if isinstance(value, AbasicDict):
        return TYPE_DICT
    if isinstance(value, (bytes, bytearray)):
        return TYPE_BYTES
    if isinstance(value, _dt.datetime):
        return TYPE_DATETIME
    if isinstance(value, _dt.date):
        return TYPE_DATE
    if isinstance(value, _dt.time):
        return TYPE_TIME
    if isinstance(value, AbasicFile):
        return TYPE_FILE
    if isinstance(value, AbasicDatabase):
        return TYPE_DB
    if isinstance(value, AbasicObject):
        return value.abasic_type()
    return TYPE_NULL


def type_check(value, vtype: str, what: str, line: int | None = None):
    """Validate that *value* is assignable to declared type *vtype*.

    NULL is assignable to any declared variable (nullable storage, spec
    section 35): it is stored as NULL so ``ISNULL(var)`` can test it.
    Using a NULL value in an operation raises NullReferenceException at
    the point of use.
    """
    if value is None:
        return value
    if vtype == TYPE_INTEGER:
        if type(value) is int:
            return value
        if isinstance(value, bool) or not isinstance(value, int):
            raise RuntimeAbasicError(
                "TypeException", f"{what}: expected INTEGER, got {typeof(value)}",
                line)
        return value
    if vtype == TYPE_NUMBER:
        if type(value) is float:
            return value
        if type(value) is int:
            return float(value)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise RuntimeAbasicError(
                "TypeException", f"{what}: expected NUMBER, got {typeof(value)}",
                line)
        return float(value)
    if vtype == TYPE_STRING:
        if type(value) is str:
            return value
        if not isinstance(value, str):
            raise RuntimeAbasicError(
                "TypeException", f"{what}: expected STRING, got {typeof(value)}",
                line)
        return value
    if vtype == TYPE_BOOLEAN:
        if type(value) is bool:
            return value
        if not isinstance(value, bool):
            raise RuntimeAbasicError(
                "TypeException", f"{what}: expected BOOLEAN, got {typeof(value)}",
                line)
        return value
    if vtype in (TYPE_DATE, TYPE_TIME, TYPE_DATETIME):
        import datetime as _dtmod
        expected = {TYPE_DATE: _dtmod.date, TYPE_TIME: _dtmod.time,
                    TYPE_DATETIME: _dtmod.datetime}[vtype]
        if not isinstance(value, expected):
            raise RuntimeAbasicError(
                "TypeException", f"{what}: expected {vtype}, got {typeof(value)}",
                line)
        return value
    if vtype == TYPE_LIST:
        if not isinstance(value, AbasicList):
            raise RuntimeAbasicError(
                "TypeException", f"{what}: expected LIST, got {typeof(value)}",
                line)
        return value
    if vtype == TYPE_DICT:
        if not isinstance(value, AbasicDict):
            raise RuntimeAbasicError(
                "TypeException", f"{what}: expected DICT, got {typeof(value)}",
                line)
        return value
    if vtype == TYPE_BYTES:
        if not isinstance(value, (bytes, bytearray)):
            raise RuntimeAbasicError(
                "TypeException", f"{what}: expected BYTES, got {typeof(value)}",
                line)
        return bytes(value)
    if vtype == TYPE_FILE:
        if not isinstance(value, AbasicFile):
            raise RuntimeAbasicError(
                "TypeException", f"{what}: expected FILE, got {typeof(value)}",
                line)
        return value
    if vtype == TYPE_DB:
        if not isinstance(value, AbasicDatabase):
            raise RuntimeAbasicError(
                "TypeException", f"{what}: expected DB, got {typeof(value)}",
                line)
        return value
    if vtype == TYPE_MODULE:
        if not isinstance(value, PyObjectValue):
            raise RuntimeAbasicError(
                "TypeException",
                f"{what}: expected MODULE, got {typeof(value)}", line)
        return value
    return value


def default_value(vtype: str):
    if vtype == TYPE_INTEGER:
        return 0
    if vtype == TYPE_NUMBER:
        return 0.0
    if vtype == TYPE_STRING:
        return ""
    if vtype == TYPE_BOOLEAN:
        return False
    if vtype == TYPE_LIST:
        return AbasicList()
    if vtype == TYPE_DICT:
        return AbasicDict()
    if vtype == TYPE_BYTES:
        return b""
    return None  # FILE, DB stay NULL until assigned


class AbasicList:
    """Ordered, zero-based, mutable list with the specified method set."""

    __slots__ = ("items",)

    def __init__(self, items=None):
        self.items = list(items) if items is not None else []

    def call(self, name: str, args: list, line: int | None = None):
        n = len(args)
        if name == "ADD" and n == 1:
            self.items.append(args[0])
            return None
        if name == "INSERT" and n == 2:
            index = self._int(args[0], "INSERT index", line)
            self.items.insert(index, args[1])
            return None
        if name == "REMOVE" and n == 1:
            index = self._int(args[0], "REMOVE index", line)
            if not (0 <= index < len(self.items)):
                raise RuntimeAbasicError("IndexException",
                                        f"list index {index} out of range",
                                        line)
            return self.items.pop(index)
        if name == "CLEAR" and n == 0:
            self.items.clear()
            return None
        if name == "INDEX" and n == 1:
            try:
                return self.items.index(args[0])
            except ValueError:
                return -1
        if name == "COUNT" and n == 0:
            return len(self.items)
        raise RuntimeAbasicError(
            "TypeException", f"LIST has no method {name} taking {n} argument(s)",
            line)

    @property
    def count(self) -> int:
        return len(self.items)

    def _int(self, value, what, line):
        if isinstance(value, bool) or not isinstance(value, int):
            raise RuntimeAbasicError(
                "TypeException", f"{what} must be an INTEGER", line)
        return value

    def __repr__(self):  # pragma: no cover
        return f"[{', '.join(repr(abasic_repr(i)) for i in self.items)}]"


class AbasicDict:
    """Key-value collection with unique string keys."""

    __slots__ = ("data",)

    def __init__(self, mapping=None):
        self.data = dict(mapping) if mapping else {}

    def call(self, name: str, args: list, line: int | None = None):
        n = len(args)
        if name == "ADD" and n == 2:
            key = self._key(args[0], line)
            if key in self.data:
                raise RuntimeAbasicError(
                    "KeyException", f"dictionary key '{key}' already exists",
                    line)
            self.data[key] = args[1]
            return None
        if name == "REMOVE" and n == 1:
            key = self._key(args[0], line)
            if key not in self.data:
                raise RuntimeAbasicError(
                    "KeyException", f"dictionary key '{key}' not found", line)
            del self.data[key]
            return None
        if name == "CLEAR" and n == 0:
            self.data.clear()
            return None
        if name == "CONTAINS" and n == 1:
            return self._key(args[0], line) in self.data
        if name == "KEYS" and n == 0:
            return AbasicList(list(self.data.keys()))
        if name == "VALUES" and n == 0:
            return AbasicList(list(self.data.values()))
        if name == "COUNT" and n == 0:
            return len(self.data)
        raise RuntimeAbasicError(
            "TypeException", f"DICT has no method {name} taking {n} argument(s)",
            line)

    @property
    def count(self) -> int:
        return len(self.data)

    def _key(self, value, line):
        if isinstance(value, bool):
            return "TRUE" if value else "FALSE"
        if isinstance(value, (int, float, str)):
            return value
        raise RuntimeAbasicError("TypeException",
                                "dictionary keys must be STRING or NUMBER",
                                line)

    def __repr__(self):  # pragma: no cover
        inner = ", ".join(f"{k!r}: {abasic_repr(v)}"
                          for k, v in self.data.items())
        return "{" + inner + "}"


class AbasicObject:
    """Base for runtime objects exposed to ABasic code."""

    def abasic_type(self) -> str:  # pragma: no cover - overridden
        return "OBJECT"

    def call(self, name: str, args: list, line: int | None = None):
        raise RuntimeAbasicError(
            "TypeException",
            f"{self.abasic_type()} has no method {name}", line)

    def member(self, name: str, line: int | None = None):
        raise RuntimeAbasicError(
            "TypeException", f"{self.abasic_type()} has no property {name}",
            line)


class AbasicInstance(AbasicObject):
    """An instance of an ABasic CLASS.

    Fields live in ``fields``; method dispatch and ``ME`` binding are
    delegated to the interpreter, which owns the class declarations.
    """

    def __init__(self, cls_name: str, interp=None):
        self.cls_name = cls_name
        self.fields: dict = {}
        self.interp = interp

    def abasic_type(self) -> str:
        return self.cls_name

    def member(self, name: str, line: int | None = None):
        if name in self.fields:
            return self.fields[name]
        if self.interp is not None and \
                self.interp.class_has_method(self.cls_name, name):
            raise RuntimeAbasicError(
                "TypeException",
                f"'{name}' is a method of {self.cls_name}; call it as "
                f".{name}(...)", line)
        return super().member(name, line)

    def call(self, name: str, args: list, line: int | None = None):
        if self.interp is None:  # pragma: no cover - defensive
            raise RuntimeAbasicError("TypeException",
                                     "instance has no interpreter", line)
        return self.interp.call_instance_method(self, name, args, line)

    def __repr__(self):  # pragma: no cover - debugging aid
        return f"<{self.cls_name} instance>"


class PyObjectValue(AbasicObject):
    """Python module or object bound by IMPORT.

    Members are read with ``.name`` and called with ``.name(args)``.
    Arguments are converted from ABasic to Python values and results
    back, so lists, dictionaries and scalars pass through seamlessly.
    """

    def __init__(self, obj):
        self.obj = obj

    def abasic_type(self) -> str:
        return TYPE_MODULE

    def label(self) -> str:
        return getattr(self.obj, "__name__", None) or type(self.obj).__name__

    def member(self, name: str, line: int | None = None):
        try:
            attr = getattr(self.obj, name)
        except AttributeError:
            raise RuntimeAbasicError(
                "MemberException",
                f"module '{self.label()}' has no member '{name}'", line) \
                from None
        return from_native(attr)

    def call(self, name: str, args: list, line: int | None = None):
        attr = getattr(self.obj, name, None)
        if attr is None or not callable(attr):
            raise RuntimeAbasicError(
                "MemberException",
                f"module '{self.label()}' has no function '{name}'", line)
        py_args = [to_native(a) for a in args]
        try:
            result = attr(*py_args)
        except RuntimeAbasicError:
            raise
        except Exception as exc:
            raise RuntimeAbasicError(
                "ExternalException",
                f"{self.label()}.{name} failed: {exc}", line) from exc
        return from_native(result)

    def __repr__(self):  # pragma: no cover
        return f"<MODULE {self.label()}>"


def from_native(value, line: int | None = None):
    """Convert a plain Python value to its ABasic representation."""
    if value is None or isinstance(value, (bool, int, float, str,
                                           bytes, bytearray)):
        return value
    if isinstance(value, (AbasicList, AbasicDict, AbasicObject)):
        return value
    if isinstance(value, (_dt.datetime, _dt.date, _dt.time)):
        return value
    if isinstance(value, (list, tuple)):
        return AbasicList([from_native(v, line) for v in value])
    if isinstance(value, dict):
        return AbasicDict({str(k): from_native(v, line)
                           for k, v in value.items()})
    return PyObjectValue(value)


def to_native(value, line: int | None = None):
    """Convert an ABasic value to a plain Python value."""
    if isinstance(value, AbasicList):
        return [to_native(v, line) for v in value.items]
    if isinstance(value, AbasicDict):
        return {k: to_native(v, line) for k, v in value.data.items()}
    if isinstance(value, PyObjectValue):
        return value.obj
    return value


class AbasicFile(AbasicObject):
    """Open file handle. Modes: READ, WRITE, APPEND, READWRITE."""

    MODES = {"READ": "r", "WRITE": "w", "APPEND": "a", "READWRITE": "r+"}

    def __init__(self, path: str, mode: str, line: int | None = None):
        self.path = path
        self.mode = mode
        self.binary = False
        if mode not in self.MODES:
            raise RuntimeAbasicError(
                "ArgumentException",
                f"unknown file mode '{mode}' (use READ, WRITE, APPEND, READWRITE)",
                line)
        py_mode = self.MODES[mode]
        if "b" in mode.upper() and mode != "READWRITE":
            pass
        try:
            self.handle = open(path, py_mode, encoding="utf-8")
        except FileNotFoundError:
            raise RuntimeAbasicError("FileNotFoundException",
                                    f"file not found: {path}", line) from None
        except PermissionError:
            raise RuntimeAbasicError("IOException",
                                    f"permission denied: {path}", line) from None
        except OSError as exc:
            raise RuntimeAbasicError("IOException",
                                    f"cannot open {path}: {exc}", line) from None

    def abasic_type(self) -> str:
        return TYPE_FILE

    def _require(self, read: bool, write: bool, line):
        if self.handle is None or self.handle.closed:
            raise RuntimeAbasicError("IOException", "file is closed", line)
        if read and self.mode not in ("READ", "READWRITE"):
            raise RuntimeAbasicError(
                "IOException", f"file not opened for reading (mode {self.mode})",
                line)
        if write and self.mode not in ("WRITE", "APPEND", "READWRITE"):
            raise RuntimeAbasicError(
                "IOException", f"file not opened for writing (mode {self.mode})",
                line)

    def call(self, name: str, args: list, line: int | None = None):
        n = len(args)
        if name == "READ" and n == 0:
            self._require(read=True, write=False, line=line)
            return self.handle.read()
        if name == "READLINE" and n == 0:
            self._require(read=True, write=False, line=line)
            text = self.handle.readline()
            return text[:-1] if text.endswith("\n") else (text or None)
        if name == "WRITE" and n == 1:
            self._require(read=False, write=True, line=line)
            self.handle.write(str(args[0]))
            return None
        if name == "WRITELINE" and n == 1:
            self._require(read=False, write=True, line=line)
            self.handle.write(str(args[0]) + "\n")
            return None
        if name == "CLOSE" and n == 0:
            if self.handle is not None and not self.handle.closed:
                self.handle.close()
            return None
        if name == "EOF" and n == 0:
            self._require(read=True, write=False, line=line)
            pos = self.handle.tell()
            end = self.handle.seek(0, 2)
            self.handle.seek(pos)
            return pos >= end
        if name == "SIZE" and n == 0:
            pos = self.handle.tell()
            size = self.handle.seek(0, 2)
            self.handle.seek(pos)
            return size
        return super().call(name, args, line)

    def member(self, name: str, line: int | None = None):
        if name == "PATH":
            return self.path
        return super().member(name, line)


class AbasicDatabase(AbasicObject):
    """SQLite connection wrapper."""

    def __init__(self, path: str, line: int | None = None):
        try:
            self.conn = _sqlite3.connect(path, isolation_level=None)
            self.conn.row_factory = _sqlite3.Row
        except _sqlite3.Error as exc:
            raise RuntimeAbasicError("DatabaseException",
                                    f"cannot open database {path}: {exc}",
                                    line) from None
        self.path = path
        self._in_transaction = False

    def abasic_type(self) -> str:
        return TYPE_DB

    def call(self, name: str, args: list, line: int | None = None):
        n = len(args)
        if name == "EXECUTE" and n >= 1:
            sql, params = self._sql(args)
            try:
                cur = self.conn.execute(sql, params)
                if not self._in_transaction:
                    self.conn.commit()
                return cur.rowcount if cur.rowcount >= 0 else None
            except _sqlite3.Error as exc:
                raise RuntimeAbasicError("DatabaseException", str(exc), line) from None
        if name == "QUERY" and n >= 1:
            sql, params = self._sql(args)
            try:
                cur = self.conn.execute(sql, params)
                rows = AbasicList()
                for row in cur.fetchall():
                    rows.items.append(AbasicDict({k: row[k] for k in row.keys()}))
                return rows
            except _sqlite3.Error as exc:
                raise RuntimeAbasicError("DatabaseException", str(exc), line) from None
        if name == "BEGIN" and n == 0:
            if self._in_transaction:
                raise RuntimeAbasicError("DatabaseException",
                                        "transaction already open", line)
            self.conn.execute("BEGIN")
            self._in_transaction = True
            return None
        if name == "COMMIT" and n == 0:
            try:
                self.conn.commit()
                self._in_transaction = False
                return None
            except _sqlite3.Error as exc:
                raise RuntimeAbasicError("DatabaseException", str(exc), line) from None
        if name == "ROLLBACK" and n == 0:
            try:
                self.conn.rollback()
                self._in_transaction = False
                return None
            except _sqlite3.Error as exc:
                raise RuntimeAbasicError("DatabaseException", str(exc), line) from None
        if name == "CLOSE" and n == 0:
            self.conn.close()
            return None
        if name == "LASTINSERTID" and n == 0:
            cur = self.conn.execute("SELECT last_insert_rowid()")
            return cur.fetchone()[0]
        return super().call(name, args, line)

    @staticmethod
    def _sql(args):
        sql = args[0]
        if not isinstance(sql, str):
            raise RuntimeAbasicError("TypeException",
                                    "SQL statement must be a STRING")
        params = [a for a in args[1:]]
        return sql, params

    def member(self, name: str, line: int | None = None):
        if name == "PATH":
            return self.path
        return super().member(name, line)


def abasic_repr(value) -> str:
    """Readable rendering used by PRINT."""
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, float):
        if value == int(value) and abs(value) < 1e15:
            return str(value)
        return repr(value)
    if isinstance(value, AbasicList):
        return repr(value)
    if isinstance(value, AbasicDict):
        return repr(value)
    if isinstance(value, _dt.datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, _dt.date):
        return value.isoformat()
    if isinstance(value, _dt.time):
        return value.isoformat()
    if isinstance(value, bytes):
        return f"<BYTES {len(value)}>"
    if isinstance(value, AbasicFile):
        return f"<FILE {value.path}>"
    if isinstance(value, AbasicDatabase):
        return f"<DB {value.path}>"
    if isinstance(value, PyObjectValue):
        return repr(value)
    return str(value)
