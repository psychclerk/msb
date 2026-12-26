"""wCodeEditor: a code editor control with line numbers, syntax
highlighting, bracket matching, auto-pairing, auto-indent and editing
helpers, built on the Tk Text widget.

The ABasic API (CODE.*) stays independent of the underlying editing widget;
if Scintilla is available in a future backend, only this module changes.
"""

from __future__ import annotations

import re

from ..errors import RuntimeAbasicError
from ..values import AbasicList

LANGUAGES = {"NONE", "BASIC", "ABASIC", "PYTHON", "JSON", "XML", "HTML",
             "CSS", "JAVASCRIPT", "SQL", "C", "CPP", "RUST", "MARKDOWN"}

THEMES = {
    "LIGHT": {"bg": "#FFFFFF", "fg": "#202020", "gutter_bg": "#F0F0F0",
              "gutter_fg": "#808080", "keyword": "#0000C0",
              "string": "#008000", "comment": "#808080", "number": "#B00080",
              "builtin": "#7030A0", "match": "#FFEE88"},
    "DARK": {"bg": "#1E1E1E", "fg": "#D4D4D4", "gutter_bg": "#252526",
             "gutter_fg": "#858585", "keyword": "#569CD6",
             "string": "#6A9955", "comment": "#6A9955", "number": "#B5CEA8",
             "builtin": "#C586C0", "match": "#5A5A30"},
}

ABASIC_KEYWORDS = {"DEFINT", "DEFNUM", "DEFSTR", "DEFBOOL", "DEFLIST",
                   "DEFDICT", "DEFBYTES", "DEFFILE", "DEFDB", "DEFDATE",
                   "DEFTIME", "DEFDATETIME", "CONST", "IF", "THEN",
                   "ELSEIF", "ELSE", "ENDIF", "FOR", "TO", "STEP", "NEXT",
                   "WHILE", "ENDWHILE", "DO", "UNTIL", "EXIT", "CONTINUE",
                   "FUNCTION", "ENDFUNCTION", "SUB", "ENDSUB", "SUBID",
                   "SUBAPP", "ON", "TRY", "CATCH", "FINALLY", "ENDTRY",
                   "RETURN", "PRINT", "OPENFILE", "CLOSEFILE", "WRITEFILE",
                   "WIN", "WCONTROL", "AND", "OR", "NOT", "MOD", "TRUE",
                   "FALSE", "NULL", "AS", "END", "WAIT"}

KEYWORD_SETS = {
    "ABASIC": ABASIC_KEYWORDS,
    "BASIC": {"PRINT", "IF", "THEN", "ELSE", "END", "FOR", "TO", "STEP",
              "NEXT", "WHILE", "WEND", "RETURN", "SUB", "FUNCTION"},
    "PYTHON": {"def", "return", "if", "elif", "else", "for", "while",
               "in", "not", "and", "or", "import", "from", "class", "True",
               "False", "None", "try", "except", "finally", "with", "as",
               "lambda", "pass", "break", "continue"},
    "SQL": {"SELECT", "FROM", "WHERE", "INSERT", "INTO", "VALUES", "UPDATE",
            "SET", "DELETE", "CREATE", "TABLE", "DROP", "JOIN", "LEFT",
            "RIGHT", "INNER", "OUTER", "ON", "GROUP", "BY", "ORDER", "HAVING",
            "LIMIT", "AND", "OR", "NOT", "NULL", "PRIMARY", "KEY", "FOREIGN",
            "INDEX", "AS", "DISTINCT", "COUNT", "SUM", "AVG", "MIN", "MAX"},
    "C": {"auto", "break", "case", "char", "const", "continue", "default",
          "do", "double", "else", "enum", "extern", "float", "for", "goto",
          "if", "int", "long", "register", "return", "short", "signed",
          "sizeof", "static", "struct", "switch", "typedef", "union",
          "unsigned", "void", "volatile", "while"},
    "CPP": {"auto", "break", "case", "catch", "class", "const", "constexpr",
            "continue", "default", "delete", "do", "else", "enum", "explicit",
            "extern", "false", "float", "for", "friend", "if", "inline",
            "int", "long", "namespace", "new", "nullptr", "operator",
            "private", "protected", "public", "return", "short", "signed",
            "sizeof", "static", "struct", "switch", "template", "this",
            "throw", "true", "try", "typedef", "typename", "union",
            "unsigned", "using", "virtual", "void", "volatile", "while"},
    "RUST": {"as", "async", "await", "break", "const", "continue", "crate",
             "dyn", "else", "enum", "extern", "false", "fn", "for", "if",
             "impl", "in", "let", "loop", "match", "mod", "move", "mut",
             "pub", "ref", "return", "self", "static", "struct", "super",
             "trait", "true", "type", "unsafe", "use", "where", "while"},
    "JAVASCRIPT": {"async", "await", "break", "case", "catch", "class",
                   "const", "continue", "debugger", "default", "delete",
                   "do", "else", "export", "extends", "finally", "for",
                   "function", "if", "import", "in", "instanceof", "let",
                   "new", "return", "super", "switch", "this", "throw",
                   "try", "typeof", "var", "void", "while", "with", "yield",
                   "true", "false", "null", "undefined"},
    "CSS": {"color", "background", "margin", "padding", "border", "width",
            "height", "display", "font", "font-size", "font-family",
            "position", "top", "left", "right", "bottom", "flex", "grid"},
    "HTML": {"html", "head", "body", "div", "span", "p", "a", "img", "ul",
             "ol", "li", "table", "tr", "td", "th", "form", "input",
             "button", "script", "style", "title", "meta", "link"},
    "XML": {"xml", "version", "encoding"},
    "JSON": set(),
    "MARKDOWN": set(),
}

