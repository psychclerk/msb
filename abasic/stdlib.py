"""Standard library modules for ABasic (spec sections 8-12, 31).

Each module supports:
- property access      ``ENV.OS`` / ``KWARGS.COUNT``
- function calls       ``JSON.PARSE(text)`` / ``HTTP.GET(url)``
- command statements   ``LOG.INFO "started"`` / ``ZIP.ADD "a.zip", "f.txt"``
"""

from __future__ import annotations

import datetime as _dt
import json as _json
import csv as _csv
import os as _os
import re as _re
import sqlite3 as _sqlite3
import subprocess as _subprocess
import sys as _sys
import tempfile as _tempfile
import threading as _threading
import time as _time
import urllib.parse as _urlparse
import urllib.request as _urllib_request
import zipfile as _zipfile

from .errors import AbasicError, RuntimeAbasicError
from .values import AbasicDict, AbasicList


class Module:
    name = "MODULE"

    def member(self, prop: str, line: int | None = None):
        raise RuntimeAbasicError(
            "TypeException",
            f"module {self.name} has no property {prop}", line)

    def call(self, func: str, args: list, line: int | None = None):
        raise RuntimeAbasicError(
            "CompileError",
            f"module {self.name} has no function {func}", line)

    def command(self, cmd: str, args: list, line: int | None = None):
        return self.call(cmd, args, line)

    @staticmethod
    def _arg(args, index, what, line, types=None):
        if index >= len(args):
            raise RuntimeAbasicError("ArgumentException",
                                    f"{what}: missing argument", line)
        value = args[index]
        if types and not isinstance(value, types):
            raise RuntimeAbasicError("TypeException",
                                    f"{what}: wrong argument type", line)
        return value


class EnvModule(Module):
    name = "ENV"

    def member(self, prop, line=None):
        if prop == "OS":
            return _sys.platform
        if prop == "ARCH":
            import platform
            return platform.machine()
        if prop == "APPDIR":
            import abasic.main as main_mod
            return main_mod.current_script_dir()
        if prop == "EXEDIR":
            return _os.path.dirname(_sys.executable)
        if prop == "TEMP":
            return _tempfile.gettempdir()
        if prop == "HOME":
            return _os.path.expanduser("~")
        if prop == "USER":
            return _os.environ.get("USER") or _os.environ.get("USERNAME") or ""
        if prop == "CWD":
            return _os.getcwd()
        return super().member(prop, line)

    def call(self, func, args, line=None):
        if func == "GETVAR" and len(args) == 1:
            return _os.environ.get(str(args[0]))
        if func == "SETVAR" and len(args) == 2:
            _os.environ[str(args[0])] = str(args[1])
            return None
        return super().call(func, args, line)


class ArgsModule(Module):
    """ARGS exposes the full process argv; KWARGS exposes the program's
    own command-line arguments (everything after the script name)."""

    name = "ARGS"

    def __init__(self):
        self.program_args: list[str] = []

    def _values(self) -> AbasicList:
        return AbasicList(list(self.program_args))

    def member(self, prop, line=None):
        if prop == "COUNT":
            return len(self.program_args)
        if prop == "SCRIPT":
            return self.program_args[0] if self.program_args else ""
        return super().member(prop, line)

    def call(self, func, args, line=None):
        if func == "GET" and len(args) == 1:
            index = int(args[0])
            if not (0 <= index < len(self.program_args)):
                raise RuntimeAbasicError("IndexException",
                                        f"argument index {index} out of range",
                                        line)
            return self.program_args[index]
        return super().call(func, args, line)


class KwargsModule(ArgsModule):
    name = "KWARGS"


class FileModule(Module):
    name = "FILE"

    def call(self, func, args, line=None):
        if func == "READ" and len(args) == 1:
            path = self._arg(args, 0, "FILE.READ", line, str)
            try:
                with open(path, "r", encoding="utf-8") as handle:
                    return handle.read()
            except FileNotFoundError:
                raise RuntimeAbasicError("FileNotFoundException",
                                        f"file not found: {path}", line) from None
            except OSError as exc:
                raise RuntimeAbasicError("IOException", str(exc), line) from None
        if func == "WRITE" and len(args) == 2:
            path = self._arg(args, 0, "FILE.WRITE", line, str)
            try:
                with open(path, "w", encoding="utf-8",
                          newline="") as handle:
                    handle.write(str(args[1]))
                return None
            except OSError as exc:
                raise RuntimeAbasicError("IOException", str(exc), line) from None
        if func == "READBYTES" and len(args) == 1:
            path = self._arg(args, 0, "FILE.READBYTES", line, str)
            try:
                with open(path, "rb") as handle:
                    return handle.read()
            except FileNotFoundError:
                raise RuntimeAbasicError("FileNotFoundException",
                                        f"file not found: {path}", line) from None
            except OSError as exc:
                raise RuntimeAbasicError("IOException", str(exc), line) from None
        if func == "WRITEBYTES" and len(args) == 2:
            path = self._arg(args, 0, "FILE.WRITEBYTES", line, str)
            data = self._arg(args, 1, "FILE.WRITEBYTES", line, (bytes, bytearray))
            try:
                with open(path, "wb") as handle:
                    handle.write(data)
                return None
            except OSError as exc:
                raise RuntimeAbasicError("IOException", str(exc), line) from None
        if func == "EXISTS" and len(args) == 1:
            return _os.path.exists(str(args[0]))
        if func == "DELETE" and len(args) == 1:
            path = str(args[0])
            try:
                _os.remove(path)
                return None
            except FileNotFoundError:
                raise RuntimeAbasicError("FileNotFoundException",
                                        f"file not found: {path}", line) from None
            except OSError as exc:
                raise RuntimeAbasicError("IOException", str(exc), line) from None
        if func == "COPY" and len(args) == 2:
            import shutil
            shutil.copyfile(str(args[0]), str(args[1]))
            return None
        if func == "MOVE" and len(args) == 2:
            import shutil
            shutil.move(str(args[0]), str(args[1]))
            return None
        if func == "SIZE" and len(args) == 1:
            try:
                return _os.path.getsize(str(args[0]))
            except OSError as exc:
                raise RuntimeAbasicError("IOException", str(exc), line) from None
        if func == "NAME" and len(args) == 1:
            return _os.path.basename(str(args[0]))
        if func == "EXTENSION" and len(args) == 1:
            return _os.path.splitext(str(args[0]))[1].lstrip(".")
        if func == "LINES" and len(args) == 1:
            path = self._arg(args, 0, "FILE.LINES", line, str)
            try:
                with open(path, "r", encoding="utf-8") as handle:
                    return AbasicList(handle.read().splitlines())
            except FileNotFoundError:
                raise RuntimeAbasicError("FileNotFoundException",
                                        f"file not found: {path}", line) from None
        return super().call(func, args, line)

    def command(self, cmd, args, line=None):
        return self.call(cmd, args, line)


