"""DPI-aware Tkinter GUI backend for ABasic (spec sections 13-19, 21-32).

Design rules implemented here:

- All coordinates and sizes in ABasic programs are *logical pixels* on a
  96-dpi design grid. The backend scales them by the real display scale
  factor (reported by Tk after DPI awareness is enabled), so a window
  declared as 800x600 looks identical at 100%, 125%, 150% and 200%
  scaling, and stays crisp because no bitmap stretching is involved.
- Font sizes in the FONT property are points; Tk maps points to physical
  pixels through the OS DPI settings automatically.
- Controls are addressed by name, never by numeric ids.
- Every event fires on the GUI thread through Tk's own event loop.
"""

from __future__ import annotations

import sys

from ..errors import RuntimeAbasicError
from ..values import AbasicDict, AbasicList

_manager = None


def enable_dpi_awareness() -> None:
    """Opt into OS DPI scaling before any Tk window exists (Windows)."""
    if sys.platform == "win32":
        try:
            import ctypes
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(2)  # per-monitor
            except Exception:
                ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass
    # Linux: Tk honours the Xft.dpi resource. macOS: Retina is automatic.


def get_gui_manager():
    return _manager


def set_gui_manager(manager) -> None:
    global _manager
    _manager = manager


CONTROL_TYPES = {
    "wButton", "wStatic", "wEditbox", "wEditarea", "wCheckbox",
    "wRadiobutton", "wCombobox", "wListbox", "wProgressbar", "wSlider",
    "wDatepicker", "wImage", "wListview", "wTreeview", "wTabcontrol",
    "wPanel", "wStaticbox", "wSplitter", "wToolbar", "wStatusbar",
    "wCodeEditor", "wCanvas", "wBrowser", "wTimer",
}

EVENTS_WITH_VALUE = {"CHANGE", "INPUT", "SELECT", "TICK"}


class Control:
    """Wrapper around one Tk widget with ABasic-level state."""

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
        self.var = None          # tk variable, where applicable
        self.extra = {}          # per-type state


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


