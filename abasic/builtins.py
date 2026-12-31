"""Built-in global functions for ABasic (spec sections 3, 31)."""

from __future__ import annotations

import datetime as _dt
import math as _math
import random as _random

from .errors import RuntimeAbasicError
from .values import (AbasicDict, AbasicList, typeof, TYPE_BOOLEAN, TYPE_BYTES,
                     TYPE_DATE, TYPE_DATETIME, TYPE_INTEGER, TYPE_NUMBER,
                     TYPE_STRING, TYPE_TIME)


def _num(value, func, line):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise RuntimeAbasicError("TypeException",
                                f"{func} expects a number, got {typeof(value)}",
                                line)
    return value


def _str(value, func, line):
    if not isinstance(value, str):
        raise RuntimeAbasicError("TypeException",
                                f"{func} expects a string, got {typeof(value)}",
                                line)
    return value


def _int_value(value, func, line):
    if isinstance(value, bool) or not isinstance(value, int):
        raise RuntimeAbasicError("TypeException",
                                f"{func} expects an INTEGER, got {typeof(value)}",
                                line)
    return value


def _check_arity(args, name, low, high=None, line=None):
    high = low if high is None else high
    if not (low <= len(args) <= high):
        expected = str(low) if low == high else f"{low}..{high}"
        raise RuntimeAbasicError(
            "ArgumentException",
            f"{name} expects {expected} argument(s), got {len(args)}", line)


def to_number(value, line=None):
    """VAL(): parse a number out of a string, else 0 (classic BASIC)."""
    if isinstance(value, bool):
        return 1 if value else 0
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, str):
        text = value.strip()
        try:
            return int(text)
        except ValueError:
            pass
        try:
            return float(text)
        except ValueError:
            return 0
    raise RuntimeAbasicError("TypeException", "VAL expects a string or number",
                            line)


def to_string(value, line=None):
    """STR$(): render any ABasic value as text."""
    from .values import abasic_repr
    return abasic_repr(value)


BUILTIN_CONSTANTS = {"PI": _math.pi, "E": _math.e}

# Names resolvable as global built-in calls (for the semantic checker).
BUILTIN_NAMES = {
    "RND", "SIN", "COS", "TAN", "SQR", "INT", "LN", "LOG", "EXP", "ABS",
    "SGN", "MIN", "MAX",
    "STRLEN", "LEFT$", "RIGHT$", "MID$", "INSTR", "CHR$", "STR$", "VAL",
    "TRIM$", "UPPER$", "LOWER$", "REPLACE$", "SPLIT$", "JOIN$",
    "CONVERT", "TYPEOF", "ISNULL", "ISNUMBER", "ISSTRING", "ISBOOLEAN",
    "ISLIST", "ISDICT", "INKEY",
    "DATE", "TIME", "DATETIME", "NOW", "TODAY", "DATEADD", "DATEDIFF",
    "FORMATDATE", "FORMATTIME",
}


