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
import subprocess as _subprocess
import sys as _sys
import tempfile as _tempfile
import time as _time
import urllib.parse as _urlparse
import urllib.request as _urllib_request
import zipfile as _zipfile

from .errors import RuntimeAbasicError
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
                with open(path, "w", encoding="utf-8") as handle:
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
        return super().call(func, args, line)

    def command(self, cmd, args, line=None):
        return self.call(cmd, args, line)


class HttpModule(Module):
    name = "HTTP"

    def call(self, func, args, line=None):
        if func in ("GET", "POST", "PUT", "PATCH", "DELETE"):
            return self._request(func, args, want_body=True, line=line)
        if func == "REQUEST":
            return self._request(None, args, want_body=False, line=line)
        if func == "DOWNLOAD" and len(args) >= 2:
            body = self._request("GET", args[:1], want_body=True, line=line,
                                 raw=True)
            data = body if isinstance(body, (bytes, bytearray)) else str(body).encode()
            with open(str(args[1]), "wb") as handle:
                handle.write(data)
            return None
        return super().call(func, args, line)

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
        url = str(args[0])
        body = args[1] if len(args) > 1 else None
        headers = args[2] if len(args) > 2 else None
        timeout = float(args[3]) if len(args) > 3 else 30.0
        if isinstance(headers, AbasicDict):
            header_map = {str(k): str(v) for k, v in headers.data.items()}
        else:
            header_map = {}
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
    _file = None
    _level = 20

    def call(self, func, args, line=None):
        if func == "SETFILE" and len(args) == 1:
            LogModule._file = open(str(args[0]), "a", encoding="utf-8")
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
        if LogModule._file is not None:
            LogModule._file.write(text + "\n")
            LogModule._file.flush()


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
            state = {"done": False, "output": "", "code": None}

            def _execute():
                try:
                    completed = _subprocess.run([str(a) for a in args],
                                                capture_output=True,
                                                text=True)
                    state["output"] = completed.stdout
                    state["code"] = completed.returncode
                    if completed.returncode != 0 and completed.stderr:
                        state["output"] = state["output"] + completed.stderr
                except FileNotFoundError:
                    state["output"] = f"command not found: {args[0]}"
                except OSError as exc:
                    state["output"] = str(exc)
                state["done"] = True

            worker = threading.Thread(target=_execute, daemon=True)
            worker.start()
            ProcessModule._jobs[id(worker)] = state
            return id(worker)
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
    """Simple application configuration backed by a JSON file next to the
    program (abasic_config.json), holding a single DICT."""

    name = "CONFIG"
    _data: AbasicDict | None = None
    _path: str | None = None

    def _load(self, line=None):
        import abasic.main as main_mod
        expected = _os.path.join(main_mod.current_script_dir(),
                                 "abasic_config.json")
        if ConfigModule._path != expected:
            ConfigModule._path = expected
            ConfigModule._data = None
        if ConfigModule._data is None:
            if _os.path.exists(ConfigModule._path):
                try:
                    with open(ConfigModule._path, "r", encoding="utf-8") as fh:
                        ConfigModule._data = AbasicDict(
                            _json_to_abasic(_json.load(fh)).data)
                except (OSError, ValueError):
                    ConfigModule._data = AbasicDict()
            else:
                ConfigModule._data = AbasicDict()
        return ConfigModule._data

    def _save(self, line=None):
        data = self._load(line)
        with open(ConfigModule._path, "w", encoding="utf-8") as fh:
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
        if func == "REMOVE" and len(args) == 1:
            data = self._load(line)
            data.data.pop(str(args[0]), None)
            self._save(line)
            return None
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
    }
