"""DPI-aware wxPython GUI backend for ABasic (spec sections 13-19, 21-32).

Design rules implemented here:

- All coordinates and sizes in ABasic programs are *logical pixels* on a
  96-dpi design grid. The backend scales them by the real display scale
  factor reported by wxWidgets after its automatic DPI awareness, so a
  window declared as 800x600 looks identical at 100%, 125%, 150% and 200%
  scaling, and stays crisp because no bitmap stretching is involved.
- Font sizes in the FONT property are points; wx maps points to physical
  pixels through the OS DPI settings automatically.
- Controls are addressed by name, never by numeric ids.
- Every event fires on the GUI thread through wx's own event loop.

wxPython is the GUI backend of ABasic. Programs that never touch the GUI
run without it; a GUI program started without wxPython installed gets a
clear `error[E3000]` report asking for `pip install wxPython`.
"""

from __future__ import annotations

import os
import re
import sys
import threading as _threading

from ..errors import RuntimeAbasicError
from ..values import AbasicDict, AbasicList

_manager = None
_wx_app = None
_NOT_HANDLED = object()   # sentinel: control/module function not recognised


def enable_dpi_awareness() -> None:
    """Opt into per-monitor DPI awareness before any window exists.

    wxWidgets marks the process DPI aware automatically on Windows, but
    only when the first wx top-level window is created; doing it here,
    before the wx.App is constructed, guarantees every monitor scale
    factor (100%, 125%, 150%, 200%) is reported correctly.
    """
    if sys.platform == "win32":
        try:
            import ctypes
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(2)  # per-monitor
            except Exception:
                ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass
    # Linux: GTK honours the desktop scaling setting. macOS: Retina is
    # automatic.


def get_gui_manager():
    return _manager


def set_gui_manager(manager) -> None:
    global _manager
    _manager = manager


CONTROL_TYPES = {
    "wButton", "wStatic", "wEditbox", "wEditarea", "wCheckbox",
    "wRadiobutton", "wCombobox", "wListbox", "wProgressbar", "wSlider",
    "wDatepicker", "wTimepicker", "wImage", "wListview",
    "wTreeview", "wTabcontrol", "wMarkdown", "wSpinner", "wToggle", "wHyperlink", "wColorPicker", "wFilePicker",
    "wPanel", "wStaticbox", "wSplitter", "wToolbar", "wStatusbar",
    "wCodeEditor", "wCanvas", "wBrowser", "wTimer",
    "wHbox", "wVbox", "wRichedit", "wPassword", "wMasked", "wCalendar",
}

EVENTS_WITH_VALUE = {"CHANGE", "INPUT", "SELECT", "TICK"}


def _app():
    """The one wx.App of the process, created on first use."""
    global _wx_app
    if _wx_app is None:
        import wx
        _wx_app = wx.App(False)
        _wx_app.SetAppName("ABasic")
    return _wx_app


def _colour(name):
    import wx
    value = str(name).strip()
    colour = wx.Colour(value)
    if colour.IsOk():
        return colour
    colour = wx.TheColourDatabase.Find(value.upper())
    if colour.IsOk():
        return colour
    return wx.Colour(0, 0, 0)


def _cursor(name):
    import wx
    cursors = {
        "ARROW": wx.CURSOR_ARROW, "DEFAULT": wx.CURSOR_ARROW,
        "WAIT": wx.CURSOR_WAIT, "CROSS": wx.CURSOR_CROSS,
        "HAND": wx.CURSOR_HAND, "IBEAM": wx.CURSOR_IBEAM,
    }
    return wx.Cursor(cursors.get(str(name).upper(), wx.CURSOR_ARROW))


def _key_name(keycode):
    import wx
    if 32 <= keycode < 127:
        return chr(keycode).upper()
    names = {
        wx.WXK_RETURN: "RETURN", wx.WXK_ESCAPE: "ESC",
        wx.WXK_TAB: "TAB", wx.WXK_SPACE: "SPACE", wx.WXK_BACK: "BACKSPACE",
        wx.WXK_DELETE: "DELETE", wx.WXK_INSERT: "INSERT",
        wx.WXK_HOME: "HOME", wx.WXK_END: "END",
        wx.WXK_PAGEUP: "PGUP", wx.WXK_PAGEDOWN: "PGDN",
        wx.WXK_UP: "UP", wx.WXK_DOWN: "DOWN",
        wx.WXK_LEFT: "LEFT", wx.WXK_RIGHT: "RIGHT",
        wx.WXK_SHIFT: "SHIFT", wx.WXK_CONTROL: "CTRL", wx.WXK_ALT: "ALT",
    }
    for index in range(1, 13):
        names[getattr(wx, f"WXK_F{index}")] = f"F{index}"
    return names.get(keycode, f"KEY{keycode}")


class Control:
    """Wrapper around one wx window with ABasic-level state."""

    def __init__(self, name, ctype, widget, parent_name, window_name,
                 x=0, y=0, w=0, h=0):
        self.name = name
        self.ctype = ctype
        self.widget = widget
        self.parent_name = parent_name
        self.window_name = window_name
        self.x, self.y, self.w, self.h = x, y, w, h
        self.visible = True
        self.enabled = True
        self.anchor = ()
        self.anchor_base = None      # parent client size when anchored
        self.anchor_margins = None   # left, right, top, bottom in device px
        self.dock_side = None        # TOP, BOTTOM, LEFT, RIGHT, FILL
        self.base_geom = None        # geometry at base_client, for auto-resize
        self.base_client = None      # client size when base_geom was recorded
        self.var = None          # compatibility with older backends
        self.extra = {}          # per-type state
        self.place_mode = "place"
        self.place_options = {}
        self.grid_cell = None


class AbasicWindow:
    def __init__(self, name, widget, width, height, title):
        self.name = name
        self.widget = widget
        self.width = width
        self.height = height
        self.title = title
        self.statusbar = None    # Control
        self.menubar = None
        self.visible = True
        self.min_size = None         # (logical width, height) or None
        self.autoresize = "PROPORTIONAL"   # or NONE
        self.last_client = None      # last usable client size seen (diagnostic)