class DirModule(Module):
    name = "DIR"

    def call(self, func, args, line=None):
        if func == "EXISTS" and len(args) == 1:
            return _os.path.isdir(str(args[0]))
        if func == "CREATE" and len(args) == 1:
            _os.makedirs(str(args[0]), exist_ok=True)
            return None
        if func == "DELETE" and len(args) == 1:
            import shutil
            shutil.rmtree(str(args[0]), ignore_errors=False)
            return None
        if func == "LIST" and len(args) == 1:
            path = str(args[0])
            try:
                return AbasicList(sorted(_os.listdir(path)))
            except FileNotFoundError:
                raise RuntimeAbasicError("FileNotFoundException",
                                        f"directory not found: {path}",
                                        line) from None
        if func == "CURRENT" and len(args) == 0:
            return _os.getcwd()
        if func == "CHANGE" and len(args) == 1:
            _os.chdir(str(args[0]))
            return None
        return super().call(func, args, line)

    def command(self, cmd, args, line=None):
        return self.call(cmd, args, line)


class DateModule(Module):
    name = "DATE"

    def member(self, prop, line=None):
        if prop == "TODAY":
            return _dt.date.today()
        if prop == "NOW":
            return _dt.datetime.now()
        return super().member(prop, line)

    def call(self, func, args, line=None):
        from .builtins import call_builtin
        if func in ("ADD", "DIFF", "FORMAT"):
            mapped = {"ADD": "DATEADD", "DIFF": "DATEDIFF", "FORMAT": "FORMATDATE"}[func]
            return call_builtin(mapped, args, line)
        if func == "MAKE" and len(args) == 3:
            return call_builtin("DATE", args, line)
        if func == "PARSE" and len(args) == 2:
            value, fmt = str(args[0]), str(args[1])
            try:
                return _dt.datetime.strptime(value, fmt)
            except ValueError as exc:
                raise RuntimeAbasicError("ValueException",
                                        f"DATE.PARSE: {exc}", line) from None
        return super().call(func, args, line)

    def command(self, cmd, args, line=None):
        return self.call(cmd, args, line)


class TimeModule(Module):
    name = "TIME"

    def member(self, prop, line=None):
        if prop == "NOW":
            return _dt.datetime.now().time()
        return super().member(prop, line)

    def call(self, func, args, line=None):
        from .builtins import call_builtin
        if func == "MAKE" and len(args) == 3:
            return call_builtin("TIME", args, line)
        if func == "FORMAT" and len(args) == 2:
            return call_builtin("FORMATTIME", args, line)
        return super().call(func, args, line)

    def command(self, cmd, args, line=None):
        return self.call(cmd, args, line)


class TimerModule(Module):
    name = "TIMER"

    def __init__(self):
        self._start = _time.monotonic()

    def member(self, prop, line=None):
        if prop == "MILLIS":
            return int((_time.monotonic() - self._start) * 1000)
        if prop == "SECONDS":
            return _time.monotonic() - self._start
        return super().member(prop, line)

    def call(self, func, args, line=None):
        if func == "MILLIS" and len(args) == 0:
            return int((_time.monotonic() - self._start) * 1000)
        if func == "RESET" and len(args) == 0:
            self._start = _time.monotonic()
            return None
        if func == "SLEEP" and len(args) == 1:
            _time.sleep(float(args[0]) / 1000.0)
            return None
        return super().call(func, args, line)

    def command(self, cmd, args, line=None):
        return self.call(cmd, args, line)


class MathModule(Module):
    name = "MATH"

    def member(self, prop, line=None):
        import math as _math
        if prop == "PI":
            return _math.pi
        if prop == "E":
            return _math.e
        return super().member(prop, line)

    def call(self, func, args, line=None):
        from .builtins import call_builtin
        upper = {"SIN", "COS", "TAN", "SQR", "LN", "LOG", "EXP", "ABS",
                 "SGN", "MIN", "MAX", "INT"}
        if func in upper:
            return call_builtin(func, args, line)
        import math as _math
        one = {"FLOOR": _math.floor, "CEIL": _math.ceil, "ROUND": round,
               "SQRT": _math.sqrt, "ATAN": _math.atan, "ASIN": _math.asin,
               "ACOS": _math.acos, "SINH": _math.sinh, "COSH": _math.cosh,
               "TANH": _math.tanh, "DEG": _math.degrees, "RAD": _math.radians}
        if func in one and len(args) == 1:
            try:
                return one[func](float(args[0]))
            except (TypeError, ValueError, OverflowError) as exc:
                raise RuntimeAbasicError("ValueException",
                                        f"MATH.{func}: {exc}", line) from None
        if func == "ATAN2" and len(args) == 2:
            return _math.atan2(float(args[0]), float(args[1]))
        if func == "POW" and len(args) == 2:
            return float(args[0]) ** float(args[1])
        if func == "HYPOT" and len(args) == 2:
            return _math.hypot(float(args[0]), float(args[1]))
        if func == "RANDOM" and len(args) == 2:
            lo, hi = float(args[0]), float(args[1])
            return lo + _rand_random.random() * (hi - lo)
        return super().call(func, args, line)

    def command(self, cmd, args, line=None):
        return self.call(cmd, args, line)


class _Rand:
    """Indirection so tests can seed the RNG deterministically."""
    def __init__(self):
        import random
        self._random = random

    def random(self):
        return self._random.random()

    def seed(self, value):
        self._random.seed(value)


_rand_random = _Rand()


class StringModule(Module):
    name = "STRING"

    def call(self, func, args, line=None):
        from .builtins import call_builtin
        mapped = {"LEN": "STRLEN", "LEFT": "LEFT$", "RIGHT": "RIGHT$",
                  "MID": "MID$", "UPPER": "UPPER$", "LOWER": "LOWER$",
                  "TRIM": "TRIM$", "REPLACE": "REPLACE$", "SPLIT": "SPLIT$",
                  "JOIN": "JOIN$", "INSTR": "INSTR", "CHAR": "CHR$",
                  "FROMNUMBER": "STR$", "TONUMBER": "VAL"}
        if func in mapped:
            return call_builtin(mapped[func], args, line)
        if func == "REPEAT" and len(args) == 2:
            text = str(args[0])
            count = int(args[1])
            if count < 0:
                raise RuntimeAbasicError("ValueException",
                                        "STRING.REPEAT count < 0", line)
            return text * count
        if func == "REVERSE" and len(args) == 1:
            return str(args[0])[::-1]
        if func == "FORMAT" and args:
            template = str(args[0])
            out = template
            for index, value in enumerate(args[1:], start=1):
                out = out.replace("{" + str(index - 1) + "}",
                                  _render(value))
            return out
        return super().call(func, args, line)

    def command(self, cmd, args, line=None):
        return self.call(cmd, args, line)