_COMMENT_TOKENS = {"ABASIC": "'", "BASIC": "'", "PYTHON": "#", "SQL": "--",
                   "C": "//", "CPP": "//", "RUST": "//",
                   "JAVASCRIPT": "//", "CSS": "/*", "NONE": "'"}

_BRACKETS = {"(": ")", "[": "]", "{": "}"}
_CLOSERS = {")": "(", "]": "[", "}": "{"}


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
        self.text = None
        self.gutter = None
        self.x = self.y = self.w = self.h = 0
        self.anchor = ()
        self.extra = {}


def build(manager, name, container, x, y, w, h):
    tk = manager.tk
    theme = THEMES["LIGHT"]
    frame = tk.Frame(container, bd=0, highlightthickness=0)
    gutter = tk.Canvas(frame, width=manager.S(38),
                       bg=theme["gutter_bg"], highlightthickness=0)
    text = tk.Text(frame, wrap="none", undo=True, bg=theme["bg"],
                   fg=theme["fg"], insertbackground=theme["fg"])
    from tkinter import ttk
    bar = ttk.Scrollbar(frame, orient="vertical", command=text.yview)
    text.config(yscrollcommand=_scroll_hook(manager, name, bar.set))
    gutter.pack(side="left", fill="y")
    bar.pack(side="right", fill="y")
    text.pack(side="left", fill="both", expand=True)
    control = _ControlShim(name, frame)
    control.text = text
    control.gutter = gutter
    control.extra = {"theme": "LIGHT", "language": "NONE",
                     "linenumbers": True, "modified": False,
                     "autoindent": True, "autopair": True,
                     "bracketmatch": True, "tabwidth": 4}
    _configure_tags(manager, control, theme)
    _bind_editor_events(manager, control)

    text.bind("<KeyRelease>", lambda _e: _on_modified(manager, control),
              add="+")
    text.bind("<ButtonRelease-1>",
              lambda _e: _on_cursor_move(manager, control), add="+")
    text.bind("<Configure>", lambda _e: manager.root.after_idle(
        lambda: redraw_gutter(manager, control)), add="+")
    return control


def _scroll_hook(manager, name, original):
    def hook(first, last):
        original(first, last)
        manager.fire(name, "SCROLL", value=float(first))
    return hook


def _configure_tags(manager, control, theme):
    control.extra["gutter_fg"] = theme["gutter_fg"]
    control.text.config(bg=theme["bg"], fg=theme["fg"],
                        insertbackground=theme["fg"])
    control.gutter.config(bg=theme["gutter_bg"])
    for tag, key in (("keyword", "keyword"), ("string", "string"),
                     ("comment", "comment"), ("number", "number"),
                     ("builtin", "builtin")):
        control.text.tag_configure(tag, foreground=theme[key])
    control.text.tag_configure("matchbracket", background=theme["match"])


def _bind_editor_events(manager, control):
    text = control.text
    name = control.name
    text.bind("<Return>", lambda e: _on_return(manager, control, e), add="+")
    text.bind("<Key>", lambda e: _on_auto_pair(manager, control, e), add="+")
    text.bind("<KeyRelease>", lambda _e: _on_cursor_move(manager, control),
              add="+")
    text.bind("<<Selection>>", lambda _e: manager.fire(
        name, "SELECTIONCHANGE"), add="+")
    text.bind("<FocusIn>", lambda _e: manager.fire(name, "GOTFOCUS"),
              add="+")
    text.bind("<FocusOut>", lambda _e: manager.fire(name, "LOSTFOCUS"),
              add="+")
    text.bind("<KeyPress>", lambda e: manager.fire(
        name, "KEYDOWN", key=e.keysym), add="+")
    text.bind("<KeyRelease>", lambda e: manager.fire(
        name, "KEYUP", key=e.keysym), add="+")
    text.bind_all("<Control-s>", lambda _e: manager.fire(name, "SAVE"),
                  add="+")