def call_builtin(name: str, args: list, line: int | None = None):
    """Dispatch a global built-in call. ``args`` are positional ABasic values."""
    n = len(args)

    if name == "RND":
        _check_arity(args, "RND", 0, 1, line)
        if n == 0:
            return _random.random()
        upper = _num(args[0], "RND", line)
        return _random.randint(0, int(upper) - 1) if upper else 0

    math1 = {
        "SIN": _math.sin, "COS": _math.cos, "TAN": _math.tan,
        "SQR": _math.sqrt, "LN": _math.log, "EXP": _math.exp,
        "ABS": abs, "INT": lambda v: int(v // 1) if isinstance(v, float) else int(v),
        "SGN": lambda v: (v > 0) - (v < 0),
    }
    if name in math1:
        _check_arity(args, name, 1, 1, line)
        value = _num(args[0], name, line)
        try:
            return math1[name](value)
        except (ValueError, OverflowError) as exc:
            raise RuntimeAbasicError("ValueException", f"{name}: {exc}", line) from None

    if name == "LOG":  # base-10 logarithm, as in classic BASIC
        _check_arity(args, "LOG", 1, 1, line)
        value = _num(args[0], "LOG", line)
        if value <= 0:
            raise RuntimeAbasicError("ValueException",
                                    "LOG expects a positive number", line)
        return _math.log10(value)

    if name in ("MIN", "MAX"):
        _check_arity(args, name, 2, 99, line)
        values = [_num(a, name, line) for a in args]
        return min(values) if name == "MIN" else max(values)

    if name == "STRLEN":
        _check_arity(args, "STRLEN", 1, 1, line)
        return len(_str(args[0], "STRLEN", line))

    if name == "LEFT$":
        _check_arity(args, "LEFT$", 2, 2, line)
        text, count = _str(args[0], "LEFT$", line), _int_value(args[1], "LEFT$", line)
        return text[:max(count, 0)]

    if name == "RIGHT$":
        _check_arity(args, "RIGHT$", 2, 2, line)
        text, count = _str(args[0], "RIGHT$", line), _int_value(args[1], "RIGHT$", line)
        return text[-count:] if count > 0 else ""

    if name == "MID$":
        _check_arity(args, "MID$", 2, 3, line)
        text = _str(args[0], "MID$", line)
        start = _int_value(args[1], "MID$", line)
        if start < 0:
            raise RuntimeAbasicError("ValueException", "MID$ start < 0", line)
        if n == 3:
            count = _int_value(args[2], "MID$", line)
            return text[start:start + max(count, 0)]
        return text[start:]

    if name == "INSTR":
        _check_arity(args, "INSTR", 2, 3, line)
        if n == 3:
            start = _int_value(args[0], "INSTR", line)
            hay, needle = _str(args[1], "INSTR", line), _str(args[2], "INSTR", line)
            return hay.find(needle, max(start, 0))
        hay, needle = _str(args[0], "INSTR", line), _str(args[1], "INSTR", line)
        return hay.find(needle)

    if name == "CHR$":
        _check_arity(args, "CHR$", 1, 1, line)
        code = _int_value(args[0], "CHR$", line)
        if not (0 <= code <= 0x10FFFF):
            raise RuntimeAbasicError("ValueException", "CHR$ code out of range", line)
        return chr(code)

    if name == "STR$":
        _check_arity(args, "STR$", 1, 1, line)
        return to_string(args[0], line)

    if name == "VAL":
        _check_arity(args, "VAL", 1, 1, line)
        return to_number(args[0], line)

    if name == "TRIM$":
        _check_arity(args, "TRIM$", 1, 1, line)
        return _str(args[0], "TRIM$", line).strip()

    if name == "UPPER$":
        _check_arity(args, "UPPER$", 1, 1, line)
        return _str(args[0], "UPPER$", line).upper()

    if name == "LOWER$":
        _check_arity(args, "LOWER$", 1, 1, line)
        return _str(args[0], "LOWER$", line).lower()

    if name == "REPLACE$":
        _check_arity(args, "REPLACE$", 3, 3, line)
        hay = _str(args[0], "REPLACE$", line)
        old = _str(args[1], "REPLACE$", line)
        new = _str(args[2], "REPLACE$", line)
        if old == "":
            raise RuntimeAbasicError("ValueException",
                                    "REPLACE$ search string is empty", line)
        return hay.replace(old, new)

    if name == "SPLIT$":
        _check_arity(args, "SPLIT$", 2, 2, line)
        text, sep = _str(args[0], "SPLIT$", line), _str(args[1], "SPLIT$", line)
        return AbasicList(text.split(sep if sep else None))

    if name == "JOIN$":
        _check_arity(args, "JOIN$", 2, 2, line)
        sep = _str(args[1], "JOIN$", line)
        if not isinstance(args[0], AbasicList):
            raise RuntimeAbasicError("TypeException", "JOIN$ expects a LIST", line)
        return sep.join(abasic_str(item) for item in args[0].items)

    if name == "CONVERT":
        _check_arity(args, "CONVERT", 2, 2, line)
        return convert(args[0], args[1], line)

    if name == "TYPEOF":
        _check_arity(args, "TYPEOF", 1, 1, line)
        return typeof(args[0])

    if name == "ISNULL":
        _check_arity(args, "ISNULL", 1, 1, line)
        return args[0] is None

    if name == "ISNUMBER":
        _check_arity(args, "ISNUMBER", 1, 1, line)
        return (not isinstance(args[0], bool)
                and isinstance(args[0], (int, float)))

    if name == "ISSTRING":
        _check_arity(args, "ISSTRING", 1, 1, line)
        return isinstance(args[0], str)

    if name == "ISBOOLEAN":
        _check_arity(args, "ISBOOLEAN", 1, 1, line)
        return isinstance(args[0], bool)

    if name == "ISLIST":
        _check_arity(args, "ISLIST", 1, 1, line)
        return isinstance(args[0], AbasicList)

    if name == "ISDICT":
        _check_arity(args, "ISDICT", 1, 1, line)
        return isinstance(args[0], AbasicDict)

    if name == "DATE":
        _check_arity(args, "DATE", 3, 3, line)
        y, m, d = (_int_value(a, "DATE", line) for a in args)
        try:
            return _dt.date(y, m, d)
        except ValueError as exc:
            raise RuntimeAbasicError("ValueException", f"DATE: {exc}", line) from None

    if name == "TIME":
        _check_arity(args, "TIME", 3, 3, line)
        h, m, s = (_int_value(a, "TIME", line) for a in args)
        try:
            return _dt.time(h, m, s)
        except ValueError as exc:
            raise RuntimeAbasicError("ValueException", f"TIME: {exc}", line) from None

    if name == "DATETIME":
        _check_arity(args, "DATETIME", 0, 6, line)
        parts = [_int_value(a, "DATETIME", line) for a in args] + [1, 1, 1, 0, 0, 0][n:]
        if n == 0:
            return _dt.datetime.now()
        try:
            return _dt.datetime(*parts)
        except ValueError as exc:
            raise RuntimeAbasicError("ValueException", f"DATETIME: {exc}", line) from None

    if name == "NOW":
        _check_arity(args, "NOW", 0, 0, line)
        return _dt.datetime.now()

    if name == "TODAY":
        _check_arity(args, "TODAY", 0, 0, line)
        return _dt.date.today()

    if name == "DATEADD":
        _check_arity(args, "DATEADD", 3, 3, line)
        unit = _str(args[0], "DATEADD", line).lower()
        amount = _int_value(args[1], "DATEADD", line)
        when = args[2]
        if isinstance(when, _dt.datetime):
            base = when
        elif isinstance(when, _dt.date):
            base = _dt.datetime(when.year, when.month, when.day)
        else:
            raise RuntimeAbasicError("TypeException",
                                    "DATEADD expects a DATE or DATETIME", line)
        is_date = isinstance(when, _dt.date) and \
            not isinstance(when, _dt.datetime)
        if unit in ("day", "days", "d"):
            result = base + _dt.timedelta(days=amount)
        elif unit in ("month", "months", "m"):
            total = base.month - 1 + amount
            year = base.year + total // 12
            month = total % 12 + 1
            day = min(base.day, _days_in_month(year, month))
            result = base.replace(year=year, month=month, day=day)
        elif unit in ("year", "years", "y"):
            year = base.year + amount
            day = min(base.day, _days_in_month(year, base.month))
            result = base.replace(year=year, day=day)
        elif unit in ("hour", "hours", "h"):
            result = base + _dt.timedelta(hours=amount)
        elif unit in ("minute", "minutes", "min"):
            result = base + _dt.timedelta(minutes=amount)
        elif unit in ("second", "seconds", "s", "sec"):
            result = base + _dt.timedelta(seconds=amount)
        else:
            raise RuntimeAbasicError("ValueException",
                                    f"DATEADD unit '{args[0]}' not recognized",
                                    line)
        return result.date() if is_date else result

    if name == "DATEDIFF":
        _check_arity(args, "DATEDIFF", 3, 3, line)
        unit = _str(args[0], "DATEDIFF", line).lower()
        a, b = args[1], args[2]
        for when in (a, b):
            if not isinstance(when, (_dt.date, _dt.datetime)):
                raise RuntimeAbasicError(
                    "TypeException", "DATEDIFF expects DATE or DATETIME values",
                    line)
        if isinstance(a, _dt.datetime) and not isinstance(b, _dt.datetime):
            b = _dt.datetime.combine(b, _dt.time())
        if isinstance(b, _dt.datetime) and not isinstance(a, _dt.datetime):
            a = _dt.datetime.combine(a, _dt.time())
        delta = a - b
        if unit in ("day", "days", "d"):
            return delta.days
        if unit in ("hour", "hours", "h"):
            return int(delta.total_seconds() // 3600)
        if unit in ("minute", "minutes", "min"):
            return int(delta.total_seconds() // 60)
        if unit in ("second", "seconds", "s", "sec"):
            return int(delta.total_seconds())
        if unit in ("week", "weeks", "w"):
            return delta.days // 7
        raise RuntimeAbasicError("ValueException",
                                f"DATEDIFF unit '{args[0]}' not recognized", line)

    if name == "FORMATDATE":
        _check_arity(args, "FORMATDATE", 2, 2, line)
        when = args[0]
        fmt = _str(args[1], "FORMATDATE", line)
        if isinstance(when, (_dt.date, _dt.datetime, _dt.time)):
            return when.strftime(fmt)
        raise RuntimeAbasicError("TypeException",
                                "FORMATDATE expects a DATE, TIME or DATETIME",
                                line)

    if name == "FORMATTIME":
        _check_arity(args, "FORMATTIME", 2, 2, line)
        return call_builtin("FORMATDATE", args, line)

    raise RuntimeAbasicError("CompileError", f"unknown function '{name}'", line)


def abasic_str(value) -> str:
    from .values import abasic_repr
    return abasic_repr(value)


def convert(value, target, line=None):
    """CONVERT(value, "TYPE") - explicit conversion between compatible types."""
    if not isinstance(target, str):
        raise RuntimeAbasicError("TypeException",
                                "CONVERT target must be a type name string",
                                line)
    t = target.upper()
    if t == TYPE_STRING:
        if isinstance(value, (bytes, bytearray)):
            return bytes(value).decode("utf-8", "replace")
        return to_string(value, line)
    if t in (TYPE_NUMBER,):
        if isinstance(value, bool):
            return 1.0 if value else 0.0
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            return to_number(value, line)
        raise RuntimeAbasicError("ValueException", f"cannot convert {typeof(value)} to NUMBER", line)
    if t == TYPE_INTEGER:
        if isinstance(value, bool):
            return 1 if value else 0
        if isinstance(value, (int, float)):
            return int(value)
        if isinstance(value, str):
            return int(to_number(value, line))
        raise RuntimeAbasicError("ValueException", f"cannot convert {typeof(value)} to INTEGER", line)
    if t == TYPE_BOOLEAN:
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)):
            return value != 0
        if isinstance(value, str):
            if value.upper() == "TRUE":
                return True
            if value.upper() == "FALSE":
                return False
            raise RuntimeAbasicError("ValueException",
                                    "cannot convert string to BOOLEAN", line)
        raise RuntimeAbasicError("ValueException", f"cannot convert {typeof(value)} to BOOLEAN", line)
    if t == TYPE_DATETIME:
        if isinstance(value, _dt.datetime):
            return value
        if isinstance(value, _dt.date):
            return _dt.datetime(value.year, value.month, value.day)
        if isinstance(value, str):
            for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d",
                        "%d/%m/%Y %H:%M:%S", "%d/%m/%Y"):
                try:
                    return _dt.datetime.strptime(value, fmt)
                except ValueError:
                    continue
            raise RuntimeAbasicError("ValueException",
                                    f"cannot parse datetime '{value}'", line)
        raise RuntimeAbasicError("ValueException", f"cannot convert {typeof(value)} to DATETIME", line)
    if t == TYPE_DATE:
        if isinstance(value, _dt.datetime):
            return value.date()
        if isinstance(value, _dt.date):
            return value
        return call_builtin("CONVERT", [value, "DATETIME"], line).date()
    if t == TYPE_TIME:
        if isinstance(value, _dt.time):
            return value
        if isinstance(value, _dt.datetime):
            return value.time()
        if isinstance(value, str):
            for fmt in ("%H:%M:%S", "%H:%M"):
                try:
                    return _dt.datetime.strptime(value, fmt).time()
                except ValueError:
                    continue
            raise RuntimeAbasicError("ValueException",
                                    f"cannot parse time '{value}'", line)
        raise RuntimeAbasicError("ValueException", f"cannot convert {typeof(value)} to TIME", line)
    if t == TYPE_BYTES:
        if isinstance(value, (bytes, bytearray)):
            return bytes(value)
        if isinstance(value, str):
            return value.encode("utf-8")
        raise RuntimeAbasicError("ValueException", f"cannot convert {typeof(value)} to BYTES", line)
    raise RuntimeAbasicError("ValueException", f"CONVERT cannot target {target}",
                            line)


def _days_in_month(year: int, month: int) -> int:
    if month == 12:
        return 31
    nxt = _dt.date(year, month, 28) + _dt.timedelta(days=4)
    return (nxt.replace(day=1) - _dt.timedelta(days=1)).day