def _render(value) -> str:
    from .values import abasic_repr
    return abasic_repr(value)


class JsonModule(Module):
    name = "JSON"

    def call(self, func, args, line=None):
        if func == "PARSE" and len(args) == 1:
            try:
                return _json_to_abasic(_json.loads(str(args[0])))
            except _json.JSONDecodeError as exc:
                raise RuntimeAbasicError("ValueException",
                                        f"JSON.PARSE: {exc}", line) from None
        if func in ("STRINGIFY", "TOSTRING") and len(args) == 1:
            try:
                return _json.dumps(_abasic_to_json(args[0]), ensure_ascii=False)
            except (TypeError, ValueError) as exc:
                raise RuntimeAbasicError("ValueException",
                                        f"JSON.STRINGIFY: {exc}", line) from None
        return super().call(func, args, line)

    def command(self, cmd, args, line=None):
        return self.call(cmd, args, line)


def _json_to_abasic(value):
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, list):
        return AbasicList([_json_to_abasic(v) for v in value])
    if isinstance(value, dict):
        return AbasicDict({str(k): _json_to_abasic(v) for k, v in value.items()})
    return value


def _abasic_to_json(value):
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, AbasicList):
        return [_abasic_to_json(v) for v in value.items]
    if isinstance(value, AbasicDict):
        return {str(k): _abasic_to_json(v) for k, v in value.data.items()}
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    from .values import abasic_repr
    return abasic_repr(value)


class CsvModule(Module):
    name = "CSV"

    def call(self, func, args, line=None):
        if func == "READ" and len(args) == 1:
            path = str(args[0])
            try:
                with open(path, "r", encoding="utf-8", newline="") as handle:
                    return AbasicList([AbasicList(row) for row in _csv.reader(handle)])
            except FileNotFoundError:
                raise RuntimeAbasicError("FileNotFoundException",
                                        f"file not found: {path}", line) from None
            except OSError as exc:
                raise RuntimeAbasicError("IOException", str(exc), line) from None
        if func == "READDICT" and len(args) == 1:
            path = str(args[0])
            try:
                with open(path, "r", encoding="utf-8", newline="") as handle:
                    rows = [AbasicDict(row) for row in _csv.DictReader(handle)]
                return AbasicList(rows)
            except FileNotFoundError:
                raise RuntimeAbasicError("FileNotFoundException",
                                        f"file not found: {path}", line) from None
        if func == "WRITE" and len(args) == 2:
            path = str(args[0])
            rows = args[1]
            if not isinstance(rows, AbasicList):
                raise RuntimeAbasicError("TypeException",
                                        "CSV.WRITE expects a LIST of rows", line)
            try:
                with open(path, "w", encoding="utf-8", newline="") as handle:
                    writer = _csv.writer(handle)
                    header_written = False
                    for row in rows.items:
                        if isinstance(row, AbasicList):
                            writer.writerow([_plain(v) for v in row.items])
                        elif isinstance(row, AbasicDict):
                            if not header_written:
                                writer.writerow(list(row.data.keys()))
                                header_written = True
                            writer.writerow([_plain(v) for v in row.data.values()])
                        else:
                            writer.writerow([_plain(row)])
                return None
            except OSError as exc:
                raise RuntimeAbasicError("IOException", str(exc), line) from None
        return super().call(func, args, line)

    def command(self, cmd, args, line=None):
        return self.call(cmd, args, line)


def _plain(value):
    if isinstance(value, AbasicList):
        return [_plain(v) for v in value.items]
    if isinstance(value, AbasicDict):
        return {k: _plain(v) for k, v in value.data.items()}
    return value


class UrlModule(Module):
    name = "URL"

    def call(self, func, args, line=None):
        if func == "PARSE" and len(args) == 1:
            parsed = _urlparse.urlsplit(str(args[0]))
            return AbasicDict({
                "scheme": parsed.scheme, "host": parsed.hostname or "",
                "port": parsed.port if parsed.port else 0,
                "path": parsed.path, "query": parsed.query,
                "fragment": parsed.fragment,
            })
        if func == "ENCODE" and len(args) == 1:
            return _urlparse.quote(str(args[0]), safe="")
        if func == "DECODE" and len(args) == 1:
            return _urlparse.unquote(str(args[0]))
        return super().call(func, args, line)

    def command(self, cmd, args, line=None):
        return self.call(cmd, args, line)


class DbModule(Module):
    name = "DB"

    def call(self, func, args, line=None):
        from .values import AbasicDatabase
        if func == "OPEN" and len(args) == 1:
            return AbasicDatabase(str(args[0]), line)
        return self._command(func, args, line)

    def command(self, cmd, args, line=None):
        return self.call(cmd, args, line)

    def _command(self, cmd, args, line=None):
        from .values import AbasicDatabase, AbasicList

        def db(arg):
            if not isinstance(arg, AbasicDatabase):
                raise RuntimeAbasicError(
                    "TypeException", f"DB.{cmd}: expected a DB handle", line)
            return arg

        if cmd in ("BEGIN", "COMMIT", "ROLLBACK") and len(args) == 1:
            db(args[0]).call(cmd, [], line)
            return None
        if cmd == "EXEC" and len(args) >= 2:
            return db(args[0]).call("EXECUTE", list(args[1:]), line)
        if cmd == "EXECMANY" and len(args) == 3:
            rows = args[2]
            if not isinstance(rows, AbasicList):
                raise RuntimeAbasicError(
                    "TypeException", "DB.EXECMANY: rows must be a LIST of "
                    "LISTs", line)
            conn = db(args[0])
            sql = args[1]
            parameter_rows = [list(row.items) if isinstance(row, AbasicList)
                              else list(row) for row in rows.items]
            try:
                conn.conn.executemany(str(sql), parameter_rows)
                if not conn._in_transaction:
                    conn.conn.commit()
            except _sqlite3.Error as exc:
                raise RuntimeAbasicError(
                    "DatabaseException", f"DB.EXECMANY: {exc}", line) from None
            return None
        if cmd == "LASTID" and len(args) == 1:
            return db(args[0]).call("LASTINSERTID", [], line)
        if cmd == "MIGRATE" and len(args) >= 3:
            conn = db(args[0])
            app = str(args[1])
            version = int(args[2])
            statements = str(args[3]) if len(args) > 3 else ""
            current = 0
            row = conn.conn.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type='table' AND name='abasic_migrations'").fetchone()
            if row is None:
                conn.conn.execute(
                    "CREATE TABLE abasic_migrations ("
                    "app TEXT PRIMARY KEY, version INTEGER NOT NULL)")
            else:
                row = conn.conn.execute(
                    "SELECT version FROM abasic_migrations WHERE app = ?",
                    (app,)).fetchone()
                if row is not None:
                    current = int(row[0])
            if version <= current:
                return False
            for statement in [s for s in statements.split(";") if s.strip()]:
                conn.conn.execute(statement)
            conn.conn.execute(
                "INSERT INTO abasic_migrations (app, version) VALUES (?, ?) "
                "ON CONFLICT(app) DO UPDATE SET version = excluded.version",
                (app, version))
            if not conn._in_transaction:
                conn.conn.commit()
            return True
        return self.call(cmd, args, line)