def _on_return(manager, control, _event):
    if not control.extra.get("autoindent"):
        return None
    text = control.text
    line = text.get("insert linestart", "insert")
    indent = line[:len(line) - len(line.lstrip())]
    text.insert("insert", "\n" + indent)
    text.see("insert")
    return "break"


def _on_auto_pair(manager, control, event):
    if not control.extra.get("autopair"):
        return None
    closer = _BRACKETS.get(event.char)
    text = control.text
    if closer:
        text.insert("insert", event.char + closer)
        text.mark_set("insert", "insert-1c")
        return "break"
    if event.char in _CLOSERS and text.get("insert") == event.char:
        text.mark_set("insert", "insert+1c")
        return "break"
    return None


def _on_cursor_move(manager, control):
    manager.fire(control.name, "CURSORCHANGE")
    _match_bracket(manager, control)


def _match_bracket(manager, control):
    text = control.text
    text.tag_remove("matchbracket", "1.0", "end")
    if not control.extra.get("bracketmatch"):
        return
    index = text.index("insert")
    before = text.get(f"{index}-1c")
    pairs = {"(": ")", "[": "]", "{": "}", ")": "(", "]": "[", "}": "{"}
    if before not in pairs:
        return
    forward = before in _BRACKETS
    if forward:
        opener, closer = before, pairs[before]
        current = index
        step = "+1c"
    else:
        opener, closer = pairs[before], before
        back_two = f"{index}-2c"
        if text.compare(back_two, "<", "1.0"):
            return
        current = back_two
        step = "-1c"
    depth = 0
    for _ in range(10000):
        if text.compare(current, ">=", "end") or \
                text.compare(current, "<", "1.0"):
            break
        char = text.get(current)
        if char == opener:
            depth += 1
        elif char == closer:
            if depth == 0:
                text.tag_add("matchbracket", current)
                text.tag_add("matchbracket", f"{index}-1c")
                return
            depth -= 1
        current = f"{current}{step}"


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


def after_text_change(manager, control):
    control.extra["modified"] = True
    redraw_gutter(manager, control)
    highlight(manager, control)


def redraw_gutter(manager, control):
    if not control.extra.get("linenumbers", True):
        return
    gutter = control.gutter
    text = control.text
    gutter.delete("all")
    lines = int(text.index("end-1c").split(".")[0])
    for i in range(1, lines + 1):
        dline = text.dlineinfo(f"{i}.0")
        if dline is None:
            continue
        y = dline[1]
        gutter.create_text(manager.S(30), y + manager.S(2), anchor="ne",
                           text=str(i - 1), fill=control.extra["gutter_fg"],
                           font=text.cget("font"))


def configure_theme(manager, control, theme):
    _configure_tags(manager, control, theme)
    redraw_gutter(manager, control)


def highlight(manager, control):
    language = control.extra.get("language", "NONE")
    text = control.text
    for tag in ("keyword", "string", "comment", "number", "builtin"):
        text.tag_remove(tag, "1.0", "end")
    keywords = KEYWORD_SETS.get(language, set())
    comment_token = _COMMENT_TOKENS.get(language)
    content = text.get("1.0", "end-1c")
    if not content:
        return
    for lineno, line in enumerate(content.split("\n"), start=1):
        if comment_token and language not in ("CSS",):
            position = line.find(comment_token)
            if position != -1:
                text.tag_add("comment", f"{lineno}.{position}",
                             f"{lineno}.{len(line)}")
        for match in re.finditer(r'"[^"]*"|\'[^\']*\'', line):
            start_char = line[match.start()]
            if comment_token and start_char == comment_token and \
                    language in ("ABASIC", "BASIC"):
                continue  # already tagged as comment
            text.tag_add("string", f"{lineno}.{match.start()}",
                         f"{lineno}.{match.end()}")
        if language in ("JSON", "JAVASCRIPT", "PYTHON"):
            for match in re.finditer(r"\b\d+(\.\d+)?\b", line):
                text.tag_add("number", f"{lineno}.{match.start()}",
                             f"{lineno}.{match.end()}")
        for match in re.finditer(r"[A-Za-z_][A-Za-z0-9_]*", line):
            word = match.group(0)
            if word in keywords or word.upper() in keywords:
                text.tag_add("keyword", f"{lineno}.{match.start()}",
                             f"{lineno}.{match.end()}")


