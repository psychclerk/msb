"""wCodeEditor: a code editor control with line numbers, syntax
highlighting and basic editing helpers, built on the Tk Text widget.

The ABasic API (CODE.*) stays independent of the underlying editing widget;
if Scintilla is available in a future backend, only this module changes.
"""

from __future__ import annotations

from ..errors import RuntimeAbasicError
from ..values import AbasicList

LANGUAGES = {"NONE", "BASIC", "ABASIC", "PYTHON", "JSON", "XML", "HTML",
             "CSS", "JAVASCRIPT", "SQL", "C", "CPP", "RUST", "MARKDOWN"}

THEMES = {
    "LIGHT": {"bg": "#FFFFFF", "fg": "#202020", "gutter_bg": "#F0F0F0",
              "gutter_fg": "#808080", "keyword": "#0000C0",
              "string": "#008000", "comment": "#808080", "number": "#B00080",
              "builtin": "#7030A0"},
    "DARK": {"bg": "#1E1E1E", "fg": "#D4D4D4", "gutter_bg": "#252526",
             "gutter_fg": "#858585", "keyword": "#569CD6",
             "string": "#6A9955", "comment": "#6A9955", "number": "#B5CEA8",
             "builtin": "#C586C0"},
}

KEYWORD_SETS = {
    "ABASIC": {"DEFINT", "DEFNUM", "DEFSTR", "DEFBOOL", "DEFLIST", "DEFDICT",
              "DEFBYTES", "DEFFILE", "DEFDB", "CONST", "IF", "THEN",
              "ELSEIF", "ELSE", "ENDIF", "FOR", "TO", "STEP", "NEXT",
              "WHILE", "ENDWHILE", "DO", "UNTIL", "EXIT", "CONTINUE",
              "FUNCTION", "ENDFUNCTION", "SUB", "ENDSUB", "SUBID", "SUBAPP",
              "ON", "TRY", "CATCH", "FINALLY", "ENDTRY", "RETURN", "PRINT",
              "OPENFILE", "CLOSEFILE", "WRITEFILE", "WIN", "WCONTROL",
              "AND", "OR", "NOT", "MOD", "TRUE", "FALSE", "NULL", "AS",
              "END", "WAIT"},
    "BASIC": {"PRINT", "IF", "THEN", "ELSE", "END", "FOR", "TO", "STEP",
              "NEXT", "WHILE", "WEND", "RETURN", "SUB", "FUNCTION"},
    "PYTHON": {"def", "return", "if", "elif", "else", "for", "while",
               "in", "not", "and", "or", "import", "from", "class", "True",
               "False", "None", "try", "except", "finally", "with", "as",
               "lambda", "pass", "break", "continue"},
}

_COMMENT_TOKENS = {"ABASIC": "'", "BASIC": "'", "PYTHON": "#",
                   "BASIC": "'", "SQL": "--", "C": "//", "CPP": "//",
                   "RUST": "//", "NONE": "'"}


def build(manager, name, container, x, y, w, h):
    tk = manager.tk
    theme = THEMES["LIGHT"]
    frame = tk.Frame(container, bd=0, highlightthickness=0)
    gutter = tk.Canvas(frame, width=manager.S(38),
                       bg=theme["gutter_bg"], highlightthickness=0)
    text = tk.Text(frame, wrap="none", undo=True, bg=theme["bg"],
                   fg=theme["fg"], insertbackground=theme["fg"],
                   font=("Consolas", -manager.S(12)) if sys_has_consolas()
                   else None)
    vsb = _scrollbar(tk, frame, text, vertical=True)
    gutter.pack(side="left", fill="y")
    vsb.pack(side="right", fill="y")
    text.pack(side="left", fill="both", expand=True)
    control = _ControlShim(name, frame)
    control.text = text
    control.gutter = gutter
    control.extra = {"theme": "LIGHT", "language": "NONE",
                     "linenumbers": True, "modified": False,
                     "highlight_job": None}
    control.gutter_ = True
    text.bind("<KeyRelease>", lambda _e: _on_modified(manager, control), add="+")
    text.bind("<<Modified>>", lambda _e: _on_flag_reset(control), add="+")
    text.bind("<Configure>", lambda _e: manager.root.after_idle(
        lambda: redraw_gutter(manager, control)), add="+")
    configure_theme(manager, control, theme)
    return control


def sys_has_consolas():
    import sys
    return sys.platform == "win32"


class _ControlShim:
    """Minimal Control stand-in; backend assigns the remaining fields."""

    ctype = "wCodeEditor"
    visible = True
    enabled = True
    var = None

    def __init__(self, name, widget):
        self.name = name
        self.widget = widget
        self.x = self.y = self.w = self.h = 0
        self.anchor = ()
        self.extra = {}


def _scrollbar(tk, frame, text, vertical=True):
    from tkinter import ttk
    bar = ttk.Scrollbar(frame, orient="vertical", command=text.yview)
    text.config(yscrollcommand=bar.set)
    return bar