class HttpModule(Module):
    name = "HTTP"

    def __init__(self):
        self.interp = None

    def call(self, func, args, line=None):
        if func in ("GET", "POST", "PUT", "PATCH", "DELETE"):
            return self._request(func, args, want_body=True, line=line)
        if func == "REQUEST":
            return self._request(None, args, want_body=False, line=line)
        if func == "DOWNLOAD" and len(args) >= 2:
            return self._download(args, line)
        if func == "STREAM" and len(args) >= 2:
            return self._stream(args, line)
        return super().call(func, args, line)

    @staticmethod
    def _options(args):
        """Trailing DICT argument: {TIMEOUT, HEADERS, BODY}."""
        if args and isinstance(args[-1], AbasicDict):
            options = {str(k).upper(): v
                       for k, v in args[-1].data.items()}
            return args[:-1], options
        return args, {}

    def _download(self, args, line):
        url, path = str(args[0]), str(args[1])
        rest, options = self._options(list(args[2:]))
        headers_opt = options.get("HEADERS")
        header_map = self._header_map(headers_opt)
        timeout = float(options.get("TIMEOUT", rest[0] if rest else 30.0))
        request = _urllib_request.Request(url, method="GET",
                                          headers=header_map)
        try:
            total = 0
            with _urllib_request.urlopen(request, timeout=timeout) as response:
                with open(path, "wb") as handle:
                    while True:
                        chunk = response.read(65536)
                        if not chunk:
                            break
                        handle.write(chunk)
                        total += len(chunk)
            return total
        except _urllib_request.HTTPError as exc:
            raise RuntimeAbasicError(
                "HttpException", f"HTTP.DOWNLOAD {url} failed: {exc.code} "
                f"{exc.reason}", line) from None
        except (_urllib_request.URLError, OSError) as exc:
            raise RuntimeAbasicError(
                "HttpException", f"HTTP.DOWNLOAD {url} failed: {exc}",
                line) from None

    def _stream(self, args, line):
        """HTTP.STREAM url, "chunkHandler" [, {TIMEOUT, HEADERS}]

        Streams a GET response in 64 KiB chunks, calling the SUB
        chunkHandler(chunk, bytesSoFar, totalBytes) for each chunk
        (totalBytes is 0 when the server sends no Content-Length).
        Returns the number of bytes received. Intended to run inside a
        TASK; the handler runs on the calling thread, so a GUI program
        should collect data there and update widgets afterwards."""
        if self.interp is None:  # pragma: no cover - wiring
            raise RuntimeAbasicError(
                "ValueException", "HTTP has no interpreter", line)
        url = str(args[0])
        handler = str(args[1])
        if handler not in self.interp.subs and \
                handler not in self.interp.functions:
            raise RuntimeAbasicError(
                "ValueException",
                f"HTTP.STREAM: no SUB or FUNCTION named '{handler}'", line)
        rest, options = self._options(list(args[2:]))
        header_map = self._header_map(options.get("HEADERS"))
        timeout = float(options.get("TIMEOUT", rest[0] if rest else 30.0))
        request = _urllib_request.Request(url, method="GET",
                                          headers=header_map)
        try:
            so_far = 0
            total = 0
            with _urllib_request.urlopen(request, timeout=timeout) as response:
                length = response.headers.get("Content-Length")
                if length is not None:
                    total = int(length)
                while True:
                    chunk = response.read(65536)
                    if not chunk:
                        break
                    so_far += len(chunk)
                    self.interp.call_thread_target(
                        handler, [chunk.decode("utf-8", "replace"),
                                  so_far, total], line)
            return so_far
        except _urllib_request.HTTPError as exc:
            raise RuntimeAbasicError(
                "HttpException", f"HTTP.STREAM {url} failed: {exc.code} "
                f"{exc.reason}", line) from None
        except (_urllib_request.URLError, OSError) as exc:
            raise RuntimeAbasicError(
                "HttpException", f"HTTP.STREAM {url} failed: {exc}",
                line) from None

    @staticmethod
    def _header_map(headers):
        if isinstance(headers, AbasicDict):
            return {str(k): str(v) for k, v in headers.data.items()}
        return {}

    def _request(self, method, args, want_body, line, raw=False):
        if method is None:
            if not args:
                raise RuntimeAbasicError("ArgumentException",
                                        "HTTP.REQUEST needs a method and URL",
                                        line)
            method = str(args[0]).upper()
            args = args[1:]
        if not args:
            raise RuntimeAbasicError("ArgumentException",
                                    "HTTP: missing URL", line)
        args, options = self._options(list(args))
        url = str(args[0])
        body = args[1] if len(args) > 1 else options.get("BODY")
        if body is None and "BODY" in options:
            body = options["BODY"]
        header_map = self._header_map(options.get("HEADERS"))
        if len(args) > 2 and header_map == {}:
            header_map = self._header_map(args[2])
        timeout = float(options.get("TIMEOUT",
                                    args[3] if len(args) > 3 else 30.0))
        data = None
        if body is not None:
            if isinstance(body, (bytes, bytearray)):
                data = bytes(body)
            else:
                data = str(body).encode("utf-8")
                header_map.setdefault("Content-Type", "text/plain")
        request = _urllib_request.Request(url, data=data, method=method,
                                          headers=header_map)
        try:
            with _urllib_request.urlopen(request, timeout=timeout) as response:
                status = response.status
                response_headers = AbasicDict(
                    {k: v for k, v in response.headers.items()})
                cookies = AbasicDict()
                for value in response.headers.get_all("Set-Cookie") or []:
                    pair = value.split(";", 1)[0]
                    if "=" in pair:
                        name, _, cvalue = pair.partition("=")
                        cookies.data[name.strip()] = cvalue.strip()
                final_url = response.geturl()
                if raw:
                    payload = response.read()
                else:
                    payload = response.read()
        except _urllib_request.HTTPError as exc:
            raise RuntimeAbasicError(
                "HttpException", f"HTTP {method} {url} failed: {exc.code} "
                f"{exc.reason}", line) from None
        except _urllib_request.URLError as exc:
            raise RuntimeAbasicError(
                "HttpException", f"HTTP {method} {url} failed: {exc.reason}",
                line) from None
        except OSError as exc:
            raise RuntimeAbasicError("HttpException",
                                    f"HTTP {method} {url} failed: {exc}",
                                    line) from None
        if raw:
            return payload
        text = payload.decode("utf-8", "replace")
        if want_body:
            return text
        return AbasicDict({
            "status": status, "headers": response_headers, "body": text,
            "cookies": cookies, "url": final_url,
        })

    def command(self, cmd, args, line=None):
        return self.call(cmd, args, line)