class GuiManager:
    """Owns every window and control of a running ABasic GUI program."""

    def __init__(self, interp):
        self.interp = interp
        self.root = None
        self.app = None
        self.scale = 1.0
        self.windows: dict[str, AbasicWindow] = {}
        self.controls: dict[str, Control] = {}
        self.menus: dict[str, dict] = {}
        self.menu_items: dict[str, tuple] = {}
        self.menu_icons: list = []
        self.current_fill = "black"
        self.draw_color = "black"
        self.theme = "SYSTEM"
        self._key_state = set()
        self._mouse = {"x": 0, "y": 0, "left": False, "right": False}
        self._exit_requested = False
        self._ended = False
        self._loop_running = False
        self._deferred_browsers: list = []
        self._hotkeys: list[dict] = []
        self._modal_blocked: dict[str, list[str]] = {}
        self._main_thread = _threading.get_ident()

    def _check_main_thread(self, line, what="GUI call"):
        """Worker threads (JOBS / TASK) must not touch wx widgets."""
        if _threading.get_ident() != self._main_thread:
            raise RuntimeAbasicError(
                "GuiException",
                f"{what} from a TASK thread is not allowed - collect the "
                "result with TASK.RESULT / AWAIT or TASK.ON and update "
                "the GUI on the main thread", line)

    # -- infrastructure -----------------------------------------------------

    def ensure_root(self, line=None):
        if self.root is not None:
            return
        self._main_thread = _threading.get_ident()
        try:
            import wx  # noqa: F401
        except ImportError as exc:
            raise RuntimeAbasicError(
                "GuiException",
                "wxPython is not installed - install it with "
                "'pip install wxPython'", line) from exc
        try:
            enable_dpi_awareness()
            self.app = _app()
            self.root = wx.Frame(None, title="ABasic")
            self.root.Hide()
        except SystemExit as exc:  # wx exits when the display cannot open
            raise RuntimeAbasicError(
                "GuiException",
                "cannot open display: wxPython could not connect to the "
                "window system", line) from exc
        except RuntimeAbasicError:
            raise
        except Exception as exc:  # no display
            raise RuntimeAbasicError(
                "GuiException", f"cannot open display: {exc}", line) from exc
        self.scale = self.root.GetDPIScaleFactor()
        if self.scale < 1.0:
            self.scale = 1.0
        self.root.Bind(wx.EVT_CHAR_HOOK, self._on_char_hook)
        self.root.Bind(wx.EVT_KEY_DOWN, self._on_key_down)
        self.root.Bind(wx.EVT_KEY_UP, self._on_key_up)
        self.root.Bind(wx.EVT_MOTION, self._on_motion)
        self.root.Bind(wx.EVT_LEFT_DOWN,
                       lambda _e: self._mouse.__setitem__("left", True))
        self.root.Bind(wx.EVT_LEFT_UP,
                       lambda _e: self._mouse.__setitem__("left", False))
        self.root.Bind(wx.EVT_RIGHT_DOWN,
                       lambda _e: self._mouse.__setitem__("right", True))
        self.root.Bind(wx.EVT_RIGHT_UP,
                       lambda _e: self._mouse.__setitem__("right", False))
        self._reconcile_timer = wx.Timer()
        self._reconcile_timer.Bind(
            wx.EVT_TIMER, lambda _e: self._reconcile())
        self._reconcile_timer.Start(80, wx.TIMER_CONTINUOUS)

    def S(self, value: float) -> int:
        """Scale a logical (96-dpi) length to physical pixels."""
        return int(round(value * self.scale))

    def font(self, spec=None, logical_size=10):
        import wx
        if spec:
            return self._font_from_spec(str(spec))
        return wx.Font(
            wx.FontInfo(logical_size + 2).Family(wx.FONTFAMILY_DEFAULT))

    @staticmethod
    def _font_from_spec(spec):
        import wx
        parts = [part.strip() for part in str(spec).split(",")]
        family = parts[0] if parts and parts[0] else "default"
        size = int(parts[1]) if len(parts) > 1 and parts[1] else 10
        bold = len(parts) > 2 and parts[2].strip().upper() == "BOLD"
        info = wx.FontInfo(size).FaceName(family)
        if bold:
            info = info.Bold()
        return wx.Font(info)

    def process_events(self, seconds=0.05):
        """Pump the event loop for a bounded time without returning to
        the caller's statement flow.

        Pending-event processing and Yield alone do not deliver every
        native message (WM_TIMER, deferred window destruction on MSW),
        so a real event loop is driven manually. On MSW Pending() can
        return TRUE while the native queue is momentarily empty, and the
        Dispatch() that follows then blocks in GetMessage forever - the
        frozen-window, never-finishes wedge. A continuous native timer
        wakes every Dispatch within ~10 ms, and the wall-clock deadline
        bounds the whole pump.
        """
        import time
        import wx
        if getattr(self, "_pumping", False):
            return
        self._pumping = True
        try:
            loop = getattr(self, "_pump_loop", None)
            if loop is None:
                loop = wx.EventLoopBase.GetActive()
                if loop is None:
                    loop = wx.GUIEventLoop()
                self._pump_loop = loop
            if loop.IsRunning():
                deadline = time.monotonic() + seconds
                while time.monotonic() < deadline:
                    self.app.ProcessPendingEvents()
                    self.app.Yield(True)
                    wx.MilliSleep(1)
                return
            previous = wx.EventLoopBase.GetActive()
            activator = wx.EventLoopActivator(loop)
            wake = wx.Timer(self.app)
            wake.Start(10, wx.TIMER_CONTINUOUS)
            try:
                deadline = time.monotonic() + seconds
                while time.monotonic() < deadline:
                    while loop.Pending():
                        loop.Dispatch()
                    self.app.ProcessPendingEvents()
                    self.app.Yield(True)
                    wx.MilliSleep(1)
            finally:
                wake.Stop()
                del activator
                if previous is not None:
                    wx.EventLoopActivator(previous)
        finally:
            self._pumping = False

    def require_control(self, name, line=None) -> Control:
        control = self.controls.get(str(name))
        if control is None:
            raise RuntimeAbasicError("GuiException",
                                     f"unknown control '{name}'", line)
        return control

    def require_window(self, name, line=None) -> AbasicWindow:
        window = self.windows.get(str(name))
        if window is None:
            raise RuntimeAbasicError("GuiException",
                                     f"unknown window '{name}'", line)
        return window

    # -- windows -------------------------------------------------------------

    def create_window(self, name, width, height, title, line=None):
        self.ensure_root(line)
        import wx
        name = str(name)
        if name in self.windows:
            raise RuntimeAbasicError("GuiException",
                                     f"window '{name}' already exists", line)
        frame = wx.Frame(None, title=str(title),
                         style=wx.DEFAULT_FRAME_STYLE)
        frame.SetBackgroundColour(
            wx.SystemSettings.GetColour(wx.SYS_COLOUR_BTNFACE))
        self._apply_window_theme(frame)
        frame.Show()
        self.root.Lower()
        factor = frame.GetDPIScaleFactor()
        if factor >= 1.0:
            self.scale = factor
        frame.SetClientSize(self.S(width), self.S(height))
        window = AbasicWindow(name, frame, width, height, str(title))
        window.extra_geometry = list(frame.GetSize()) + \
            list(frame.GetPosition())
        window.is_iconized = False
        self.windows[name] = window
        self._bind_window_events(window)
        wx.CallAfter(self.fire, name, "CREATE")
        return window

    def _sync_window_size(self, window):
        """Size-change processing deferred from EVT_SIZE via CallAfter.

        Re-reads the final client size once, fires RESIZE/MOVE,
        reallocates docks, anchors and auto-resize from that single
        read, and keeps the status bar width in sync. Also detects the
        minimize/restore transition, which wxMSW does not report
        through EVT_ICONIZE on restore.

        The relayout is gated on the recorded client size rather than
        only on the extra_geometry compare: wxMSW can report a
        mid-transition client inside the size processing, leaving the
        two inconsistent; the reconcile timer re-runs this sync, and a
        client differing from the last laid-out one always triggers a
        fresh, idempotent layout pass.
        """
        import wx
        frame = window.widget
        if frame is None or self.root is None:
            return
        try:
            iconized = bool(frame.IsIconized())
        except Exception:
            return  # window destroyed since the size event was queued
        if iconized:
            if not window.is_iconized:
                window.is_iconized = True
                self.fire(window.name, "MINIMIZE")
            return
        if window.is_iconized:
            window.is_iconized = False
            self.fire(window.name, "RESTORE")
        width, height = frame.GetClientSize()
        position = frame.GetPosition()
        previous = window.extra_geometry
        size_changed = [width, height] != previous[:2]
        position_changed = [position.x, position.y] != previous[2:]
        layout_needed = [width, height] != window.last_client
        if size_changed or position_changed:
            window.extra_geometry = [width, height, position.x, position.y]
        if size_changed:
            window.width = int(round(width / self.scale))
            window.height = int(round(height / self.scale))
            frame.Layout()
            self.fire(window.name, "RESIZE", x=width, y=height)
        elif position_changed:
            self.fire(window.name, "MOVE", x=position.x, y=position.y)
        if size_changed or position_changed or layout_needed:
            self._apply_window_layout(window, (width, height))
            self._apply_window_anchors(window)
            self._apply_autoresize(window, (width, height))
        if window.statusbar is not None and \
                window.statusbar.widget is not None:
            bar = window.statusbar.widget
            bar.SetSize(wx.Size(width, bar.GetSize().height))

    def _reconcile(self):
        """Periodic layout reconciliation.

        wxMSW delivers size processing for maximize/restore at points
        where the client rectangle is still mid-transition, so event
        handlers alone cannot be trusted to leave the layout correct.
        The sync is idempotent and cheap when nothing changed, so a
        periodic pass guarantees convergence.
        """
        if self.root is None:
            return
        for window in list(self.windows.values()):
            try:
                self._sync_window_size(window)
            except Exception:
                continue

    def _bind_window_events(self, window):
        import wx
        frame = window.widget
        name = window.name

        def on_size(event):
            event.Skip()  # let the frame's own resize processing run
            # Defer the sync: on wxMSW the client size reported during
            # the maximize/restore WM_SIZE can still be mid-transition,
            # so re-read it once the message has been fully processed.
            wx.CallAfter(self._sync_window_size, window)

        def on_move(event):
            event.Skip()
            width, height = frame.GetClientSize()
            position = frame.GetPosition()
            previous = window.extra_geometry
            if [position.x, position.y] == previous[2:]:
                return
            window.extra_geometry = [width, height, position.x, position.y]
            self.fire(name, "MOVE", x=position.x, y=position.y)

        def on_close(event):
            info = self.interp.fire_handler(name, "CLOSE")
            if info and info.get("CANCEL"):
                event.Veto()
                return
            if self._modal_blocked.get(name):
                # a modal window is transient: X-close destroys it for
                # real and releases the windows it disabled
                self._destroy_window(window)
                event.Skip()
                return
            if self.interp.event_decls.get((name, "CLOSE")) is None \
                    and not self._is_main_window(window):
                # no CLOSE handler and not the main window: closing the
                # window with its X only hides it, so SHOWWIN can bring
                # it back later instead of finding a deleted frame
                window.visible = False
                window.widget.Hide()
                self._release_modal(name)
                self._raise_top_window()
                event.Veto()
                return
            self._destroy_window(window)
            event.Skip()

        def on_iconize(event):
            event.Skip()
            # wxMSW does not reliably send EVT_ICONIZE when a window is
            # restored; _sync_window_size detects the transition from
            # the size messages instead. Both paths share the state.
            if event.IsIconized() and not window.is_iconized:
                window.is_iconized = True
                self.fire(name, "MINIMIZE")
            elif not event.IsIconized() and window.is_iconized:
                window.is_iconized = False
                self.fire(name, "RESTORE")

        def on_maximize(event):
            event.Skip()
            # wxMSW can deliver the EVT_SIZE of a programmatic maximize
            # while the client rectangle is still mid-transition, so the
            # deferred size sync re-runs from here as well.
            wx.CallAfter(self._sync_window_size, window)
            self.fire(name, "MAXIMIZE")

        def on_activate(event):
            if event.GetActive():
                self.fire(name, "FOCUS")
            else:
                self.fire(name, "BLUR")

        frame.Bind(wx.EVT_SIZE, on_size)
        frame.Bind(wx.EVT_MOVE, on_move)
        frame.Bind(wx.EVT_CLOSE, on_close)
        frame.Bind(wx.EVT_ICONIZE, on_iconize)
        frame.Bind(wx.EVT_MAXIMIZE, on_maximize)
        frame.Bind(wx.EVT_ACTIVATE, on_activate)
        frame.Bind(wx.EVT_KEY_DOWN,
                   lambda e: self._window_key(window, e, "KEYDOWN"))
        frame.Bind(wx.EVT_KEY_UP,
                   lambda e: self._window_key(window, e, "KEYUP"))
        frame.Bind(wx.EVT_CHAR_HOOK, self._on_char_hook)

    def _window_key(self, window, event, event_name):
        self._track_key(event, event_name == "KEYDOWN")
        self.fire(window.name, event_name, key=_key_name(event.GetKeyCode()))
        event.Skip()

    def _is_main_window(self, window):
        return bool(self.windows) and \
            next(iter(self.windows)) == window.name

    def _raise_top_window(self):
        for window in reversed(list(self.windows.values())):
            if window.visible:
                window.widget.Raise()
                return

    def _release_modal(self, name):
        for other_name in self._modal_blocked.pop(name, []):
            if other_name in self.windows:
                self.windows[other_name].widget.Enable(True)

    def _destroy_window(self, window):
        window.widget.Destroy()
        window.visible = False
        self.windows.pop(window.name, None)
        self._release_modal(window.name)
        for name in [n for n, c in self.controls.items()
                     if c.window_name == window.name]:
            self.controls.pop(name, None)
        self._raise_top_window()
        if all(not w.visible for w in self.windows.values()):
            if self._loop_running:
                self.app.ExitMainLoop()

    def close_window(self, name, line=None):
        window = self.require_window(name, line)
        info = self.interp.fire_handler(name, "CLOSE")
        if info and info.get("CANCEL"):
            return
        self._destroy_window(window)

    def window_command(self, cmd, args, line=None):
        import wx
        self._check_main_thread(line, f"{cmd}")
        name = str(args[0])
        if cmd == "SETWINCAPTION" and len(args) == 2:
            window = self.require_window(name, line)
            window.title = str(args[1])
            window.widget.SetTitle(window.title)
        elif cmd == "SETWINSIZE" and len(args) == 3:
            window = self.require_window(name, line)
            window.width, window.height = args[1], args[2]
            window.widget.SetClientSize(self.S(args[1]), self.S(args[2]))
        elif cmd == "SETWINPOSITION" and len(args) == 3:
            window = self.require_window(name, line)
            window.widget.Move(self.S(args[1]), self.S(args[2]))
        elif cmd == "SHOWWIN":
            window = self.require_window(name, line)
            window.visible = True
            window.widget.Show()
            window.widget.Raise()
        elif cmd == "HIDEWIN":
            window = self.require_window(name, line)
            window.visible = False
            window.widget.Hide()
            self._release_modal(name)
            self._raise_top_window()
            if all(not w.visible for w in self.windows.values()):
                if self._loop_running:
                    self.app.ExitMainLoop()
        elif cmd in ("MAXIMIZEWIN", "SETWINMAXIMIZE"):
            self.require_window(name, line).widget.Maximize(True)
        elif cmd in ("MINIMIZEWIN", "SETWINMINIMIZE"):
            self.require_window(name, line).widget.Iconize(True)
        elif cmd == "RESTOREWIN":
            window = self.require_window(name, line)
            window.widget.Iconize(False)
            window.widget.Maximize(False)
            window.widget.Show()
        elif cmd == "CENTERWIN":
            self.require_window(name, line).widget.CentreOnScreen()
        elif cmd == "CLOSEWIN":
            self.close_window(name, line)
        elif cmd == "SETWINRESIZABLE" and len(args) == 2:
            window = self.require_window(name, line)
            if args[1]:
                window.widget.SetWindowStyleFlag(wx.DEFAULT_FRAME_STYLE)
            else:
                window.widget.SetWindowStyleFlag(
                    wx.DEFAULT_FRAME_STYLE
                    & ~(wx.RESIZE_BORDER | wx.MAXIMIZE_BOX))
        elif cmd == "SETWINMINSIZE" and len(args) == 3:
            window = self.require_window(name, line)
            min_w, min_h = int(args[1]), int(args[2])
            window.min_size = (min_w, min_h)
            window.widget.SetSizeHints(self.S(min_w), self.S(min_h))
        elif cmd == "SETWINAUTORESIZE" and len(args) == 2:
            window = self.require_window(name, line)
            mode = str(args[1]).upper()
            aliases = {"ON": "PROPORTIONAL", "OFF": "NONE",
                       "TRUE": "PROPORTIONAL", "FALSE": "NONE"}
            mode = aliases.get(mode, mode)
            if mode not in ("PROPORTIONAL", "NONE"):
                raise RuntimeAbasicError(
                    "ValueException",
                    f"unknown auto-resize mode '{args[1]}' "
                    "(use PROPORTIONAL or NONE)", line)
            window.autoresize = mode
            window.last_client = list(self._usable_client(window))
        elif cmd == "SETWINONTOP" and len(args) == 2:
            window = self.require_window(name, line)
            style = window.widget.GetWindowStyleFlag()
            window.widget.SetWindowStyleFlag(
                style | wx.STAY_ON_TOP if args[1] else style & ~wx.STAY_ON_TOP)
            window.widget.Raise()
        elif cmd == "SETWINICON" and len(args) == 2:
            window = self.require_window(name, line)
            window.widget.SetIcon(wx.Icon(str(args[1]), wx.BITMAP_TYPE_ANY))
        elif cmd == "SETWINMODAL" and len(args) == 2:
            window = self.require_window(name, line)
            if args[1]:
                if name not in self._modal_blocked:
                    self._modal_blocked[name] = [
                        other.name for other in self.windows.values()
                        if other.name != name and other.visible
                        and other.widget.IsEnabled()]
                    for other_name in self._modal_blocked[name]:
                        self.windows[other_name].widget.Disable()
            else:
                self._release_modal(name)
        elif cmd == "SETWINDROP" and len(args) == 2:
            window = self.require_window(name, line)
            if args[1]:
                window.widget.SetDropTarget(
                    make_file_drop_target(self, window.name))
            else:
                window.widget.SetDropTarget(None)
        else:
            raise RuntimeAbasicError("GuiException",
                                     f"unknown window command {cmd}", line)

    def window_function(self, func, args, line=None):
        name = str(args[0])
        window = self.require_window(name, line)
        if func == "GETWINWIDTH":
            return window.width
        if func == "GETWINHEIGHT":
            return window.height
        if func == "GETWINCAPTION":
            return window.title
        if func == "GETWINVISIBLE":
            return window.visible
        raise RuntimeAbasicError("GuiException",
                                 f"unknown window function {func}", line)

    # -- control creation ----------------------------------------------------

    def create_control(self, ctype, x, y, w, h, parent, name, line=None):
        self.ensure_root(line)
        ctype, name = str(ctype), str(name)
        if ctype not in CONTROL_TYPES:
            raise RuntimeAbasicError(
                "GuiException", f"unknown control type '{ctype}'", line)
        if name in self.controls:
            raise RuntimeAbasicError(
                "GuiException", f"control name '{name}' already exists", line)

        parent_name = str(parent)
        window_name = None
        container = None
        if parent_name in self.windows:
            container = self.windows[parent_name].widget
            window_name = parent_name
        elif parent_name == "0":
            if not self.windows:
                raise RuntimeAbasicError(
                    "GuiException",
                    "parent 0 refers to the most recent window, "
                    "but none exists", line)
            window_name = next(reversed(self.windows))
            container = self.windows[window_name].widget
        elif parent_name in self.controls:
            parent_control = self.controls[parent_name]
            if parent_control.widget is None or not parent_control.window_name:
                raise RuntimeAbasicError(
                    "GuiException",
                    f"'{parent_name}' cannot host child controls "
                    "(it is not assigned to a window)", line)
            container = parent_control.widget
            window_name = parent_control.window_name
        else:
            raise RuntimeAbasicError(
                "GuiException", f"unknown parent '{parent}'", line)

        builder = getattr(self, f"_build_{ctype[1:].lower()}", None)
        if builder is None:
            raise RuntimeAbasicError(
                "GuiException",
                f"control type {ctype} is not implemented by this backend",
                line)
        control = builder(name, container, x, y, w, h, line)
        control.parent_name = parent_name
        control.window_name = window_name
        control.created_geom = (control.x, control.y, control.w, control.h)
        self.controls[name] = control
        if ctype != "wTimer":
            self._bind_common_events(control)
        self._apply_theme_to(control)
        parent_control = self.controls.get(parent_name)
        if parent_control is not None and parent_control.extra.get("layout"):
            self._add_managed(control, parent_control)
        return control

    def _bind_common_events(self, control):
        import wx
        widget = control.widget
        if widget is None:
            return
        name = control.name

        def skip_after(action):
            def handler(event):
                try:
                    action(event)
                finally:
                    event.Skip()  # let the widget's own processing run
            return handler
        widget.Bind(wx.EVT_ENTER_WINDOW,
                    skip_after(lambda _e: self.fire(name, "ENTER")))
        widget.Bind(wx.EVT_LEAVE_WINDOW,
                    skip_after(lambda _e: self.fire(name, "LEAVE")))
        widget.Bind(wx.EVT_LEFT_DOWN, skip_after(lambda e: self.fire(
            name, "MOUSEDOWN", x=e.GetPosition().x, y=e.GetPosition().y)))
        widget.Bind(wx.EVT_LEFT_UP, skip_after(lambda e: self.fire(
            name, "MOUSEUP", x=e.GetPosition().x, y=e.GetPosition().y)))
        widget.Bind(wx.EVT_MOTION, skip_after(lambda e: self.fire(
            name, "MOUSEMOVE", x=e.GetPosition().x, y=e.GetPosition().y)))
        widget.Bind(wx.EVT_MOUSEWHEEL, skip_after(lambda e: self.fire(
            name, "SCROLL", value=e.GetWheelRotation())))
        if control.ctype == "wCodeEditor":
            # the editor module binds its own focus and key events
            # (GOTFOCUS/LOSTFOCUS, SAVE); wx runs only the newest handler
            # per event type on a widget, so they must not be duplicated
            return
        widget.Bind(wx.EVT_SET_FOCUS,
                    skip_after(lambda _e: self.fire(name, "FOCUS")))
        widget.Bind(wx.EVT_KILL_FOCUS,
                    skip_after(lambda _e: self.fire(name, "BLUR")))
        widget.Bind(wx.EVT_KEY_DOWN, skip_after(lambda e: self.fire(
            name, "KEYDOWN", key=_key_name(e.GetKeyCode()))))
        widget.Bind(wx.EVT_KEY_UP, skip_after(lambda e: self.fire(
            name, "KEYUP", key=_key_name(e.GetKeyCode()))))

    # layout managers (LAYOUT.SET on a container)

    def _add_managed(self, control, parent):
        import wx
        mode = parent.extra["layout"]
        spacing = parent.extra.get("spacing", 4)
        pad = self.S(max(spacing // 2, 0))
        container = parent.widget
        sizer = container.GetSizer()
        if sizer is None:
            sizers = {"VERTICAL": wx.BoxSizer(wx.VERTICAL),
                      "HORIZONTAL": wx.BoxSizer(wx.HORIZONTAL),
                      "GRID": wx.GridSizer(0, 2, pad, pad)}
            sizer = sizers[mode]
            container.SetSizer(sizer)
        control.place_mode = "sizer"
        sizer.Add(control.widget, 0, wx.EXPAND | wx.ALL, pad)
        container.Layout()

    # generic placement helper
    def _place(self, control, x, y, w, h, container_kind="window"):
        import wx
        control.x, control.y, control.w, control.h = x, y, w, h
        if control.widget is None:
            return
        parent = control.widget.GetParent()
        if parent is not None and parent.GetSizer() is not None \
                and control.place_mode == "sizer":
            return  # managed by a layout sizer
        control.widget.SetPosition(wx.Point(self.S(x), self.S(y)))
        if w and h:
            control.widget.SetSize(wx.Size(self.S(w), self.S(h)))
        elif w or h:
            size = control.widget.GetSize()
            control.widget.SetSize(wx.Size(self.S(w) if w else size.width,
                                           self.S(h) if h else size.height))

    # individual builders
    def _build_button(self, name, container, x, y, w, h, line):
        import wx
        widget = wx.Button(container, label=name)
        widget.Bind(wx.EVT_BUTTON, lambda _e: self.fire(name, "CLICK"))
        control = Control(name, "wButton", widget, "", "", x, y, w, h)
        self._place(control, x, y, w, h)
        return control

    def _build_static(self, name, container, x, y, w, h, line):
        import wx
        widget = wx.StaticText(container, label="")
        control = Control(name, "wStatic", widget, "", "", x, y, w, h)
        self._place(control, x, y, w, h)
        return control

    def _build_editbox(self, name, container, x, y, w, h, line):
        import wx
        widget = wx.TextCtrl(container)
        widget.Bind(wx.EVT_TEXT, lambda e: (
            self.fire(name, "CHANGE", value=e.GetString()),
            self.fire(name, "INPUT", value=e.GetString())))
        control = Control(name, "wEditbox", widget, "", "", x, y, w, h)
        self._place(control, x, y, w, h)
        return control

    def _build_editarea(self, name, container, x, y, w, h, line):
        import wx
        widget = wx.TextCtrl(container, style=wx.TE_MULTILINE
                             | wx.TE_WORDWRAP)
        widget.Bind(wx.EVT_TEXT, lambda e: self.fire(
            name, "CHANGE", value=e.GetString()))
        control = Control(name, "wEditarea", widget, "", "", x, y, w, h)
        self._place(control, x, y, w, h)
        return control

    def _build_checkbox(self, name, container, x, y, w, h, line):
        import wx
        widget = wx.CheckBox(container, label=name)
        widget.Bind(wx.EVT_CHECKBOX, lambda _e: self.fire(
            name, "CLICK", value=widget.GetValue()))
        control = Control(name, "wCheckbox", widget, "", "", x, y, w, h)
        self._place(control, x, y, w, h)
        return control

    def _build_radiobutton(self, name, container, x, y, w, h, line):
        import wx
        widget = wx.RadioButton(container, label=name)
        widget.Bind(wx.EVT_RADIOBUTTON, lambda _e: self.fire(
            name, "CLICK", value=widget.GetValue()))
        control = Control(name, "wRadiobutton", widget, "", "", x, y, w, h)
        self._place(control, x, y, w, h)
        return control

    def _build_combobox(self, name, container, x, y, w, h, line):
        import wx
        widget = wx.ComboBox(container, style=wx.CB_READONLY)
        widget.Bind(wx.EVT_COMBOBOX, lambda _e: self.fire(
            name, "SELECT", value=widget.GetStringSelection(),
            index=widget.GetSelection()
            if widget.GetSelection() >= 0 else None))
        control = Control(name, "wCombobox", widget, "", "", x, y, w, h)
        self._place(control, x, y, w, h)
        return control

    def _build_listbox(self, name, container, x, y, w, h, line):
        import wx
        widget = wx.ListBox(container)
        widget.Bind(wx.EVT_LISTBOX, lambda _e: self._listbox_selection(
            name, widget))
        widget.Bind(wx.EVT_LISTBOX_DCLICK, lambda _e: self.fire(
            name, "DOUBLECLICK", index=self._selection_index(widget)))
        control = Control(name, "wListbox", widget, "", "", x, y, w, h)
        self._place(control, x, y, w, h)
        return control

    def _listbox_selection(self, name, widget):
        index = self._selection_index(widget)
        if index is None:
            self.fire(name, "DESELECT", value=None)
        else:
            self.fire(name, "SELECT", index=index,
                      value=widget.GetString(index))

    @staticmethod
    def _selection_index(widget):
        index = widget.GetSelection()
        return index if index >= 0 else None

    @staticmethod
    def _selected_text(widget):
        index = widget.GetSelection()
        if index >= 0:
            return widget.GetString(index)
        return None

    def _build_progressbar(self, name, container, x, y, w, h, line):
        import wx
        widget = wx.Gauge(container, range=100)
        control = Control(name, "wProgressbar", widget, "", "", x, y, w, h)
        self._place(control, x, y, w, h)
        return control

    def _build_slider(self, name, container, x, y, w, h, line):
        import wx
        widget = wx.Slider(container, value=0, minValue=0, maxValue=100,
                           style=wx.SL_HORIZONTAL)
        widget.Bind(wx.EVT_SLIDER, lambda _e: self.fire(
            name, "CHANGE", value=widget.GetValue()))
        control = Control(name, "wSlider", widget, "", "", x, y, w, h)
        self._place(control, x, y, w, h)
        return control

    def _build_datepicker(self, name, container, x, y, w, h, line):
        import wx
        import wx.adv
        widget = wx.adv.DatePickerCtrl(
            container, style=wx.adv.DP_DROPDOWN | wx.adv.DP_SHOWCENTURY)

        def on_date_changed(event):
            control = self.controls.get(name)
            fmt = control.extra.get("dateformat") if control else None
            self.fire(name, "CHANGE",
                      value=_date_to_str_fmt(widget.GetValue(), fmt))

        widget.Bind(wx.adv.EVT_DATE_CHANGED, on_date_changed)
        control = Control(name, "wDatepicker", widget, "", "", x, y, w, h)
        control.extra = {"dateformat": None}
        self._place(control, x, y, w, h)
        return control

    def _build_timepicker(self, name, container, x, y, w, h, line):
        import wx
        import wx.adv
        widget = wx.adv.TimePickerCtrl(container)
        widget.Bind(wx.adv.EVT_TIME_CHANGED, lambda e: self.fire(
            name, "CHANGE", value=_time_to_str(widget.GetTime())))
        control = Control(name, "wTimepicker", widget, "", "", x, y, w, h)
        self._place(control, x, y, w, h)
        return control

    def _build_markdown(self, name, container, x, y, w, h, line):
        import wx
        control = Control(name, "wMarkdown", None, "", "", x, y, w, h)
        control.extra = {"engine": "text", "source": ""}
        try:
            from wx.html2 import WebView
            widget = WebView.New(container)
            control.extra["engine"] = "webview"
        except Exception:
            try:
                import wx.html
                widget = wx.html.HtmlWindow(container)
                control.extra["engine"] = "html"
            except Exception:
                widget = wx.TextCtrl(
                    container, style=wx.TE_MULTILINE | wx.TE_READONLY
                    | wx.TE_WORDWRAP)
        control.widget = widget
        self._place(control, x, y, w, h)
        return control

    def _markdown_render(self, control):
        from .markdown import markdown_to_html
        source = control.extra.get("source", "")
        engine = control.extra.get("engine", "text")
        if engine == "text":
            control.widget.SetValue(source)
        else:
            control.widget.SetPage(markdown_to_html(source), "")

    def _build_spinner(self, name, container, x, y, w, h, line):
        import wx
        widget = wx.SpinCtrl(container, min=0, max=100, initial=0)
        widget.Bind(wx.EVT_SPINCTRL, lambda e: self.fire(
            name, "CHANGE", value=widget.GetValue()))
        control = Control(name, "wSpinner", widget, "", "", x, y, w, h)
        self._place(control, x, y, w, h)
        return control

    def _build_toggle(self, name, container, x, y, w, h, line):
        import wx
        widget = wx.ToggleButton(container)
        widget.Bind(wx.EVT_TOGGLEBUTTON, lambda e: self.fire(
            name, "CLICK", value=widget.GetValue()))
        control = Control(name, "wToggle", widget, "", "", x, y, w, h)
        self._place(control, x, y, w, h)
        return control

    def _build_hyperlink(self, name, container, x, y, w, h, line):
        import wx
        import wx.adv
        widget = wx.adv.HyperlinkCtrl(container, label=name, url="")
        widget.Bind(wx.adv.EVT_HYPERLINK, lambda e: self.fire(name, "CLICK"))
        control = Control(name, "wHyperlink", widget, "", "", x, y, w, h)
        self._place(control, x, y, w, h)
        return control

    def _build_colorpicker(self, name, container, x, y, w, h, line):
        import wx
        widget = wx.ColourPickerCtrl(container)
        widget.Bind(wx.EVT_COLOURPICKER_CHANGED, lambda e: self.fire(
            name, "CHANGE", value=_colour_to_hex(widget.GetColour())))
        control = Control(name, "wColorPicker", widget, "", "", x, y, w, h)
        self._place(control, x, y, w, h)
        return control

    def _build_filepicker(self, name, container, x, y, w, h, line):
        import wx
        widget = wx.FilePickerCtrl(container)
        widget.Bind(wx.EVT_FILEPICKER_CHANGED, lambda e: self.fire(
            name, "CHANGE", value=widget.GetPath()))
        control = Control(name, "wFilePicker", widget, "", "", x, y, w, h)
        self._place(control, x, y, w, h)
        return control

    def _build_image(self, name, container, x, y, w, h, line):
        import wx
        widget = wx.StaticBitmap(container)
        control = Control(name, "wImage", widget, "", "", x, y, w, h)
        self._place(control, x, y, w, h)
        return control

    def _build_listview(self, name, container, x, y, w, h, line):
        import wx
        widget = wx.ListCtrl(container, style=wx.LC_REPORT | wx.LC_SINGLE_SEL)
        control = Control(name, "wListview", widget, "", "", x, y, w, h)
        control.extra = {"columns": [], "stripes": False, "checkboxes": False,
                         "checked": set()}
        self._bind_listview_events(control)
        self._place(control, x, y, w, h)
        return control

    def _bind_listview_events(self, control):
        import wx
        widget = control.widget
        name = control.name
        widget.Bind(wx.EVT_LIST_ITEM_SELECTED, lambda e: self.fire(
            name, "SELECT", index=e.GetIndex()))
        widget.Bind(wx.EVT_LIST_ITEM_DESELECTED, lambda e: self.fire(
            name, "DESELECT", index=e.GetIndex()))
        widget.Bind(wx.EVT_LIST_ITEM_ACTIVATED, lambda e: self.fire(
            name, "DOUBLECLICK", index=e.GetIndex()))
        widget.Bind(wx.EVT_LIST_COL_CLICK, lambda e: self.fire(
            name, "HEADERCLICK", index=e.GetColumn()))
        widget.Bind(wx.EVT_LIST_ITEM_CHECKED, lambda e: self._lv_checked(
            control, e.GetIndex(), True))
        widget.Bind(wx.EVT_LIST_ITEM_UNCHECKED, lambda e: self._lv_checked(
            control, e.GetIndex(), False))

    def _lv_checked(self, control, index, checked):
        if not control.extra.get("checkboxes"):
            return
        state = control.extra["checked"]
        if checked:
            state.add(index)
        else:
            state.discard(index)
        self.fire(control.name, "CHECK", index=index, value=checked)

    def _listview_row_index(self, widget):
        index = widget.GetFirstSelected()
        return index if index >= 0 else None

    def _listview_retint(self, control):
        widget = control.widget
        palette = self._theme_palette(control.ctype)
        themed = bool(palette[0])
        stripes = control.extra.get("stripes")
        for position in range(widget.GetItemCount()):
            if themed:
                widget.SetItemTextColour(position, _colour(palette[1]))
            if stripes:
                if position % 2 == 1:
                    widget.SetItemBackgroundColour(
                        position, _colour("#2A2A2E" if themed else "#F2F2F2"))
                else:
                    widget.SetItemBackgroundColour(
                        position,
                        _colour(palette[0] if themed else "white"))
        widget.Refresh()

    def _lv_selectmode(self, args, line):
        import wx
        control = self._listview(args, line, "LISTVIEW.SELECTMODE")
        mode = str(args[1]).upper() if len(args) > 1 else "SINGLE"
        if mode not in ("SINGLE", "MULTI", "EXTENDED", "NONE"):
            raise RuntimeAbasicError(
                "ValueException",
                f"unknown select mode '{args[1]}' (use SINGLE, MULTI, "
                "EXTENDED, NONE)", line)
        parent = control.widget.GetParent()
        geometry = control.widget.GetSize()
        position = control.widget.GetPosition()
        widget = wx.ListCtrl(
            parent,
            style=wx.LC_REPORT
            | (wx.LC_SINGLE_SEL if mode == "SINGLE" else 0)
            | (wx.LC_NO_HEADER if mode == "NONE" else 0))
        self._copy_listview(control.widget, widget)
        control.widget.Destroy()
        control.widget = widget
        widget.SetPosition(position)
        widget.SetSize(geometry)
        self._bind_listview_events(control)
        self._apply_theme_to(control)

    @staticmethod
    def _copy_listview(old, new):
        for column in range(old.GetColumnCount()):
            item = old.GetColumn(column)
            new.InsertColumn(column, item.GetText(), format=item.GetAlign(),
                             width=old.GetColumnWidth(column))
        for row in range(old.GetItemCount()):
            index = new.InsertItem(new.GetItemCount(), "")
            for column in range(old.GetColumnCount()):
                new.SetItem(index, column, old.GetItem(row, column).GetText())

    def _lv_setstripes(self, args, line):
        control = self._listview(args, line, "LISTVIEW.STRIPES")
        control.extra["stripes"] = bool(args[1])
        self._listview_retint(control)

    def _lv_setcheckboxes(self, args, line):
        control = self._listview(args, line, "LISTVIEW.CHECKBOXES")
        control.extra["checkboxes"] = bool(args[1])
        control.widget.EnableCheckBoxes(bool(args[1]))

    def _build_treeview(self, name, container, x, y, w, h, line):
        import wx
        widget = wx.TreeCtrl(container, style=wx.TR_HIDE_ROOT
                             | wx.TR_HAS_BUTTONS | wx.TR_LINES_AT_ROOT)
        control = Control(name, "wTreeview", widget, "", "", x, y, w, h)
        control.extra = {"hidden_root": widget.AddRoot(""),
                         "items": {}, "names": {}, "check_state": {},
                         "base_text": {}}
        widget.Bind(wx.EVT_TREE_SEL_CHANGED, lambda _e: self.fire(
            name, "SELECT", value=self._tree_selected(widget)))
        widget.Bind(wx.EVT_TREE_ITEM_ACTIVATED, lambda _e: self.fire(
            name, "DOUBLECLICK", value=self._tree_selected(widget)))
        widget.Bind(wx.EVT_TREE_ITEM_EXPANDED, lambda e: self.fire(
            name, "EXPAND", value=self._tree_node_name(control, e.GetItem())))
        widget.Bind(wx.EVT_TREE_ITEM_COLLAPSED, lambda e: self.fire(
            name, "COLLAPSE",
            value=self._tree_node_name(control, e.GetItem())))
        widget.Bind(wx.EVT_LEFT_DOWN, self._tree_click(control))
        self._place(control, x, y, w, h)
        return control

    @staticmethod
    def _tree_node_name(control, item_id):
        return control.extra["names"].get(item_id)

    def _tree_click(self, control):
        import wx

        def handler(event):
            point = event.GetPosition()
            item_id, flags = control.widget.HitTest(point)
            name = control.extra["names"].get(item_id) if item_id else None
            on_icon = (flags & wx.TREE_HITTEST_ONITEMICON
                       or flags & wx.TREE_HITTEST_ONITEMSTATEICON)
            near_left = False
            if name and not on_icon:
                rect = control.widget.GetBoundingRect(item_id)
                if rect is not None:
                    near_left = point.x <= rect.x + self.S(18)
            if name and (on_icon or near_left) \
                    and name in control.extra["base_text"]:
                checked = not control.extra["check_state"].get(name, False)
                control.extra["check_state"][name] = checked
                self._tree_repaint_check(control, name)
                self.fire(control.name, "CHECK", value=name)
            event.Skip()
        return handler

    def _tree_repaint_check(self, control, node):
        widget = control.widget
        item_id = control.extra["items"].get(node)
        base = control.extra["base_text"].get(node, "")
        checked = control.extra["check_state"].get(node, False)
        widget.SetItemText(item_id, ("☑ " if checked else "☐ ") + base)

    def _tree_setchecked(self, args, line):
        control = self._tree(args, line, "TREE.SETCHECKED")
        if len(args) < 3:
            raise RuntimeAbasicError(
                "ArgumentException", "TREE.SETCHECKED needs control, node, "
                "state", line)
        node = str(args[1])
        if node not in control.extra["items"]:
            raise RuntimeAbasicError("GuiException",
                                     f"unknown node '{node}'", line)
        control.extra["check_state"][node] = bool(args[2])
        self._tree_repaint_check(control, node)

    def _tree_getchecked(self, args, line):
        control = self._tree(args, line, "TREE.GETCHECKED")
        node = str(args[1])
        if node not in control.extra["items"]:
            raise RuntimeAbasicError("GuiException",
                                     f"unknown node '{node}'", line)
        return bool(control.extra["check_state"].get(node, False))

    @staticmethod
    def _tree_selected(widget):
        item_id = widget.GetSelection()
        if item_id and item_id.IsOk():
            return widget.GetItemData(item_id)
        return None

    def _build_tabcontrol(self, name, container, x, y, w, h, line):
        import wx
        widget = wx.Notebook(container)
        widget.Bind(wx.EVT_NOTEBOOK_PAGE_CHANGED, lambda e: self.fire(
            name, "SELECT", index=e.GetSelection()))
        control = Control(name, "wTabcontrol", widget, "", "", x, y, w, h)
        control.extra = {"tab_count": 0}
        self._place(control, x, y, w, h)
        return control

    def _build_panel(self, name, container, x, y, w, h, line):
        import wx
        widget = wx.Panel(container)
        control = Control(name, "wPanel", widget, "", "", x, y, w, h)
        self._place(control, x, y, w, h)
        return control

    def _build_hbox(self, name, container, x, y, w, h, line):
        import wx
        widget = wx.Panel(container)
        widget.SetSizer(wx.BoxSizer(wx.HORIZONTAL))
        control = Control(name, "wHbox", widget, "", "", x, y, w, h)
        control.extra = {"layout": "HORIZONTAL", "spacing": 4}
        self._place(control, x, y, w, h)
        return control

    def _build_vbox(self, name, container, x, y, w, h, line):
        import wx
        widget = wx.Panel(container)
        widget.SetSizer(wx.BoxSizer(wx.VERTICAL))
        control = Control(name, "wVbox", widget, "", "", x, y, w, h)
        control.extra = {"layout": "VERTICAL", "spacing": 4}
        self._place(control, x, y, w, h)
        return control

    def _build_password(self, name, container, x, y, w, h, line):
        import wx
        widget = wx.TextCtrl(container, style=wx.TE_PASSWORD)
        control = Control(name, "wPassword", widget, "", "", x, y, w, h)
        self._place(control, x, y, w, h)
        return control

    def _build_masked(self, name, container, x, y, w, h, line):
        try:
            from wx.lib import masked
            widget = masked.TextCtrl(container, mask="")
        except Exception:
            widget = wx.TextCtrl(container)
        control = Control(name, "wMasked", widget, "", "", x, y, w, h)
        control.extra = {"mask": ""}
        self._place(control, x, y, w, h)
        return control

    def _build_calendar(self, name, container, x, y, w, h, line):
        import wx
        import wx.adv
        widget = wx.adv.CalendarCtrl(container)
        control = Control(name, "wCalendar", widget, "", "", x, y, w, h)
        self._place(control, x, y, w, h)
        return control

    def _build_richedit(self, name, container, x, y, w, h, line):
        import wx
        import wx.richtext
        widget = wx.richtext.RichTextCtrl(
            container, style=wx.richtext.RE_MULTILINE)
        control = Control(name, "wRichedit", widget, "", "", x, y, w, h)
        self._place(control, x, y, w, h)
        return control

    def _build_staticbox(self, name, container, x, y, w, h, line):
        import wx
        widget = wx.StaticBox(container, label=name)
        control = Control(name, "wStaticbox", widget, "", "", x, y, w, h)
        self._place(control, x, y, w, h)
        return control

    def _build_splitter(self, name, container, x, y, w, h, line):
        import wx
        widget = wx.SplitterWindow(container)
        control = Control(name, "wSplitter", widget, "", "", x, y, w, h)
        self._place(control, x, y, w, h)
        return control

    def _build_toolbar(self, name, container, x, y, w, h, line):
        import wx
        widget = wx.Panel(container)
        control = Control(name, "wToolbar", widget, "", "", x, y, w, h)
        self._place(control, x, y, w, h)
        return control

    def _build_statusbar(self, name, container, x, y, w, h, line):
        statusbar = container.GetStatusBar()
        if statusbar is None:
            statusbar = container.CreateStatusBar(1)
        control = Control(name, "wStatusbar", statusbar,
                          "", "", x, y, w, h)
        control.extra = {"fields": 1}
        return control

    def _build_codeeditor(self, name, container, x, y, w, h, line):
        from . import codeeditor
        control = codeeditor.build(self, name, container, x, y, w, h)
        self._place(control, x, y, w, h)
        return control

    def _build_canvas(self, name, container, x, y, w, h, line):
        import wx
        widget = wx.Panel(container, style=wx.FULL_REPAINT_ON_RESIZE)
        widget.SetBackgroundColour("white")
        control = Control(name, "wCanvas", widget, "", "", x, y, w, h)
        control.extra = {"ops": [], "photo": None}
        widget.Bind(wx.EVT_PAINT, lambda _e: self._canvas_paint(control))
        self._place(control, x, y, w, h)
        return control

    def _canvas_paint(self, control):
        import wx
        paint = wx.PaintDC(control.widget)
        paint.SetBackground(wx.Brush("white"))
        paint.Clear()
        for op in control.extra["ops"]:
            self._canvas_draw_op(paint, op)

    def _canvas_draw_op(self, dc, op):
        import wx
        kind = op[0]
        if kind == "PSET":
            _kind, x, y, fill = op
            dc.SetPen(wx.Pen(_colour(fill)))
            dc.SetBrush(wx.Brush(_colour(fill)))
            dc.DrawCircle(self.S(x), self.S(y),
                          max(1, int(round(self.scale))))
        elif kind == "LINE":
            _kind, x1, y1, x2, y2, fill = op
            dc.SetPen(wx.Pen(_colour(fill)))
            dc.DrawLine(self.S(x1), self.S(y1), self.S(x2), self.S(y2))
        elif kind == "RECT":
            _kind, x1, y1, x2, y2, fill = op
            dc.SetPen(wx.Pen(_colour(fill)))
            dc.SetBrush(wx.TRANSPARENT_BRUSH)
            dc.DrawRectangle(self.S(x1), self.S(y1),
                             self.S(x2 - x1), self.S(y2 - y1))
        elif kind == "CIRCLE":
            _kind, cx, cy, r, fill = op
            dc.SetPen(wx.Pen(_colour(fill)))
            dc.SetBrush(wx.TRANSPARENT_BRUSH)
            dc.DrawCircle(self.S(cx), self.S(cy), self.S(r))
        elif kind == "ELLIPSE":
            _kind, cx, cy, rx, ry, fill = op
            dc.SetPen(wx.Pen(_colour(fill)))
            dc.SetBrush(wx.TRANSPARENT_BRUSH)
            dc.DrawEllipse(self.S(cx - rx), self.S(cy - ry),
                           self.S(2 * rx), self.S(2 * ry))
        elif kind == "IMAGE":
            _kind, x, y, path, _fill = op
            bitmap = load_bitmap(path)
            if bitmap.IsOk():
                dc.DrawBitmap(bitmap, self.S(x), self.S(y), True)

    def _build_browser(self, name, container, x, y, w, h, line):
        import sys as _sys
        import wx
        control = Control(name, "wBrowser", None, "", "", x, y, w, h)
        try:
            parent_shown = bool(container.IsShownOnScreen())
        except Exception:
            parent_shown = True
        if _sys.platform == "win32" and not self._loop_running \
                and not parent_shown:
            # The MSW Edge (WebView2) backend needs a pumped message loop
            # while it initializes; creating it inside a bare script whose
            # window is hidden and has no running event loop can block
            # forever. Defer the real webview to WAIT (or the next pump)
            # and keep a plain placeholder in the layout meanwhile.
            placeholder = wx.Panel(container)
            control.widget = placeholder
            control.extra = {"engine": "webview-deferred", "url": "",
                             "loaded": False,
                             "defer_container": placeholder}
            self._deferred_browsers.append(control)
            self._place(control, x, y, w, h)
            return control
        try:
            from wx import html2
            from wx.html2 import WebView
            from wx.html2 import WebView
            widget = WebView.New(container)

            def on_web_loaded(_event, _name=name, _ctrl=control):
                _ctrl.extra["loaded"] = True
                self.fire(_name, "LOADED")
            widget.Bind(html2.EVT_WEBVIEW_LOADED, on_web_loaded)
            control.extra = {"engine": "webview", "url": "", "loaded": False}
        except Exception:
            try:
                import wx.html
                widget = wx.html.HtmlWindow(container)
                control.extra = {"engine": "html", "url": ""}
            except Exception:
                widget = wx.Panel(container)
                text = wx.TextCtrl(
                    widget, style=wx.TE_MULTILINE | wx.TE_READONLY
                    | wx.TE_WORDWRAP)
                control.extra = {"engine": "text", "url": "", "text": text}
        control.widget = widget
        self._place(control, x, y, w, h)
        return control

    def _browser_navigate(self, control, url, line=None):
        url = str(url).strip()
        if url and not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", url) \
                and not url.startswith("data:"):
            url = "https://" + url
        control.extra["url"] = url
        if control.extra.get("engine") == "webview-deferred":
            return  # applied when the webview is realized
        control.extra["loaded"] = False
        engine = control.extra["engine"]
        if engine == "webview":
            import wx
            widget = control.widget
            # on some platforms loading immediately after creation fails
            # silently; defer until the widget is fully realized
            wx.CallAfter(widget.LoadURL, url)
            return
        import re as _re
        import urllib.request as _request
        try:
            with _request.urlopen(str(url), timeout=15) as response:
                html = response.read().decode("utf-8", "replace")
        except Exception as exc:
            html = f"error loading {url}: {exc}"
        text = _re.sub(r"<script.*?</script>|<style.*?</style>", "", html,
                       flags=_re.S | _re.I)
        text = _re.sub(r"<[^>]+>", " ", text)
        import html as _html
        text = _html.unescape(_re.sub(r"[ \t]+", " ", text))
        if engine == "html":
            control.widget.SetPage(html)
        else:
            control.extra["text"].ChangeValue(text.strip())
        self.fire(control.name, "LOADED")

    def _build_timer(self, name, container, x, y, w, h, line):
        import wx
        control = Control(name, "wTimer", None, "", "", 0, 0, 0, 0)
        timer = wx.Timer()
        timer.Bind(wx.EVT_TIMER, lambda _e: self._tick(control))
        control.extra = {"interval": 1000, "running": False, "timer": timer}
        return control

    # -- generic control commands -------------------------------------------

    def control_command(self, cmd, args, line=None):
        self._check_main_thread(line, f"{cmd}")
        handler = self._CONTROL_COMMANDS.get(cmd)
        if handler is None:
            return False
        handler(self, args, line)
        return True

    def control_function(self, func, args, line=None):
        self._check_main_thread(line, f"{func}")
        handler = self._CONTROL_FUNCTIONS.get(func)
        if handler is not None:
            return handler(self, args, line)
        if func in ("GETWINWIDTH", "GETWINHEIGHT", "GETWINCAPTION",
                    "GETWINVISIBLE"):
            if not args:
                raise RuntimeAbasicError("ArgumentException",
                                         f"{func}: missing window name", line)
            return self.window_function(func, args, line)
        return _NOT_HANDLED

    def _cmd_settooltip(self, args, line):
        control = self.require_control(str(args[0]), line)
        text = str(args[1])
        entry = self.menu_items.get(control.name)
        if entry is not None:
            entry[0]["wx_menu"].FindItemById(entry[2]).SetHelp(text)
            return
        if control.widget is not None:
            control.widget.SetToolTip(text)

    def _cmd_setcontextmenu(self, args, line):
        import wx
        control = self.require_control(str(args[0]), line)
        menu = self._require_menu(str(args[1]), line)
        widget = control.widget
        if widget is None:
            return

        def on_context_menu(_event, _menu=menu):
            widget.PopupMenu(_menu["wx_menu"])

        widget.Bind(wx.EVT_CONTEXT_MENU, on_context_menu)

    def _arg_name(self, args, line, what):
        if not args:
            raise RuntimeAbasicError("ArgumentException",
                                     f"{what}: missing control name", line)
        return str(args[0])

    # text and state
    def _cmd_settext(self, args, line):
        control = self.require_control(self._arg_name(args, line, "SETTEXT"),
                                       line)
        value = args[1] if len(args) > 1 else ""
        text = "" if value is None else str(value)
        if control.ctype == "wEditbox":
            control.widget.SetValue(text)
        elif control.ctype == "wDatepicker":
            fmt = control.extra.get("dateformat")
            control.widget.SetValue(_date_from_str_fmt(text, fmt, line))
            self.fire(control.name, "CHANGE",
                      value=_date_to_str_fmt(control.widget.GetValue(), fmt))
        elif control.ctype == "wTimepicker":
            control.widget.SetTime(*_time_from_str(text, line))
            self.fire(control.name, "CHANGE",
                      value=_time_to_str(control.widget.GetTime()))
        elif control.ctype == "wEditarea":
            control.widget.ChangeValue(text)
        elif control.ctype == "wCodeEditor":
            from . import codeeditor
            codeeditor.set_text(self, control, text)
        elif control.ctype == "wMarkdown":
            control.extra["source"] = text
            self._markdown_render(control)
        elif control.ctype == "wSpinner":
            control.widget.SetValue(int(float(text or 0)))
        elif control.ctype in ("wStatic", "wButton", "wCheckbox",
                               "wRadiobutton", "wStaticbox", "wToggle",
                               "wHyperlink"):
            control.widget.SetLabel(text)
        elif control.ctype == "wCombobox":
            control.widget.SetStringSelection(text)
        elif control.ctype == "wStatusbar":
            self._status_settext([control.name, text], line)
        elif control.ctype == "wSlider":
            control.widget.SetValue(int(float(text or 0)))
        elif control.ctype == "wListbox":
            index = control.widget.FindString(text)
            if index >= 0:
                control.widget.SetSelection(index)
        elif control.ctype == "wCalendar":
            control.widget.SetDate(_date_from_str(text, line))
        elif control.ctype in ("wPassword", "wMasked", "wRichedit"):
            control.widget.SetValue(text)
        else:
            raise RuntimeAbasicError(
                "GuiException", f"control {control.ctype} has no text", line)

    def _fn_gettext(self, args, line):
        control = self.require_control(self._arg_name(args, line, "GETTEXT"),
                                       line)
        if control.ctype == "wEditbox":
            return control.widget.GetValue()
        if control.ctype == "wDatepicker":
            return _date_to_str_fmt(control.widget.GetValue(),
                                    control.extra.get("dateformat"))
        if control.ctype == "wTimepicker":
            return _time_to_str(control.widget.GetTime())
        if control.ctype == "wEditarea":
            return control.widget.GetValue()
        if control.ctype == "wCodeEditor":
            return control.widget.GetText()
        if control.ctype in ("wStatic", "wButton", "wCheckbox",
                             "wRadiobutton", "wStaticbox", "wToggle",
                             "wHyperlink"):
            return control.widget.GetLabel()
        if control.ctype == "wSpinner":
            return control.widget.GetValue()
        if control.ctype == "wMarkdown":
            return control.extra.get("source", "")
        if control.ctype == "wCombobox":
            return control.widget.GetStringSelection()
        if control.ctype == "wListbox":
            return self._selected_text(control.widget)
        if control.ctype == "wSlider":
            return control.widget.GetValue()
        if control.ctype == "wStatusbar":
            return control.widget.GetStatusText(0)
        if control.ctype in ("wPassword", "wMasked", "wRichedit"):
            return control.widget.GetValue()
        if control.ctype == "wCalendar":
            return _date_to_str(control.widget.GetDate())
        raise RuntimeAbasicError(
            "GuiException", f"control {control.ctype} has no text", line)

    def _cmd_cleartext(self, args, line):
        control = self.require_control(self._arg_name(args, line,
                                                      "CLEARTEXT"), line)
        if control.ctype == "wEditbox":
            control.widget.ChangeValue("")
        elif control.ctype == "wDatepicker":
            import wx
            control.widget.SetValue(wx.DateTime.Today())
        elif control.ctype == "wTimepicker":
            control.widget.SetTime(0, 0, 0)
        elif control.ctype == "wEditarea":
            control.widget.ChangeValue("")
        elif control.ctype == "wCodeEditor":
            from . import codeeditor
            codeeditor.set_text(self, control, "")
        elif control.ctype == "wMarkdown":
            control.extra["source"] = ""
            self._markdown_render(control)
        elif control.ctype == "wSpinner":
            control.widget.SetValue(0)
        elif control.ctype == "wListbox":
            control.widget.Clear()
        elif control.ctype == "wListview":
            control.widget.DeleteAllItems()
            control.extra.get("checked", set()).clear()
        elif control.ctype == "wTreeview":
            self._tree_clear([control.name], line)
        else:
            self._cmd_settext([control.name, ""], line)

    def _cmd_appendtext(self, args, line):
        control = self.require_control(self._arg_name(args, line,
                                                      "APPENDTEXT"), line)
        value = args[1] if len(args) > 1 else ""
        text = "" if value is None else str(value)
        if control.ctype in ("wEditarea", "wEditbox"):
            control.widget.AppendText(text)
        elif control.ctype == "wRichedit":
            control.widget.AppendText(text)
        elif control.ctype in ("wPassword", "wMasked"):
            control.widget.SetValue(control.widget.GetValue() + text)
        elif control.ctype == "wMarkdown":
            control.extra["source"] = control.extra.get("source", "") + text
            self._markdown_render(control)
        elif control.ctype == "wCodeEditor":
            from . import codeeditor
            codeeditor.append_text(self, control, text)
        elif control.ctype == "wListbox":
            control.widget.Append(text)
        else:
            raise RuntimeAbasicError(
                "GuiException", f"control {control.ctype} cannot append",
                line)

    # visibility / enablement
    def _cmd_showcontrol(self, args, line):
        control = self.require_control(
            self._arg_name(args, line, "SHOWCONTROL"), line)
        control.visible = True
        if control.widget is None:
            return
        control.widget.Show()
        if control.place_mode == "sizer":
            parent = control.widget.GetParent()
            if parent is not None and parent.GetSizer() is not None:
                parent.Layout()
        self._sync_enabled(control)

    def _cmd_hidecontrol(self, args, line):
        control = self.require_control(
            self._arg_name(args, line, "HIDECONTROL"), line)
        control.visible = False
        if control.widget is None:
            return
        control.widget.Hide()

    def _sync_enabled(self, control):
        if control.widget is None or control.ctype == "wTimer":
            return
        try:
            control.widget.Enable(control.enabled)
        except Exception:
            pass

    def _cmd_enablecontrol(self, args, line):
        control = self.require_control(
            self._arg_name(args, line, "ENABLECONTROL"), line)
        control.enabled = True
        if control.widget is not None:
            control.widget.Enable(True)

    def _cmd_disablecontrol(self, args, line):
        control = self.require_control(
            self._arg_name(args, line, "DISABLECONTROL"), line)
        control.enabled = False
        if control.widget is not None:
            control.widget.Enable(False)

    # geometry
    def _cmd_setcontrolxy(self, args, line):
        import wx
        control = self.require_control(
            self._arg_name(args, line, "SETCONTROLXY"), line)
        control.x, control.y = args[1], args[2]
        if getattr(control, "created_geom", None) is not None:
            control.created_geom = (control.x, control.y,
                                    control.created_geom[2],
                                    control.created_geom[3])
        self._rebase_control(control)
        if control.anchor:
            self._apply_anchor(control)
            return
        if control.widget is not None:
            control.widget.SetPosition(
                wx.Point(self.S(control.x), self.S(control.y)))

    def _cmd_setcontrolsize(self, args, line):
        import wx
        control = self.require_control(
            self._arg_name(args, line, "SETCONTROLSIZE"), line)
        control.w, control.h = args[1], args[2]
        if getattr(control, "created_geom", None) is not None:
            control.created_geom = (control.created_geom[0],
                                    control.created_geom[1],
                                    control.w, control.h)
        self._rebase_control(control)
        if control.widget is not None:
            control.widget.SetSize(
                wx.Size(self.S(control.w), self.S(control.h)))
            if control.anchor:
                control.anchor_base = None
                self._apply_anchor(control)

    def _fn_getcontrolwidth(self, args, line):
        return self.require_control(
            self._arg_name(args, line, "GETCONTROLWIDTH"), line).w

    def _fn_getcontrolheight(self, args, line):
        return self.require_control(
            self._arg_name(args, line, "GETCONTROLHEIGHT"), line).h

    def _cmd_setfocus(self, args, line):
        control = self.require_control(
            self._arg_name(args, line, "SETFOCUS"), line)
        if control.widget is not None:
            control.widget.SetFocus()

    def _cmd_destroycontrol(self, args, line):
        control = self.require_control(
            self._arg_name(args, line, "DESTROYCONTROL"), line)
        if control.ctype == "wTray":
            self._dispose_tray(control)
        elif control.ctype == "wProgress":
            self._dispose_progress(control)
        if control.widget is not None:
            control.widget.Destroy()
        self._forget_control_tree(control)

    def _fn_getcontrolvisible(self, args, line):
        return self.require_control(
            self._arg_name(args, line, "GETCONTROLVISIBLE"), line).visible

    def _fn_getcontrolenabled(self, args, line):
        return self.require_control(
            self._arg_name(args, line, "GETCONTROLENABLED"), line).enabled

    # properties
    def _cmd_setcontrolprop(self, args, line):
        if len(args) < 3:
            raise RuntimeAbasicError("ArgumentException",
                                     "SETCONTROLPROP needs control, name, "
                                     "value", line)
        control = self.require_control(str(args[0]), line)
        prop = str(args[1]).upper()
        value = args[2]
        self.set_control_prop(control, prop, value, line)

    def set_control_prop(self, control, prop, value, line=None):
        widget = control.widget
        control.extra.setdefault("props", {})
        if prop in ("BGCOLOR", "BG"):
            control.extra["props"]["BGCOLOR"] = str(value)
            if widget is not None:
                widget.SetBackgroundColour(_colour(value))
                widget.Refresh()
        elif prop in ("FGCOLOR", "FG"):
            control.extra["props"]["FGCOLOR"] = str(value)
            if widget is not None:
                widget.SetForegroundColour(_colour(value))
                widget.Refresh()
        elif prop == "FONT":
            control.extra["props"]["FONT"] = str(value)
            if widget is not None:
                widget.SetFont(self._font_from_spec(str(value)))
                widget.Refresh()
        elif prop == "TEXT":
            self._cmd_settext([control.name, value], line)
        elif prop == "CHECKED":
            if control.ctype in ("wCheckbox", "wRadiobutton", "wToggle"):
                widget.SetValue(bool(value))
            else:
                raise RuntimeAbasicError(
                    "GuiException",
                    f"{control.ctype} has no CHECKED property", line)
        elif prop == "VALUE":
            if control.ctype == "wProgressbar":
                widget.SetValue(min(int(float(value)), widget.GetRange()))
            elif control.ctype == "wSlider":
                widget.SetValue(int(float(value)))
            elif control.ctype == "wSpinner":
                widget.SetValue(int(float(value)))
            elif control.ctype == "wColorPicker":
                widget.SetColour(str(value))
            elif control.ctype == "wFilePicker":
                widget.SetPath(str(value))
            elif control.ctype == "wDatepicker":
                fmt = control.extra.get("dateformat")
                control.widget.SetValue(
                    _date_from_str_fmt(str(value), fmt, line))
                self.fire(control.name, "CHANGE",
                          value=_date_to_str_fmt(
                              control.widget.GetValue(), fmt))
            elif control.ctype == "wTimepicker":
                control.widget.SetTime(*_time_from_str(str(value), line))
                self.fire(control.name, "CHANGE",
                          value=_time_to_str(control.widget.GetTime()))
            elif control.ctype == "wCalendar":
                control.widget.SetDate(_date_from_str(str(value), line))
            else:
                raise RuntimeAbasicError(
                    "GuiException", f"{control.ctype} has no VALUE property",
                    line)
        elif prop == "MIN":
            if control.ctype == "wSlider":
                widget.SetRange(int(float(value)), widget.GetMax())
            elif control.ctype == "wSpinner":
                widget.SetRange(int(float(value)), widget.GetMax())
            else:
                raise RuntimeAbasicError(
                    "GuiException", f"{control.ctype} has no MIN property",
                    line)
        elif prop == "MAX":
            if control.ctype == "wProgressbar":
                widget.SetRange(int(float(value)))
            elif control.ctype == "wSlider":
                widget.SetRange(0, int(float(value)))
            elif control.ctype == "wSpinner":
                widget.SetRange(widget.GetMin(), int(float(value)))
            else:
                raise RuntimeAbasicError(
                    "GuiException", f"{control.ctype} has no MAX property",
                    line)
        elif prop == "IMAGE":
            if control.ctype not in ("wImage", "wCanvas"):
                raise RuntimeAbasicError(
                    "GuiException", f"{control.ctype} has no IMAGE property",
                    line)
            control.extra["photo"] = load_bitmap(str(value), line)
            if control.ctype == "wImage":
                widget.SetBitmap(control.extra["photo"])
                if control.w and control.h:
                    widget.SetSize(self.S(control.w), self.S(control.h))
            else:
                control.extra["ops"].append(
                    ["IMAGE", 0, 0, str(value), self.draw_color])
                widget.Refresh()
        elif prop == "URL":
            if control.ctype == "wBrowser":
                self._browser_navigate(control, value, line)
            elif control.ctype == "wHyperlink":
                widget.SetURL(str(value))
            else:
                raise RuntimeAbasicError(
                    "GuiException", f"{control.ctype} has no URL property",
                    line)
        elif prop == "PLACEHOLDER":
            if control.ctype in ("wEditbox", "wEditarea"):
                widget.SetHint(str(value))
            else:
                raise RuntimeAbasicError(
                    "GuiException",
                    f"{control.ctype} has no PLACEHOLDER property", line)
        elif prop == "SPACING":
            if control.ctype in ("wHbox", "wVbox"):
                control.extra["spacing"] = int(value)
            else:
                raise RuntimeAbasicError(
                    "GuiException", f"{control.ctype} has no SPACING property",
                    line)
        elif prop == "FLEX":
            if control.place_mode != "sizer":
                raise RuntimeAbasicError(
                    "GuiException",
                    f"'{control.name}' is not in a hbox/vbox/grid parent",
                    line)
            parent = control.widget.GetParent()
            sizer = parent.GetSizer() if parent is not None else None
            item = sizer.GetItem(control.widget) if sizer is not None else None
            if item is None:
                raise RuntimeAbasicError(
                    "GuiException",
                    f"'{control.name}' has no sizer item", line)
            item.SetProportion(max(int(value), 0))
            parent.Layout()
        elif prop == "MASK":
            if control.ctype != "wMasked":
                raise RuntimeAbasicError(
                    "GuiException", f"{control.ctype} has no MASK property",
                    line)
            control.extra["mask"] = str(value)
            setter = getattr(widget, "SetCtrlParameters", None)
            if setter is not None:
                setter(mask=str(value))
        elif prop == "FORMAT":
            if control.ctype != "wDatepicker":
                raise RuntimeAbasicError(
                    "GuiException", f"{control.ctype} has no FORMAT property",
                    line)
            spec = _date_format_spec(str(value), line)
            control.extra["dateformat"] = str(value).strip()
        elif prop == "VALUE":
            if control.ctype == "wCalendar":
                widget.SetDate(_date_from_str(str(value), line))
            else:
                raise RuntimeAbasicError(
                    "GuiException", f"{control.ctype} has no VALUE property",
                    line)
        elif prop == "PULSE":
            if control.ctype == "wProgressbar":
                widget.Pulse()
            else:
                raise RuntimeAbasicError(
                    "GuiException", f"{control.ctype} has no PULSE property",
                    line)
        elif prop == "ITEMS":
            if control.ctype == "wCombobox":
                widget.Set([str(v) for v in _to_list(value, line)])
            elif control.ctype == "wListbox":
                widget.Set([str(v) for v in _to_list(value, line)])
            else:
                raise RuntimeAbasicError(
                    "GuiException", f"{control.ctype} has no ITEMS property",
                    line)
        elif prop == "READONLY":
            if control.ctype == "wEditbox":
                widget.SetEditable(not bool(value))
            elif control.ctype == "wEditarea":
                widget.SetEditable(not bool(value))
            else:
                raise RuntimeAbasicError(
                    "GuiException",
                    f"{control.ctype} has no READONLY property", line)
        else:
            raise RuntimeAbasicError(
                "GuiException",
                f"unknown property {prop} for {control.ctype}", line)

    def _fn_getcontrolprop(self, args, line):
        if len(args) < 2:
            raise RuntimeAbasicError("ArgumentException",
                                     "GETCONTROLPROP needs control and name",
                                     line)
        control = self.require_control(str(args[0]), line)
        prop = str(args[1]).upper()
        widget = control.widget
        props = control.extra.setdefault("props", {})
        if prop in ("BGCOLOR", "BG"):
            return props.get("BGCOLOR", "")
        if prop in ("FGCOLOR", "FG"):
            return props.get("FGCOLOR", "")
        if prop == "FONT":
            return props.get("FONT", "")
        if prop == "TEXT":
            return self._fn_gettext([control.name], line)
        if prop == "CHECKED":
            if control.ctype in ("wCheckbox", "wRadiobutton", "wToggle"):
                return widget.GetValue()
            raise RuntimeAbasicError(
                "GuiException", f"{control.ctype} has no CHECKED property",
                line)
        if prop == "VALUE":
            if control.ctype == "wProgressbar":
                return widget.GetValue()
            if control.ctype == "wSlider":
                return widget.GetValue()
            if control.ctype == "wSpinner":
                return widget.GetValue()
            if control.ctype == "wColorPicker":
                return _colour_to_hex(widget.GetColour())
            if control.ctype == "wFilePicker":
                return widget.GetPath()
            if control.ctype == "wDatepicker":
                return _date_to_str_fmt(widget.GetValue(),
                                        control.extra.get("dateformat"))
            if control.ctype == "wTimepicker":
                return _time_to_str(widget.GetTime())
            if control.ctype == "wCalendar":
                return _date_to_str(widget.GetDate())
            if control.ctype == "wMasked":
                return widget.GetValue()
            raise RuntimeAbasicError(
                "GuiException", f"{control.ctype} has no VALUE property", line)
        if prop == "MIN":
            if control.ctype == "wSlider":
                return widget.GetMin()
            if control.ctype == "wSpinner":
                return widget.GetMin()
            raise RuntimeAbasicError(
                "GuiException", f"{control.ctype} has no MIN property", line)
        if prop == "URL":
            if control.ctype == "wHyperlink":
                return widget.GetURL()
        if prop == "MAX":
            if control.ctype == "wProgressbar":
                return widget.GetRange()
            if control.ctype == "wSlider":
                return widget.GetMax()
            if control.ctype == "wSpinner":
                return widget.GetMax()
            raise RuntimeAbasicError(
                "GuiException", f"{control.ctype} has no MAX property", line)
        if prop == "URL":
            if control.ctype != "wBrowser":
                raise RuntimeAbasicError(
                    "GuiException", f"{control.ctype} has no URL property",
                    line)
            return control.extra.get("url")
        if prop == "ITEMS":
            if control.ctype == "wCombobox":
                return AbasicList(list(widget.GetStrings()))
            if control.ctype == "wListbox":
                return AbasicList(list(widget.GetStrings()))
            raise RuntimeAbasicError(
                "GuiException", f"{control.ctype} has no ITEMS property", line)
        if prop == "FORMAT":
            if control.ctype != "wDatepicker":
                raise RuntimeAbasicError(
                    "GuiException", f"{control.ctype} has no FORMAT property",
                    line)
            return control.extra.get("dateformat") or "YYYY-MM-DD"
        raise RuntimeAbasicError(
            "GuiException", f"unknown property {prop} for {control.ctype}",
            line)

    # docking and anchoring
    def _cmd_setdock(self, args, line):
        if len(args) < 2:
            raise RuntimeAbasicError("ArgumentException",
                                     "SETDOCK needs control and side", line)
        control = self.require_control(str(args[0]), line)
        side = str(args[1]).upper()
        if side not in ("TOP", "BOTTOM", "LEFT", "RIGHT", "FILL", "NONE"):
            raise RuntimeAbasicError("ValueException",
                                     f"unknown dock side '{side}'", line)
        if side == "NONE":
            control.dock_side = None
            self._place(control, control.x, control.y, control.w, control.h)
            return
        control.dock_side = side
        window = self.windows.get(control.window_name)
        if window is not None:
            self._apply_window_layout(window)

    def _usable_client(self, window):
        """Client rectangle the program's controls may occupy.

        wx.Frame.GetClientSize excludes the menu bar and status bar on
        every supported platform. The overlap problem is therefore not
        the client size itself but controls that were created and sized
        before a status bar existed: creating the status bar shrinks the
        client while the controls keep their old extent, so their bottom
        edge lands over the status bar. _statusbar relayouts the window
        when that happens; this helper is the single source of truth for
        the area docks, anchors and auto-resize may fill.
        """
        return window.widget.GetClientSize()

    def _apply_window_layout(self, window, client=None):
        """Allocate docked controls around the window's client rectangle.

        Docks are consumed in creation order: LEFT/RIGHT take a
        full-height strip off the remaining rectangle (the control keeps
        its width), TOP/BOTTOM take a full-width strip (the control keeps
        its height), and FILL takes whatever remains. Runs on every
        window resize and once before the event loop starts.
        """
        cw, ch = client if client is not None \
            else self._usable_client(window)
        rx, ry, rw, rh = 0, 0, cw, ch
        for control in list(self.controls.values()):
            if control.window_name != window.name or \
                    not control.dock_side or control.widget is None:
                continue
            side = control.dock_side
            sw, sh = self.S(control.w), self.S(control.h)
            if side == "LEFT":
                dx, dy, dw, dh = rx, ry, sw, rh
                rx += sw
                rw -= sw
            elif side == "RIGHT":
                dx, dy, dw, dh = rx + rw - sw, ry, sw, rh
                rw -= sw
            elif side == "TOP":
                dx, dy, dw, dh = rx, ry, rw, sh
                ry += sh
                rh -= sh
            elif side == "BOTTOM":
                dx, dy, dw, dh = rx, ry + rh - sh, rw, sh
                rh -= sh
            else:  # FILL
                dx, dy, dw, dh = rx, ry, rw, rh
            control.x = int(round(dx / self.scale))
            control.y = int(round(dy / self.scale))
            control.w = int(round(dw / self.scale))
            control.h = int(round(dh / self.scale))
            control.widget.SetSize(self.S(control.x), self.S(control.y),
                                   self.S(control.w), self.S(control.h))
            self._apply_child_anchors(control)

    def _apply_child_anchors(self, control):
        for child in self.controls.values():
            if child.parent_name == control.name and child.anchor:
                self._apply_anchor(child)

    def apply_initial_layout(self):
        """One deterministic layout pass before the event loop starts.

        Auto-resize syncs its reference client size, docks are
        allocated, and anchors are re-recorded so they reflect the final
        window chrome.
        """
        for window in self.windows.values():
            client = self._usable_client(window)
            self._apply_autoresize(window, client)
            self._apply_window_layout(window, client)
            for control in self.controls.values():
                if control.window_name == window.name and control.anchor:
                    control.anchor_base = None
            self._apply_window_anchors(window)

    def _apply_autoresize(self, window, client=None):
        """Auto-resize: scale plain controls proportionally.

        With the default PROPORTIONAL mode, every control of the window
        that has no dock or anchor keeps its proportions. The scaling is
        idempotent: each control's geometry is recomputed from its
        recorded base geometry times the ratio of the current usable
        client size to the client size the base was recorded at. The
        result therefore depends only on the current client size, never
        on how many resize events fired, in which order, or whether one
        was seen mid-transition (which wxMSW does when maximizing).
        Creating the status bar shrinks the client, and the next pass
        compresses controls sized before it existed, so nothing ends
        over the bar.
        """
        cw, ch = client if client is not None \
            else self._usable_client(window)
        if cw <= 0 or ch <= 0:
            return
        window.last_client = [cw, ch]
        if window.autoresize != "PROPORTIONAL":
            return
        for control in list(self.controls.values()):
            if control.window_name != window.name:
                continue
            if control.dock_side or control.anchor:
                continue  # managed by the dock/anchor allocators
            if control.parent_name in self.controls:
                # children are scaled from their container; just record
                # their base at this client if never seen, so a later
                # scale pass ratios them against the right client size
                if getattr(control, "base_geom", None) is None and \
                        getattr(control, "base_client", None) is None:
                    control.base_geom = [float(control.x), float(control.y),
                                         float(control.w), float(control.h)]
                    control.base_client = [cw, ch]
                continue
            self._scale_control(control, cw, ch)

    def _scale_control(self, control, cw, ch):
        """Fit one control's geometry to the current client size."""
        if control.widget is None:
            return
        if control.ctype in ("wStatusbar", "wTimer", "wMenuItem"):
            return
        if getattr(control, "base_geom", None) is None:
            control.base_geom = [float(control.x), float(control.y),
                                 float(control.w), float(control.h)]
        if getattr(control, "base_client", None) is None:
            control.base_client = [cw, ch]
            return
        fx = cw / control.base_client[0]
        fy = ch / control.base_client[1]
        bx, by, bw, bh = control.base_geom
        control.x = int(round(bx * fx))
        control.y = int(round(by * fy))
        control.w = max(1, int(round(bw * fx))) if bw else 0
        control.h = max(1, int(round(bh * fy))) if bh else 0
        control.widget.SetSize(self.S(control.x), self.S(control.y),
                               self.S(control.w), self.S(control.h))
        for child in list(self.controls.values()):
            if child.parent_name != control.name:
                continue
            if child.dock_side or child.anchor:
                self._apply_anchor(child)
            elif child.place_mode == "sizer" or (child.w == 0 and child.h == 0):
                if child.ctype == "wTab":
                    # notebook page: sized by the tab control itself;
                    # its children follow the window's resize ratios
                    for grand in list(self.controls.values()):
                        if grand.parent_name != child.name:
                            continue
                        if grand.dock_side or grand.anchor:
                            self._apply_anchor(grand)
                        elif grand.place_mode != "sizer" and \
                                not (grand.w == 0 and grand.h == 0):
                            self._scale_control(grand, cw, ch)
                continue  # sizer-managed (toolbar buttons): the parent
                # widget's sizer reflows them; SetSize(0, 0) would make
                # them vanish on wxMSW
            else:
                self._scale_control(child, cw, ch)

    def _rebase_control(self, control):
        """Make the control's current geometry its auto-resize base."""
        control.base_geom = [float(control.x), float(control.y),
                             float(control.w), float(control.h)]
        window = self.windows.get(control.window_name)
        if window is not None and window.widget is not None:
            cw, ch = self._usable_client(window)
            if cw > 0 and ch > 0:
                control.base_client = [cw, ch]

    def _cmd_setanchor(self, args, line):
        control = self.require_control(str(args[0]), line)
        control.anchor = tuple(str(a).upper() for a in args[1:])
        self._apply_anchor(control)

    def _apply_window_anchors(self, window):
        for control in self.controls.values():
            if control.window_name == window.name and control.anchor:
                self._apply_anchor(control)

    def _record_anchor_margins(self, control):
        """Snapshot the control's edge distances, in device pixels.

        For a control inside a container the distances are taken from the
        geometry the program gave both controls at creation, so the
        result does not depend on whether docks or the statusbar have
        already resized the parent when SETANCHOR runs. For a control
        parented to the window itself the live usable client size is
        used (the window chrome is final by the time anchors are
        applied).
        """
        parent_w, parent_h = control.widget.GetParent().GetClientSize()
        parent_control = self.controls.get(control.parent_name)
        created = getattr(control, "created_geom", None)
        if parent_control is not None and created is not None:
            parent_created = getattr(parent_control, "created_geom", None)
            if parent_created is not None:
                parent_w = self.S(parent_created[2])
                parent_h = self.S(parent_created[3])
            x, y, w, h = created
        else:
            window = self.windows.get(control.window_name)
            if window is not None:
                parent_w, parent_h = self._usable_client(window)
            x, y, w, h = control.x, control.y, control.w, control.h
        control.anchor_base = (parent_w, parent_h)
        control.anchor_margins = (
            self.S(x),
            parent_w - self.S(x + w),
            self.S(y),
            parent_h - self.S(y + h),
        )

    def _apply_anchor(self, control):
        if not control.anchor or control.widget is None:
            return
        if control.anchor_base is None:
            self._record_anchor_margins(control)
        parent_control = self.controls.get(control.parent_name)
        if parent_control is not None:
            parent_w, parent_h = control.widget.GetParent().GetClientSize()
        else:
            window = self.windows.get(control.window_name)
            if window is None:
                return
            parent_w, parent_h = self._usable_client(window)
        base_w, base_h = control.anchor_base
        ml, mr, mt, mb = control.anchor_margins
        stretch_w = "LEFT" in control.anchor and "RIGHT" in control.anchor
        stretch_h = "TOP" in control.anchor and "BOTTOM" in control.anchor
        w, h = control.w, control.h
        if stretch_w:
            x = int(round(ml / self.scale))
            w = int(round((parent_w - ml - mr) / self.scale))
        elif "RIGHT" in control.anchor:
            x = int(round((parent_w - mr) / self.scale)) - w
        else:
            x = control.x
        if stretch_h:
            y = int(round(mt / self.scale))
            h = int(round((parent_h - mt - mb) / self.scale))
        elif "BOTTOM" in control.anchor:
            y = int(round((parent_h - mb) / self.scale)) - h
        else:
            y = control.y
        control.x, control.y, control.w, control.h = x, y, w, h
        import wx
        control.widget.SetSize(self.S(x), self.S(y), self.S(w), self.S(h))
        for child in self.controls.values():
            if child.parent_name == control.name and child.anchor:
                self._apply_anchor(child)

    # -- Listbox / Combobox helpers ------------------------------------------

    def _listbox_control(self, args, line, what):
        if not args:
            raise RuntimeAbasicError("ArgumentException",
                                     f"{what}: missing control name", line)
        control = self.require_control(str(args[0]), line)
        if control.ctype != "wListbox":
            raise RuntimeAbasicError("GuiException",
                                     f"'{control.name}' is not a wListbox",
                                     line)
        return control

    def _lb_add(self, args, line):
        control = self._listbox_control(args, line, "LISTBOX.ADD")
        for item in args[1:]:
            control.widget.Append(str(item))

    def _lb_insert(self, args, line):
        control = self._listbox_control(args, line, "LISTBOX.INSERT")
        control.widget.Insert(str(args[2]), int(args[1]))

    def _lb_remove(self, args, line):
        control = self._listbox_control(args, line, "LISTBOX.REMOVE")
        control.widget.Delete(int(args[1]))

    def _lb_clear(self, args, line):
        control = self._listbox_control(args, line, "LISTBOX.CLEAR")
        control.widget.Clear()

    def _lb_getselected(self, args, line):
        control = self._listbox_control(args, line, "LISTBOX.GETSELECTED")
        return self._selection_index(control.widget)

    def _lb_select(self, args, line):
        control = self._listbox_control(args, line, "LISTBOX.SELECT")
        control.widget.SetSelection(int(args[1]))

    def _combo_control(self, args, line, what):
        if not args:
            raise RuntimeAbasicError("ArgumentException",
                                     f"{what}: missing control name", line)
        control = self.require_control(str(args[0]), line)
        if control.ctype != "wCombobox":
            raise RuntimeAbasicError("GuiException",
                                     f"'{control.name}' is not a wCombobox",
                                     line)
        return control

    def _combo_add(self, args, line):
        control = self._combo_control(args, line, "COMBO.ADD")
        for item in args[1:]:
            control.widget.Append(str(item))

    def _combo_clear(self, args, line):
        control = self._combo_control(args, line, "COMBO.CLEAR")
        control.widget.Clear()
        control.widget.SetValue("")

    def _combo_select(self, args, line):
        control = self._combo_control(args, line, "COMBO.SELECT")
        control.widget.SetSelection(int(args[1]))

    # -- event plumbing -------------------------------------------------------

    def fire(self, target, event, value=None, index=None, key=None, x=None,
             y=None):
        return self.interp.fire_handler(target, event, value=value,
                                        index=index, key=key, x=x, y=y)

    def _on_char_hook(self, event):
        import wx
        event.Skip()
        self._track_key(event, True)
        modifiers = event.GetModifiers()
        keycode = event.GetKeyCode()
        for entry in list(self._hotkeys):
            if entry["modifiers"] == modifiers and \
                    entry["keycode"] == keycode:
                wx.CallAfter(self.fire, entry["name"], entry["event"])
                return

    def _on_key_down(self, event):
        self._track_key(event, True)
        event.Skip()

    def _on_key_up(self, event):
        self._track_key(event, False)
        event.Skip()

    def _track_key(self, event, down):
        name = _key_name(event.GetKeyCode())
        if down:
            self._key_state.add(name)
        else:
            self._key_state.discard(name)

    def _on_motion(self, event):
        import wx
        position = wx.GetMousePosition()
        self._mouse["x"], self._mouse["y"] = position.x, position.y
        event.Skip()

    def keyboard_down(self, key):
        import wx
        name = str(key).upper()
        name = {"CONTROL": "CTRL", "ESC": "ESC", "ENTER": "RETURN"}.get(
            name, name)
        if name in ("CTRL", "SHIFT", "ALT"):
            codes = {"CTRL": wx.WXK_CONTROL, "SHIFT": wx.WXK_SHIFT,
                     "ALT": wx.WXK_ALT}
            return bool(wx.GetKeyState(codes[name]))
        return name in self._key_state

    def mouse_x(self):
        import wx
        return wx.GetMousePosition().x

    def mouse_y(self):
        import wx
        return wx.GetMousePosition().y

    def mouse_left(self):
        import wx
        return bool(wx.GetMouseState().LeftIsDown())

    def mouse_right(self):
        import wx
        return bool(wx.GetMouseState().RightIsDown())

    def hotkey(self, spec, name, line=None):
        import wx
        self.ensure_root(line)
        modifiers = 0
        keycode = None
        for part in str(spec).split("+"):
            token = part.strip().upper()
            if token in ("CTRL", "CONTROL"):
                modifiers |= wx.MOD_CONTROL
            elif token == "SHIFT":
                modifiers |= wx.MOD_SHIFT
            elif token == "ALT":
                modifiers |= wx.MOD_ALT
            elif token in ("META", "CMD", "WIN"):
                modifiers |= wx.MOD_RAW_CONTROL
            else:
                keycode = self._hotkey_keycode(token, spec, line)
        if keycode is None:
            raise RuntimeAbasicError(
                "GuiException", f"hotkey '{spec}' has no key", line)
        self._hotkeys.append({"modifiers": modifiers, "keycode": keycode,
                              "name": name, "event": "HOTKEY"})

    @staticmethod
    def _hotkey_keycode(token, spec, line):
        import wx
        if len(token) == 1:
            return ord(token.upper())
        function_keys = {f"F{index}": getattr(wx, f"WXK_F{index}")
                         for index in range(1, 13)}
        names = {"ESC": wx.WXK_ESCAPE, "SPACE": wx.WXK_SPACE,
                 "ENTER": wx.WXK_RETURN, "RETURN": wx.WXK_RETURN,
                 "TAB": wx.WXK_TAB, "DEL": wx.WXK_DELETE,
                 "DELETE": wx.WXK_DELETE, "UP": wx.WXK_UP,
                 "DOWN": wx.WXK_DOWN, "LEFT": wx.WXK_LEFT,
                 "RIGHT": wx.WXK_RIGHT, "PGUP": wx.WXK_PAGEUP,
                 "PGDN": wx.WXK_PAGEDOWN, "HOME": wx.WXK_HOME,
                 "END": wx.WXK_END, "INS": wx.WXK_INSERT,
                 "BACKSPACE": wx.WXK_BACK}
        if token in function_keys:
            return function_keys[token]
        if token in names:
            return names[token]
        raise RuntimeAbasicError("GuiException",
                                 f"cannot bind hotkey '{spec}'", line)

    # -- timers ---------------------------------------------------------------

    def timer_command(self, cmd, args, line=None):
        control = self.require_control(str(args[0]), line)
        if control.ctype != "wTimer":
            raise RuntimeAbasicError("GuiException",
                                     f"'{control.name}' is not a wTimer",
                                     line)
        if cmd == "SETINTERVAL" and len(args) == 2:
            control.extra["interval"] = int(args[1])
        elif cmd == "START" and not control.extra["running"]:
            control.extra["running"] = True
            self._schedule_tick(control)
        elif cmd == "STOP":
            control.extra["running"] = False
            control.extra["timer"].Stop()
        else:
            raise RuntimeAbasicError("GuiException",
                                     f"unknown timer command {cmd}", line)

    def _schedule_tick(self, control):
        import wx
        if not control.extra["running"]:
            return
        interval = max(control.extra["interval"], 10)
        control.extra["timer"].Start(interval, wx.TIMER_CONTINUOUS)

    def _tick(self, control):
        if not control.extra.get("running"):
            return
        if self.root is None or control.name not in self.controls:
            control.extra["running"] = False
            control.extra["timer"].Stop()
            return
        self.fire(control.name, "TICK")

    # -- dialogs ----------------------------------------------------------------

    def _dialog_parent(self):
        """Parent dialogs to a visible program window; a hidden parent
        makes modal dialogs hang on wxMSW."""
        for window in reversed(list(self.windows.values())):
            if window.visible and window.widget:
                return window.widget
        return None

    def messagebox(self, args, line=None):
        import wx
        self.ensure_root(line)
        text = str(args[0]) if args else ""
        title = str(args[1]) if len(args) > 1 else "Message"
        dialog = wx.MessageDialog(self._dialog_parent(), text, title,
                                  wx.OK | wx.ICON_INFORMATION)
        dialog.ShowModal()
        dialog.Destroy()

    def confirm(self, args, line=None):
        import wx
        self.ensure_root(line)
        dialog = wx.MessageDialog(self._dialog_parent(),
                                  str(args[0]) if args else "Confirm?",
                                  "Confirm", wx.YES_NO | wx.ICON_QUESTION)
        result = dialog.ShowModal() == wx.ID_YES
        dialog.Destroy()
        return result

    def ask(self, args, line=None):
        import wx
        self.ensure_root(line)
        title = str(args[0]) if args else "Message"
        message = str(args[1]) if len(args) > 1 else ""
        buttons = str(args[2]).upper() if len(args) > 2 else "OK"
        icon = str(args[3]).upper() if len(args) > 3 else "INFO"
        button_styles = {
            "OK": wx.OK,
            "OKCANCEL": wx.OK | wx.CANCEL,
            "YESNO": wx.YES_NO,
            "YESNOCANCEL": wx.YES_NO | wx.CANCEL,
        }
        icon_styles = {
            "INFO": wx.ICON_INFORMATION,
            "WARNING": wx.ICON_WARNING,
            "ERROR": wx.ICON_ERROR,
            "QUESTION": wx.ICON_QUESTION,
        }
        if buttons not in button_styles:
            raise RuntimeAbasicError(
                "ValueException",
                f"unknown ASK buttons '{buttons}' (use OK, OKCANCEL, "
                "YESNO, YESNOCANCEL)", line)
        if icon not in icon_styles:
            raise RuntimeAbasicError(
                "ValueException",
                f"unknown ASK icon '{icon}' (use INFO, WARNING, ERROR, "
                "QUESTION)", line)
        labels = {
            wx.ID_OK: "OK", wx.ID_CANCEL: "CANCEL", wx.ID_YES: "YES",
            wx.ID_NO: "NO",
        }
        dialog = wx.MessageDialog(self._dialog_parent(), message, title,
                                  button_styles[buttons]
                                  | icon_styles[icon])
        result = dialog.ShowModal()
        dialog.Destroy()
        return labels.get(result, "CANCEL")

    def inputbox(self, args, line=None):
        import wx
        self.ensure_root(line)
        prompt = str(args[0]) if args else "Input:"
        title = str(args[1]) if len(args) > 1 else "Input"
        initial = str(args[2]) if len(args) > 2 else ""
        dialog = wx.TextEntryDialog(self._dialog_parent(), prompt, title,
                                    initial)
        result = dialog.ShowModal()
        value = dialog.GetValue() if result == wx.ID_OK else None
        dialog.Destroy()
        return value

    def filedialog(self, func, args, line=None):
        import wx
        self.ensure_root(line)
        if func == "OPEN":
            pattern = str(args[0]) if args and args[0] else "*.*"
            dialog = wx.FileDialog(self._dialog_parent(), "Open file", wildcard=pattern,
                                   style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST)
        elif func == "OPENMULTI":
            pattern = str(args[0]) if args and args[0] else "*.*"
            dialog = wx.FileDialog(self._dialog_parent(), "Open files",
                                   wildcard=pattern,
                                   style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST
                                   | wx.FD_MULTIPLE)
            chosen = dialog.ShowModal() in (wx.ID_OK, wx.ID_YES)
            from .values import AbasicList
            paths = AbasicList(list(dialog.GetPaths())) if chosen \
                else AbasicList([])
            dialog.Destroy()
            return paths
        elif func == "SAVE":
            dialog = wx.FileDialog(self._dialog_parent(), "Save file",
                                   style=wx.FD_SAVE
                                   | wx.FD_OVERWRITE_PROMPT)
        elif func == "FOLDER":
            dialog = wx.DirDialog(self._dialog_parent(), "Choose folder")
        else:
            raise RuntimeAbasicError("GuiException",
                                     f"unknown file dialog {func}", line)
        chosen = dialog.ShowModal() in (wx.ID_OK, wx.ID_YES)
        path = dialog.GetPath() if chosen else None
        dialog.Destroy()
        return path

    def colordialog(self, args, line=None):
        import wx
        self.ensure_root(line)
        dialog = wx.ColourDialog(self._dialog_parent())
        if dialog.ShowModal() != wx.ID_OK:
            dialog.Destroy()
            return None
        colour = dialog.GetColourData().GetColour()
        dialog.Destroy()
        return f"#{colour.Red():02X}{colour.Green():02X}{colour.Blue():02X}"

    def fontdialog(self, args, line=None):
        import wx
        self.ensure_root(line)
        dialog = wx.FontDialog(self._dialog_parent(), wx.FontData())
        if dialog.ShowModal() != wx.ID_OK:
            dialog.Destroy()
            return None
        font = dialog.GetFontData().GetChosenFont()
        dialog.Destroy()
        style = ",BOLD" if font.GetWeight() == wx.FONTWEIGHT_BOLD else ""
        return f"{font.GetFaceName()},{font.GetPointSize()}{style}"

    # -- clipboard ---------------------------------------------------------

    def clipboard_settext(self, text, line=None):
        import wx
        self.ensure_root(line)
        data = wx.TextDataObject(str(text))
        if not self._clipboard_open(line):
            raise RuntimeAbasicError(
                "GuiException",
                "cannot open the clipboard - another program may be "
                "holding it open", line)
        try:
            if not wx.TheClipboard.SetData(data):
                raise RuntimeAbasicError("GuiException",
                                         "cannot write the clipboard", line)
            # Flush asks the OS to take ownership of the data at once;
            # on wxMSW a later read-back can otherwise fail. Flush does
            # not close the clipboard on every platform, so Close is
            # always called in the finally block.
            try:
                wx.TheClipboard.Flush()
            except Exception:
                pass
        except RuntimeAbasicError:
            raise
        except Exception as exc:
            raise RuntimeAbasicError("GuiException",
                                     f"clipboard error: {exc}", line) from None
        finally:
            try:
                wx.TheClipboard.Close()
            except Exception:
                pass

    def _clipboard_open(self, line, attempts=20):
        """Open the clipboard, retrying with backoff.

        On Windows the clipboard is a shared resource: clipboard managers,
        remote-desktop sessions or a slow reader in another program can
        hold it for hundreds of milliseconds, so a fixed short retry
        window fails in real sessions. Escalating 10 ms -> 100 ms waits
        give roughly 1.5 s before giving up.
        """
        import wx
        import time as _time
        delay = 0.01
        for attempt in range(attempts):
            if wx.TheClipboard.Open():
                return True
            if attempt < attempts - 1:
                _time.sleep(delay)
                delay = min(delay * 2, 0.1)
        return False

    def clipboard_gettext(self, line=None):
        import wx
        self.ensure_root(line)
        data = wx.TextDataObject()
        if not self._clipboard_open(line):
            return None
        try:
            success = wx.TheClipboard.GetData(data)
        finally:
            wx.TheClipboard.Close()
        return data.GetText() if success else None

    def clipboard_clear(self, line=None):
        import wx
        self.ensure_root(line)
        if self._clipboard_open(line):
            try:
                wx.TheClipboard.Clear()
            finally:
                wx.TheClipboard.Close()

    # -- menus ---------------------------------------------------------------

    def menu_command(self, cmd, args, line=None):
        import wx
        self.ensure_root(line)
        self._check_main_thread(line, f"{cmd}")
        if cmd == "CREATEMENU" and len(args) == 1:
            name = str(args[0])
            self.menus[name] = {"menubar": wx.MenuBar(), "menu": None,
                                "wx_menu": wx.Menu(), "path": name}
            return
        if cmd == "ADDMENU" and len(args) == 2:
            parent = self._require_menu(str(args[0]), line)
            label = str(args[1])
            submenu = wx.Menu()
            path = f"{parent['path']}.{label}"
            if parent["menubar"] is not None:
                parent["menubar"].Append(submenu, label)
            else:
                parent["wx_menu"].AppendSubMenu(submenu, label)
            self.menus[path] = {"menubar": None, "wx_menu": submenu,
                                "path": path}
            return
        if cmd == "ADDMENUITEM" and len(args) == 4:
            parent = self._require_menu(f"{args[0]}.{args[1]}", line)
            label, item_name = str(args[2]), str(args[3])
            item_id = wx.NewIdRef()
            parent["wx_menu"].Append(item_id, label)
            parent["wx_menu"].Bind(
                wx.EVT_MENU, lambda _e: self.fire(item_name, "CLICK"),
                id=item_id)
            self.controls[item_name] = Control(item_name, "wMenuItem", None,
                                               "", "")
            self.menu_items[item_name] = (parent, label, item_id)
            return
        if cmd == "ADDMENUITEM" and len(args) == 3:
            parent = self._require_menu(str(args[0]), line)
            label, item_name = str(args[1]), str(args[2])
            item_id = wx.NewIdRef()
            parent["wx_menu"].Append(item_id, label)
            parent["wx_menu"].Bind(
                wx.EVT_MENU, lambda _e: self.fire(item_name, "CLICK"),
                id=item_id)
            self.controls[item_name] = Control(item_name, "wMenuItem", None,
                                               "", "")
            self.menu_items[item_name] = (parent, label, item_id)
            return
        if cmd == "ADDMENUCHECK" and len(args) == 4:
            parent = self._require_menu(f"{args[0]}.{args[1]}", line)
            label, item_name = str(args[2]), str(args[3])
            item_id = wx.NewIdRef()
            parent["wx_menu"].AppendCheckItem(item_id, label)
            parent["wx_menu"].Bind(
                wx.EVT_MENU,
                lambda _e: self.fire(item_name, "CLICK",
                                     value=parent["wx_menu"]
                                     .IsChecked(item_id)),
                id=item_id)
            control = Control(item_name, "wMenuItem", None, "", "")
            self.controls[item_name] = control
            self.menu_items[item_name] = (parent, label, item_id)
            return
        if cmd == "ADDMENUSEPARATOR" and len(args) == 2:
            parent = self._require_menu(f"{args[0]}.{args[1]}", line)
            parent["wx_menu"].AppendSeparator()
            return
        if cmd == "SETMENU" and len(args) == 2:
            window = self.require_window(str(args[0]), line)
            menu = self._require_menu(str(args[1]), line)
            window.widget.SetMenuBar(menu["menubar"])
            window.menubar = menu
            root_path = menu["path"]
            for item_name, (parent, _label, _item_id) in \
                    self.menu_items.items():
                if parent["path"] == root_path or \
                        parent["path"].startswith(root_path + "."):
                    item = self.controls.get(item_name)
                    if item is not None:
                        item.window_name = window.name
                        item.parent_name = parent["path"]
            return
        if cmd == "SHORTCUT" and len(args) == 2:
            self.hotkey(str(args[0]), str(args[1]), line)
            self._hotkeys[-1]["event"] = "CLICK"
            return
        if cmd == "SETMENULABEL" and len(args) == 2:
            self._menu_setlabel(args, line)
            return
        if cmd == "SETMENUCHECKED" and len(args) == 2:
            self._menu_setchecked(args, line)
            return
        if cmd == "REMOVEMENUITEM" and len(args) == 1:
            self._menu_remove_item(str(args[0]))
            return
        if cmd == "INSERTMENUITEM" and len(args) == 4:
            parent = self._require_menu(str(args[0]), line)
            index = int(args[1])
            label, item_name = str(args[2]), str(args[3])
            item_id = wx.NewIdRef()
            parent["wx_menu"].Insert(index, item_id, label)
            parent["wx_menu"].Bind(
                wx.EVT_MENU,
                lambda _e, _name=item_name: self.fire(_name, "CLICK"),
                id=item_id)
            self.controls[item_name] = Control(item_name, "wMenuItem", None,
                                               "", "")
            self.menu_items[item_name] = (parent, label, item_id)
            return
        raise RuntimeAbasicError("GuiException",
                                 f"unknown menu command {cmd}", line)

    def _browser_nav(self, control, action):
        widget = control.widget
        engine = control.extra.get("engine")
        if engine == "webview":
            if action == "BACK":
                widget.GoBack()
            elif action == "FORWARD":
                widget.GoForward()
            elif action == "RELOAD":
                widget.Reload()
            elif action == "STOP":
                widget.Stop()
        elif action == "RELOAD" and control.extra.get("url"):
            self._browser_navigate(control, control.extra["url"])

    def _menu_remove_item(self, item_name):
        entry = self.menu_items.pop(item_name, None)
        if entry is None:
            return
        _parent, _label, item_id = entry
        _parent["wx_menu"].Delete(item_id)

    def _menu_entry_index(self, item_name, line):
        entry = self.menu_items.get(item_name)
        if entry is None:
            raise RuntimeAbasicError("GuiException",
                                     f"unknown menu item '{item_name}'",
                                     line)
        return entry

    def _menu_enable(self, args, line):
        parent, _label, item_id = self._menu_entry_index(str(args[0]), line)
        parent["wx_menu"].Enable(item_id, True)

    def _menu_disable(self, args, line):
        parent, _label, item_id = self._menu_entry_index(str(args[0]), line)
        parent["wx_menu"].Enable(item_id, False)

    def _menu_setlabel(self, args, line):
        parent, _label, item_id = self._menu_entry_index(str(args[0]), line)
        parent["wx_menu"].FindItemById(item_id).SetItemLabel(str(args[1]))

    def _menu_setchecked(self, args, line):
        parent, _label, item_id = self._menu_entry_index(str(args[0]), line)
        parent["wx_menu"].Check(item_id, bool(args[1]))

    def _menu_seticon(self, args, line):
        parent, _label, item_id = self._menu_entry_index(str(args[0]), line)
        bitmap = load_bitmap(str(args[1]), line)
        parent["wx_menu"].FindItemById(item_id).SetBitmap(bitmap)
        self.menu_icons.append(bitmap)  # keep a reference alive

    def _require_menu(self, path, line):
        menu = self.menus.get(str(path))
        if menu is None:
            raise RuntimeAbasicError("GuiException",
                                     f"unknown menu '{path}'", line)
        return menu

    # -- module-level GUI helpers (LISTVIEW, TREE, TAB, ...) -----------------

    def set_theme(self, name, line=None):
        self.ensure_root(line)
        theme = str(name).upper()
        if theme == "SYSTEM":
            self.theme = "SYSTEM"
            return
        if theme not in ("DARK", "LIGHT"):
            raise RuntimeAbasicError(
                "ValueException",
                f"unknown theme '{name}' (use SYSTEM, LIGHT, DARK)", line)
        self.theme = theme
        for control in self.controls.values():
            self._apply_theme_to(control)
        for window in self.windows.values():
            self._apply_window_theme(window.widget)

    def _apply_window_theme(self, frame):
        palette = self._theme_palette()
        if palette[0]:
            frame.SetBackgroundColour(_colour(palette[0]))

    # native widgets where forced colours break the MSW themed renderer
    _THEME_NATIVE_TYPES = ("wTimer", "wMenuItem", "wProgressbar",
                           "wDatepicker", "wTimepicker", "wCalendar",
                           "wStatusbar", "wTabcontrol", "wProgress")
    # text-entry surfaces get an elevated dark shade with brighter text
    _THEME_INPUT_TYPES = ("wEditbox", "wEditarea", "wPassword", "wMasked",
                          "wRichedit", "wCombobox", "wSpinner", "wListbox",
                          "wListview", "wStaticbox")

    def _theme_palette(self, for_type=None):
        if self.theme == "DARK":
            bg, fg = "#1E1E1E", "#E8E8E8"
            if for_type in self._THEME_INPUT_TYPES:
                bg = "#2A2A2E"
            return (bg, fg)
        if self.theme == "LIGHT":
            return ("#F0F0F0", "#202020")
        return ("", "")

    def _apply_theme_to(self, control):
        if control.ctype in self._THEME_NATIVE_TYPES:
            # the gauge is left native: on Windows its fill follows the
            # foreground colour, and custom colours switch off the themed
            # renderer leaving the bar empty; pickers, tabs, tray and
            # statusbar keep their platform rendering
            return
        widget = control.widget
        if widget is None:
            return
        palette = self._theme_palette(control.ctype)
        if not palette[0]:
            return
        try:
            widget.SetBackgroundColour(_colour(palette[0]))
            widget.SetForegroundColour(_colour(palette[1]))
            widget.Refresh()
        except Exception:
            pass
        if control.ctype == "wListview":
            self._listview_retint(control)

    def layout_command(self, cmd, args, line=None):
        import wx
        if cmd == "SET" and len(args) == 2:
            control = self.require_control(str(args[0]), line)
            mode = str(args[1]).upper()
            if mode not in ("VERTICAL", "HORIZONTAL", "GRID"):
                raise RuntimeAbasicError(
                    "ValueException",
                    f"unknown layout '{args[1]}' "
                    "(use VERTICAL, HORIZONTAL, GRID)", line)
            control.extra["layout"] = mode
            if control.widget is not None:
                sizers = {"VERTICAL": wx.BoxSizer(wx.VERTICAL),
                          "HORIZONTAL": wx.BoxSizer(wx.HORIZONTAL),
                          "GRID": wx.GridSizer(0, 2, 0, 0)}
                control.widget.SetSizer(sizers[mode], True)
        elif cmd == "SPACING" and len(args) == 2:
            control = self.require_control(str(args[0]), line)
            control.extra["spacing"] = int(args[1])
        else:
            raise RuntimeAbasicError("GuiException",
                                     f"unknown LAYOUT command {cmd}", line)

    def mouse_setposition(self, args, line=None):
        if len(args) < 2:
            raise RuntimeAbasicError("ArgumentException",
                                     "MOUSE.SETPOSITION needs x and y", line)
        if sys.platform == "win32":
            import ctypes
            ctypes.windll.user32.SetCursorPos(int(args[0]), int(args[1]))

    def set_cursor(self, args, line=None):
        if len(args) < 2:
            raise RuntimeAbasicError("ArgumentException",
                                     "SETCURSOR needs control and cursor",
                                     line)
        control = self.require_control(str(args[0]), line)
        if control.widget is not None:
            control.widget.SetCursor(_cursor(args[1]))

    def draw_command(self, cmd, args, line=None):
        self._check_main_thread(line, f"{cmd}")
        if not args:
            raise RuntimeAbasicError("ArgumentException",
                                     f"{cmd}: missing canvas name", line)
        control = self.require_control(str(args[0]), line)
        if control.ctype != "wCanvas":
            raise RuntimeAbasicError("GuiException",
                                     f"'{control.name}' is not a wCanvas",
                                     line)
        ops = control.extra["ops"]
        if cmd == "PSET" and len(args) >= 3:
            ops.append(["PSET", args[1], args[2], self.draw_color])
        elif cmd == "LINE" and len(args) >= 5:
            ops.append(["LINE", args[1], args[2], args[3], args[4],
                        self.draw_color])
        elif cmd == "RECT" and len(args) >= 5:
            ops.append(["RECT", args[1], args[2], args[3], args[4],
                        self.draw_color])
        elif cmd == "CIRCLE" and len(args) >= 4:
            ops.append(["CIRCLE", args[1], args[2], args[3],
                        self.draw_color])
        elif cmd == "ELLIPSE" and len(args) >= 5:
            ops.append(["ELLIPSE", args[1], args[2], args[3], args[4],
                        self.draw_color])
        elif cmd == "FILLCOLOR" and len(args) >= 2:
            self.draw_color = str(args[1])
        elif cmd == "LOADIMAGE" and len(args) >= 2:
            control.extra["photo"] = load_bitmap(str(args[1]), line)
        elif cmd == "SHOWIMAGE" and len(args) >= 3:
            if control.extra.get("photo") is None:
                raise RuntimeAbasicError(
                    "GuiException", "LOADIMAGE must run before SHOWIMAGE",
                    line)
            ops.append(["IMAGE", args[1], args[2], str(args[1]),
                        self.draw_color])
        elif cmd == "SAVEBITMAP" and len(args) >= 2:
            self._canvas_save(control, str(args[1]))
        else:
            raise RuntimeAbasicError("GuiException",
                                     f"bad drawing command {cmd}", line)
        control.widget.Refresh()

    def _canvas_save(self, control, path):
        import wx
        width, height = control.widget.GetSize()
        bitmap = wx.Bitmap(max(width, 1), max(height, 1))
        dc = wx.MemoryDC(bitmap)
        dc.SetBackground(wx.Brush("white"))
        dc.Clear()
        for op in control.extra["ops"]:
            self._canvas_draw_op(dc, op)
        dc.SelectObject(wx.NullBitmap)
        if not bitmap.SaveFile(path, _bitmap_type(path)):
            raise RuntimeAbasicError("IOException",
                                     f"cannot save bitmap '{path}'", None)

    def module_command(self, module, cmd, args, line=None):
        self._check_main_thread(line, f"{module}.{cmd}")
        handler = self._MODULE_COMMANDS.get((module, cmd))
        if handler is None:
            return False
        handler(self, args, line)
        return True

    def module_function(self, module, func, args, line=None):
        self._check_main_thread(line, f"{module}.{func}")
        handler = self._MODULE_FUNCTIONS.get((module, func))
        if handler is None:
            return _NOT_HANDLED
        return handler(self, args, line)

    # -- ListView ------------------------------------------------------------

    def _listview(self, args, line, what):
        if not args:
            raise RuntimeAbasicError("ArgumentException",
                                     f"{what}: missing control name", line)
        control = self.require_control(str(args[0]), line)
        if control.ctype != "wListview":
            raise RuntimeAbasicError("GuiException",
                                     f"'{control.name}' is not a wListview",
                                     line)
        return control

    def _lv_addcolumn(self, args, line):
        import wx
        control = self._listview(args, line, "LISTVIEW.ADDCOLUMN")
        if len(args) < 2:
            raise RuntimeAbasicError("ArgumentException",
                                     "LISTVIEW.ADDCOLUMN needs a title", line)
        title = str(args[1])
        width = args[2] if len(args) > 2 else 120
        columns = control.extra.setdefault("columns", [])
        index = len(columns)
        columns.append((f"c{index}", title))
        control.widget.InsertColumn(index, title, format=wx.LIST_FORMAT_LEFT,
                                    width=self.S(width))

    def _lv_setgrid(self, args, line):
        import sys
        control = self._listview(args, line, "LISTVIEW.GRID")
        control.extra["grid"] = bool(args[1])
        if sys.platform == "win32":
            import ctypes
            lvm_set_extended_style = 0x1036
            lvs_ex_gridlines = 0x0001
            hwnd = control.widget.GetHandle()
            ctypes.windll.user32.SendMessageW(
                hwnd, lvm_set_extended_style, lvs_ex_gridlines,
                lvs_ex_gridlines if control.extra["grid"] else 0)
            control.widget.Refresh()

    def _lv_setcolumnwidth(self, args, line):
        control = self._listview(args, line, "LISTVIEW.SETCOLUMNWIDTH")
        index = int(args[1])
        if not (0 <= index < control.widget.GetColumnCount()):
            raise RuntimeAbasicError(
                "IndexException", f"column {index} out of range", line)
        control.widget.SetColumnWidth(index, self.S(int(args[2])))

    def _lv_getcolumnwidth(self, args, line):
        control = self._listview(args, line, "LISTVIEW.GETCOLUMNWIDTH")
        index = int(args[1])
        if not (0 <= index < control.widget.GetColumnCount()):
            raise RuntimeAbasicError(
                "IndexException", f"column {index} out of range", line)
        return int(round(control.widget.GetColumnWidth(index) / self.scale))

    def _lv_addrow(self, args, line):
        control = self._listview(args, line, "LISTVIEW.ADDROW")
        values = _to_list(args[1] if len(args) > 1 else None, line)
        from ..values import abasic_repr
        display = [abasic_repr(v) if not isinstance(v, str) else v
                   for v in values]
        widget = control.widget
        index = widget.InsertItem(widget.GetItemCount(),
                                  display[0] if display else "")
        for column in range(1, min(len(display), widget.GetColumnCount())):
            widget.SetItem(index, column, display[column])
        self._listview_retint(control)
        self.fire(control.name, "CHANGE")

    def _lv_rowcount(self, args, line):
        control = self._listview(args, line, "LISTVIEW.ROWCOUNT")
        return control.widget.GetItemCount()

    def _lv_columncount(self, args, line):
        control = self._listview(args, line, "LISTVIEW.COLUMNCOUNT")
        return len(control.extra.get("columns", []))

    def _lv_getcell(self, args, line):
        control = self._listview(args, line, "LISTVIEW.GETCELL")
        row, col = int(args[1]), int(args[2])
        if not (0 <= row < control.widget.GetItemCount()):
            raise RuntimeAbasicError("IndexException",
                                     f"row {row} out of range", line)
        if not (0 <= col < control.widget.GetColumnCount()):
            raise RuntimeAbasicError("IndexException",
                                     f"column {col} out of range", line)
        return control.widget.GetItem(row, col).GetText()

    def _lv_setcell(self, args, line):
        control = self._listview(args, line, "LISTVIEW.SETCELL")
        row, col, value = int(args[1]), int(args[2]), str(args[3])
        if not (0 <= row < control.widget.GetItemCount()):
            raise RuntimeAbasicError("IndexException",
                                     f"row {row} out of range", line)
        if not (0 <= col < control.widget.GetColumnCount()):
            raise RuntimeAbasicError("IndexException",
                                     f"column {col} out of range", line)
        control.widget.SetItem(row, col, value)

    def _lv_getselectedrow(self, args, line):
        control = self._listview(args, line, "LISTVIEW.GETSELECTEDROW")
        return self._listview_row_index(control.widget)

    def _lv_selectrow(self, args, line):
        control = self._listview(args, line, "LISTVIEW.SELECTROW")
        row = int(args[1])
        if not (0 <= row < control.widget.GetItemCount()):
            raise RuntimeAbasicError("IndexException",
                                     f"row {row} out of range", line)
        control.widget.Select(row)

    def _lv_getselectedrows(self, args, line):
        control = self._listview(args, line, "LISTVIEW.GETSELECTEDROWS")
        widget = control.widget
        rows = []
        index = widget.GetFirstSelected()
        while index >= 0:
            rows.append(index)
            index = widget.GetNextSelected(index)
        return AbasicList(rows)

    def _lv_deleterow(self, args, line):
        control = self._listview(args, line, "LISTVIEW.DELETEROW")
        row = int(args[1])
        if not (0 <= row < control.widget.GetItemCount()):
            raise RuntimeAbasicError("IndexException",
                                     f"row {row} out of range", line)
        control.widget.DeleteItem(row)
        checked = control.extra.get("checked", set())
        control.extra["checked"] = {
            (index - 1 if index > row else index) for index in checked
            if index != row}
        self._listview_retint(control)
        self.fire(control.name, "CHANGE")

    def _lv_clear(self, args, line):
        control = self._listview(args, line, "LISTVIEW.CLEAR")
        control.widget.DeleteAllItems()
        control.extra.get("checked", set()).clear()
        self.fire(control.name, "CHANGE")

    def _lv_sort(self, args, line):
        control = self._listview(args, line, "LISTVIEW.SORT")
        column = int(args[1])
        descending = len(args) > 2 and str(args[2]).upper() == "DESC"
        widget = control.widget

        def sort_key(row):
            text = widget.GetItem(row, column).GetText() \
                if column < widget.GetColumnCount() else ""
            try:
                return (0, float(text), "")
            except ValueError:
                return (1, 0.0, text)

        rows = list(range(widget.GetItemCount()))
        ordered = sorted(rows, key=sort_key, reverse=descending)
        contents = []
        for row in ordered:
            contents.append([
                widget.GetItem(row, col).GetText()
                for col in range(widget.GetColumnCount())])
        widget.DeleteAllItems()
        for index, values in enumerate(contents):
            widget.InsertItem(index, values[0] if values else "")
            for col in range(1, len(values)):
                widget.SetItem(index, col, values[col])
        self._listview_retint(control)

    # -- TreeView --------------------------------------------------------------

    def _tree(self, args, line, what):
        if not args:
            raise RuntimeAbasicError("ArgumentException",
                                     f"{what}: missing control name", line)
        control = self.require_control(str(args[0]), line)
        if control.ctype != "wTreeview":
            raise RuntimeAbasicError("GuiException",
                                     f"'{control.name}' is not a wTreeview",
                                     line)
        return control

    def _tree_add(self, args, line):
        import wx
        control = self._tree(args, line, "TREE.ADD")
        if len(args) < 4:
            raise RuntimeAbasicError(
                "ArgumentException",
                'TREE.ADD needs control, parent ("NULL" for root), node '
                "name, text", line)
        parent = str(args[1])
        node_name, text = str(args[2]), str(args[3])
        extra = control.extra
        if node_name in extra["items"]:
            raise RuntimeAbasicError(
                "GuiException", f"node '{node_name}' already exists", line)
        if parent.upper() in ("NULL", "", "ROOT"):
            parent_id = extra["hidden_root"]
        elif parent in extra["items"]:
            parent_id = extra["items"][parent]
        else:
            raise RuntimeAbasicError(
                "GuiException", f"unknown node '{parent}'", line)
        item_id = control.widget.AppendItem(parent_id, text)
        control.widget.SetItemData(item_id, node_name)
        extra["items"][node_name] = item_id
        extra["names"][item_id] = node_name
        extra["base_text"][node_name] = text

    def _tree_delete(self, args, line):
        control = self._tree(args, line, "TREE.DELETE")
        node = str(args[1])
        item_id = control.extra["items"].get(node)
        if item_id is None:
            raise RuntimeAbasicError("GuiException",
                                     f"unknown node '{node}'", line)
        control.widget.Delete(item_id)
        self._tree_forget(control, node)

    def _tree_forget(self, control, node):
        extra = control.extra
        item_id = extra["items"].pop(node, None)
        if item_id is not None:
            extra["names"].pop(item_id, None)
        extra["base_text"].pop(node, None)
        extra["check_state"].pop(node, None)

    def _tree_expand(self, args, line):
        control = self._tree(args, line, "TREE.EXPAND")
        item_id = control.extra["items"].get(str(args[1]))
        if item_id is None:
            raise RuntimeAbasicError("GuiException",
                                     f"unknown node '{args[1]}'", line)
        control.widget.Expand(item_id)

    def _tree_collapse(self, args, line):
        control = self._tree(args, line, "TREE.COLLAPSE")
        item_id = control.extra["items"].get(str(args[1]))
        if item_id is None:
            raise RuntimeAbasicError("GuiException",
                                     f"unknown node '{args[1]}'", line)
        control.widget.Collapse(item_id)

    def _tree_clear(self, args, line):
        control = self._tree(args, line, "TREE.CLEAR")
        control.widget.DeleteChildren(control.extra["hidden_root"])
        control.extra["items"].clear()
        control.extra["names"].clear()
        control.extra["base_text"].clear()
        control.extra["check_state"].clear()

    def _tree_getselected(self, args, line):
        control = self._tree(args, line, "TREE.GETSELECTED")
        return self._tree_selected(control.widget)

    # -- TabControl --------------------------------------------------------------

    def _tab_control(self, args, line, what):
        if not args:
            raise RuntimeAbasicError("ArgumentException",
                                     f"{what}: missing control name", line)
        control = self.require_control(str(args[0]), line)
        if control.ctype != "wTabcontrol":
            raise RuntimeAbasicError("GuiException",
                                     f"'{control.name}' is not a wTabcontrol",
                                     line)
        return control

    def _tab_add(self, args, line):
        import wx
        control = self._tab_control(args, line, "TAB.ADD")
        title = str(args[1]) if len(args) > 1 else "Tab"
        index = control.extra["tab_count"]
        control.extra["tab_count"] = index + 1
        frame = wx.Panel(control.widget)
        control.widget.AddPage(frame, title)
        tab_name = f"{control.name}.tab{index}"
        self.controls[tab_name] = Control(tab_name, "wTab", frame,
                                          control.name, control.window_name)
        return None

    def _tab_select(self, args, line):
        control = self._tab_control(args, line, "TAB.SELECT")
        control.widget.SetSelection(int(args[1]))

    def _tab_delete(self, args, line):
        control = self._tab_control(args, line, "TAB.DELETE")
        index = int(args[1])
        if 0 <= index < control.widget.GetPageCount():
            page = control.widget.GetPage(index)
            control.widget.RemovePage(index)
            page_ctrl = next((c for c in self.controls.values()
                              if c.widget is page), None)
            page.Destroy()
            if page_ctrl is not None:
                self._forget_control_tree(page_ctrl)
            else:
                for name, other in list(self.controls.items()):
                    if other.widget is page:
                        self.controls.pop(name, None)

    def _forget_control_tree(self, control):
        """Remove a control and every control created inside it."""
        for child in list(self.controls.values()):
            if child.parent_name == control.name:
                self._forget_control_tree(child)
        self.controls.pop(control.name, None)

    def _tab_count(self, args, line):
        control = self._tab_control(args, line, "TAB.COUNT")
        return control.widget.GetPageCount()

    def _tab_getname(self, args, line):
        control = self._tab_control(args, line, "TAB.GETNAME")
        index = int(args[1])
        if not (0 <= index < control.widget.GetPageCount()):
            raise RuntimeAbasicError("IndexException",
                                     f"tab {index} out of range", line)
        page = control.widget.GetPage(index)
        for other in self.controls.values():
            if other.ctype == "wTab" and other.widget is page:
                return other.name
        raise RuntimeAbasicError("GuiException",
                                 f"tab {index} has no page control", line)

    def _tab_settitle(self, args, line):
        control = self._tab_control(args, line, "TAB.SETTITLE")
        if len(args) < 3:
            raise RuntimeAbasicError(
                "ArgumentException",
                "TAB.SETTITLE needs control, index and title", line)
        index = int(args[1])
        if 0 <= index < control.widget.GetPageCount():
            control.widget.SetPageText(index, str(args[2]))

    def _tab_getselected(self, args, line):
        control = self._tab_control(args, line, "TAB.GETSELECTED")
        return control.widget.GetSelection() \
            if control.widget.GetPageCount() else None

    # -- StatusBar / Toolbar ------------------------------------------------------

    def _statusbar(self, args, line, what):
        if not args:
            raise RuntimeAbasicError("ArgumentException",
                                     f"{what}: missing window name", line)
        key = str(args[0])
        declared = self.controls.get(key)
        if declared is not None and declared.ctype == "wStatusbar":
            return declared
        window = self.require_window(key, line)
        if window.statusbar is None:
            existing = window.widget.GetStatusBar()
            if existing is not None:
                control = self.controls.get(f"{window.name}.statusbar")
                if control is not None and control.widget is existing:
                    window.statusbar = control
                    return control
                window.statusbar = Control(
                    f"{window.name}.statusbar", "wStatusbar", existing,
                    window.name, window.name, 0, 0, 0, 24)
                window.statusbar.extra = {"fields": 1}
                self.controls[window.statusbar.name] = window.statusbar
                return window.statusbar
            # Record the reference client before creation so the pass
            # after creation compresses controls sized for the larger
            # area into the remaining space, instead of ending over the
            # status bar.
            self._apply_autoresize(window)
            statusbar = window.widget.CreateStatusBar(1)
            window.widget.Layout()
            window.widget.SendSizeEvent()
            name = f"{window.name}.statusbar"
            control = Control(name, "wStatusbar", statusbar,
                              window.name, window.name, 0, 0, 0, 24)
            control.extra = {"fields": 1}
            window.statusbar = control
            self.controls[name] = control
            self._apply_autoresize(window)
            self._apply_window_layout(window)
            self._apply_window_anchors(window)
        return window.statusbar

    def _status_settext(self, args, line):
        control = self._statusbar(args, line, "STATUS.SETTEXT")
        control.widget.SetStatusText(str(args[1]) if len(args) > 1 else "", 0)

    def _status_addpanel(self, args, line):
        control = self._statusbar(args, line, "STATUS.ADDPANEL")
        control.extra["fields"] += 1
        width = int(args[1]) if len(args) > 1 else 120
        control.extra.setdefault("widths", []).append(self.S(width))
        widget = control.widget
        widget.SetFieldsCount(control.extra["fields"])
        widget.SetStatusWidths([-1] + control.extra["widths"])

    def _status_setpaneltext(self, args, line):
        control = self._statusbar(args, line, "STATUS.SETPANELTEXT")
        index = int(args[1])
        if not (0 <= index < control.extra["fields"]):
            raise RuntimeAbasicError("IndexException",
                                     f"status panel {index} out of range",
                                     line)
        control.widget.SetStatusText(str(args[2]) if len(args) > 2 else "",
                                     index)

    def _browser(self, args, line):
        control = self.require_control(str(args[0]), line)
        if control.ctype != "wBrowser":
            raise RuntimeAbasicError(
                "GuiException", f"'{control.name}' is not a wBrowser", line)
        return control

    def _browser_ready(self, control, line=None):
        import wx
        widget = control.widget
        if control.extra.get("engine") != "webview":
            return True
        deadline = 5.0
        waited = 0.0
        while waited < deadline:
            try:
                busy = widget.IsBusy()
            except Exception:
                busy = False
            if control.extra.get("url"):
                if not busy and control.extra.get("loaded", False):
                    break
            elif not busy:
                break
            self.process_events(0.05)
            waited += 0.05
        self.process_events(0.02)
        return bool(control.extra.get("loaded", False))

    def _browser_script_guard(self, control, loaded):
        # wxMSW's Edge backend blocks forever in RunScript when the page
        # has not finished loading; refuse instead of wedging the app
        try:
            busy = control.widget.IsBusy()
        except Exception:
            busy = False
        if busy or (control.extra.get("url") and not loaded):
            raise RuntimeAbasicError(
                "GuiException",
                f"'{control.name}' page is not ready; script not run")

    def _browser_sethtml(self, args, line):
        control = self._browser(args, line)
        if len(args) < 2:
            raise RuntimeAbasicError("ArgumentException",
                                     "BROWSER.SETHTML needs html", line)
        html = str(args[1])
        engine = control.extra.get("engine")
        if engine == "webview":
            control.widget.SetPage(html, "")
        elif engine == "html":
            control.widget.SetPage(html)
        else:
            text = _re.sub(r"<script.*?</script>|<style.*?</style>", "",
                           html, flags=_re.S | _re.I)
            text = _re.sub(r"<[^>]+>", " ", text)
            import html as _html
            text = _html.unescape(_re.sub(r"[ \t]+", " ", text))
            control.extra["text"].ChangeValue(text.strip())
        control.extra["url"] = ""
        return None

    def _browser_evaljs(self, args, line):
        control = self._browser(args, line)
        if len(args) < 2:
            raise RuntimeAbasicError("ArgumentException",
                                     "BROWSER.EVALJS needs a script", line)
        widget = control.widget
        if control.extra.get("engine") != "webview":
            raise RuntimeAbasicError(
                "GuiException",
                f"'{control.name}' has no JavaScript engine", line)
        import json as _json
        script = str(args[1])
        loaded = self._browser_ready(control, line)
        self._browser_script_guard(control, loaded)
        widget.RunScript(script)
        self.process_events(0.02)
        return None

    def _browser_calljs(self, args, line):
        control = self._browser(args, line)
        if len(args) < 2:
            raise RuntimeAbasicError(
                "ArgumentException",
                "BROWSER.CALLJS needs a function name", line)
        widget = control.widget
        if control.extra.get("engine") != "webview":
            raise RuntimeAbasicError(
                "GuiException",
                f"'{control.name}' has no JavaScript engine", line)
        fn = str(args[1])
        call_args = [str(a) for a in args[2:]]
        script = f"{fn}(" + ", ".join(
            _json_quote(a) for a in call_args) + ")"
        loaded = self._browser_ready(control, line)
        self._browser_script_guard(control, loaded)
        widget.RunScript(script)
        self.process_events(0.02)
        return None

    def _browser_onnavigate(self, args, line):
        control = self._browser(args, line)
        if len(args) < 2:
            raise RuntimeAbasicError(
                "ArgumentException",
                "BROWSER.ONNAVIGATE needs a handler name", line)
        handler = str(args[1])
        engine = control.extra.get("engine")
        if engine == "webview-deferred":
            control.extra["pending_navigate_handler"] = handler
            return None
        widget = control.widget
        if engine != "webview":
            raise RuntimeAbasicError(
                "GuiException",
                f"'{control.name}' has no navigation events", line)
        self._bind_navigate(widget, control, handler)
        return None

    def _focus_set(self, args, line):
        if not args:
            raise RuntimeAbasicError("ArgumentException",
                                     "FOCUS.SET: missing control name", line)
        self.control_command("SETFOCUS", [str(args[0])], line)
        return None

    def _focus_next(self, args, line, step):
        import wx
        if not args:
            raise RuntimeAbasicError("ArgumentException",
                                     f"FOCUS: missing window name", line)
        window = self.require_window(str(args[0]), line)
        order = [c for c in self.controls.values()
                 if c.window_name == window.name and c.widget is not None
                 and c.ctype != "wTimer"
                 and getattr(c.widget, "AcceptsFocus", lambda: True)()]
        if not order:
            return None
        current = window.widget.FindFocus()
        names = [c.name for c in order]
        index = -1
        for i, c in enumerate(order):
            if c.widget is current:
                index = i
                break
        nxt = (index + step) % len(order)
        order[nxt].widget.SetFocus()
        return names[nxt]

    def _toast_show(self, args, line):
        import wx
        if not args:
            raise RuntimeAbasicError("ArgumentException",
                                     "TOAST.SHOW needs a message", line)
        message = str(args[0])
        seconds = float(args[1]) if len(args) > 1 else 3.0
        title = str(args[2]) if len(args) > 2 else ""
        parent = self._dialog_parent()
        # FRAME_FLOAT_ON_PARENT is an MSW assertion failure without a
        # parent; the toast must also work when every window is hidden
        if parent is not None:
            frame = wx.Frame(
                parent, title=title,
                style=wx.FRAME_NO_TASKBAR | wx.FRAME_FLOAT_ON_PARENT
                | wx.BORDER_SIMPLE)
        else:
            frame = wx.Frame(
                None, title=title, style=wx.FRAME_NO_TASKBAR | wx.BORDER_SIMPLE)
        panel = wx.Panel(frame)
        sizer = wx.BoxSizer(wx.VERTICAL)
        label = wx.StaticText(panel, label=message)
        sizer.Add(label, 0, wx.ALL, 12)
        panel.SetSizer(sizer)
        panel.Fit()
        frame.Fit()
        try:
            pos = parent.ClientToScreen(parent.GetClientSize())
            frame.SetPosition(wx.Point(max(pos.x - frame.GetSize().x - 16, 0),
                                       max(pos.y - frame.GetSize().y - 40, 0)))
        except Exception:
            pass
        frame.Show()

        def close(_event):
            try:
                frame.Destroy()
            except Exception:
                pass
        timer = wx.Timer(frame)
        timer.Bind(wx.EVT_TIMER, close)
        timer.StartOnce(max(int(seconds * 1000), 250))
        return None

    def _tray(self, args, line, what):
        import wx.adv
        if not args:
            raise RuntimeAbasicError("ArgumentException",
                                     f"{what}: missing tray name", line)
        name = str(args[0])
        control = self.controls.get(name)
        icon = None
        if control is not None and control.ctype == "wTray":
            icon = control.extra.get("trayIcon")
        return name, icon

    def _tray_create(self, args, line):
        import wx
        import wx.adv
        if len(args) < 1:
            raise RuntimeAbasicError("ArgumentException",
                                     "TRAY.CREATE needs a name", line)
        name = str(args[0])
        tooltip = str(args[1]) if len(args) > 1 else name
        icon_path = str(args[2]) if len(args) > 2 else ""
        if name in self.controls:
            raise RuntimeAbasicError(
                "GuiException",
                f"control name '{name}' already exists", line)
        tray = wx.adv.TaskBarIcon()
        icon = None
        if icon_path:
            # Constructing wx.Icon on a missing file wedges wxGTK's
            # shutdown (the process hangs at exit), so the path must be
            # verified before the icon object is created.
            if not os.path.exists(icon_path):
                raise RuntimeAbasicError(
                    "FileNotFoundException",
                    f"tray icon '{icon_path}' does not exist", line)
            try:
                icon = wx.Icon(icon_path)
            except Exception:
                icon = None
        if icon is None or not icon.IsOk():
            icon = wx.ArtProvider.GetIcon(wx.ART_INFORMATION)
        tray.SetIcon(icon, tooltip)
        control = Control(name, "wTray", None, "", "", 0, 0, 0, 0)
        control.extra = {"tray": tray, "trayIcon": icon}
        self.controls[name] = control

        def on_left(_event):
            self.fire(name, "CLICK")

        def on_right(event):
            self.fire(name, "RIGHTCLICK")
            event.Skip()

        tray.Bind(wx.adv.EVT_TASKBAR_LEFT_DOWN, on_left)
        tray.Bind(wx.adv.EVT_TASKBAR_RIGHT_DOWN, on_right)
        return None

    def _tray_notify(self, args, line):
        import wx
        import wx.adv
        if len(args) < 3:
            raise RuntimeAbasicError(
                "ArgumentException",
                "TRAY.NOTIFY needs name, title and message", line)
        control = self.require_control(str(args[0]), line)
        if control.ctype != "wTray":
            raise RuntimeAbasicError(
                "GuiException", f"'{control.name}' is not a tray icon", line)
        tray = control.extra.get("tray")
        if tray is not None:
            icon = control.extra.get("trayIcon")
            if icon is None:
                icon = wx.ArtProvider.GetIcon(wx.ART_INFORMATION)
            try:
                tray.ShowBalloon(str(args[1]), str(args[2]), 2500, icon)
            except Exception:
                pass
        return None

    def _dispose_tray(self, control):
        """Remove and destroy a TaskBarIcon; a live tray icon at process
        exit hangs the GTK backend."""
        tray = control.extra.pop("tray", None)
        if tray is not None:
            try:
                tray.RemoveIcon()
            except Exception:
                pass
            try:
                tray.Destroy()
            except Exception:
                pass

    def _dispose_progress(self, control):
        dialog = control.extra.pop("dialog", None)
        if dialog is not None:
            try:
                dialog.Destroy()
            except Exception:
                pass

    def _tray_remove(self, args, line):
        control = self.require_control(str(args[0]), line)
        if control.ctype != "wTray":
            raise RuntimeAbasicError(
                "GuiException", f"'{control.name}' is not a tray icon", line)
        self._dispose_tray(control)
        return None

    def _progress_open(self, args, line):
        import wx
        if len(args) < 3:
            raise RuntimeAbasicError(
                "ArgumentException",
                "PROGRESS.OPEN needs title, message and range", line)
        name = str(args[0])
        if name in self.controls:
            raise RuntimeAbasicError(
                "GuiException",
                f"progress '{name}' already exists", line)
        dialog = wx.ProgressDialog(str(args[1]), str(args[2]),
                                   maximum=max(int(args[3]), 1),
                                   parent=self._dialog_parent())
        control = Control(name, "wProgress", None, "", "", 0, 0, 0, 0)
        control.extra = {"dialog": dialog}
        self.controls[name] = control
        return None

    def _progress(self, args, line, what):
        if not args:
            raise RuntimeAbasicError("ArgumentException",
                                     f"{what}: missing progress name", line)
        control = self.require_control(str(args[0]), line)
        if control.ctype != "wProgress":
            raise RuntimeAbasicError(
                "GuiException", f"'{control.name}' is not a PROGRESS dialog",
                line)
        return control

    def _progress_update(self, args, line):
        control = self._progress(args, line, "PROGRESS.UPDATE")
        if len(args) < 2:
            raise RuntimeAbasicError("ArgumentException",
                                     "PROGRESS.UPDATE needs a value", line)
        dialog = control.extra["dialog"]
        message = str(args[2]) if len(args) > 2 else None
        dialog.Update(int(args[1]), message)
        return None

    def _progress_close(self, args, line):
        control = self._progress(args, line, "PROGRESS.CLOSE")
        dialog = control.extra.get("dialog")
        if dialog is not None:
            dialog.Destroy()
        control.extra["dialog"] = None
        return None

    def _rich(self, args, line, what):
        if not args:
            raise RuntimeAbasicError("ArgumentException",
                                     f"{what}: missing control name", line)
        control = self.require_control(str(args[0]), line)
        if control.ctype != "wRichedit":
            raise RuntimeAbasicError(
                "GuiException", f"'{control.name}' is not a wRichedit", line)
        return control

    def _rich_bold(self, args, line):
        self._rich(args, line, "RICH.BOLD").widget.ApplyBoldToSelection()
        return None

    def _rich_italic(self, args, line):
        self._rich(args, line, "RICH.ITALIC").widget.ApplyItalicToSelection()
        return None

    def _rich_underline(self, args, line):
        self._rich(args, line, "RICH.UNDERLINE").widget.ApplyUnderlineToSelection()
        return None

    def _rich_fontsize(self, args, line):
        if len(args) < 2:
            raise RuntimeAbasicError("ArgumentException",
                                     "RICH.FONTSIZE needs a size", line)
        import wx
        import wx.richtext
        control = self._rich(args, line, "RICH.FONTSIZE")
        size = max(int(args[1]), 4)
        attr = wx.richtext.RichTextAttr()
        attr.SetFontSize(size)
        control.widget.SetStyle(control.widget.GetSelectionRange(), attr)
        return None

    def _wizard(self, args, line):
        import wx
        import wx.adv
        title = str(args[0]) if args else "Wizard"
        wizard = wx.adv.Wizard(self._dialog_parent(), title=title)
        name = f"wizard{len(self.controls)}"
        control = Control(name, "wWizard", wizard, "", "", 0, 0, 0, 0)
        control.extra = {"firstPage": None, "lastPage": None}
        self.controls[name] = control
        return control

    def _wizard_page(self, args, line):
        import wx
        import wx.adv
        if len(args) < 2:
            raise RuntimeAbasicError(
                "ArgumentException",
                "WIZARD.PAGE needs a page control name and a title", line)
        page_name = str(args[0])
        wizard_control = None
        for control in self.controls.values():
            if control.ctype == "wWizard":
                wizard_control = control
        if wizard_control is None:
            raise RuntimeAbasicError(
                "GuiException", "WIZARD.PAGE: no wizard is open", line)
        if page_name in self.controls:
            raise RuntimeAbasicError(
                "GuiException",
                f"control name '{page_name}' already exists", line)
        page = wx.adv.WizardPageSimple(wizard_control.widget)
        control = Control(page_name, "wPanel", page, "", "", 0, 0, 0, 0)
        control.window_name = wizard_control.name
        control.parent_name = wizard_control.name
        self.controls[page_name] = control
        if wizard_control.extra["firstPage"] is None:
            wizard_control.extra["firstPage"] = page
        else:
            wx.adv.WizardPageSimple.Chain(
                wizard_control.extra["lastPage"], page)
        wizard_control.extra["lastPage"] = page
        return None

    def _wizard_run(self, args, line):
        wizard_control = None
        for control in self.controls.values():
            if control.ctype == "wWizard":
                wizard_control = control
        if wizard_control is None:
            raise RuntimeAbasicError(
                "GuiException", "WIZARD.RUN: no wizard is open", line)
        first = wizard_control.extra.get("firstPage")
        if first is None:
            raise RuntimeAbasicError(
                "GuiException", "WIZARD.RUN: the wizard has no pages", line)
        finished = wizard_control.widget.RunWizard(first)
        wizard_control.widget.Destroy()
        return bool(finished)

    def taskdialog(self, args, line):
        import wx
        if len(args) < 3:
            raise RuntimeAbasicError(
                "ArgumentException",
                "TASKDIALOG needs title, message and buttons", line)
        title = str(args[0])
        message = str(args[1])
        detail = str(args[2]) if len(args) > 2 else ""
        buttons = [str(b) for b in _to_list(args[3], line)] \
            if len(args) > 3 else ["OK"]
        icon_name = str(args[4]).upper() if len(args) > 4 else "INFO"
        icons = {"INFO": wx.ICON_INFORMATION, "WARNING": wx.ICON_WARNING,
                 "ERROR": wx.ICON_ERROR, "QUESTION": wx.ICON_QUESTION}
        dialog = wx.Dialog(self._dialog_parent(), title=title,
                           size=(420, 240))
        sizer = wx.BoxSizer(wx.VERTICAL)
        text = wx.StaticText(dialog, label=message)
        sizer.Add(text, 0, wx.ALL, 14)
        detail_pane = None
        if detail:
            detail_pane = wx.CollapsiblePane(dialog, label="Details")
            pane_child = detail_pane.GetPane()
            pane_sizer = wx.BoxSizer(wx.VERTICAL)
            pane_sizer.Add(wx.StaticText(pane_child, label=detail), 0,
                           wx.ALL, 8)
            pane_child.SetSizer(pane_sizer)
            sizer.Add(detail_pane, 0, wx.LEFT | wx.RIGHT | wx.EXPAND, 14)
        row = wx.BoxSizer(wx.HORIZONTAL)
        result = {"label": buttons[0]}
        for index, label in enumerate(buttons):
            button = wx.Button(dialog, wx.ID_ANY, label)
            button.Bind(wx.EVT_BUTTON, lambda _e, i=index, l=label:
                        (result.__setitem__("label", l),
                         dialog.EndModal(wx.ID_OK + i)))
            row.Add(button, 0, wx.ALL, 6)
        sizer.Add(row, 0, wx.ALIGN_CENTRE | wx.BOTTOM, 10)
        dialog.SetSizer(sizer)
        dialog.SetEscapeId(wx.ID_ANY)
        dialog.ShowModal()
        dialog.Destroy()
        return result["label"]


    def _toolbar(self, args, line, what):
        if not args:
            raise RuntimeAbasicError("ArgumentException",
                                     f"{what}: missing control name", line)
        control = self.require_control(str(args[0]), line)
        if control.ctype != "wToolbar":
            raise RuntimeAbasicError("GuiException",
                                     f"'{control.name}' is not a wToolbar",
                                     line)
        return control

    def _toolbar_addbutton(self, args, line):
        import wx
        control = self._toolbar(args, line, "TOOLBAR.ADDBUTTON")
        if len(args) < 3:
            raise RuntimeAbasicError("ArgumentException",
                                     "TOOLBAR.ADDBUTTON needs name and label",
                                     line)
        button_name, label = str(args[1]), str(args[2])
        button = wx.Button(control.widget, label=label)
        button.Bind(wx.EVT_BUTTON, lambda _e: self.fire(button_name, "CLICK"))
        if len(args) > 3 and args[3]:
            bitmap = load_bitmap(str(args[3]), line)
            button.SetBitmap(bitmap)
            button.SetBitmapPosition(wx.LEFT)
            button.SetBitmapMargins(self.S(2), self.S(1))
            self.menu_icons.append(bitmap)
        if len(args) > 4 and args[4]:
            button.SetToolTip(str(args[4]))
        sizer = control.widget.GetSizer()
        if sizer is None:
            sizer = wx.BoxSizer(wx.HORIZONTAL)
            control.widget.SetSizer(sizer)
        sizer.Add(button, 0, wx.ALL, self.S(1))
        control.widget.Layout()
        self.controls[button_name] = Control(button_name, "wButton", button,
                                             control.name,
                                             control.window_name)

    def _toolbar_addseparator(self, args, line):
        import wx
        control = self._toolbar(args, line, "TOOLBAR.ADDSEPARATOR")
        sizer = control.widget.GetSizer()
        if sizer is None:
            sizer = wx.BoxSizer(wx.HORIZONTAL)
            control.widget.SetSizer(sizer)
        sizer.AddSpacer(self.S(6))
        control.widget.Layout()

    # -- event loop ------------------------------------------------------------

    def request_exit(self):
        self._exit_requested = True
        if self._loop_running:
            self.app.ExitMainLoop()

    def end_program(self):
        self._ended = True
        if self._loop_running:
            self.app.ExitMainLoop()

    def _realize_deferred_browsers(self):
        for ctrl in list(self._deferred_browsers):
            try:
                self._realize_browser(ctrl)
            except Exception:
                pass
            self._deferred_browsers.remove(ctrl)

    def _realize_browser(self, control):
        import wx
        from wx import html2
        from wx.html2 import WebView
        host = control.extra.get("defer_container")
        if host is None:
            return
        widget = WebView.New(host)
        widget.SetSize(host.GetClientSize())

        def on_host_size(_e):
            widget.SetSize(host.ClientSize)

        host.Bind(wx.EVT_SIZE, on_host_size)

        def on_web_loaded(_e):
            control.extra["loaded"] = True
            self.fire(control.name, "LOADED")

        widget.Bind(html2.EVT_WEBVIEW_LOADED, on_web_loaded)
        handler = control.extra.pop("pending_navigate_handler", None)
        if handler:
            self._bind_navigate(widget, control, handler)
        control.widget = widget
        control.extra["engine"] = "webview"
        url = control.extra.get("url", "")
        control.extra["url"] = ""
        widget.Show()
        if url:
            control.extra["loaded"] = False
            widget.LoadURL(url)

    def _bind_navigate(self, widget, control, handler_name):
        import wx.html2
        name = control.name

        def on_navigating(event):
            info = self.fire(name, "NAVIGATE", value=event.GetURL())
            if info is not None and info.get("CANCEL"):
                event.Veto()
                return
            event.Skip()

        widget.Bind(wx.html2.EVT_WEBVIEW_NAVIGATING, on_navigating)
        control.extra["navigateHandler"] = handler_name

    def run_event_loop(self):
        """WAIT: run START handlers, the wx main loop, then EXIT handlers."""
        if self.root is None:
            return  # console program: WAIT is a no-op
        self.interp.run_app_handlers("START")
        if self._ended or not self.windows:
            return
        self.apply_initial_layout()
        self._realize_deferred_browsers()
        # APP.EXIT or END inside a START handler must take effect even
        # though the loop never ran: the exit request was recorded
        # before _loop_running was set, so check it here as well.
        if not self._exit_requested:
            self._loop_running = True
            try:
                self.app.MainLoop()
            finally:
                self._loop_running = False
        if not self._ended:
            self.interp.run_app_handlers("EXIT")
            if self._exit_requested:
                self._exit_requested = False

    def shutdown(self):
        timer = getattr(self, "_reconcile_timer", None)
        if timer is not None:
            try:
                timer.Stop()
            except Exception:
                pass
        for control in list(self.controls.values()):
            if control.ctype == "wTimer":
                control.extra["running"] = False
                try:
                    control.extra["timer"].Stop()
                except Exception:
                    pass
            elif control.ctype == "wTray":
                self._dispose_tray(control)
            elif control.ctype == "wProgress":
                self._dispose_progress(control)
        if self.root is not None:
            for window in list(self.windows.values()):
                if window.widget:
                    try:
                        window.widget.Destroy()
                    except Exception:
                        pass
            self.windows.clear()
            self.controls.clear()
            self._deferred_browsers.clear()
            try:
                self.root.Destroy()
            except Exception:
                pass
            # wx defers Destroy() until native messages are pumped. A
            # program that never ran WAIT (bare runs, --nowait) would
            # otherwise leave windows undestroyed and wedge the process
            # at exit on MSW, leaving a dead window on screen.
            try:
                self.process_events(0.1)
            except Exception:
                pass
            try:
                self.app.ProcessPendingEvents()
            except Exception:
                pass
            self.root = None

    # command / function tables ------------------------------------------------

    _CONTROL_COMMANDS = {
        "SETTEXT": _cmd_settext,
        "CLEARTEXT": _cmd_cleartext,
        "APPENDTEXT": _cmd_appendtext,
        "SHOWCONTROL": _cmd_showcontrol,
        "HIDECONTROL": _cmd_hidecontrol,
        "ENABLECONTROL": _cmd_enablecontrol,
        "DISABLECONTROL": _cmd_disablecontrol,
        "SETCONTROLXY": _cmd_setcontrolxy,
        "SETCONTROLSIZE": _cmd_setcontrolsize,
        "SETFOCUS": _cmd_setfocus,
        "DESTROYCONTROL": _cmd_destroycontrol,
        "SETCONTROLPROP": _cmd_setcontrolprop,
        "SETDOCK": _cmd_setdock,
        "SETANCHOR": _cmd_setanchor,
        "SETCONTEXTMENU": _cmd_setcontextmenu,
        "SETTOOLTIP": _cmd_settooltip,
        "HOTKEY": lambda self, args, line: self.hotkey(args[0], args[1], line),
    }

    _CONTROL_FUNCTIONS = {
        "GETTEXT": _fn_gettext,
        "GETCONTROLVISIBLE": _fn_getcontrolvisible,
        "GETCONTROLENABLED": _fn_getcontrolenabled,
        "GETCONTROLWIDTH": _fn_getcontrolwidth,
        "GETCONTROLHEIGHT": _fn_getcontrolheight,
        "GETCONTROLPROP": _fn_getcontrolprop,
    }

    _MODULE_COMMANDS = {
        ("LISTVIEW", "ADDCOLUMN"): _lv_addcolumn,
        ("LISTVIEW", "ADDROW"): _lv_addrow,
        ("LISTVIEW", "SETCOLUMNWIDTH"): _lv_setcolumnwidth,
        ("LISTVIEW", "GRID"): _lv_setgrid,
        ("LISTVIEW", "SELECTROW"): _lv_selectrow,
        ("LISTVIEW", "DELETEROW"): _lv_deleterow,
        ("LISTVIEW", "CLEAR"): _lv_clear,
        ("LISTVIEW", "SORT"): _lv_sort,
        ("LISTVIEW", "SETCELL"): _lv_setcell,
        ("LISTVIEW", "SELECTMODE"): _lv_selectmode,
        ("LISTVIEW", "STRIPES"): _lv_setstripes,
        ("LISTVIEW", "CHECKBOXES"): _lv_setcheckboxes,
        ("TREE", "SETCHECKED"): _tree_setchecked,
        ("MENU", "ENABLE"): _menu_enable,
        ("MENU", "DISABLE"): _menu_disable,
        ("MENU", "SETLABEL"): _menu_setlabel,
        ("MENU", "SETCHECKED"): _menu_setchecked,
        ("MENU", "SETICON"): _menu_seticon,
        ("TREE", "ADD"): _tree_add,
        ("TREE", "DELETE"): _tree_delete,
        ("TREE", "EXPAND"): _tree_expand,
        ("TREE", "COLLAPSE"): _tree_collapse,
        ("TREE", "CLEAR"): _tree_clear,
        ("TAB", "ADD"): _tab_add,
        ("TAB", "SELECT"): _tab_select,
        ("TAB", "DELETE"): _tab_delete,
        ("TAB", "SETTITLE"): _tab_settitle,
        ("STATUS", "SETTEXT"): _status_settext,
        ("STATUS", "ADDPANEL"): _status_addpanel,
        ("STATUS", "SETPANELTEXT"): _status_setpaneltext,
        ("TOOLBAR", "ADDBUTTON"): _toolbar_addbutton,
        ("TOOLBAR", "ADDSEPARATOR"): _toolbar_addseparator,
        ("LISTBOX", "ADD"): _lb_add,
        ("LISTBOX", "INSERT"): _lb_insert,
        ("LISTBOX", "REMOVE"): _lb_remove,
        ("LISTBOX", "CLEAR"): _lb_clear,
        ("LISTBOX", "SELECT"): _lb_select,
        ("COMBO", "ADD"): _combo_add,
        ("COMBO", "CLEAR"): _combo_clear,
        ("COMBO", "SELECT"): _combo_select,
        ("BROWSER", "ONNAVIGATE"): _browser_onnavigate,
        ("BROWSER", "SETHTML"): _browser_sethtml,
        ("BROWSER", "BACK"): lambda self, args, line: self._browser_nav(
            self._browser(args, line), "BACK"),
        ("BROWSER", "FORWARD"): lambda self, args, line: self._browser_nav(
            self._browser(args, line), "FORWARD"),
        ("BROWSER", "RELOAD"): lambda self, args, line: self._browser_nav(
            self._browser(args, line), "RELOAD"),
        ("BROWSER", "STOP"): lambda self, args, line: self._browser_nav(
            self._browser(args, line), "STOP"),
        ("BROWSER", "EVALJS"): _browser_evaljs,
        ("BROWSER", "CALLJS"): _browser_calljs,
        ("FOCUS", "NEXT"): lambda self, args, line: self._focus_next(
            args, line, 1),
        ("FOCUS", "PREV"): lambda self, args, line: self._focus_next(
            args, line, -1),
        ("FOCUS", "SET"): _focus_set,
        ("TOAST", "SHOW"): _toast_show,
        ("TRAY", "CREATE"): _tray_create,
        ("TRAY", "NOTIFY"): _tray_notify,
        ("TRAY", "REMOVE"): _tray_remove,
        ("PROGRESS", "OPEN"): _progress_open,
        ("PROGRESS", "UPDATE"): _progress_update,
        ("PROGRESS", "CLOSE"): _progress_close,
        ("RICH", "BOLD"): _rich_bold,
        ("RICH", "ITALIC"): _rich_italic,
        ("RICH", "UNDERLINE"): _rich_underline,
        ("RICH", "FONTSIZE"): _rich_fontsize,
        ("WIZARD", "START"): _wizard,
        ("WIZARD", "PAGE"): _wizard_page,
        ("WIZARD", "RUN"): _wizard_run,
    }

    _MODULE_FUNCTIONS = {
        ("LISTVIEW", "ROWCOUNT"): _lv_rowcount,
        ("LISTVIEW", "COLUMNCOUNT"): _lv_columncount,
        ("LISTVIEW", "GETCELL"): _lv_getcell,
        ("LISTVIEW", "GETCOLUMNWIDTH"): _lv_getcolumnwidth,
        ("LISTVIEW", "GETSELECTEDROW"): _lv_getselectedrow,
        ("LISTVIEW", "GETSELECTEDROWS"): _lv_getselectedrows,
        ("TREE", "GETSELECTED"): _tree_getselected,
        ("TREE", "GETCHECKED"): _tree_getchecked,
        ("TAB", "COUNT"): _tab_count,
        ("TAB", "GETSELECTED"): _tab_getselected,
        ("TAB", "GETNAME"): _tab_getname,
        ("LISTBOX", "GETSELECTED"): _lb_getselected,
        ("FOCUS", "NEXT"): lambda self, args, line: self._focus_next(
            args, line, 1),
        ("FOCUS", "PREV"): lambda self, args, line: self._focus_next(
            args, line, -1),
        ("WIZARD", "RUN"): _wizard_run,
    }


_BITMAP_CACHE: dict = {}


def _json_quote(text: str) -> str:
    import json
    return json.dumps(text)


def _date_to_str(dt):
    if dt is None or not dt.IsValid():
        return ""
    return dt.Format("%Y-%m-%d")


_DATE_FORMAT_CACHE: dict = {}


def _date_format_spec(spec, line):
    """Validate a date format like 'DD-MM-YYYY'; returns a compiled
    (wx format, regex, token order) triple, cached per spec."""
    import re
    spec = str(spec).strip()
    cached = _DATE_FORMAT_CACHE.get(spec)
    if cached is not None:
        return cached
    if not re.fullmatch(r"(YYYY|MM|DD)([-/. ](YYYY|MM|DD)){2}", spec):
        raise RuntimeAbasicError(
            "ValueException",
            f"invalid date format '{spec}' (use YYYY, MM and DD once each, "
            "separated by - / . or space)", line)
    mapping = {"YYYY": ("%Y", r"(\d{4})"), "MM": ("%m", r"(\d{2})"),
               "DD": ("%d", r"(\d{2})")}
    wx_fmt = ""
    pattern = ""
    order = []
    index = 0
    while index < len(spec):
        if spec[index:index + 4] == "YYYY":
            token = "YYYY"
            length = 4
        elif spec[index:index + 2] in ("MM", "DD"):
            token = spec[index:index + 2]
            length = 2
        else:
            wx_fmt += spec[index]
            pattern += re.escape(spec[index])
            index += 1
            continue
        wx_fmt += mapping[token][0]
        pattern += mapping[token][1]
        order.append(token)
        index += length
    entry = (wx_fmt, re.compile(pattern), order)
    _DATE_FORMAT_CACHE[spec] = entry
    return entry


def _date_to_str_fmt(dt, spec):
    if dt is None or not dt.IsValid():
        return ""
    if not spec:
        return _date_to_str(dt)
    wx_fmt, _, _ = _date_format_spec(spec, None)
    return dt.Format(wx_fmt)


def _date_from_str_fmt(text, spec, line):
    text = str(text).strip()
    if not spec:
        return _date_from_str(text, line)
    import datetime as _dt
    import wx
    _, pattern, order = _date_format_spec(spec, line)
    match = pattern.fullmatch(text)
    if match is None:
        raise RuntimeAbasicError(
            "ValueException",
            f"invalid date '{text}' (use {spec})", line)
    fields = dict(zip(order, (int(g) for g in match.groups())))
    try:
        _dt.date(fields["YYYY"], fields["MM"], fields["DD"])
    except ValueError:
        raise RuntimeAbasicError(
            "ValueException",
            f"invalid date '{text}' (no such calendar day)", line) from None
    date = wx.DateTime.FromDMY(fields["DD"], fields["MM"] - 1,
                               fields["YYYY"])
    if not date.IsValid():
        raise RuntimeAbasicError(
            "ValueException", f"invalid date '{text}'", line)
    return date


def _time_to_str(t):
    if t is None:
        return ""
    hour, minute, second = t
    return f"{hour:02d}:{minute:02d}:{second:02d}"


def _colour_to_hex(colour):
    return f"#{colour.Red():02X}{colour.Green():02X}{colour.Blue():02X}"


def _date_from_str(text, line):
    import wx
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d.%m.%Y"):
        dt = wx.DateTime()
        if dt.ParseFormat(text.strip(), fmt) and dt.IsValid() \
                and dt.Format(fmt) == text.strip():
            return dt
    raise RuntimeAbasicError(
        "ValueException",
        f"invalid date '{text}' (use YYYY-MM-DD)", line)


def _time_from_str(text, line):
    parts = text.strip().split(":")
    if len(parts) in (2, 3):
        try:
            values = [int(p) for p in parts]
            if len(values) == 2:
                values.append(0)
            hour, minute, second = values
            if 0 <= hour <= 23 and 0 <= minute <= 59 and 0 <= second <= 59:
                return hour, minute, second
        except ValueError:
            pass
    raise RuntimeAbasicError(
        "ValueException",
        f"invalid time '{text}' (use HH:MM or HH:MM:SS)", line)


def make_file_drop_target(manager, window_name):
    import wx

    class _Target(wx.FileDropTarget):
        def __init__(self):
            super().__init__()
            self.manager = manager
            self.window_name = window_name

        def OnDropFiles(self, x, y, paths):
            self.manager.fire(self.window_name, "DROPFILES",
                              value=list(paths))
            return True

    return _Target()


def load_bitmap(path, line=None):
    import wx
    path = str(path)
    if path in _BITMAP_CACHE:
        return _BITMAP_CACHE[path]
    if not os.path.exists(path):
        raise RuntimeAbasicError("FileNotFoundException",
                                 f"image '{path}' does not exist", line)
    bitmap = wx.Bitmap(path, wx.BITMAP_TYPE_ANY)
    if not bitmap.IsOk():
        raise RuntimeAbasicError("GuiException",
                                 f"cannot load image '{path}'", line)
    _BITMAP_CACHE[path] = bitmap
    return bitmap


def _bitmap_type(path):
    import wx
    extension = os.path.splitext(path)[1].lower()
    types = {".png": wx.BITMAP_TYPE_PNG, ".jpg": wx.BITMAP_TYPE_JPEG,
             ".jpeg": wx.BITMAP_TYPE_JPEG, ".bmp": wx.BITMAP_TYPE_BMP,
             ".gif": wx.BITMAP_TYPE_GIF, ".ico": wx.BITMAP_TYPE_ICO}
    return types.get(extension, wx.BITMAP_TYPE_PNG)


def _to_list(value, line=None):
    if isinstance(value, AbasicList):
        return value.items
    if isinstance(value, (list, tuple)):
        return list(value)
    return [value]