def require_editor(manager, args, line, what):
    if not args:
        raise RuntimeAbasicError("ArgumentException",
                                f"{what}: missing editor name", line)
    control = manager.require_control(str(args[0]), line)
    if control.ctype != "wCodeEditor":
        raise RuntimeAbasicError("GuiException",
                                f"'{control.name}' is not a wCodeEditor",
                                line)
    return control


def _on_modified(manager, control):
    control.extra["modified"] = True
    redraw_gutter(manager, control)
    highlight(manager, control)
    manager.fire(control.name, "CHANGE")


def _on_flag_reset(control):
    try:
        control.text.edit_modified(False)
    except Exception:
        pass


def after_text_change(manager, control):
    control.extra["modified"] = True
    redraw_gutter(manager, control)
    highlight(manager, control)


def _replace_lines(manager, control, index, mutator, allow_end=False):
    text = control.text
    if isinstance(index, float) or isinstance(index, str):
        index = int(index)
    lines = text.get("1.0", "end-1c").split("\n") or [""]
    if not (0 <= index < len(lines) + (1 if allow_end else 0)):
        raise RuntimeAbasicError("IndexException",
                                f"line {index} out of range")
    mutator(lines)
    text.delete("1.0", "end")
    text.insert("1.0", "\n".join(lines))
    after_text_change(manager, control)


def redraw_gutter(manager, control):
    if not control.extra.get("linenumbers", True):
        return
    gutter = control.gutter
    text = control.text
    gutter.delete("all")
    lines = int(text.index("end-1c").split(".")[0])
    for i in range(1, lines + 1):
        y = text.index(f"{i}.0")
        dline = text.dlineinfo(f"{i}.0")
        if dline is None:
            continue
        y = dline[1]
        gutter.create_text(manager.S(30), y + manager.S(2), anchor="ne",
                           text=str(i - 1), fill=control.extra["gutter_fg"],
                           font=text.cget("font"))


def configure_theme(manager, control, theme):
    control.extra["gutter_fg"] = theme["gutter_fg"]
    control.text.config(bg=theme["bg"], fg=theme["fg"],
                        insertbackground=theme["fg"])
    control.gutter.config(bg=theme["gutter_bg"])
    for tag, key in (("keyword", "keyword"), ("string", "string"),
                     ("comment", "comment"), ("number", "number"),
                     ("builtin", "builtin")):
        control.text.tag_configure(tag, foreground=theme[key])


def highlight(manager, control):
    language = control.extra.get("language", "NONE")
    text = control.text
    for tag in ("keyword", "string", "comment", "number", "builtin"):
        text.tag_remove(tag, "1.0", "end")
    if language not in KEYWORD_SETS and language not in ("JSON", "XML",
                                                         "HTML", "CSS",
                                                         "JAVASCRIPT",
                                                         "MARKDOWN"):
        return
    keywords = KEYWORD_SETS.get(language, set())
    comment_token = _COMMENT_TOKENS.get(language, "'")
    content = text.get("1.0", "end-1c")
    if not content:
        return
    import re
    line_start = 0
    for lineno, line in enumerate(content.split("\n"), start=1):
        for match in re.finditer(r'"[^"]*"|\'[^\']*\'', line):
            if line[match.start()] == comment_token and language in (
                    "ABASIC", "BASIC"):
                text.tag_add("comment", f"{lineno}.{match.start()}",
                             f"{lineno}.{match.end()}")
            else:
                text.tag_add("string", f"{lineno}.{match.start()}",
                             f"{lineno}.{match.end()}")
        for match in re.finditer(r"\b\d+(\.\d+)?\b", line):
            text.tag_add("number", f"{lineno}.{match.start()}",
                         f"{lineno}.{match.end()}")
        for match in re.finditer(r"[A-Za-z_][A-Za-z0-9_]*", line):
            word = match.group(0)
            tag = None
            if word in keywords or word.upper() in keywords:
                tag = "keyword"
            elif language == "ABASIC" and word[0].isupper() and word[1:2].islower():
                tag = "builtin" if word.isupper() else None
            if tag:
                text.tag_add(tag, f"{lineno}.{match.start()}",
                             f"{lineno}.{match.end()}")
        line_start += len(line) + 1


# ---------------------------------------------------------------------------
# CODE.* command and function dispatch
# ---------------------------------------------------------------------------