class RegexModule(Module):
    name = "REGEX"

    def call(self, func, args, line=None):
        if len(args) >= 1:
            pattern = str(args[0])
            try:
                compiled = _re.compile(pattern)
            except _re.error as exc:
                raise RuntimeAbasicError("ValueException",
                                        f"REGEX: bad pattern: {exc}", line) from None
            if func == "MATCH" and len(args) == 2:
                return compiled.match(str(args[1])) is not None
            if func == "FIND" and len(args) == 2:
                found = compiled.search(str(args[1]))
                return found.group(0) if found else None
            if func == "FINDALL" and len(args) == 2:
                return AbasicList(compiled.findall(str(args[1])))
            if func == "REPLACE" and len(args) == 3:
                return compiled.sub(str(args[1]), str(args[2]))
        return super().call(func, args, line)

    def command(self, cmd, args, line=None):
        return self.call(cmd, args, line)


class LogModule(Module):
    name = "LOG"

    LEVELS = {"DEBUG": 10, "INFO": 20, "WARN": 30, "ERROR": 40}
    _stream = _sys.stderr
    _path = None
    _level = 20

    def call(self, func, args, line=None):
        if func == "SETFILE" and len(args) == 1:
            LogModule._path = str(args[0])
            return None
        if func == "SETLEVEL" and len(args) == 1:
            level = str(args[0]).upper()
            if level not in self.LEVELS:
                raise RuntimeAbasicError("ValueException",
                                        f"unknown log level {level}", line)
            LogModule._level = self.LEVELS[level]
            return None
        if func in self.LEVELS and args:
            self._write(func, [str(a) for a in args])
            return None
        return super().call(func, args, line)

    def command(self, cmd, args, line=None):
        return self.call(cmd, args, line)

    def _write(self, level, parts):
        if self.LEVELS[level] < LogModule._level:
            return
        stamp = _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        text = f"[{stamp}] [{level}] " + " ".join(parts)
        print(text, file=LogModule._stream)
        if LogModule._path is not None:
            # open/append/close per line: a permanently held handle
            # would keep the file locked on Windows (WinError 32)
            try:
                with open(LogModule._path, "a", encoding="utf-8",
                          newline="") as fh:
                    fh.write(text + "\n")
            except OSError as exc:
                raise RuntimeAbasicError(
                    "IOException", f"LOG: cannot write log file: {exc}",
                    None) from None


class ProcessModule(Module):
    name = "PROCESS"
    _jobs: dict = {}

    def call(self, func, args, line=None):
        if func == "OUTPUT" and len(args) >= 1:
            try:
                completed = _subprocess.run(
                    [str(a) for a in args], capture_output=True, text=True,
                    timeout=120)
            except FileNotFoundError:
                raise RuntimeAbasicError("FileNotFoundException",
                                        f"command not found: {args[0]}",
                                        line) from None
            except _subprocess.TimeoutExpired:
                raise RuntimeAbasicError("ValueException",
                                         "PROCESS.OUTPUT timed out", line) from None
            output = completed.stdout
            if completed.returncode != 0 and completed.stderr:
                output = output + completed.stderr
            return output
        if func == "RUN" and len(args) >= 1:
            try:
                completed = _subprocess.run([str(a) for a in args],
                                            capture_output=True, text=True,
                                            timeout=120)
                return completed.returncode
            except FileNotFoundError:
                raise RuntimeAbasicError("FileNotFoundException",
                                        f"command not found: {args[0]}",
                                        line) from None
        if func == "START" and len(args) >= 1:
            import threading
            state = {"done": False, "output": "", "code": None,
                     "pending": [], "lock": threading.Lock()}

            def _execute():
                lines = []
                try:
                    proc = _subprocess.Popen(
                        [str(a) for a in args],
                        stdout=_subprocess.PIPE,
                        stderr=_subprocess.STDOUT, text=True, bufsize=1)
                    for raw in proc.stdout:
                        line = raw.rstrip("\r\n")
                        lines.append(line)
                        with state["lock"]:
                            state["pending"].append(line)
                    proc.wait()
                    state["code"] = proc.returncode
                    state["output"] = "\n".join(lines)
                except FileNotFoundError:
                    state["output"] = f"command not found: {args[0]}"
                    state["code"] = -1
                except OSError as exc:
                    state["output"] = str(exc)
                    state["code"] = -1
                finally:
                    state["done"] = True

            worker = threading.Thread(target=_execute, daemon=True)
            worker.start()
            ProcessModule._jobs[id(worker)] = state
            return id(worker)
        if func == "READLINE" and len(args) == 1:
            state = ProcessModule._jobs.get(int(args[0]))
            if state is None:
                return None
            with state["lock"]:
                if state["pending"]:
                    return state["pending"].pop(0)
            return None
        if func == "DONE" and len(args) == 1:
            state = ProcessModule._jobs.get(int(args[0]))
            return bool(state and state["done"])
        if func == "RESULT" and len(args) == 1:
            state = ProcessModule._jobs.get(int(args[0]))
            if state is None or not state["done"]:
                return None
            return state["output"]
        return super().call(func, args, line)

    def command(self, cmd, args, line=None):
        return self.call(cmd, args, line)


class ZipModule(Module):
    name = "ZIP"

    def call(self, func, args, line=None):
        if func == "CREATE" and len(args) >= 1:
            archive = str(args[0])
            try:
                with _zipfile.ZipFile(archive, "w") as zf:
                    for path in args[1:]:
                        zf.write(str(path),
                                 arcname=_os.path.basename(str(path)))
                return None
            except OSError as exc:
                raise RuntimeAbasicError("IOException", str(exc), line) from None
        if func == "ADD" and len(args) == 2:
            try:
                with _zipfile.ZipFile(str(args[0]), "a") as zf:
                    zf.write(str(args[1]),
                             arcname=_os.path.basename(str(args[1])))
                return None
            except OSError as exc:
                raise RuntimeAbasicError("IOException", str(exc), line) from None
        if func == "EXTRACT" and len(args) == 2:
            try:
                with _zipfile.ZipFile(str(args[0])) as zf:
                    zf.extractall(str(args[1]))
                return None
            except (OSError, _zipfile.BadZipFile) as exc:
                raise RuntimeAbasicError("IOException", str(exc), line) from None
        if func == "LIST" and len(args) == 1:
            try:
                with _zipfile.ZipFile(str(args[0])) as zf:
                    return AbasicList(zf.namelist())
            except (OSError, _zipfile.BadZipFile) as exc:
                raise RuntimeAbasicError("IOException", str(exc), line) from None
        return super().call(func, args, line)

    def command(self, cmd, args, line=None):
        return self.call(cmd, args, line)