def _search_pattern(needle, case_sensitive, whole_word, use_regex):
    if use_regex:
        pattern = needle
    else:
        pattern = re.escape(needle)
    if whole_word:
        pattern = r"\b" + pattern + r"\b"
    flags = 0 if case_sensitive else re.IGNORECASE
    return re.compile(pattern, flags)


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
                                     f"unknown language mode {language}",
                                     line)
        control.extra["language"] = language
        highlight(manager, control)
    elif cmd == "SETTHEME" and rest:
        theme_name = str(rest[0]).upper()
        if theme_name not in THEMES:
            raise RuntimeAbasicError("ValueException",
                                     f"unknown theme {theme_name}", line)
        control.extra["theme"] = theme_name
        configure_theme(manager, control, THEMES[theme_name])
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
    elif cmd == "SETAUTOPAIR" and rest:
        control.extra["autopair"] = bool(rest[0])
    elif cmd == "SETBRACKETMATCH" and rest:
        control.extra["bracketmatch"] = bool(rest[0])
        if not rest[0]:
            text.tag_remove("matchbracket", "1.0", "end")
    elif cmd == "SETTABS" and rest:
        control.extra["tabwidth"] = int(rest[0])
        text.config(tabs=manager.S(int(rest[0])))
    elif cmd == "SETWHITESPACE" and rest:
        control.extra["whitespace"] = bool(rest[0])
    elif cmd == "SETREADONLY" and rest:
        text.config(state="disabled" if rest[0] else "normal")
    elif cmd == "SETCURSOR" and len(rest) == 2:
        text.mark_set("insert", f"{int(rest[0]) + 1}.{int(rest[1])}")
        text.see("insert")
        _match_bracket(manager, control)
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
        _find(manager, control, rest)
    elif cmd == "REPLACE" and len(rest) >= 2:
        _replace_first(manager, control, rest)
    elif cmd == "REPLACEALL" and len(rest) >= 2:
        _replace_all(manager, control, rest)
    elif cmd in ("FOLD", "UNFOLD", "FOLDALL", "UNFOLDALL", "SETMINIMAP",
                 "SETFOLDING"):
        pass  # accepted; folding/minimap rendering is backend-specific
    else:
        raise RuntimeAbasicError("GuiException",
                                 f"unknown CODE command {cmd}", line)
    return True


def _find(manager, control, rest):
    text = control.text
    needle = str(rest[0])
    case_sensitive = len(rest) > 1 and bool(rest[1])
    whole_word = len(rest) > 2 and bool(rest[2])
    use_regex = len(rest) > 3 and bool(rest[3])
    text.tag_remove("sel", "1.0", "end")
    try:
        pattern = _search_pattern(needle, case_sensitive, whole_word,
                                  use_regex)
    except re.error as exc:
        raise RuntimeAbasicError("ValueException",
                                 f"CODE.FIND: {exc}", None) from None
    content = text.get("1.0", "end-1c")
    start_from = text.index("insert")
    offset = int(start_from.split(".")[0]) - 1, int(start_from.split(".")[1])
    flat_offset = sum(len(part) + 1
                      for part in content.split("\n")[:offset[0]]) + offset[1]
    match = pattern.search(content, flat_offset) or \
        pattern.search(content, 0)
    if match:
        start = _flat_to_index(content, match.start())
        end = _flat_to_index(content, match.end())
        text.tag_add("sel", start, end)
        text.mark_set("insert", end)
        text.see(start)


def _flat_to_index(content, offset):
    line = content.count("\n", 0, offset)
    column = offset - (content.rfind("\n", 0, offset) + 1)
    return f"{line + 1}.{column}"


def _replace_first(manager, control, rest):
    text = control.text
    needle, replacement = str(rest[0]), str(rest[1])
    case_sensitive = len(rest) > 2 and bool(rest[2])
    use_regex = len(rest) > 3 and bool(rest[3])
    try:
        pattern = _search_pattern(needle, case_sensitive, False, use_regex)
    except re.error as exc:
        raise RuntimeAbasicError("ValueException",
                                 f"CODE.REPLACE: {exc}", None) from None
    content = text.get("1.0", "end-1c")
    match = pattern.search(content)
    if not match:
        return
    start = _flat_to_index(content, match.start())
    end = _flat_to_index(content, match.end())
    text.delete(start, end)
    text.insert(start, match.expand(replacement))
    after_text_change(manager, control)


def _replace_all(manager, control, rest):
    text = control.text
    needle, replacement = str(rest[0]), str(rest[1])
    case_sensitive = len(rest) > 2 and bool(rest[2])
    use_regex = len(rest) > 3 and bool(rest[3])
    try:
        pattern = _search_pattern(needle, case_sensitive, False, use_regex)
    except re.error as exc:
        raise RuntimeAbasicError("ValueException",
                                 f"CODE.REPLACEALL: {exc}", None) from None
    content = text.get("1.0", "end-1c")
    updated, count = pattern.subn(replacement, content)
    if count:
        text.delete("1.0", "end")
        text.insert("1.0", updated)
    after_text_change(manager, control)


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