class GuiManager:
    """Owns every window and control of a running ABasic GUI program."""

    def __init__(self, interp):
        self.interp = interp
        self.root = None
        self.scale = 1.0
        self.windows: dict[str, AbasicWindow] = {}
        self.controls: dict[str, Control] = {}
        self.menus: dict[str, dict] = {}
        self.menu_items: dict[str, tuple] = {}
        self.menu_icons: list = []
        self.current_fill = "black"
        self.draw_color = "black"
        self._key_state = set()
        self._mouse = {"x": 0, "y": 0, "left": False, "right": False}
        self._exit_requested = False
        self._ended = False

    # -- infrastructure -----------------------------------------------------

    def ensure_root(self, line=None):
        if self.root is not None:
            return
        enable_dpi_awareness()
        try:
            import tkinter as tk
        except ImportError as exc:  # pragma: no cover
            raise RuntimeAbasicError(
                "GuiException",
                "Tkinter is not available in this Python installation", line,
            ) from exc
        self.tk = tk
        try:
            self.root = tk.Tk()
        except Exception as exc:  # no display
            raise RuntimeAbasicError(
                "GuiException", f"cannot open display: {exc}", line) from exc
        self.root.withdraw()
        dpi = self.root.winfo_fpixels("1i")
        self.scale = dpi / 96.0
        self.root.option_add("*Font", ("TkDefaultFont",))
        self.root.bind_all("<KeyPress>", self._on_any_key, add="+")
        self.root.bind_all("<KeyRelease>", self._on_any_key, add="+")
        self.root.bind_all("<Motion>", self._on_motion, add="+")
        self.root.bind_all("<ButtonPress-1>", lambda e: self._mouse.__setitem__("left", True), add="+")
        self.root.bind_all("<ButtonRelease-1>", lambda e: self._mouse.__setitem__("left", False), add="+")
        self.root.bind_all("<ButtonPress-3>", lambda e: self._mouse.__setitem__("right", True), add="+")
        self.root.bind_all("<ButtonRelease-3>", lambda e: self._mouse.__setitem__("right", False), add="+")

    def S(self, value: float) -> int:
        """Scale a logical (96-dpi) length to physical pixels."""
        return int(round(value * self.scale))

    def font(self, spec=None, logical_size=10):
        if spec:
            return spec
        return ("TkDefaultFont", -self.S(logical_size + 2))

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
        name = str(name)
        if name in self.windows:
            raise RuntimeAbasicError("GuiException",
                                    f"window '{name}' already exists", line)
        widget = self.tk.Toplevel(self.root)
        widget.title(str(title))
        widget.geometry(f"{self.S(width)}x{self.S(height)}")
        widget.protocol("WM_DELETE_WINDOW",
                        lambda: self.close_window(name, None))
        window = AbasicWindow(name, widget, width, height, str(title))
        self.windows[name] = window
        self._bind_window_events(window)
        widget.after_idle(lambda: self.fire(name, "CREATE"))
        return window

    def _bind_window_events(self, window):
        widget = window.widget
        name = window.name
        window.extra_geometry = [widget.winfo_width(), widget.winfo_height(),
                                 widget.winfo_x(), widget.winfo_y()]

        def on_configure(_event):
            width = widget.winfo_width()
            height = widget.winfo_height()
            x = widget.winfo_x()
            y = widget.winfo_y()
            previous = window.extra_geometry
            if [width, height, x, y] == previous:
                return
            window.extra_geometry = [width, height, x, y]
            if [width, height] != previous[:2]:
                self.fire(name, "RESIZE", x=width, y=height)
            if [x, y] != previous[2:]:
                self.fire(name, "MOVE", x=x, y=y)

        widget.bind("<Configure>", on_configure, add="+")
        widget.bind("<FocusIn>", lambda _e: self.fire(name, "FOCUS"), add="+")
        widget.bind("<FocusOut>", lambda _e: self.fire(name, "BLUR"), add="+")
        widget.bind("<KeyPress>", lambda e: self.fire(
            name, "KEYDOWN", key=e.keysym), add="+")
        widget.bind("<KeyRelease>", lambda e: self.fire(
            name, "KEYUP", key=e.keysym), add="+")
        widget.bind("<Unmap>", lambda _e: self._window_state_change(
            window, unmapped=True), add="+")
        widget.bind("<Map>", lambda _e: self._window_state_change(
            window, unmapped=False), add="+")

    def _window_state_change(self, window, unmapped):
        try:
            state = window.widget.state()
        except Exception:
            return
        if unmapped and state == "iconified":
            self.fire(window.name, "MINIMIZE")
        elif not unmapped:
            if state == "zoomed":
                self.fire(window.name, "MAXIMIZE")
            else:
                self.fire(window.name, "RESTORE")

    def close_window(self, name, line=None):
        window = self.require_window(name, line)
        info = self.interp.fire_handler(name, "CLOSE")
        if info and info.get("CANCEL"):
            return
        window.widget.destroy()
        window.visible = False
        if all(not w.visible for w in self.windows.values()):
            self.root.quit()

    def window_command(self, cmd, args, line=None):
        name = str(args[0])
        if cmd == "SETWINCAPTION" and len(args) == 2:
            window = self.require_window(name, line)
            window.title = str(args[1])
            window.widget.title(window.title)
        elif cmd == "SETWINSIZE" and len(args) == 3:
            window = self.require_window(name, line)
            window.width, window.height = args[1], args[2]
            window.widget.geometry(
                f"{self.S(args[1])}x{self.S(args[2])}")
        elif cmd == "SETWINPOSITION" and len(args) == 3:
            window = self.require_window(name, line)
            window.widget.geometry(f"+{self.S(args[1])}+{self.S(args[2])}")
        elif cmd == "SHOWWIN":
            self.require_window(name, line).widget.deiconify()
        elif cmd == "HIDEWIN":
            self.require_window(name, line).widget.withdraw()
        elif cmd == "MAXIMIZEWIN" or cmd == "SETWINMAXIMIZE":
            try:
                self.require_window(name, line).widget.state("zoomed")
            except Exception:
                pass  # no window manager (e.g. X11 without WM)
        elif cmd == "MINIMIZEWIN" or cmd == "SETWINMINIMIZE":
            self.require_window(name, line).widget.iconify()
        elif cmd == "RESTOREWIN":
            self.require_window(name, line).widget.deiconify()
        elif cmd == "CENTERWIN":
            window = self.require_window(name, line)
            window.widget.update_idletasks()
            screen_w = window.widget.winfo_screenwidth()
            screen_h = window.widget.winfo_screenheight()
            w = window.widget.winfo_width()
            h = window.widget.winfo_height()
            window.widget.geometry(f"+{(screen_w - w) // 2}+{(screen_h - h) // 2}")
        elif cmd == "CLOSEWIN":
            self.close_window(name, line)
        elif cmd == "SETWINRESIZABLE" and len(args) == 2:
            self.require_window(name, line).widget.resizable(bool(args[1]),
                                                             bool(args[1]))
        elif cmd == "SETWINONTOP" and len(args) == 2:
            window = self.require_window(name, line)
            if args[1]:
                window.widget.attributes("-topmost", True)
            else:
                window.widget.attributes("-topmost", False)
        elif cmd == "SETWINICON" and len(args) == 2:
            from tkinter import PhotoImage
            window = self.require_window(name, line)
            window.widget.iconphoto(True, PhotoImage(file=str(args[1])))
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
        tk = self.tk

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
                    "parent 0 refers to the main window, but none exists", line)
            window_name = next(reversed(self.windows))
            container = self.windows[window_name].widget
        elif parent_name in self.controls:
            parent_control = self.controls[parent_name]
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
        self.controls[name] = control
        if ctype != "wTimer":
            self._bind_common_events(control)
        parent_control = self.controls.get(parent_name)
        if parent_control is not None and parent_control.extra.get("layout"):
            self._pack_managed(control, parent_control)
        return control

    def _bind_common_events(self, control):
        widget = control.widget
        if widget is None:
            return
        name = control.name

        def event_name(key):
            return name, key

        widget.bind("<Enter>", lambda _e: self.fire(name, "ENTER"), add="+")
        widget.bind("<Leave>", lambda _e: self.fire(name, "LEAVE"), add="+")
        widget.bind("<FocusIn>", lambda _e: self.fire(name, "FOCUS"), add="+")
        widget.bind("<FocusOut>", lambda _e: self.fire(name, "BLUR"), add="+")
        widget.bind("<Button-1>", lambda e: self.fire(
            name, "MOUSEDOWN", x=e.x, y=e.y), add="+")
        widget.bind("<ButtonRelease-1>", lambda e: self.fire(
            name, "MOUSEUP", x=e.x, y=e.y), add="+")
        widget.bind("<Motion>", lambda e: self.fire(
            name, "MOUSEMOVE", x=e.x, y=e.y), add="+")
        widget.bind("<MouseWheel>", lambda e: self.fire(
            name, "SCROLL", value=e.delta), add="+")
        widget.bind("<Button-4>", lambda _e: self.fire(
            name, "SCROLL", value=-1), add="+")
        widget.bind("<Button-5>", lambda _e: self.fire(
            name, "SCROLL", value=1), add="+")
        widget.bind("<KeyPress>", lambda e: self.fire(
            name, "KEYDOWN", key=e.keysym), add="+")
        widget.bind("<KeyRelease>", lambda e: self.fire(
            name, "KEYUP", key=e.keysym), add="+")

    def _pack_managed(self, control, parent):
        mode = parent.extra["layout"]
        spacing = parent.extra.get("spacing", 4)
        control.widget.place_forget()
        pad = self.S(max(spacing // 2, 0))
        if mode == "VERTICAL":
            control.widget.pack(side="top", fill="x", padx=pad, pady=pad)
        elif mode == "HORIZONTAL":
            control.widget.pack(side="left", fill="y", padx=pad, pady=pad)
        else:
            cell = parent.extra.setdefault("grid", {"row": 0, "col": 0})
            control.widget.grid(row=cell["row"], column=cell["col"],
                                padx=pad, pady=pad, sticky="nsew")
            cell["col"] += 1

    # generic placement helper
    def _place(self, control, x, y, w, h, container_kind="window"):
        control.x, control.y, control.w, control.h = x, y, w, h
        if w and h:
            control.widget.place(x=self.S(x), y=self.S(y),
                                 width=self.S(w), height=self.S(h))
        elif w:
            control.widget.place(x=self.S(x), y=self.S(y), width=self.S(w))
        elif h:
            control.widget.place(x=self.S(x), y=self.S(y), height=self.S(h))
        else:
            control.widget.place(x=self.S(x), y=self.S(y))

    # individual builders
    def _make_var(self, kind, value=None):
        var = {"b": self.tk.BooleanVar, "s": self.tk.StringVar,
               "i": self.tk.IntVar, "d": self.tk.DoubleVar}[kind]()
        if value is not None:
            var.set(value)
        return var

    def _build_button(self, name, container, x, y, w, h, line):
        widget = self.tk.Button(container, text=name,
                                command=lambda: self.fire(name, "CLICK"))
        control = Control(name, "wButton", widget, "", "", x, y, w, h)
        self._place(control, x, y, w, h)
        return control

    def _build_static(self, name, container, x, y, w, h, line):
        widget = self.tk.Label(container, text="", anchor="w")
        control = Control(name, "wStatic", widget, "", "", x, y, w, h)
        self._place(control, x, y, w, h)
        return control

    def _build_editbox(self, name, container, x, y, w, h, line):
        var = self._make_var("s")
        widget = self.tk.Entry(container, textvariable=var)
        var.trace_add("write", lambda *_a: (
            self.fire(name, "CHANGE", value=var.get()),
            self.fire(name, "INPUT", value=var.get())))
        control = Control(name, "wEditbox", widget, "", "", x, y, w, h)
        control.var = var
        self._place(control, x, y, w, h)
        return control

    def _build_editarea(self, name, container, x, y, w, h, line):
        widget = self.tk.Text(container, wrap="word", undo=True)
        widget.bind("<KeyRelease>", lambda _e: self.fire(
            name, "CHANGE", value=self._text_widget_text(widget)))
        control = Control(name, "wEditarea", widget, "", "", x, y, w, h)
        self._place(control, x, y, w, h)
        return control

    def _build_checkbox(self, name, container, x, y, w, h, line):
        var = self._make_var("b", False)
        widget = self.tk.Checkbutton(container, text=name, variable=var,
                                     command=lambda: self.fire(
                                         name, "CLICK", value=var.get()))
        control = Control(name, "wCheckbox", widget, "", "", x, y, w, h)
        control.var = var
        self._place(control, x, y, w, h)
        return control

    def _build_radiobutton(self, name, container, x, y, w, h, line):
        var = self._make_var("b", False)
        widget = self.tk.Radiobutton(container, text=name, value=True,
                                     variable=var,
                                     command=lambda: self._radio_selected(name))
        control = Control(name, "wRadiobutton", widget, "", "", x, y, w, h)
        control.var = var
        self._place(control, x, y, w, h)
        return control

    def _radio_selected(self, name):
        clicked = self.controls[name]
        for other in self.controls.values():
            if (other.ctype == "wRadiobutton" and other is not clicked
                    and other.parent_name == clicked.parent_name):
                other.var.set(False)
        self.fire(name, "CLICK", value=True)

    def _build_combobox(self, name, container, x, y, w, h, line):
        widget = self.tk.Combobox(container, state="readonly")
        widget.bind("<<ComboboxSelected>>", lambda _e: self.fire(
            name, "SELECT", value=widget.get(),
            index=self._safe_current(widget.current())))
        control = Control(name, "wCombobox", widget, "", "", x, y, w, h)
        self._place(control, x, y, w, h)
        return control

    @staticmethod
    def _safe_current(value):
        return value if isinstance(value, int) else None

    def _build_listbox(self, name, container, x, y, w, h, line):
        widget = self.tk.Listbox(container, exportselection=False,
                                 selectmode="browse")
        widget.bind("<<ListboxSelect>>", lambda _e: self._listbox_selection(
            name, widget))
        widget.bind("<Double-Button-1>", lambda _e: self.fire(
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
                      value=widget.get(index))

    @staticmethod
    def _selection_index(widget):
        selection = widget.curselection()
        return selection[0] if selection else None

    @staticmethod
    def _selected_text(widget):
        selection = widget.curselection()
        if selection:
            return widget.get(selection[0])
        return None

    def _build_progressbar(self, name, container, x, y, w, h, line):
        from tkinter import ttk
        widget = ttk.Progressbar(container, maximum=100, value=0)
        control = Control(name, "wProgressbar", widget, "", "", x, y, w, h)
        self._place(control, x, y, w, h)
        return control

    def _build_slider(self, name, container, x, y, w, h, line):
        widget = self.tk.Scale(container, from_=0, to=100, orient="horizontal",
                               showvalue=False, command=lambda _v: self.fire(
                                   name, "CHANGE", value=widget.get()))
        control = Control(name, "wSlider", widget, "", "", x, y, w, h)
        self._place(control, x, y, w, h)
        return control

    def _build_datepicker(self, name, container, x, y, w, h, line):
        var = self._make_var("s", "")
        widget = self.tk.Entry(container, textvariable=var)
        control = Control(name, "wDatepicker", widget, "", "", x, y, w, h)
        control.var = var
        self._place(control, x, y, w, h)
        return control

    def _build_image(self, name, container, x, y, w, h, line):
        widget = self.tk.Label(container)
        control = Control(name, "wImage", widget, "", "", x, y, w, h)
        self._place(control, x, y, w, h)
        return control

    def _build_listview(self, name, container, x, y, w, h, line):
        from tkinter import ttk
        widget = ttk.Treeview(container, show="headings", columns=())
        widget.tag_configure("stripe", background="#F2F2F2")
        widget.bind("<<TreeviewSelect>>", lambda _e: self.fire(
            name, "SELECT", index=self._listview_row_index(widget)))
        widget.bind("<Double-Button-1>", lambda _e: self.fire(
            name, "DOUBLECLICK", index=self._listview_row_index(widget)))
        widget.bind("<Button-1>", self._listview_header_click(widget, name),
                    add="+")
        control = Control(name, "wListview", widget, "", "", x, y, w, h)
        control.extra["columns"] = []
        control.extra["stripes"] = False
        control.extra["checkboxes"] = False
        control.extra["checked"] = set()
        self._place(control, x, y, w, h)
        return control

    @staticmethod
    def _listview_row_index(widget):
        selection = widget.selection()
        if not selection:
            return None
        return widget.index(selection[0])

    def _listview_retint(self, control):
        widget = control.widget
        for position, iid in enumerate(widget.get_children()):
            tags = [t for t in widget.item(iid, "tags")
                    if t != "stripe"]
            if control.extra.get("stripes") and position % 2 == 1:
                tags.append("stripe")
            widget.item(iid, tags=tags)

    def _lv_selectmode(self, args, line):
        control = self._listview(args, line, "LISTVIEW.SELECTMODE")
        mode = str(args[1]).upper() if len(args) > 1 else "SINGLE"
        modes = {"SINGLE": "browse", "MULTI": "extended",
                 "EXTENDED": "extended", "NONE": "none"}
        if mode not in modes:
            raise RuntimeAbasicError(
                "ValueException",
                f"unknown select mode '{args[1]}' (use SINGLE, MULTI, "
                "EXTENDED, NONE)", line)
        control.widget.config(selectmode=modes[mode])

    def _lv_getselectedrows(self, args, line):
        control = self._listview(args, line, "LISTVIEW.GETSELECTEDROWS")
        widget = control.widget
        return AbasicList([widget.index(iid)
                           for iid in widget.selection()])

    def _lv_setstripes(self, args, line):
        control = self._listview(args, line, "LISTVIEW.STRIPES")
        control.extra["stripes"] = bool(args[1])
        self._listview_retint(control)

    def _lv_setcheckboxes(self, args, line):
        control = self._listview(args, line, "LISTVIEW.CHECKBOXES")
        control.extra["checkboxes"] = bool(args[1])
        if control.extra["checkboxes"]:
            control.widget.bind("<Button-1>",
                                self._listview_checkbox_click(control),
                                add="+")

    def _listview_checkbox_click(self, control):
        def handler(event):
            if not control.extra.get("checkboxes"):
                return
            if event.x > self.S(24):
                return
            iid = control.widget.identify_row(event.y)
            if not iid:
                return
            index = control.widget.index(iid)
            checked = control.extra["checked"]
            if index in checked:
                checked.discard(index)
            else:
                checked.add(index)
            self._listview_repaint_check(control, iid, index in checked)
            self.fire(control.name, "CHECK", index=index,
                      value=index in checked)
        return handler

    def _listview_repaint_check(self, control, iid, checked):
        values = list(control.widget.item(iid, "values"))
        if values:
            text = values[0]
            for glyph in ("☑ ", "☐ "):
                if text.startswith(glyph):
                    text = text[len(glyph):]
                    break
            values[0] = ("☑ " if checked else "☐ ") + text
            control.widget.item(iid, values=values)

    def _listview_header_click(self, widget, name):
        def handler(event):
            region = widget.identify("region", event.x, event.y)
            if region == "heading":
                column = widget["columns"].index(
                    widget["columns"][int(widget.identify_column(event.x)[1:]) - 1]) \
                    if widget["columns"] else None
                self.fire(name, "HEADERCLICK", index=column)
        return handler

    def _build_treeview(self, name, container, x, y, w, h, line):
        from tkinter import ttk
        widget = ttk.Treeview(container, show="tree")
        widget.bind("<<TreeviewSelect>>", lambda _e: self.fire(
            name, "SELECT", value=self._tree_selected(widget)))
        widget.bind("<Double-Button-1>", lambda _e: self.fire(
            name, "DOUBLECLICK", value=self._tree_selected(widget)))
        widget.bind("<<TreeviewOpen>>", lambda _e: self.fire(
            name, "EXPAND", value=self._tree_selected(widget)))
        widget.bind("<<TreeviewClose>>", lambda _e: self.fire(
            name, "COLLAPSE", value=self._tree_selected(widget)))
        widget.bind("<Button-1>", self._tree_click(widget, name), add="+")
        control = Control(name, "wTreeview", widget, "", "", x, y, w, h)
        control.extra["check_state"] = {}
        control.extra["base_text"] = {}
        self._place(control, x, y, w, h)
        return control

    def _tree_click(self, widget, name):
        def handler(event):
            control = self.controls.get(name)
            iid = widget.identify_row(event.y)
            if not iid or control is None:
                return
            if event.x <= self.S(20) and iid in control.extra["base_text"]:
                checked = not control.extra["check_state"].get(iid, False)
                control.extra["check_state"][iid] = checked
                self._tree_repaint_check(control, iid)
                self.fire(name, "CHECK", value=iid)
        return handler

    def _tree_repaint_check(self, control, iid):
        widget = control.widget
        base = control.extra["base_text"].get(iid, "")
        checked = control.extra["check_state"].get(iid, False)
        widget.item(iid, text=("☑ " if checked else "☐ ") + base)

    def _tree_setchecked(self, args, line):
        control = self._tree(args, line, "TREE.SETCHECKED")
        if len(args) < 3:
            raise RuntimeAbasicError(
                "ArgumentException", "TREE.SETCHECKED needs control, node, "
                "state", line)
        node = str(args[1])
        if not control.widget.exists(node):
            raise RuntimeAbasicError("GuiException",
                                     f"unknown node '{node}'", line)
        checked = bool(args[2])
        control.extra["base_text"].setdefault(
            node, control.widget.item(node, "text"))
        control.extra["check_state"][node] = checked
        self._tree_repaint_check(control, node)

    def _tree_getchecked(self, args, line):
        control = self._tree(args, line, "TREE.GETCHECKED")
        node = str(args[1])
        if not control.widget.exists(node):
            raise RuntimeAbasicError("GuiException",
                                     f"unknown node '{node}'", line)
        return bool(control.extra["check_state"].get(node, False))

    @staticmethod
    def _tree_selected(widget):
        selection = widget.selection()
        return selection[0] if selection else None

    def _build_tabcontrol(self, name, container, x, y, w, h, line):
        from tkinter import ttk
        widget = ttk.Notebook(container)
        widget.bind("<<NotebookTabChanged>>", lambda _e: self.fire(
            name, "SELECT", index=self._safe_current(widget.index(
                widget.select())) if widget.tabs() else None))
        control = Control(name, "wTabcontrol", widget, "", "", x, y, w, h)
        control.extra["tab_count"] = 0
        self._place(control, x, y, w, h)
        return control

    def _build_panel(self, name, container, x, y, w, h, line):
        from tkinter import ttk
        widget = ttk.Frame(container)
        control = Control(name, "wPanel", widget, "", "", x, y, w, h)
        self._place(control, x, y, w, h)
        return control

    def _build_staticbox(self, name, container, x, y, w, h, line):
        from tkinter import ttk
        widget = ttk.LabelFrame(container, text=name)
        control = Control(name, "wStaticbox", widget, "", "", x, y, w, h)
        self._place(control, x, y, w, h)
        return control

    def _build_splitter(self, name, container, x, y, w, h, line):
        from tkinter import ttk
        widget = ttk.PanedWindow(container, orient="horizontal")
        control = Control(name, "wSplitter", widget, "", "", x, y, w, h)
        self._place(control, x, y, w, h)
        return control

    def _build_toolbar(self, name, container, x, y, w, h, line):
        from tkinter import ttk
        widget = ttk.Frame(container)
        control = Control(name, "wToolbar", widget, "", "", x, y, w, h)
        control.extra["side"] = "top"
        self._place(control, x, y, w, h)
        return control

    def _build_statusbar(self, name, container, x, y, w, h, line):
        widget = self.tk.Frame(container, bd=1, relief="sunken")
        label = self.tk.Label(widget, text="", anchor="w")
        label.pack(side="left", fill="both", expand=True)
        control = Control(name, "wStatusbar", widget, "", "", x, y, w, h)
        control.extra["panels"] = [label]
        self._place(control, x, y, w, h)
        return control

    def _build_codeeditor(self, name, container, x, y, w, h, line):
        from . import codeeditor
        control = codeeditor.build(self, name, container, x, y, w, h)
        self._place(control, x, y, w, h)
        return control

    def _build_canvas(self, name, container, x, y, w, h, line):
        widget = self.tk.Canvas(container, bg="white", highlightthickness=0)
        control = Control(name, "wCanvas", widget, "", "", x, y, w, h)
        self._place(control, x, y, w, h)
        return control

    def _build_browser(self, name, container, x, y, w, h, line):
        try:
            from tkinterweb import HtmlFrame  # type: ignore
            widget = HtmlFrame(container)
            control = Control(name, "wBrowser", widget, "", "", x, y, w, h)
            control.extra = {"engine": "tkinterweb", "url": ""}
        except ImportError:
            frame = self.tk.Frame(container, bg="white")
            text = self.tk.Text(frame, wrap="word", bg="white", fg="#202020",
                                state="disabled")
            scroll = self.tk.Scrollbar(frame, command=text.yview)
            text.config(yscrollcommand=scroll.set)
            scroll.pack(side="right", fill="y")
            text.pack(side="left", fill="both", expand=True)
            control = Control(name, "wBrowser", frame, "", "", x, y, w, h)
            control.extra = {"engine": "text", "url": "", "text": text}
        self._place(control, x, y, w, h)
        return control

    def _browser_navigate(self, control, url, line=None):
        control.extra["url"] = str(url)
        engine = control.extra["engine"]
        if engine == "tkinterweb":
            control.widget.load_url(str(url))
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
        widget = control.extra["text"]
        widget.config(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", text.strip())
        widget.config(state="disabled")

    def _build_timer(self, name, container, x, y, w, h, line):
        control = Control(name, "wTimer", None, "", "", 0, 0, 0, 0)
        control.extra = {"interval": 1000, "running": False, "job": None}
        return control

    # -- generic control commands -------------------------------------------

    def control_command(self, cmd, args, line=None):
        handler = self._CONTROL_COMMANDS.get(cmd)
        if handler is None:
            return False
        handler(self, args, line)
        return True

    def control_function(self, func, args, line=None):
        handler = self._CONTROL_FUNCTIONS.get(func)
        if handler is not None:
            return handler(self, args, line)
        if func in ("GETWINWIDTH", "GETWINHEIGHT", "GETWINCAPTION",
                    "GETWINVISIBLE"):
            if not args:
                raise RuntimeAbasicError("ArgumentException",
                                        f"{func}: missing window name", line)
            return self.window_function(func, args, line)
        return False

    def _arg_name(self, args, line, what):
        if not args:
            raise RuntimeAbasicError("ArgumentException",
                                    f"{what}: missing control name", line)
        return str(args[0])

    # text and state
    def _editor_text(self, control):
        if control.ctype == "wCodeEditor":
            return control.text
        return control.widget

    def _cmd_settext(self, args, line):
        control = self.require_control(self._arg_name(args, line, "SETTEXT"),
                                       line)
        value = args[1] if len(args) > 1 else ""
        text = "" if value is None else str(value)
        if control.ctype in ("wEditbox",):
            control.var.set(text)
        elif control.ctype in ("wEditarea", "wCodeEditor"):
            widget = self._editor_text(control)
            widget.delete("1.0", "end")
            widget.insert("1.0", text)
            if control.ctype == "wCodeEditor":
                self._after_text_change(control)
        elif control.ctype in ("wStatic", "wButton", "wCheckbox",
                               "wRadiobutton", "wStaticbox"):
            control.widget.config(text=text)
        elif control.ctype == "wDatepicker":
            control.var.set(text)
        elif control.ctype == "wCombobox":
            control.widget.set(text)
        elif control.ctype == "wStatusbar":
            control.extra["panels"][0].config(text=text)
        else:
            raise RuntimeAbasicError(
                "GuiException", f"control {control.ctype} has no text", line)

    def _fn_gettext(self, args, line):
        control = self.require_control(self._arg_name(args, line, "GETTEXT"),
                                       line)
        if control.ctype == "wEditbox" or control.ctype == "wDatepicker":
            return control.var.get()
        if control.ctype in ("wEditarea", "wCodeEditor"):
            return self._text_widget_text(self._editor_text(control))
        if control.ctype in ("wStatic", "wButton", "wCheckbox",
                             "wRadiobutton", "wStaticbox"):
            return control.widget.cget("text")
        if control.ctype == "wCombobox":
            return control.widget.get()
        if control.ctype == "wListbox":
            return self._selected_text(control.widget)
        if control.ctype == "wSlider":
            return control.widget.get()
        raise RuntimeAbasicError(
            "GuiException", f"control {control.ctype} has no text", line)

    @staticmethod
    def _text_widget_text(widget):
        return widget.get("1.0", "end-1c")

    def _cmd_cleartext(self, args, line):
        control = self.require_control(self._arg_name(args, line, "CLEARTEXT"),
                                       line)
        if control.ctype in ("wEditbox", "wDatepicker"):
            control.var.set("")
        elif control.ctype in ("wEditarea", "wCodeEditor"):
            self._editor_text(control).delete("1.0", "end")
            if control.ctype == "wCodeEditor":
                self._after_text_change(control)
        elif control.ctype == "wListbox":
            control.widget.delete(0, "end")
        elif control.ctype in ("wListview", "wTreeview"):
            control.widget.delete(*control.widget.get_children())
        else:
            self._cmd_settext([control.name, ""], line)

    def _cmd_appendtext(self, args, line):
        control = self.require_control(self._arg_name(args, line,
                                                      "APPENDTEXT"), line)
        value = args[1] if len(args) > 1 else ""
        if control.ctype in ("wEditarea", "wCodeEditor"):
            self._editor_text(control).insert("end", str(value))
            if control.ctype == "wCodeEditor":
                self._after_text_change(control)
        elif control.ctype == "wListbox":
            control.widget.insert("end", str(value))
        elif control.ctype == "wEditbox":
            control.var.set(control.var.get() + str(value))
        else:
            raise RuntimeAbasicError(
                "GuiException", f"control {control.ctype} cannot append", line)

    # visibility / enablement
    def _cmd_showcontrol(self, args, line):
        control = self.require_control(
            self._arg_name(args, line, "SHOWCONTROL"), line)
        control.widget.place.info()  # ensure mapped
        control.visible = True
        if control.ctype == "wTimer":
            return
        control.widget.configure(state="normal" if control.enabled else "disabled")

    def _cmd_hidecontrol(self, args, line):
        control = self.require_control(
            self._arg_name(args, line, "HIDECONTROL"), line)
        control.visible = False
        control.widget.place_forget()

    def _cmd_enablecontrol(self, args, line):
        control = self.require_control(
            self._arg_name(args, line, "ENABLECONTROL"), line)
        control.enabled = True
        if control.widget is not None:
            try:
                control.widget.config(state="normal")
            except Exception:
                pass

    def _cmd_disablecontrol(self, args, line):
        control = self.require_control(
            self._arg_name(args, line, "DISABLECONTROL"), line)
        control.enabled = False
        if control.widget is not None:
            try:
                control.widget.config(state="disabled")
            except Exception:
                pass

    # geometry
    def _cmd_setcontrolxy(self, args, line):
        control = self.require_control(
            self._arg_name(args, line, "SETCONTROLXY"), line)
        control.x, control.y = args[1], args[2]
        if control.anchor:
            self._apply_anchor(control)
            return
        control.widget.place(x=self.S(control.x), y=self.S(control.y))

    def _cmd_setcontrolsize(self, args, line):
        control = self.require_control(
            self._arg_name(args, line, "SETCONTROLSIZE"), line)
        control.w, control.h = args[1], args[2]
        control.widget.place(width=self.S(control.w), height=self.S(control.h))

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
            control.widget.focus_set()

    def _cmd_destroycontrol(self, args, line):
        control = self.require_control(
            self._arg_name(args, line, "DESTROYCONTROL"), line)
        if control.widget is not None:
            control.widget.destroy()
        self.controls.pop(control.name, None)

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
                                    "SETCONTROLPROP needs control, name, value",
                                    line)
        control = self.require_control(str(args[0]), line)
        prop = str(args[1]).upper()
        value = args[2]
        self.set_control_prop(control, prop, value, line)

    def set_control_prop(self, control, prop, value, line=None):
        widget = control.widget
        if prop in ("BGCOLOR", "BG"):
            widget.config(bg=str(value))
        elif prop in ("FGCOLOR", "FG"):
            widget.config(fg=str(value))
        elif prop == "FONT":
            parts = str(value).split(",")
            family = parts[0].strip()
            size = int(parts[1]) if len(parts) > 1 else 10
            bold = len(parts) > 2 and parts[2].strip().upper() == "BOLD"
            widget.config(font=(family, size, "bold" if bold else "normal"))
        elif prop == "TEXT":
            self._cmd_settext([control.name, value], line)
        elif prop == "CHECKED":
            if control.ctype in ("wCheckbox", "wRadiobutton"):
                control.var.set(bool(value))
            else:
                raise RuntimeAbasicError(
                    "GuiException",
                    f"{control.ctype} has no CHECKED property", line)
        elif prop == "VALUE":
            if control.ctype == "wProgressbar":
                widget.config(value=float(value))
            elif control.ctype == "wSlider":
                widget.set(float(value))
            elif control.ctype == "wDatepicker":
                control.var.set(str(value))
            else:
                raise RuntimeAbasicError(
                    "GuiException", f"{control.ctype} has no VALUE property",
                    line)
        elif prop == "MAX":
            if control.ctype == "wProgressbar":
                widget.config(maximum=float(value))
            elif control.ctype == "wSlider":
                widget.config(to=float(value))
            else:
                raise RuntimeAbasicError(
                    "GuiException", f"{control.ctype} has no MAX property",
                    line)
        elif prop == "IMAGE":
            from tkinter import PhotoImage
            if control.ctype != "wImage":
                raise RuntimeAbasicError(
                    "GuiException", f"{control.ctype} has no IMAGE property",
                    line)
            control.extra["photo"] = PhotoImage(file=str(value))
            widget.config(image=control.extra["photo"])
        elif prop == "URL":
            if control.ctype != "wBrowser":
                raise RuntimeAbasicError(
                    "GuiException", f"{control.ctype} has no URL property",
                    line)
            self._browser_navigate(control, value, line)
        elif prop == "ITEMS":
            if control.ctype == "wCombobox":
                items = [str(v) for v in _to_list(value, line)]
                widget.config(values=items)
            elif control.ctype == "wListbox":
                widget.delete(0, "end")
                for item in _to_list(value, line):
                    widget.insert("end", str(item))
            else:
                raise RuntimeAbasicError(
                    "GuiException", f"{control.ctype} has no ITEMS property",
                    line)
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
        if prop in ("BGCOLOR", "BG"):
            return widget.cget("bg")
        if prop in ("FGCOLOR", "FG"):
            return widget.cget("fg")
        if prop == "TEXT":
            return self._fn_gettext([control.name], line)
        if prop == "CHECKED":
            if control.ctype in ("wCheckbox", "wRadiobutton"):
                return control.var.get()
            raise RuntimeAbasicError(
                "GuiException", f"{control.ctype} has no CHECKED property",
                line)
        if prop == "VALUE":
            if control.ctype == "wProgressbar":
                return widget.cget("value")
            if control.ctype == "wSlider":
                return widget.get()
            if control.ctype == "wDatepicker":
                return control.var.get()
            raise RuntimeAbasicError(
                "GuiException", f"{control.ctype} has no VALUE property", line)
        if prop == "MAX":
            if control.ctype == "wProgressbar":
                return widget.cget("maximum")
            if control.ctype == "wSlider":
                return widget.cget("to")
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
                return AbasicList(list(widget.cget("values")))
            if control.ctype == "wListbox":
                return AbasicList(list(widget.get(0, "end")))
            raise RuntimeAbasicError(
                "GuiException", f"{control.ctype} has no ITEMS property", line)
        raise RuntimeAbasicError(
            "GuiException", f"unknown property {prop} for {control.ctype}",
            line)

    # docking and anchoring
    def _cmd_setdock(self, args, line):
        if len(args) < 2:
            raise RuntimeAbasicError("ArgumentException",
                                    'SETDOCK needs control and side', line)
        control = self.require_control(str(args[0]), line)
        side = str(args[1]).upper()
        sides = {"TOP": "top", "BOTTOM": "bottom", "LEFT": "left",
                 "RIGHT": "right", "FILL": None, "NONE": None}
        if side not in sides:
            raise RuntimeAbasicError("ValueException",
                                    f"unknown dock side '{side}'", line)
        control.widget.place_forget()
        if side == "FILL":
            control.widget.pack(fill="both", expand=True)
        elif side != "NONE":
            control.widget.pack(side=sides[side],
                                fill="both" if side in ("TOP", "BOTTOM")
                                else "y")

    def _cmd_setanchor(self, args, line):
        control = self.require_control(str(args[0]), line)
        control.anchor = tuple(str(a).upper() for a in args[1:])
        window = self.windows.get(control.window_name)
        if window is not None:
            window.widget.bind("<Configure>",
                               lambda _e: self._apply_anchor(control),
                               add="+")

    def _apply_anchor(self, control):
        if not control.anchor:
            return
        window = self.windows.get(control.window_name)
        if window is None:
            return
        w, h = control.w, control.h
        if "RIGHT" in control.anchor:
            x = window.width - w - self._anchor_margin(control, "right")
        else:
            x = control.x
        if "BOTTOM" in control.anchor:
            y = window.height - h - self._anchor_margin(control, "bottom")
        else:
            y = control.y
        control.widget.place(x=self.S(x), y=self.S(y))

    @staticmethod
    def _anchor_margin(control, side):
        return 0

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
            control.widget.insert("end", str(item))

    def _lb_insert(self, args, line):
        control = self._listbox_control(args, line, "LISTBOX.INSERT")
        control.widget.insert(int(args[1]), str(args[2]))

    def _lb_remove(self, args, line):
        control = self._listbox_control(args, line, "LISTBOX.REMOVE")
        control.widget.delete(int(args[1]))

    def _lb_clear(self, args, line):
        control = self._listbox_control(args, line, "LISTBOX.CLEAR")
        control.widget.delete(0, "end")

    def _lb_getselected(self, args, line):
        control = self._listbox_control(args, line, "LISTBOX.GETSELECTED")
        return self._selection_index(control.widget)

    def _lb_select(self, args, line):
        control = self._listbox_control(args, line, "LISTBOX.SELECT")
        control.widget.selection_clear(0, "end")
        control.widget.selection_set(int(args[1]))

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
        values = list(control.widget.cget("values"))
        for item in args[1:]:
            values.append(str(item))
        control.widget.config(values=values)

    def _combo_clear(self, args, line):
        control = self._combo_control(args, line, "COMBO.CLEAR")
        control.widget.config(values=())
        control.widget.set("")

    def _combo_select(self, args, line):
        control = self._combo_control(args, line, "COMBO.SELECT")
        control.widget.current(int(args[1]))

    # -- event plumbing -------------------------------------------------------

    def fire(self, target, event, value=None, index=None, key=None, x=None,
             y=None):
        return self.interp.fire_handler(target, event, value=value,
                                        index=index, key=key, x=x, y=y)

    def _on_any_key(self, event):
        keysym = event.keysym.upper()
        if event.type == "2":  # KeyPress
            self._key_state.add(keysym)
        else:
            self._key_state.discard(keysym)

    def _on_motion(self, event):
        self._mouse["x"], self._mouse["y"] = event.x_root, event.y_root

    def keyboard_down(self, key):
        return str(key).upper() in self._key_state

    def mouse_x(self):
        return self._mouse["x"]

    def mouse_y(self):
        return self._mouse["y"]

    def mouse_left(self):
        return self._mouse["left"]

    def mouse_right(self):
        return self._mouse["right"]

    def hotkey(self, spec, name, line=None):
        self.ensure_root(line)
        keys = [k.strip().upper() for k in str(spec).split("+")]
        sequence = "-".join(_key_sequence(k) for k in keys)
        try:
            self.root.bind_all(sequence, lambda _e: self.fire(name, "HOTKEY"))
        except Exception:
            raise RuntimeAbasicError("GuiException",
                                    f"cannot bind hotkey '{spec}'", line) from None

    # -- timers ---------------------------------------------------------------

    def timer_command(self, cmd, args, line=None):
        control = self.require_control(str(args[0]), line)
        if control.ctype != "wTimer":
            raise RuntimeAbasicError("GuiException",
                                    f"'{control.name}' is not a wTimer", line)
        if cmd == "SETINTERVAL" and len(args) == 2:
            control.extra["interval"] = int(args[1])
        elif cmd == "START" and not control.extra["running"]:
            control.extra["running"] = True
            self._schedule_tick(control)
        elif cmd == "STOP":
            control.extra["running"] = False
            if control.extra["job"]:
                self.root.after_cancel(control.extra["job"])
                control.extra["job"] = None
        else:
            raise RuntimeAbasicError("GuiException",
                                    f"unknown timer command {cmd}", line)

    def _schedule_tick(self, control):
        if not control.extra["running"]:
            return
        interval = max(control.extra["interval"], 10)
        control.extra["job"] = self.root.after(
            interval, lambda: self._tick(control))

    def _tick(self, control):
        if not control.extra["running"]:
            return
        self.fire(control.name, "TICK")
        self._schedule_tick(control)

    # -- dialogs ----------------------------------------------------------------

    def messagebox(self, args, line=None):
        from tkinter import messagebox
        text = str(args[0]) if args else ""
        if len(args) > 1:
            messagebox.showinfo(title=str(args[1]), message=text)
        else:
            messagebox.showinfo(message=text)

    def confirm(self, args, line=None):
        from tkinter import messagebox
        return messagebox.askyesno(
            message=str(args[0]) if args else "Confirm?")

    def inputbox(self, args, line=None):
        from tkinter import simpledialog
        prompt = str(args[0]) if args else "Input:"
        title = str(args[1]) if len(args) > 1 else "Input"
        initial = str(args[2]) if len(args) > 2 else ""
        return simpledialog.askstring(title, prompt, initialvalue=initial)

    def filedialog(self, func, args, line=None):
        from tkinter import filedialog
        if func == "OPEN":
            filetypes = [("All files", "*.*")]
            if args and args[0]:
                pattern = str(args[0])
                filetypes = [(pattern, pattern)]
            chosen = filedialog.askopenfilename(filetypes=filetypes)
            return chosen or None
        if func == "SAVE":
            chosen = filedialog.asksaveasfilename()
            return chosen or None
        if func == "FOLDER":
            chosen = filedialog.askdirectory()
            return chosen or None
        raise RuntimeAbasicError("GuiException",
                                f"unknown file dialog {func}", line)

    def colordialog(self, args, line=None):
        from tkinter import colorchooser
        chosen = colorchooser.askcolor()
        return chosen[1] if chosen and chosen[1] else None

    def fontdialog(self, args, line=None):
        self.ensure_root(line)
        from tkinter import font as tkfont
        from tkinter import simpledialog
        families = sorted(set(tkfont.families(self.root)))
        family = simpledialog.askstring(
            "Font", "Font family:", parent=self.root)
        if family is None:
            return None
        if family not in families:
            family = "TkDefaultFont"
        size = simpledialog.askinteger("Font", "Size:", parent=self.root,
                                       initialvalue=10)
        if size is None:
            return None
        return f"{family},{size}"

    # -- clipboard ---------------------------------------------------------

    def clipboard_settext(self, text, line=None):
        self.ensure_root(line)
        self.root.clipboard_clear()
        self.root.clipboard_append(str(text))

    def clipboard_gettext(self, line=None):
        self.ensure_root(line)
        try:
            return self.root.clipboard_get()
        except Exception:
            return None

    def clipboard_clear(self, line=None):
        self.ensure_root(line)
        self.root.clipboard_clear()

    # -- menus ---------------------------------------------------------------

    def menu_command(self, cmd, args, line=None):
        self.ensure_root(line)
        tk = self.tk
        if cmd == "CREATEMENU" and len(args) == 1:
            name = str(args[0])
            self.menus[name] = {"menu": tk.Menu(self.root, tearoff=0),
                                "path": name}
            return
        if cmd == "ADDMENU" and len(args) == 2:
            parent = self._require_menu(str(args[0]), line)
            label = str(args[1])
            submenu = tk.Menu(parent["menu"], tearoff=0)
            path = f"{parent['path']}.{label}"
            parent["menu"].add_cascade(label=label, menu=submenu)
            self.menus[path] = {"menu": submenu, "path": path}
            return
        if cmd == "ADDMENUITEM" and len(args) == 4:
            parent = self._require_menu(f"{args[0]}.{args[1]}", line)
            label, item_name = str(args[2]), str(args[3])
            parent["menu"].add_command(
                label=label,
                command=lambda: self.fire(item_name, "CLICK"))
            self.controls[item_name] = Control(item_name, "wMenuItem", None,
                                               "", "")
            self.menu_items[item_name] = (parent, label)
            return
        if cmd == "ADDMENUCHECK" and len(args) == 4:
            parent = self._require_menu(f"{args[0]}.{args[1]}", line)
            label, item_name = str(args[2]), str(args[3])
            var = self._make_var("b", False)
            parent["menu"].add_checkbutton(
                label=label, variable=var,
                command=lambda: self.fire(item_name, "CLICK",
                                          value=var.get()))
            control = Control(item_name, "wMenuItem", None, "", "")
            control.var = var
            self.controls[item_name] = control
            self.menu_items[item_name] = (parent, label)
            return
        if cmd == "ADDMENUSEPARATOR" and len(args) == 2:
            parent = self._require_menu(f"{args[0]}.{args[1]}", line)
            parent["menu"].add_separator()
            return
        if cmd == "SETMENU" and len(args) == 2:
            window = self.require_window(str(args[0]), line)
            menu = self._require_menu(str(args[1]), line)
            window.widget.config(menu=menu["menu"])
            return
        if cmd == "SHORTCUT" and len(args) == 2:
            item_name, spec = str(args[0]), str(args[1])
            keys = [k.strip().upper() for k in spec.split("+")]
            sequence = "-".join(_key_sequence(k) for k in keys)
            self.root.bind_all(sequence,
                               lambda _e: self.fire(item_name, "CLICK"))
            return
        raise RuntimeAbasicError("GuiException",
                                f"unknown menu command {cmd}", line)

    def _menu_entry_index(self, item_name, line):
        entry = self.menu_items.get(item_name)
        if entry is None:
            raise RuntimeAbasicError("GuiException",
                                     f"unknown menu item '{item_name}'",
                                     line)
        menu, label = entry
        end = menu["menu"].index("end")
        for index in range((end + 1) if end is not None else 0):
            if menu["menu"].entrycget(index, "label") == label:
                return menu, index
        raise RuntimeAbasicError("GuiException",
                                 f"menu item '{item_name}' not found", line)

    def _menu_enable(self, args, line):
        menu, index = self._menu_entry_index(str(args[0]), line)
        menu["menu"].entryconfig(index, state="normal")

    def _menu_disable(self, args, line):
        menu, index = self._menu_entry_index(str(args[0]), line)
        menu["menu"].entryconfig(index, state="disabled")

    def _menu_seticon(self, args, line):
        from tkinter import PhotoImage
        menu, index = self._menu_entry_index(str(args[0]), line)
        photo = PhotoImage(file=str(args[1]))
        menu["menu"].entryconfig(index, image=photo)
        self.menu_icons.append(photo)  # keep a reference alive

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
        palettes = {
            "DARK": ("#1E1E1E", "#D4D4D4"),
            "LIGHT": ("#F0F0F0", "#202020"),
        }
        if theme == "SYSTEM":
            return
        if theme not in palettes:
            raise RuntimeAbasicError(
                "ValueException",
                f"unknown theme '{name}' (use SYSTEM, LIGHT, DARK)", line)
        bg, fg = palettes[theme]
        self.root.tk_setPalette(background=bg, foreground=fg)

    def layout_command(self, cmd, args, line=None):
        if cmd == "SET" and len(args) == 2:
            control = self.require_control(str(args[0]), line)
            mode = str(args[1]).upper()
            if mode not in ("VERTICAL", "HORIZONTAL", "GRID"):
                raise RuntimeAbasicError(
                    "ValueException",
                    f"unknown layout '{args[1]}' "
                    "(use VERTICAL, HORIZONTAL, GRID)", line)
            control.extra["layout"] = mode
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
                                    'SETCURSOR needs control and cursor', line)
        control = self.require_control(str(args[0]), line)
        cursors = {"ARROW": "arrow", "WAIT": "watch", "CROSS": "crosshair",
                   "HAND": "hand2", "IBEAM": "xterm", "DEFAULT": "arrow"}
        control.widget.config(
            cursor=cursors.get(str(args[1]).upper(), "arrow"))

    def draw_command(self, cmd, args, line=None):
        if not args:
            raise RuntimeAbasicError("ArgumentException",
                                    f"{cmd}: missing canvas name", line)
        control = self.require_control(str(args[0]), line)
        if control.ctype != "wCanvas":
            raise RuntimeAbasicError("GuiException",
                                    f"'{control.name}' is not a wCanvas", line)
        canvas = control.widget
        S = self.S
        if cmd == "PSET" and len(args) >= 3:
            x, y = S(args[1]), S(args[2])
            radius = max(1, int(self.scale))
            canvas.create_oval(x - radius, y - radius, x + radius, y + radius,
                               fill=self.draw_color, outline=self.draw_color)
        elif cmd == "LINE" and len(args) >= 5:
            canvas.create_line(S(args[1]), S(args[2]), S(args[3]), S(args[4]),
                               fill=self.draw_color)
        elif cmd == "RECT" and len(args) >= 5:
            canvas.create_rectangle(S(args[1]), S(args[2]), S(args[3]),
                                    S(args[4]), outline=self.draw_color)
        elif cmd == "CIRCLE" and len(args) >= 4:
            cx, cy, r = S(args[1]), S(args[2]), S(args[3])
            canvas.create_oval(cx - r, cy - r, cx + r, cy + r,
                               outline=self.draw_color)
        elif cmd == "ELLIPSE" and len(args) >= 5:
            cx, cy, rx, ry = S(args[1]), S(args[2]), S(args[3]), S(args[4])
            canvas.create_oval(cx - rx, cy - ry, cx + rx, cy + ry,
                               outline=self.draw_color)
        elif cmd == "FILLCOLOR" and len(args) >= 2:
            self.draw_color = str(args[1])
        elif cmd == "LOADIMAGE" and len(args) >= 2:
            from tkinter import PhotoImage
            control.extra["photo"] = PhotoImage(file=str(args[1]))
        elif cmd == "SHOWIMAGE" and len(args) >= 3:
            photo = control.extra.get("photo")
            if photo is None:
                raise RuntimeAbasicError(
                    "GuiException", "LOADIMAGE must run before SHOWIMAGE",
                    line)
            canvas.create_image(S(args[1]), S(args[2]), image=photo,
                                anchor="nw")
        elif cmd == "SAVEBITMAP" and len(args) >= 2:
            postscript = canvas.postscript()
            with open(str(args[1]), "w", encoding="utf-8") as handle:
                handle.write(postscript)
        else:
            raise RuntimeAbasicError("GuiException",
                                    f"bad drawing command {cmd}", line)

    def module_command(self, module, cmd, args, line=None):
        handler = self._MODULE_COMMANDS.get((module, cmd))
        if handler is None:
            return False
        handler(self, args, line)
        return True

    def module_function(self, module, func, args, line=None):
        handler = self._MODULE_FUNCTIONS.get((module, func))
        if handler is None:
            return False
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
        control = self._listview(args, line, "LISTVIEW.ADDCOLUMN")
        if len(args) < 2:
            raise RuntimeAbasicError("ArgumentException",
                                    "LISTVIEW.ADDCOLUMN needs a title", line)
        title = str(args[1])
        width = args[2] if len(args) > 2 else 120
        columns = control.extra.setdefault("columns", [])
        column_id = f"c{len(columns)}"
        columns.append((column_id, title))
        widget = control.widget
        widget.config(columns=[c[0] for c in columns])
        widget.heading(column_id, text=title)
        widget.column(column_id, width=self.S(width))

    def _lv_addrow(self, args, line):
        control = self._listview(args, line, "LISTVIEW.ADDROW")
        values = _to_list(args[1] if len(args) > 1 else None, line)
        from ..values import abasic_repr
        display = [abasic_repr(v) if not isinstance(v, str) else v
                   for v in values]
        control.widget.insert("", "end", values=display)
        self._listview_retint(control)
        self.fire(control.name, "CHANGE")

    def _lv_rowcount(self, args, line):
        control = self._listview(args, line, "LISTVIEW.ROWCOUNT")
        return len(control.widget.get_children())

    def _lv_columncount(self, args, line):
        control = self._listview(args, line, "LISTVIEW.COLUMNCOUNT")
        return len(control.extra.get("columns", []))

    def _lv_getcell(self, args, line):
        control = self._listview(args, line, "LISTVIEW.GETCELL")
        row, col = int(args[1]), int(args[2])
        children = control.widget.get_children()
        if not (0 <= row < len(children)):
            raise RuntimeAbasicError("IndexException",
                                    f"row {row} out of range", line)
        values = control.widget.item(children[row], "values")
        if not (0 <= col < len(values)):
            raise RuntimeAbasicError("IndexException",
                                    f"column {col} out of range", line)
        return values[col]

    def _lv_setcell(self, args, line):
        control = self._listview(args, line, "LISTVIEW.SETCELL")
        row, col, value = int(args[1]), int(args[2]), str(args[3])
        children = control.widget.get_children()
        if not (0 <= row < len(children)):
            raise RuntimeAbasicError("IndexException",
                                    f"row {row} out of range", line)
        values = list(control.widget.item(children[row], "values"))
        while len(values) <= col:
            values.append("")
        values[col] = value
        control.widget.item(children[row], values=values)

    def _lv_getselectedrow(self, args, line):
        control = self._listview(args, line, "LISTVIEW.GETSELECTEDROW")
        return self._listview_row_index(control.widget)

    def _lv_selectrow(self, args, line):
        control = self._listview(args, line, "LISTVIEW.SELECTROW")
        row = int(args[1])
        children = control.widget.get_children()
        if not (0 <= row < len(children)):
            raise RuntimeAbasicError("IndexException",
                                    f"row {row} out of range", line)
        control.widget.selection_set(children[row])

    def _lv_deleterow(self, args, line):
        control = self._listview(args, line, "LISTVIEW.DELETEROW")
        row = int(args[1])
        children = control.widget.get_children()
        if not (0 <= row < len(children)):
            raise RuntimeAbasicError("IndexException",
                                    f"row {row} out of range", line)
        control.widget.delete(children[row])
        control.extra.get("checked", set()).discard(row)
        self._listview_retint(control)
        self.fire(control.name, "CHANGE")

    def _lv_clear(self, args, line):
        control = self._listview(args, line, "LISTVIEW.CLEAR")
        control.widget.delete(*control.widget.get_children())
        control.extra.get("checked", set()).clear()
        self.fire(control.name, "CHANGE")

    def _lv_sort(self, args, line):
        control = self._listview(args, line, "LISTVIEW.SORT")
        column = int(args[1])
        descending = len(args) > 2 and str(args[2]).upper() == "DESC"
        children = control.widget.get_children()
        def sort_key(iid):
            values = control.widget.item(iid, "values")
            text = values[column] if column < len(values) else ""
            try:
                return (0, float(text), "")
            except ValueError:
                return (1, 0.0, text)
        ordered = sorted(children, key=sort_key, reverse=descending)
        for position, iid in enumerate(ordered):
            control.widget.move(iid, "", position)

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
        control = self._tree(args, line, "TREE.ADD")
        if len(args) < 4:
            raise RuntimeAbasicError(
                "ArgumentException",
                'TREE.ADD needs control, parent ("NULL" for root), node '
                "name, text", line)
        parent = str(args[1])
        parent_iid = "" if parent.upper() in ("NULL", "", "ROOT") else parent
        node_name, text = str(args[2]), str(args[3])
        try:
            control.widget.insert(parent_iid, "end", iid=node_name,
                                  text=text, open=False)
        except Exception as exc:
            raise RuntimeAbasicError(
                "GuiException", f"TREE.ADD failed: {exc}", line) from None
        control.extra["base_text"][node_name] = text

    def _tree_delete(self, args, line):
        control = self._tree(args, line, "TREE.DELETE")
        control.widget.delete(str(args[1]))

    def _tree_expand(self, args, line):
        control = self._tree(args, line, "TREE.EXPAND")
        control.widget.item(str(args[1]), open=True)

    def _tree_collapse(self, args, line):
        control = self._tree(args, line, "TREE.COLLAPSE")
        control.widget.item(str(args[1]), open=False)

    def _tree_clear(self, args, line):
        control = self._tree(args, line, "TREE.CLEAR")
        control.widget.delete(*control.widget.get_children())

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
        control = self._tab_control(args, line, "TAB.ADD")
        title = str(args[1]) if len(args) > 1 else f"Tab"
        index = control.extra["tab_count"]
        control.extra["tab_count"] = index + 1
        frame = self.tk.Frame(control.widget)
        control.widget.add(frame, text=title)
        tab_name = f"{control.name}.tab{index}"
        self.controls[tab_name] = Control(tab_name, "wTab", frame,
                                          control.name, control.window_name)
        return None

    def _tab_select(self, args, line):
        control = self._tab_control(args, line, "TAB.SELECT")
        control.widget.select(int(args[1]))

    def _tab_delete(self, args, line):
        control = self._tab_control(args, line, "TAB.DELETE")
        index = int(args[1])
        if 0 <= index < len(control.widget.tabs()):
            tab = control.widget.tabs()[index]
            control.widget.forget(tab)
            for name, other in list(self.controls.items()):
                if other.widget is tab:
                    other.widget.destroy()
                    self.controls.pop(name, None)

    def _tab_count(self, args, line):
        control = self._tab_control(args, line, "TAB.COUNT")
        return len(control.widget.tabs())

    def _tab_getselected(self, args, line):
        control = self._tab_control(args, line, "TAB.GETSELECTED")
        return control.widget.index(control.widget.select()) \
            if control.widget.tabs() else None

    # -- StatusBar / Toolbar ------------------------------------------------------

    def _statusbar(self, args, line, what):
        if not args:
            raise RuntimeAbasicError("ArgumentException",
                                    f"{what}: missing window name", line)
        window = self.require_window(str(args[0]), line)
        if window.statusbar is None:
            name = f"{window.name}.statusbar"
            control = self._build_statusbar(name, window.widget, 0, 0, 0,
                                            self.S(24), line)
            control.parent_name = window.name
            control.window_name = window.name
            control.widget.place(x=0, rely=1.0, y=-self.S(24),
                                 width=window.widget.winfo_width(),
                                 height=self.S(24))
            window.widget.bind(
                "<Configure>",
                lambda _e: control.widget.place(
                    x=0, rely=1.0, y=-self.S(24),
                    width=window.widget.winfo_width(), height=self.S(24)),
                add="+")
            window.statusbar = control
            self.controls[name] = control
        return window.statusbar

    def _status_settext(self, args, line):
        control = self._statusbar(args, line, "STATUS.SETTEXT")
        control.extra["panels"][0].config(
            text=str(args[1]) if len(args) > 1 else "")

    def _status_addpanel(self, args, line):
        control = self._statusbar(args, line, "STATUS.ADDPANEL")
        width = int(args[1]) if len(args) > 1 else 120
        label = self.tk.Label(control.widget, text="", anchor="w", bd=1,
                              relief="sunken")
        label.pack(side="left", fill="y", padx=1)
        control.extra["panels"].append(label)

    def _status_setpaneltext(self, args, line):
        control = self._statusbar(args, line, "STATUS.SETPANELTEXT")
        index = int(args[1])
        if not (0 <= index < len(control.extra["panels"])):
            raise RuntimeAbasicError("IndexException",
                                    f"status panel {index} out of range",
                                    line)
        control.extra["panels"][index].config(
            text=str(args[2]) if len(args) > 2 else "")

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
        control = self._toolbar(args, line, "TOOLBAR.ADDBUTTON")
        if len(args) < 3:
            raise RuntimeAbasicError("ArgumentException",
                                    "TOOLBAR.ADDBUTTON needs name and label",
                                    line)
        button_name, label = str(args[1]), str(args[2])
        button = self.tk.Button(control.widget, text=label,
                                command=lambda: self.fire(button_name, "CLICK"))
        if len(args) > 3 and args[3]:
            from tkinter import PhotoImage
            photo = PhotoImage(file=str(args[3]))
            button.config(image=photo, compound="left")
            self.menu_icons.append(photo)
        if len(args) > 4 and args[4]:
            self._attach_tooltip(button, str(args[4]))
        button.pack(side="left", padx=self.S(2), pady=self.S(2))
        control2 = Control(button_name, "wButton", button, control.name,
                           control.window_name)
        self.controls[button_name] = control2

    def _attach_tooltip(self, widget, text):
        tip = {"window": None}

        def show(_event):
            if tip["window"] is not None:
                return
            window = self.tk.Toplevel(widget)
            window.wm_overrideredirect(True)
            x = widget.winfo_rootx() + self.S(10)
            y = widget.winfo_rooty() + widget.winfo_height() + self.S(4)
            window.wm_geometry(f"+{x}+{y}")
            self.tk.Label(window, text=text, bg="#FFFFE1", relief="solid",
                          borderwidth=1, padx=self.S(4), pady=self.S(1)).pack()
            tip["window"] = window

        def hide(_event):
            if tip["window"] is not None:
                tip["window"].destroy()
                tip["window"] = None

        widget.bind("<Enter>", show, add="+")
        widget.bind("<Leave>", hide, add="+")

    def _toolbar_addseparator(self, args, line):
        control = self._toolbar(args, line, "TOOLBAR.ADDSEPARATOR")
        separator = self.tk.Frame(control.widget, width=self.S(8))
        separator.pack(side="left", fill="y")

    def module_command(self, module, cmd, args, line=None):
        handler = self._MODULE_COMMANDS.get((module, cmd))
        if handler is None:
            return False
        handler(self, args, line)
        return True

    def module_function(self, module, func, args, line=None):
        handler = self._MODULE_FUNCTIONS.get((module, func))
        if handler is None:
            return False
        return handler(self, args, line)

    # -- event loop ------------------------------------------------------------

    def request_exit(self):
        self._exit_requested = True
        if self.root is not None:
            self.root.quit()

    def end_program(self):
        self._ended = True
        if self.root is not None:
            self.root.quit()

    def run_event_loop(self):
        """WAIT: run START handlers, the Tk main loop, then EXIT handlers."""
        if self.root is None:
            return  # console program: WAIT is a no-op
        self.interp.run_app_handlers("START")
        if self._ended or not self.windows:
            return
        for window in self.windows.values():
            window.widget.update_idletasks()
        self.root.mainloop()
        if not self._ended:
            self.interp.run_app_handlers("EXIT")
            if self._exit_requested:
                self._exit_requested = False

    def shutdown(self):
        if self.root is not None:
            try:
                self.root.destroy()
            except Exception:
                pass
            self.root = None

    # -- code editor support delegated to codeeditor module --------------------

    def _after_text_change(self, control):
        from . import codeeditor
        codeeditor.after_text_change(self, control)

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
        ("MENU", "SETICON"): _menu_seticon,
        ("TREE", "ADD"): _tree_add,
        ("TREE", "DELETE"): _tree_delete,
        ("TREE", "EXPAND"): _tree_expand,
        ("TREE", "COLLAPSE"): _tree_collapse,
        ("TREE", "CLEAR"): _tree_clear,
        ("TAB", "ADD"): _tab_add,
        ("TAB", "SELECT"): _tab_select,
        ("TAB", "DELETE"): _tab_delete,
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
    }

    _MODULE_FUNCTIONS = {
        ("LISTVIEW", "ROWCOUNT"): _lv_rowcount,
        ("LISTVIEW", "COLUMNCOUNT"): _lv_columncount,
        ("LISTVIEW", "GETCELL"): _lv_getcell,
        ("LISTVIEW", "GETSELECTEDROW"): _lv_getselectedrow,
        ("LISTVIEW", "GETSELECTEDROWS"): _lv_getselectedrows,
        ("TREE", "GETSELECTED"): _tree_getselected,
        ("TREE", "GETCHECKED"): _tree_getchecked,
        ("TAB", "COUNT"): _tab_count,
        ("TAB", "GETSELECTED"): _tab_getselected,
        ("LISTBOX", "GETSELECTED"): _lb_getselected,
    }


def _to_list(value, line=None):
    if isinstance(value, AbasicList):
        return value.items
    if isinstance(value, (list, tuple)):
        return list(value)
    return [value]


def _key_sequence(key: str) -> str:
    mapping = {
        "CTRL": "Control", "CONTROL": "Control", "SHIFT": "Shift",
        "ALT": "Alt", "ESC": "Escape", "SPACE": "space", "ENTER": "Return",
        "RETURN": "Return", "TAB": "Tab", "DEL": "Delete",
        "DELETE": "Delete", "UP": "Up", "DOWN": "Down", "LEFT": "Left",
        "RIGHT": "Right", "PGUP": "Prior", "PGDN": "Next",
    }
    return mapping.get(key, key.lower() if len(key) > 1 else key)