class ConfigModule(Module):
    """Application configuration backed by a JSON file, holding a single
    DICT. By default the file sits next to the program
    (abasic_config.json); CONFIG.USE "appname" switches to a per-user
    file in the platform config directory instead."""

    name = "CONFIG"

    def __init__(self):
        self._data: AbasicDict | None = None
        self._path: str | None = None

    @staticmethod
    def user_config_path(app: str) -> str:
        home = _os.path.expanduser("~")
        if _sys.platform == "win32":
            base = _os.environ.get("APPDATA", _os.path.join(home, "AppData",
                                                            "Roaming"))
        elif _sys.platform == "darwin":
            base = _os.path.join(home, "Library", "Application Support")
        else:
            base = _os.environ.get("XDG_CONFIG_HOME",
                                   _os.path.join(home, ".config"))
        return _os.path.join(base, "abasic", f"{app}.config.json")

    def _load(self, line=None):
        import abasic.main as main_mod
        if self._path is None:
            self._path = _os.path.join(main_mod.current_script_dir(),
                                       "abasic_config.json")
        if self._data is None:
            if _os.path.exists(self._path):
                try:
                    with open(self._path, "r", encoding="utf-8") as fh:
                        self._data = AbasicDict(
                            _json_to_abasic(_json.load(fh)).data)
                except (OSError, ValueError):
                    self._data = AbasicDict()
            else:
                self._data = AbasicDict()
        return self._data

    def _save(self, line=None):
        data = self._load(line)
        parent = _os.path.dirname(self._path)
        if parent and not _os.path.isdir(parent):
            _os.makedirs(parent, exist_ok=True)
        with open(self._path, "w", encoding="utf-8", newline="") as fh:
            _json.dump(_abasic_to_json(data), fh, indent=2, ensure_ascii=False)

    def call(self, func, args, line=None):
        if func == "GET" and len(args) >= 1:
            data = self._load(line)
            key = str(args[0])
            if key not in data.data:
                return args[1] if len(args) > 1 else None
            return data.data[key]
        if func == "SET" and len(args) == 2:
            data = self._load(line)
            data.data[str(args[0])] = args[1]
            self._save(line)
            return None
        if func in ("REMOVE", "DELETE") and len(args) == 1:
            data = self._load(line)
            data.data.pop(str(args[0]), None)
            self._save(line)
            return None
        if func == "HAS" and len(args) == 1:
            return str(args[0]) in self._load(line).data
        if func == "USE" and len(args) == 1:
            self._path = self.user_config_path(str(args[0]))
            self._data = None
            return None
        return super().call(func, args, line)

    def command(self, cmd, args, line=None):
        return self.call(cmd, args, line)


class JobsModule(Module):
    """Background execution: run a parameterless SUB or FUNCTION on a
    worker thread. The GUI must only be touched again after JOBS.WAIT."""

    name = "JOBS"

    def __init__(self):
        self.interp = None
        self.jobs: dict = {}

    def _state(self, name, line):
        state = self.jobs.get(name)
        if state is None:
            raise RuntimeAbasicError("ValueException",
                                    f"unknown job '{name}'", line)
        return state

    def call(self, func, args, line=None):
        import threading
        if func == "SPAWN" and len(args) >= 1:
            name = str(args[0])
            target = str(args[1]) if len(args) > 1 else name
            interp = self.interp
            if interp is None:  # pragma: no cover - wiring
                raise RuntimeAbasicError(
                    "ValueException", "JOBS has no interpreter", line)
            if target not in interp.subs and target not in interp.functions:
                raise RuntimeAbasicError(
                    "ValueException",
                    f"JOBS.SPAWN: no SUB or FUNCTION named '{target}'", line)
            old = self.jobs.get(name)
            if old is not None and not old["done"]:
                raise RuntimeAbasicError(
                    "ValueException", f"job '{name}' is already running",
                    line)
            state = {"done": False, "result": None, "error": None}

            def run():
                try:
                    state["result"] = interp.call_thread_target(
                        target, [], line)
                except AbasicError as exc:
                    state["error"] = str(exc)
                except Exception as exc:  # worker failures surface in RESULT
                    state["error"] = f"{type(exc).__name__}: {exc}"
                finally:
                    state["done"] = True

            thread = threading.Thread(target=run, daemon=True,
                                      name=f"abasic-job-{name}")
            state["thread"] = thread
            self.jobs[name] = state
            thread.start()
            return None
        if func == "RUNNING" and len(args) == 1:
            state = self._state(str(args[0]), line)
            return not state["done"]
        if func == "DONE" and len(args) == 1:
            return self._state(str(args[0]), line)["done"]
        if func == "WAIT" and len(args) >= 1:
            state = self._state(str(args[0]), line)
            timeout = float(args[1]) if len(args) > 1 else None
            state["thread"].join(timeout)
            return state["done"]
        if func == "RESULT" and len(args) == 1:
            state = self._state(str(args[0]), line)
            if not state["done"]:
                raise RuntimeAbasicError(
                    "ValueException",
                    f"job '{args[0]}' is still running", line)
            if state["error"] is not None:
                raise RuntimeAbasicError(
                    "JobException",
                    f"job '{args[0]}' failed: {state['error']}", line)
            return state["result"]
        if func == "ERROR" and len(args) == 1:
            state = self._state(str(args[0]), line)
            return state["error"] if state["done"] else None
        if func == "COUNT" and not args:
            return len(self.jobs)
        return super().call(func, args, line)

    def command(self, cmd, args, line=None):
        return self.call(cmd, args, line)


# Completion events posted from worker threads when the program has no
# GUI event loop; drained by TASK.WAIT and AWAIT on the main thread.
_pending_main_events: list = []


def post_to_main(interp, fn):
    """Run `fn` on the interpreter's main thread.

    GUI programs (an interp.gui exists) use wx.CallAfter, which the wx
    main loop dispatches - events posted before WAIT are held until the
    loop starts. Console programs queue the call and TASK.WAIT / AWAIT
    dispatch it.
    """
    if interp is not None and getattr(interp, "gui", None) is not None:
        import wx
        wx.CallAfter(fn)
        return
    _pending_main_events.append(fn)


def pump_main_events():
    while _pending_main_events:
        fn = _pending_main_events.pop(0)
        fn()