def command(manager, cmd, args, line=None):
    what = f"CODE.{cmd}"
    control = require_editor(manager, args, line, what)
    text = control.text
    rest = args[1:]
    if cmd == "SETLANGUAGE" and rest:
        language = str(rest[0]).upper()
        if language not in LANGUAGES:
            raise RuntimeAbasicError("ValueException",
                                    f"unknown language mode {language}", line)
        control.extra["language"] = language
        highlight(manager, control)
    elif cmd == "SETTHEME" and rest:
        theme_name = str(rest[0]).upper()
        if theme_name not in THEMES:
            raise RuntimeAbasicError("ValueException",
                                    f"unknown theme {theme_name}", line)
        control.extra["theme"] = theme_name
        configure_theme(manager, control, THEMES[theme_name])
        redraw_gutter(manager, control)
    elif cmd == "SETLINENUMBERS" and rest:
        control.extra["linenumbers"] = bool(rest[0])
        if rest[0]:
            redraw_gutter(manager, control)
        else:
            control.gutter.delete("all")
            control.gutter.config(width=manager.S(4))
    elif cmd == "SETWORDWRAP" and rest:
        text.config(wrap="word" if rest[0] else "none")
    elif cmd == "SETAUTINDENT" and rest:
        control.extra["autoindent"] = bool(rest[0])
    elif cmd == "SETTABS" and rest:
        text.config(tabs=manager.S(int(rest[0])))
    elif cmd == "SETWHITESPACE" and rest:
        control.extra["whitespace"] = bool(rest[0])
    elif cmd == "SETREADONLY" and rest:
        text.config(state="disabled" if rest[0] else "normal")
    elif cmd == "SETCURSOR" and len(rest) == 2:
        text.mark_set("insert", f"{int(rest[0]) + 1}.{int(rest[1])}")
        text.see("insert")
    elif cmd == "SELECT" and len(rest) == 4:
        text.tag_remove("sel", "1.0", "end")
        start = f"{int(rest[0]) + 1}.{int(rest[1])}"
        end = f"{int(rest[2]) + 1}.{int(rest[3])}"
        text.tag_add("sel", start, end)
    elif cmd == "SELECTALL":
        text.tag_add("sel", "1.0", "end-1c")
    elif cmd == "SETLINECONTENT" and len(rest) == 2:
        _replace_lines(manager, control, rest[0], lambda lines:
                       lines.__setitem__(int(rest[0]), str(rest[1])))
    elif cmd == "INSERTLINE" and len(rest) == 2:
        _replace_lines(manager, control, rest[0], lambda lines:
                       lines.insert(int(rest[0]), str(rest[1])),
                       allow_end=True)
    elif cmd == "DELETELINE" and len(rest) == 1:
        _replace_lines(manager, control, rest[0], lambda lines:
                       lines.__delitem__(int(rest[0])))
    elif cmd == "UNDO":
        try:
            text.edit_undo()
        except Exception:
            pass
        after_text_change(manager, control)
    elif cmd == "REDO":
        try:
            text.edit_redo()
        except Exception:
            pass
        after_text_change(manager, control)
    elif cmd == "CUT":
        text.event_generate("<<Cut>>")
    elif cmd == "COPY":
        text.event_generate("<<Copy>>")
    elif cmd == "PASTE":
        text.event_generate("<<Paste>>")
    elif cmd == "DELETESELECTION":
        try:
            text.delete("sel.first", "sel.last")
        except Exception:
            pass
        after_text_change(manager, control)
    elif cmd == "FIND" and len(rest) >= 1:
        needle = str(rest[0])
        case_sensitive = len(rest) > 1 and bool(rest[1])
        text.tag_remove("sel", "1.0", "end")
        pos = text.search(needle, "1.0",
                          nocase=not case_sensitive, forwards=True)
        if pos:
            text.tag_add("sel", pos, f"{pos}+{len(needle)}c")
            text.see(pos)
    elif cmd == "REPLACE" and len(rest) == 2:
        try:
            text.delete("sel.first", "sel.last")
            text.insert("sel.first", str(rest[1]))
        except Exception:
            pass
        after_text_change(manager, control)
    elif cmd == "REPLACEALL" and len(rest) == 2:
        content = text.get("1.0", "end-1c")
        updated = content.replace(str(rest[0]), str(rest[1]))
        if updated != content:
            text.delete("1.0", "end")
            text.insert("1.0", updated)
        after_text_change(manager, control)
    elif cmd == "FOLD" or cmd == "UNFOLD" or cmd == "FOLDALL" \
            or cmd == "UNFOLDALL":
        pass  # folding is accepted but not rendered by this backend
    else:
        raise RuntimeAbasicError("GuiException", f"unknown CODE command {cmd}",
                                line)
    return True


def function(manager, func, args, line=None):
    control = require_editor(manager, args, line, f"CODE.{func}")
    text = control.text
    if func == "GETLINE":
        return int(text.index("insert").split(".")[0]) - 1
    if func == "GETCOLUMN":
        return int(text.index("insert").split(".")[1])
    if func == "GETSELECTED":
        try:
            return text.get("sel.first", "sel.last")
        except Exception:
            return None
    if func == "LINECOUNT":
        return int(text.index("end-1c").split(".")[0])
    if func == "GETLINECONTENT" and len(args) > 1:
        index = int(args[1])
        return text.get(f"{index + 1}.0", f"{index + 1}.end")
    if func == "ISMODIFIED":
        return bool(control.extra.get("modified"))
    if func == "HASSELECTED":
        return bool(text.tag_ranges("sel"))
    raise RuntimeAbasicError("GuiException", f"unknown CODE function {func}",
                            line)
