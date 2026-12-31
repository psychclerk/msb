"""Console (CLI) screen helpers for the CLS, COLOR, LOCATE and INKEY
statements, plus BEEP and SOUND.

Both statements work on the terminal, never on GUI windows. Colors use
ANSI SGR sequences; Windows 10+ consoles understand them once virtual
terminal processing is enabled (done lazily, see ``_enable_vt``).

``COLOR`` follows the classic QBasic palette for values 0-15:

    0 black        8  dark gray
    1 blue         9  light blue
    2 green        10 light green
    3 cyan         11 light cyan
    4 red          12 light red
    5 magenta      13 light magenta
    6 brown        14 yellow
    7 light gray   15 white

Values 16-255 select an xterm-256 palette color directly.
"""

import os
import sys

_vt_enabled = False

# Current console color state; None means the terminal default.
_fg: int | None = None
_bg: int | None = None

# QBasic palette index -> ANSI base color code (0-7); 8-15 add the
# bright offset.
_QB_TO_ANSI = (0, 4, 2, 6, 1, 5, 3, 7,
               0, 4, 2, 6, 1, 5, 3, 7)

_BRIGHT_OFFSET = 60


def _enable_vt(out) -> None:
    """Enable ANSI processing on Windows consoles (a no-op elsewhere)."""
    global _vt_enabled
    if _vt_enabled or sys.platform != "win32":
        _vt_enabled = True
        return
    try:
        if not out.isatty():
            return
        import ctypes
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)
        mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            kernel32.SetConsoleMode(
                handle, mode.value | 0x0004)  # ENABLE_VIRTUAL_TERMINAL_PROCESSING
    except Exception:
        pass


def _sgr_code(value: int, base: int, bright_base: int) -> str:
    if value < 8:
        return str(base + _QB_TO_ANSI[value])
    if value < 16:
        return str(bright_base + _QB_TO_ANSI[value])
    return f"{'38' if base == 30 else '48'};5;{value}"


def color(out, fg: int | None, bg: int | None) -> None:
    """Apply fg/bg console colors; None keeps the current setting."""
    global _fg, _bg
    _enable_vt(out)
    new_fg = _fg if fg is None else fg
    new_bg = _bg if bg is None else bg
    if new_fg is None and new_bg is None:
        print("\x1b[0m", end="", file=out)
        return
    codes: list[str] = []
    if new_fg is not None:
        codes.append(_sgr_code(new_fg, 30, 90))
    if new_bg is not None:
        codes.append(_sgr_code(new_bg, 40, 100))
    print(f"\x1b[{';'.join(codes)}m", end="", file=out)
    _fg, _bg = new_fg, new_bg


def reset(out) -> None:
    """Restore the terminal default colors."""
    global _fg, _bg
    _enable_vt(out)
    _fg = None
    _bg = None
    print("\x1b[0m", end="", file=out)


def clear(out) -> None:
    """Clear the screen and move the cursor home, keeping the color."""
    _enable_vt(out)
    print("\x1b[2J\x1b[H", end="", file=out)
    color(out, _fg, _bg)


def locate(out, row: int, col: int | None = None, cursor=None) -> None:
    """Move the console cursor to a 1-based position, as in QBasic's LOCATE.

    ``LOCATE row[, col[, cursor]]``: omitted slots keep the current
    position. ``cursor`` follows QBasic — 0 hides the text cursor, 1
    shows it, and an omitted slot keeps the current visibility.
    """
    _enable_vt(out)
    seq = f"\x1b[{int(row)}"
    if col is not None:
        seq += f";{int(col)}"
    print(seq + "H", end="", file=out)
    if cursor is not None:
        show = bool(cursor)
        print("\x1b[?25h" if show else "\x1b[?25l", end="", file=out)


_saved_termios = None


def _raw_stdin_enable() -> None:
    """Switch a POSIX tty to cbreak mode so INKEY sees keys without Enter."""
    global _saved_termios
    if sys.platform == "win32" or _saved_termios is not None:
        return
    try:
        if not sys.stdin.isatty():
            return
        import atexit
        import termios
        _saved_termios = termios.tcgetattr(0)
        raw = termios.tcgetattr(0)
        raw[3] &= ~(termios.ECHO | termios.ICANON)
        raw[6][termios.VMIN] = 0
        raw[6][termios.VTIME] = 0
        termios.tcsetattr(0, termios.TCSANOW, raw)
        atexit.register(_raw_stdin_disable)
    except Exception:
        _saved_termios = None


def _raw_stdin_disable() -> None:
    global _saved_termios
    if _saved_termios is not None:
        try:
            import termios
            termios.tcsetattr(0, termios.TCSANOW, _saved_termios)
        except Exception:
            pass
        _saved_termios = None


def inkey(stream=None) -> str:
    """One pending keystroke, as in QBasic's INKEY$; "" when none pending.

    Never blocks or echoes. On a Windows console it reads the keyboard
    buffer directly (extended keys arrive as QBasic's two-character
    codes); on other platforms the terminal is put in cbreak mode on
    the first call and restored at exit. An explicitly given stream
    (tests, redirected input) is read without blocking when possible.
    """
    if stream is None or stream is sys.stdin:
        if sys.platform == "win32":
            try:
                import msvcrt
                if not sys.stdin.isatty():
                    return ""
                if not msvcrt.kbhit():
                    return ""
                ch = msvcrt.getwch()
                if ch in ("\x00", "\u00e0"):
                    ch += msvcrt.getwch()
                return ch
            except Exception:
                return ""
        _raw_stdin_enable()
        try:
            import select
            ready, _, _ = select.select([sys.stdin], [], [], 0)
            if not ready:
                return ""
            data = os.read(sys.stdin.fileno(), 32)
            return data.decode("utf-8", "replace") if data else ""
        except Exception:
            return ""
    try:
        return stream.read(1) or ""
    except Exception:
        return ""


def beep(out) -> None:
    """Short beep, as in QBasic's BEEP: the terminal bell."""
    print("\a", end="", file=out)


def error_beep() -> None:
    """Short bell on stderr when the CLI reports an error."""
    try:
        sys.stderr.write("\a")
        sys.stderr.flush()
    except Exception:
        pass


# QBasic's SOUND duration unit: the PC speaker tick, 18.2 per second.
_TICKS_PER_SECOND = 18.2


def sound(out, frequency: int, duration_ticks) -> None:
    """Play a tone, as in QBasic's SOUND freq, duration.

    ``duration_ticks`` uses QBasic's clock-tick unit (18.2 per second).
    Windows plays a real tone through winsound; other platforms fall
    back to the terminal bell.
    """
    if frequency < 37 or frequency > 32767:
        raise ValueError("SOUND frequency must be 37-32767 Hz")
    ms = int(round(duration_ticks / _TICKS_PER_SECOND * 1000))
    if ms <= 0:
        return
    if sys.platform == "win32":
        try:
            import winsound
            winsound.Beep(frequency, ms)
        except Exception:
            print("\a", end="", file=out)
    else:
        print("\a", end="", file=out)