class TaskModule(Module):
    """Background tasks: run a SUB or FUNCTION on a worker thread with
    arguments, cancellation and completion events. The GUI must only be
    touched from the main thread - marshal results with TASK.ON or
    TASK.RESULT / AWAIT."""

    name = "TASK"

    def __init__(self):
        self.interp = None
        self.tasks: dict = {}

    def _state(self, name, line):
        state = self.tasks.get(name)
        if state is None:
            raise RuntimeAbasicError("ValueException",
                                     f"unknown task '{name}'", line)
        return state

    def _spawn(self, name, target, args, line):
        interp = self.interp
        if interp is None:  # pragma: no cover - wiring
            raise RuntimeAbasicError(
                "ValueException", "TASK has no interpreter", line)
        bridge = interp.thread_targets.get(target)
        if bridge is None and target not in interp.subs and \
                target not in interp.functions:
            raise RuntimeAbasicError(
                "ValueException",
                f"TASK.RUN: no SUB or FUNCTION named '{target}'", line)
        old = self.tasks.get(name)
        if old is not None and not old["done"]:
            raise RuntimeAbasicError(
                "ValueException", f"task '{name}' is already running", line)
        state = {"done": False, "result": None, "error": None,
                 "cancel": _threading.Event(), "notify": False,
                 "fired": False}
        if interp.event_decls.get((name, "DONE")) is not None or \
                interp.event_decls.get((name, "ERROR")) is not None:
            state["notify"] = True

        def run():
            try:
                if bridge is not None:
                    state["result"] = bridge(args)
                else:
                    state["result"] = interp.call_thread_target(
                        target, args, line)
            except AbasicError as exc:
                state["error"] = str(exc)
            except Exception as exc:  # worker failures surface in ERROR
                state["error"] = f"{type(exc).__name__}: {exc}"
            finally:
                state["done"] = True
                if state["notify"]:
                    state["fired"] = True
                    post_to_main(self.interp,
                                 lambda: self._fire_completion(name))

        thread = _threading.Thread(target=run, daemon=True,
                                   name=f"abasic-task-{name}")
        state["thread"] = thread
        self.tasks[name] = state
        thread.start()

    def _fire_completion(self, name):
        state = self.tasks.get(name)
        if state is None or self.interp is None:
            return
        if state["error"] is not None:
            self.interp.fire_handler(name, "ERROR", value=state["error"])
        else:
            self.interp.fire_handler(name, "DONE", value=state["result"])

    def call(self, func, args, line=None):
        if func == "RUN" and len(args) >= 2:
            self._spawn(str(args[0]), str(args[1]),
                        [a for a in args[2:]], line)
            return None
        if func == "AWAIT" and len(args) >= 1:
            state = self._state(str(args[0]), line)
            timeout = float(args[1]) if len(args) > 1 else None
            state["thread"].join(timeout)
            if not state["done"]:
                raise RuntimeAbasicError(
                    "JobException",
                    f"AWAIT timed out for task '{args[0]}'", line)
            pump_main_events()
            if state["error"] is not None:
                raise RuntimeAbasicError(
                    "JobException",
                    f"task '{args[0]}' failed: {state['error']}", line)
            return state["result"]
        if func == "WAIT" and len(args) >= 1:
            state = self._state(str(args[0]), line)
            timeout = float(args[1]) if len(args) > 1 else None
            state["thread"].join(timeout)
            pump_main_events()
            return state["done"]
        if func == "RESULT" and len(args) == 1:
            state = self._state(str(args[0]), line)
            if not state["done"]:
                raise RuntimeAbasicError(
                    "ValueException",
                    f"task '{args[0]}' is still running", line)
            if state["error"] is not None:
                raise RuntimeAbasicError(
                    "JobException",
                    f"task '{args[0]}' failed: {state['error']}", line)
            return state["result"]
        if func == "RUNNING" and len(args) == 1:
            return not self._state(str(args[0]), line)["done"]
        if func == "DONE" and len(args) == 1:
            return self._state(str(args[0]), line)["done"]
        if func == "ERROR" and len(args) == 1:
            state = self._state(str(args[0]), line)
            return state["error"] if state["done"] else None
        if func == "CANCEL" and len(args) == 1:
            self._state(str(args[0]), line)["cancel"].set()
            return None
        if func == "CANCELLED" and len(args) == 1:
            return self._state(str(args[0]), line)["cancel"].is_set()
        if func == "YIELD":
            task = _threading.current_thread()
            state = None
            for candidate in self.tasks.values():
                if candidate.get("thread") is task:
                    state = candidate
                    break
            if state is not None and state["cancel"].is_set():
                raise RuntimeAbasicError(
                    "JobException", "task cancelled", line)
            _time.sleep(0)
            return None
        if func == "ON" and len(args) == 2:
            state = self._state(str(args[0]), line)
            state["notify"] = True
            if state["done"] and not state["fired"]:
                state["fired"] = True
                post_to_main(self.interp, lambda: self._fire_completion(str(args[0])))
            return None
        if func == "COUNT" and not args:
            return len(self.tasks)
        return super().call(func, args, line)

    def command(self, cmd, args, line=None):
        return self.call(cmd, args, line)


class WSocketModule(Module):
    """WebSockets (RFC 6455): WSOCKET.OPEN/SEND/RECV/CLOSE plus event
    driven WSOCKET.ON. Works with ws:// and wss:// URLs."""

    name = "WSOCKET"

    def __init__(self):
        self.interp = None
        self.sockets: dict = {}

    def _ws(self, name, line):
        sock = self.sockets.get(name)
        if sock is None:
            raise RuntimeAbasicError("ValueException",
                                     f"unknown WebSocket '{name}'", line)
        return sock

    def _fire(self, name, event, value=None):
        if self.interp is not None:
            self.interp.fire_handler(name, event, value=value)

    def _reader(self, name, ws):
        try:
            while True:
                with ws._lock:
                    if ws.closed:
                        break
                try:
                    message = ws.recv_text(0.5)
                except Exception:
                    break
                if message is None:
                    continue
                post_to_main(self.interp, lambda m=message:
                                 self._fire(name, "MESSAGE", m))
            post_to_main(self.interp,
                             lambda: self._fire(name, "CLOSED"))
        except Exception:
            pass

    def call(self, func, args, line=None):
        if func == "OPEN" and len(args) >= 2:
            from .wsock import WebSocket, WebSocketError
            name = str(args[0])
            old = self.sockets.get(name)
            if old is not None and not old.closed:
                raise RuntimeAbasicError(
                    "ValueException",
                    f"WebSocket '{name}' is already open", line)
            try:
                sock = WebSocket(str(args[1]))
            except WebSocketError as exc:
                raise RuntimeAbasicError(
                    "ConnectionException",
                    f"WSOCKET.OPEN failed: {exc}", line) from None
            except OSError as exc:
                raise RuntimeAbasicError(
                    "ConnectionException",
                    f"WSOCKET.OPEN failed: {exc}", line) from None
            self.sockets[name] = sock
            return None
        if func == "SEND" and len(args) == 2:
            from .wsock import WebSocketError
            sock = self._ws(str(args[0]), line)
            try:
                sock.send_text(str(args[1]))
            except WebSocketError as exc:
                raise RuntimeAbasicError(
                    "ConnectionException",
                    f"WSOCKET.SEND failed: {exc}", line) from None
            except OSError as exc:
                raise RuntimeAbasicError(
                    "ConnectionException",
                    f"WSOCKET.SEND failed: {exc}", line) from None
            return None
        if func == "RECV" and len(args) >= 1:
            from .wsock import WebSocketError
            sock = self._ws(str(args[0]), line)
            timeout = float(args[1]) if len(args) > 1 else 10.0
            try:
                return sock.recv_text(timeout)
            except WebSocketError as exc:
                raise RuntimeAbasicError(
                    "ConnectionException",
                    f"WSOCKET.RECV failed: {exc}", line) from None
            except OSError as exc:
                raise RuntimeAbasicError(
                    "ConnectionException",
                    f"WSOCKET.RECV failed: {exc}", line) from None
        if func == "OPENED" and len(args) == 1:
            sock = self.sockets.get(str(args[0]))
            return sock is not None and not sock.closed
        if func == "CLOSE" and len(args) == 1:
            name = str(args[0])
            sock = self._ws(name, line)
            sock.close()
            del self.sockets[name]
            return None
        if func == "ON" and len(args) == 2:
            import threading
            name = str(args[0])
            sock = self._ws(name, line)
            # validate that a handler exists for MESSAGE before spawning
            if self.interp is not None and \
                    (name, "MESSAGE") not in self.interp.event_decls:
                raise RuntimeAbasicError(
                    "ValueException",
                    f"WSOCKET.ON: no handler bound for '{name}' "
                    "(bind with SUBID ... ON MESSAGE ... ENDSUB)", line)
            thread = threading.Thread(target=self._reader, args=(name, sock),
                                      daemon=True, name=f"abasic-ws-{name}")
            thread.start()
            return None
        if func == "COUNT" and not args:
            return len(self.sockets)
        return super().call(func, args, line)

    def command(self, cmd, args, line=None):
        return self.call(cmd, args, line)


class PasswordModule(Module):
    """Password strength scoring for professional login forms."""

    name = "PASSWORD"

    @staticmethod
    def _score(password: str) -> int:
        score = 0
        length = len(password)
        if length >= 8:
            score += 25
        if length >= 12:
            score += 15
        if any(c.islower() for c in password):
            score += 15
        if any(c.isupper() for c in password):
            score += 15
        if any(c.isdigit() for c in password):
            score += 15
        if any(not c.isalnum() for c in password):
            score += 15
        if length < 6:
            score = min(score, 20)
        return min(score, 100)

    def call(self, func, args, line=None):
        if func in ("STRENGTH", "SCORE") and len(args) == 1:
            return self._score(str(args[0] or ""))
        if func == "LABEL" and len(args) == 1:
            score = self._score(str(args[0] or ""))
            if score < 25:
                return "VERY WEAK"
            if score < 45:
                return "WEAK"
            if score < 65:
                return "FAIR"
            if score < 85:
                return "STRONG"
            return "VERY STRONG"
        if func == "VALID" and len(args) >= 2:
            password = str(args[0] or "")
            minimum = int(args[1])
            return len(password) >= minimum and self._score(password) >= 45
        return super().call(func, args, line)

    def command(self, cmd, args, line=None):
        return self.call(cmd, args, line)


class PrintModule(Module):
    """Printing and PDF export. PRINT.TEXT accumulates lines,
    PRINT.PAGEBREAK ends a page; PRINT.PDFSAVE writes the buffer as a
    PDF, PRINT.DIALOG / PRINT.PREVIEW / PRINT.SETUP use the platform
    print dialogs (require a GUI)."""

    name = "PRINT"

    def _buffer(self):
        from .gui.printing import buffer
        return buffer()

    def call(self, func, args, line=None):
        if func == "TEXT" and len(args) >= 1:
            self._buffer().add_line(" ".join(str(a) for a in args))
            return None
        if func == "PAGEBREAK" and not args:
            self._buffer().page_break()
            return None
        if func == "CLEAR" and not args:
            self._buffer().clear()
            return None
        if func == "PDFSAVE" and len(args) >= 1:
            from .gui.printing import write_pdf
            pages = self._buffer().pages
            title = str(args[1]) if len(args) > 1 else ""
            return write_pdf(pages, str(args[0]), title)
        if func == "SETUP" and not args:
            from .gui.printing import page_setup
            page_setup(line)
            return None
        if func == "PREVIEW" and not args:
            from .gui.printing import preview
            preview(line)
            return None
        if func == "DIALOG" and not args:
            from .gui.printing import print_dialog
            return print_dialog(line)
        return super().call(func, args, line)

    def command(self, cmd, args, line=None):
        return self.call(cmd, args, line)


class ClipboardModule(Module):
    """Clipboard access; requires the GUI subsystem (Tk)."""

    name = "CLIPBOARD"

    def call(self, func, args, line=None):
        from .gui.backend import get_gui_manager
        manager = get_gui_manager()
        if manager is None:
            raise RuntimeAbasicError(
                "GuiException", "CLIPBOARD requires a GUI window", line)
        if func == "GETTEXT" and len(args) == 0:
            return manager.clipboard_gettext(line)
        return super().call(func, args, line)

    def command(self, cmd, args, line=None):
        from .gui.backend import get_gui_manager
        manager = get_gui_manager()
        if manager is None:
            raise RuntimeAbasicError(
                "GuiException", "CLIPBOARD requires a GUI window", line)
        if cmd == "SETTEXT" and len(args) == 1:
            manager.clipboard_settext(str(args[0]), line)
            return None
        if cmd == "CLEAR" and len(args) == 0:
            manager.clipboard_clear(line)
            return None
        return self.call(cmd, args, line)


def create_modules() -> dict:
    args_module = ArgsModule()
    kwargs_module = KwargsModule()
    return {
        "ENV": EnvModule(),
        "ARGS": args_module,
        "KWARGS": kwargs_module,
        "FILE": FileModule(),
        "DIR": DirModule(),
        "DATE": DateModule(),
        "TIME": TimeModule(),
        "TIMER": TimerModule(),
        "MATH": MathModule(),
        "STRING": StringModule(),
        "JSON": JsonModule(),
        "CSV": CsvModule(),
        "URL": UrlModule(),
        "DB": DbModule(),
        "HTTP": HttpModule(),
        "REGEX": RegexModule(),
        "LOG": LogModule(),
        "PROCESS": ProcessModule(),
        "ZIP": ZipModule(),
        "CONFIG": ConfigModule(),
        "CLIPBOARD": ClipboardModule(),
        "JOBS": JobsModule(),
        "TASK": TaskModule(),
        "WSOCKET": WSocketModule(),
        "PASSWORD": PasswordModule(),
        "PRINT": PrintModule(),
    }
