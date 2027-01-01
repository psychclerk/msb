"""wCodeEditor: a code editor control with line numbers, syntax
highlighting, bracket matching, auto-pairing, auto-indent and editing
helpers, built on wx.stc.StyledTextCtrl (Scintilla).

The ABasic API (CODE.*) stays independent of the underlying editing
widget; Scintilla ships inside wxPython, so the spec's requirement for a
mature editing engine is met without extra dependencies.
"""

from __future__ import annotations

import re

from ..errors import RuntimeAbasicError
from ..values import AbasicList
from ..builtins import BUILTIN_NAMES
from ..interpreter import (DRAWING_COMMANDS, GUI_CONTROL_COMMANDS,
                           GUI_DIALOG_MODULES, GUI_FUNCTIONS,
                           GUI_MENU_COMMANDS, GUI_MODULE_PREFIXES,
                           GUI_WINDOW_COMMANDS)

LANGUAGES = {"NONE", "BASIC", "ABASIC", "PYTHON", "JSON", "XML", "HTML",
             "CSS", "JAVASCRIPT", "SQL", "C", "CPP", "RUST", "MARKDOWN"}

THEMES = {
    "LIGHT": {"bg": "#FFFFFF", "fg": "#202020", "gutter_bg": "#F0F0F0",
              "gutter_fg": "#808080", "keyword": "#0000C0",
              "string": "#008000", "comment": "#808080", "number": "#B00080",
              "builtin": "#7030A0", "match": "#FFEE88",
              "caretline": "#F2F4F7"},
    "DARK": {"bg": "#1E1E1E", "fg": "#D4D4D4", "gutter_bg": "#252526",
             "gutter_fg": "#858585", "keyword": "#569CD6",
             "string": "#6A9955", "comment": "#6A9955", "number": "#B5CEA8",
             "builtin": "#C586C0", "match": "#5A5A30",
             "caretline": "#2A2D2E"},
}

ABASIC_KEYWORDS = {"DEFINT", "DEFNUM", "DEFSTR", "DEFBOOL", "DEFLIST",
                   "DEFDICT", "DEFBYTES", "DEFFILE", "DEFDB", "DEFDATE",
                   "DEFTIME", "DEFDATETIME", "DEFOBJ", "CONST", "IMPORT",
                   "IF", "THEN", "ELSEIF", "ELSE", "ENDIF", "FOR", "TO",
                   "STEP", "NEXT", "WHILE", "ENDWHILE", "DO", "UNTIL",
                   "EXIT", "CONTINUE", "FUNCTION", "ENDFUNCTION", "SUB",
                   "ENDSUB", "SUBID", "SUBAPP", "ON", "TRY", "CATCH",
                   "FINALLY", "ENDTRY", "RETURN", "PRINT", "OPENFILE",
                   "CLOSEFILE", "WRITEFILE", "WIN", "WCONTROL", "AND",
                   "OR", "NOT", "MOD", "TRUE", "FALSE", "NULL", "AS",
                   "END", "WAIT", "MESSAGEBOX", "CLASS", "ENDCLASS",
                   "EXTENDS", "MODULE", "ENDMODULE", "ME", "NEW"}

# The ABasic API surface as implemented by this package, mirrored from
# the live dispatchers (abasic/builtins.py, abasic/stdlib.py,
# abasic/interpreter.py) so the editor highlights what actually runs.

# Global built-in functions plus the constants PI/E.
ABASIC_GLOBALS = set(BUILTIN_NAMES) | {"PI", "E"}

# Console statements usable as bare words.
ABASIC_CONSOLE = {"CLS", "COLOR", "BEEP", "SOUND", "LOCATE", "SLEEP"}

# Special objects whose members are API.
ABASIC_SPECIAL = {"EVENT", "ERR", "MOUSE", "APP", "ERR"}

# Module name -> implemented functions and properties.
ABASIC_MODULES = {
    "ENV": {"GETVAR", "SETVAR", "OS", "ARCH", "APPDIR", "EXEDIR",
            "HOME", "TEMP", "USER", "CWD"},
    "ARGS": {"GET", "COUNT", "SCRIPT"},
    "KWARGS": {"GET", "COUNT"},
    "FILE": {"READ", "WRITE", "READBYTES", "WRITEBYTES", "EXISTS",
             "SIZE", "NAME", "EXTENSION", "COPY", "MOVE", "DELETE",
             "LINES"},
    "DIR": {"CREATE", "CURRENT", "DELETE", "EXISTS", "LIST", "CHANGE"},
    "DATE": {"MAKE", "PARSE", "NOW", "TODAY"},
    "TIME": {"MAKE", "FORMAT", "NOW"},
    "TIMER": {"MILLIS", "SECONDS", "RESET", "SLEEP", "SETINTERVAL",
              "START", "STOP"},
    "MATH": {"POW", "HYPOT", "ATAN2", "RANDOM", "PI", "E"},
    "STRING": {"LEN", "LEFT", "RIGHT", "MID", "UPPER", "LOWER", "TRIM",
               "REPLACE", "SPLIT", "JOIN", "INSTR", "CHAR", "FROMNUMBER",
               "TONUMBER", "REPEAT", "REVERSE", "FORMAT"},
    "JSON": {"PARSE", "STRINGIFY", "TOSTRING"},
    "CSV": {"READ", "READDICT", "WRITE"},
    "URL": {"PARSE", "ENCODE", "DECODE"},
    "REGEX": {"MATCH", "FIND", "FINDALL", "REPLACE"},
    "LOG": {"SETFILE", "SETLEVEL"},
    "PROCESS": {"OUTPUT", "RUN", "START", "DONE", "READLINE", "RESULT"},
    "ZIP": {"CREATE", "ADD", "EXTRACT", "LIST"},
    "CONFIG": {"GET", "SET", "HAS", "USE", "REMOVE", "DELETE"},
    "PASSWORD": {"STRENGTH", "SCORE", "LABEL", "VALID"},
    "PRINT": {"TEXT", "PAGEBREAK", "CLEAR", "PDFSAVE", "SETUP", "DIALOG",
              "PREVIEW"},
    "DB": {"OPEN", "BEGIN", "COMMIT", "ROLLBACK", "EXEC", "EXECMANY",
           "LASTID", "MIGRATE", "EXECUTE", "QUERY", "CLOSE",
           "LASTINSERTID"},
    "TASK": {"RUN", "AWAIT", "WAIT", "DONE", "RUNNING", "RESULT", "ERROR",
             "CANCEL", "CANCELLED", "YIELD", "ON", "COUNT"},
    "JOBS": {"SPAWN", "WAIT", "DONE", "RUNNING", "RESULT", "ERROR",
             "COUNT"},
    "CLIPBOARD": {"SETTEXT", "GETTEXT", "CLEAR"},
    "HTTP": {"REQUEST", "GET", "POST", "PUT", "PATCH", "DELETE",
             "DOWNLOAD", "STREAM"},
    "WSOCKET": {"OPEN", "SEND", "RECV", "OPENED", "CLOSE", "ON", "COUNT"},
    "FILEDIALOG": {"OPEN", "SAVE"},
    "COLORDIALOG": {"OPEN", "CHOOSE"},
    "FONTDIALOG": {"OPEN", "CHOOSE"},
}

# Methods available on value objects (lists, dicts, file handles,
# databases).
ABASIC_VALUE_METHODS = {"ADD", "INSERT", "REMOVE", "CLEAR", "INDEX",
                        "COUNT", "CONTAINS", "KEYS", "VALUES", "READ",
                        "READLINE", "WRITE", "WRITELINE", "EOF", "SIZE",
                        "PATH", "EXECUTE", "QUERY", "LASTINSERTID",
                        "CLOSE"}

# Everything highlightable as a built-in word (module names included).
ABASIC_MODULE_NAMES = set(ABASIC_MODULES) | set(GUI_MODULE_PREFIXES)
ABASIC_WORDS = (ABASIC_GLOBALS | ABASIC_CONSOLE | ABASIC_SPECIAL
                | ABASIC_MODULE_NAMES | set(GUI_DIALOG_MODULES)
                | GUI_FUNCTIONS | GUI_WINDOW_COMMANDS | GUI_CONTROL_COMMANDS
                | GUI_MENU_COMMANDS | DRAWING_COMMANDS)
ABASIC_MEMBERS = ABASIC_VALUE_METHODS.union(
    *(set(members) for members in ABASIC_MODULES.values()))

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
            "RIGHT", "INNER", "OUTER", "ON", "GROUP", "BY", "ORDER",
            "HAVING", "LIMIT", "AND", "OR", "NOT", "NULL", "PRIMARY", "KEY",
            "FOREIGN", "INDEX", "AS", "DISTINCT", "COUNT", "SUM", "AVG",
            "MIN", "MAX"},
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

_STYLE_IDS = {"keyword": 10, "string": 11, "comment": 12, "number": 13,
              "builtin": 14, "brace": 16}


class _ControlShim:
    """Minimal Control stand-in; backend assigns the remaining fields."""

    ctype = "wCodeEditor"
    visible = True
    enabled = True
    var = None

    def __init__(self, name, widget):
        self.name = name
        self.widget = widget
        self.text = widget      # compatibility: the editing widget itself
        self.gutter = None
        self.x = self.y = self.w = self.h = 0
        self.anchor = ()
        self.anchor_base = None
        self.anchor_margins = None
        self.dock_side = None
        self.base_geom = None
        self.base_client = None
        self.place_mode = "place"
        self.extra = {}


def build(manager, name, container, x, y, w, h):
    import wx
    import wx.stc
    editor = wx.stc.StyledTextCtrl(container)
    editor.SetMarginType(0, wx.stc.STC_MARGIN_NUMBER)
    editor.SetMarginWidth(0, _gutter_width(manager, editor))
    editor.SetMarginType(1, wx.stc.STC_MARGIN_SYMBOL)
    editor.SetMarginMask(1, wx.stc.STC_MASK_FOLDERS)
    editor.SetMarginWidth(1, 0)
    editor.SetProperty("fold", "1")
    editor.SetTabWidth(4)
    editor.SetIndentationGuides(0)
    editor.SetCaretStyle(wx.stc.STC_CARETSTYLE_BLOCK)
    editor.SetCaretPeriod(530)
    editor.SetCaretLineVisible(True)
    editor.SetCaretLineBackground(
        wx.Colour(THEMES["LIGHT"]["caretline"]))
    # on Windows the caret only shows while the control holds key focus;
    # a SetFocus issued before the window is shown (or before the frame
    # becomes active) gets lost, so re-focus after the loop is running
    # and re-assert the caret on every focus gain
    def _apply_caret():
        editor.SetFocus()
        editor.EnsureCaretVisible()

    def _initial_focus():
        wx.CallAfter(_apply_caret)
    wx.CallAfter(_initial_focus)

    control = _ControlShim(name, editor)
    control.extra = {"theme": "LIGHT", "language": "NONE",
                     "linenumbers": True, "modified": False,
                     "autoindent": True, "autopair": False,
                     "bracketmatch": True, "tabwidth": 4,
                     "whitespace": False, "fold": True, "suppress": 0,
                     "caretstyle": "BLOCK", "last_sel": (0, 0)}
    _configure_theme(manager, control, THEMES["LIGHT"])
    # single handler per event type: on this wxPython build a second
    # Bind for the same event on the same control replaces the first,
    # so fan-out handlers dispatch to every subscriber explicitly
    def _on_stc_modified(event):
        _on_modified(manager, control)(event)

    def _on_stc_update_ui(event):
        _on_update_ui(manager, control)

    def _on_stc_set_focus(event):
        _apply_caret()
        manager.fire(name, "GOTFOCUS")
        event.Skip()

    def _on_stc_kill_focus(event):
        manager.fire(name, "LOSTFOCUS")
        event.Skip()

    editor.Bind(wx.stc.EVT_STC_MODIFIED, _on_stc_modified)
    editor.Bind(wx.stc.EVT_STC_UPDATEUI, _on_stc_update_ui)
    editor.Bind(wx.EVT_SET_FOCUS, _on_stc_set_focus)
    editor.Bind(wx.EVT_KILL_FOCUS, _on_stc_kill_focus)
    editor.Bind(wx.stc.EVT_STC_CHANGE, lambda _e: _fire_change(manager,
                                                               control))
    editor.Bind(wx.stc.EVT_STC_CHARADDED, _on_char_added(manager, control))
    editor.Bind(wx.EVT_KEY_DOWN, _on_key_down(manager, control))
    editor.Bind(wx.EVT_KEY_UP, lambda e: (
        manager.fire(name, "KEYUP",
                     key=backend_key_name(e.GetKeyCode())), e.Skip()))
    editor.Bind(wx.stc.EVT_STC_MARGINCLICK, _on_margin_click(manager, control))
    return control


def _on_margin_click(manager, control):
    """Clicking the line-number gutter selects the whole line (standard
    editor behaviour); shift+click extends the selection by lines."""
    def handler(event):
        if event.GetMargin() != 0:
            event.Skip()
            return
        editor = control.widget
        line = editor.LineFromPosition(event.GetPosition())
        start = editor.PositionFromLine(line)
        end = editor.GetLineEndPosition(line)
        if event.GetShift():
            cur = editor.GetCurrentPos()
            anchor_line = editor.LineFromPosition(editor.GetAnchor())
            if line >= anchor_line:
                start = min(start, cur)
            else:
                end = cur
        editor.SetSelection(start, end)
        editor.SetCurrentPos(end)
        manager.fire(control.name, "SELECTIONCHANGE")
    return handler


def backend_key_name(keycode):
    from .backend import _key_name
    return _key_name(keycode)


def _gutter_width(manager, editor):
    import wx.stc
    width = editor.TextWidth(wx.stc.STC_STYLE_LINENUMBER, "99999")
    return width + manager.S(8)


def _configure_theme(manager, control, theme):
    import wx.stc
    editor = control.widget
    control.extra["theme_colors"] = theme
    editor.StyleSetBackground(wx.stc.STC_STYLE_DEFAULT, theme["bg"])
    editor.StyleSetForeground(wx.stc.STC_STYLE_DEFAULT, theme["fg"])
    editor.StyleClearAll()
    editor.StyleSetBackground(wx.stc.STC_STYLE_LINENUMBER,
                              theme["gutter_bg"])
    editor.StyleSetForeground(wx.stc.STC_STYLE_LINENUMBER,
                              theme["gutter_fg"])
    editor.SetCaretForeground(theme["fg"])
    editor.SetCaretLineBackground(wx.Colour(theme["caretline"]))
    for key, style in _STYLE_IDS.items():
        if key == "brace":
            editor.StyleSetBackground(style, theme["match"])
        else:
            editor.StyleSetForeground(style, theme[key])
    if control.extra.get("language") == "SQL":
        highlight(manager, control)


def _style_span(editor, start, length, style_id):
    import wx.stc
    if length <= 0:
        return
    editor.StartStyling(start)
    editor.SetStyling(length, style_id)


_INDIC_MARKS = 0
_INDIC_CURRENT = 1


def _setup_indicators(editor):
    import wx.stc
    editor.IndicatorSetStyle(_INDIC_MARKS, wx.stc.STC_INDIC_FULLBOX)
    editor.IndicatorSetForeground(_INDIC_MARKS, wx.Colour(230, 180, 40, 70))
    editor.IndicatorSetUnder(_INDIC_MARKS, True)
    editor.IndicatorSetStyle(_INDIC_CURRENT, wx.stc.STC_INDIC_FULLBOX)
    editor.IndicatorSetForeground(_INDIC_CURRENT, wx.Colour(255, 150, 40, 110))
    editor.IndicatorSetUnder(_INDIC_CURRENT, True)


def _clear_marks(editor):
    for indicator in (_INDIC_MARKS, _INDIC_CURRENT):
        editor.SetIndicatorCurrent(indicator)
        editor.IndicatorClearRange(0, editor.GetLength())


def _mark_all_matches(editor, pattern, current_start):
    _clear_marks(editor)
    content = editor.GetText()
    for match in pattern.finditer(content):
        editor.SetIndicatorCurrent(
            _INDIC_CURRENT if match.start() == current_start else _INDIC_MARKS)
        editor.IndicatorFillRange(match.start(), match.end() - match.start())


def _on_modified(manager, control):
    import wx.stc

    def handler(event):
        mtype = event.GetModificationType()
        text_change = bool(
            mtype & (wx.stc.STC_MOD_INSERTTEXT | wx.stc.STC_MOD_DELETETEXT))
        if text_change:
            control.extra["modified"] = True
            _clear_marks(control.widget)
        if text_change and not control.extra.get("suppress"):
            highlight(manager, control)

    return handler


def after_text_change(manager, control):
    control.extra["modified"] = True
    highlight(manager, control)


def set_text(manager, control, text):
    control.extra["suppress"] = control.extra.get("suppress", 0) + 1
    try:
        control.widget.SetText(text)
        control.extra["modified"] = True
        highlight(manager, control)
    finally:
        control.extra["suppress"] = max(
            0, control.extra.get("suppress", 1) - 1)


def append_text(manager, control, text):
    import wx.stc
    control.extra["suppress"] = control.extra.get("suppress", 0) + 1
    try:
        editor = control.widget
        editor.AddText(text)
        highlight(manager, control)
    finally:
        control.extra["suppress"] = max(
            0, control.extra.get("suppress", 1) - 1)


def _fire_change(manager, control):
    if control.extra.get("suppress"):
        return
    manager.fire(control.name, "CHANGE", value=control.widget.GetText())


def _on_update_ui(manager, control):
    import wx.stc
    editor = control.widget
    if control.extra.get("bracketmatch"):
        _match_bracket(manager, control)
    position = editor.GetCurrentPos()
    selection = (editor.GetSelectionStart(), editor.GetSelectionEnd())
    if selection != control.extra.get("last_sel"):
        control.extra["last_sel"] = selection
        manager.fire(control.name, "SELECTIONCHANGE")
    manager.fire(control.name, "CURSORCHANGE")


def _on_char_added(manager, control):
    import wx.stc

    def handler(event):
        if control.extra.get("inserting"):
            return
        char = chr(event.GetKey())
        editor = control.widget
        if char == "\r" or char == "\n":
            if not control.extra.get("autoindent"):
                return
            position = editor.GetCurrentPos()
            line = editor.LineFromPosition(position)
            previous = editor.GetLine(line - 1)
            indent = previous[:len(previous) - len(previous.lstrip())]
            editor.AddText(indent)
        elif control.extra.get("autopair"):
            closer = _BRACKETS.get(char)
            if closer:
                editor.AddText(closer)
                editor.SetCurrentPos(editor.GetCurrentPos() - 1)
            elif char in _CLOSERS:
                position = editor.GetCurrentPos()
                if editor.GetCharAt(position) == ord(char):
                    editor.DeleteBack()
    return handler


def _editor_eol(editor):
    import wx.stc
    if editor.GetEOLMode() == wx.stc.STC_EOL_CRLF:
        return "\r\n"
    return "\n"


def _insert_indented_newline(manager, control):
    editor = control.widget
    position = editor.GetCurrentPos()
    line = editor.LineFromPosition(position)
    previous = editor.GetLine(max(line - 1, 0))
    previous = previous.rstrip("\r\n")
    indent = previous[:len(previous) - len(previous.lstrip())]
    control.extra["inserting"] = True
    try:
        editor.AddText(_editor_eol(editor) + indent)
    finally:
        control.extra["inserting"] = False


def _on_key_down(manager, control):
    import wx

    def handler(event):
        keycode = event.GetKeyCode()
        if keycode == ord("S") and event.GetModifiers() == wx.MOD_CONTROL:
            manager.fire(control.name, "SAVE")
            return  # do not skip: the editor does not insert an "s"
        manager.fire(control.name, "KEYDOWN", key=backend_key_name(keycode))
        if keycode in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER) \
                and not event.ShiftDown() and not event.ControlDown():
            # one deterministic insertion of newline + indent; the native
            # Enter is swallowed so it can never double-fire
            if control.extra.get("autoindent"):
                _insert_indented_newline(manager, control)
            else:
                control.extra["inserting"] = True
                try:
                    control.widget.AddText(_editor_eol(control.widget))
                finally:
                    control.extra["inserting"] = False
            return
        event.Skip()
    return handler


def _on_auto_pair(manager, control, event):
    if not control.extra.get("autopair"):
        return None
    closer = _BRACKETS.get(event.char)
    editor = control.widget
    if closer:
        editor.AddText(event.char + closer)
        return "break"
    if event.char in _CLOSERS and \
            editor.GetCharAt(editor.GetCurrentPos()) == ord(event.char):
        return "break"
    return None


def _on_return(manager, control, _event):
    if not control.extra.get("autoindent"):
        return None
    editor = control.widget
    line = editor.GetCurrentLine()
    previous = editor.GetLine(max(line - 1, 0))
    indent = previous[:len(previous) - len(previous.rstrip("\r\n"))]
    indent = indent[:len(indent) - len(indent.lstrip())]
    editor.AddText("\n" + indent)
    return "break"


def _match_bracket(manager, control):
    import wx.stc
    editor = control.widget
    editor.BraceHighlight(wx.stc.STC_INVALID_POSITION,
                          wx.stc.STC_INVALID_POSITION)
    if not control.extra.get("bracketmatch"):
        return
    position = editor.GetCurrentPos()
    before = position - 1
    if before < 0:
        return
    char = chr(editor.GetCharAt(before))
    pairs = {")": "(", "]": "[", "}": "{", "(": ")", "[": "]", "{": "}"}
    if char not in pairs:
        return
    match = editor.BraceMatch(before)
    if match != wx.stc.STC_INVALID_POSITION:
        editor.BraceHighlight(before, match)
        control.extra["braces"] = (before, match)
    else:
        control.extra["braces"] = None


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


def configure_theme(manager, control, theme):
    _configure_theme(manager, control, theme)


def highlight(manager, control):
    import wx.stc
    language = control.extra.get("language", "NONE")
    editor = control.widget
    editor.StartStyling(0)
    editor.SetStyling(editor.GetLength(),
                      wx.stc.STC_STYLE_DEFAULT)
    keywords = KEYWORD_SETS.get(language, set())
    comment_token = _COMMENT_TOKENS.get(language)
    content = editor.GetText()
    if not content:
        return
    offset = 0
    for line in content.split("\n"):
        if comment_token and language != "CSS":
            position = line.find(comment_token)
            if position != -1:
                _style_span(editor, offset + position, len(line) - position,
                            _STYLE_IDS["comment"])
        for match in re.finditer(r'"[^"]*"|\'[^\']*\'', line):
            start_char = line[match.start()]
            if comment_token and start_char == comment_token \
                    and language in ("ABASIC", "BASIC"):
                continue  # already tagged as comment
            _style_span(editor, offset + match.start(),
                        match.end() - match.start(), _STYLE_IDS["string"])
        if language in ("JSON", "JAVASCRIPT", "PYTHON"):
            for match in re.finditer(r"\b\d+(\.\d+)?\b", line):
                _style_span(editor, offset + match.start(),
                            match.end() - match.start(),
                            _STYLE_IDS["number"])
        for match in re.finditer(r"[A-Za-z_][A-Za-z0-9_$]*", line):
            word = match.group(0)
            upper = word.upper()
            if upper in keywords or word in keywords:
                _style_span(editor, offset + match.start(),
                            match.end() - match.start(),
                            _STYLE_IDS["keyword"])
            elif language == "ABASIC":
                dotted = match.start() > 0 and line[match.start() - 1] == "."
                if dotted:
                    if upper in ABASIC_MEMBERS:
                        _style_span(editor, offset + match.start(),
                                    match.end() - match.start(),
                                    _STYLE_IDS["builtin"])
                elif upper in ABASIC_WORDS:
                    _style_span(editor, offset + match.start(),
                                match.end() - match.start(),
                                _STYLE_IDS["builtin"])
        offset += len(line) + 1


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
    import wx.stc
    what = f"CODE.{cmd}"
    control = require_editor(manager, args, line, what)
    editor = control.widget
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
        editor.SetMarginWidth(0, _gutter_width(manager, editor)
                              if rest[0] else 0)
    elif cmd == "SETWORDWRAP" and rest:
        editor.SetWrapMode(wx.stc.STC_WRAP_WORD if rest[0]
                           else wx.stc.STC_WRAP_NONE)
    elif cmd == "SETAUTINDENT" and rest:
        control.extra["autoindent"] = bool(rest[0])
    elif cmd == "SETAUTOPAIR" and rest:
        control.extra["autopair"] = bool(rest[0])
    elif cmd == "SETBRACKETMATCH" and rest:
        control.extra["bracketmatch"] = bool(rest[0])
        if not rest[0]:
            editor.BraceHighlight(wx.stc.STC_INVALID_POSITION,
                                  wx.stc.STC_INVALID_POSITION)
    elif cmd == "SETTABS" and rest:
        control.extra["tabwidth"] = int(rest[0])
        editor.SetTabWidth(int(rest[0]))
    elif cmd == "SETWHITESPACE" and rest:
        control.extra["whitespace"] = bool(rest[0])
        editor.SetViewWhiteSpace(wx.stc.STC_WS_VISIBLEALWAYS if rest[0]
                                 else wx.stc.STC_WS_INVISIBLE)
    elif cmd == "SETREADONLY" and rest:
        editor.SetReadOnly(bool(rest[0]))
    elif cmd == "SETFONT" and rest:
        spec = str(rest[0])
        parts = [part.strip() for part in spec.split(",")]
        if parts[0]:
            editor.StyleSetFaceName(wx.stc.STC_STYLE_DEFAULT, parts[0])
        if len(parts) > 1 and parts[1]:
            editor.StyleSetSize(wx.stc.STC_STYLE_DEFAULT, int(parts[1]))
        editor.StyleClearAll()
        _configure_theme(manager, control,
                         THEMES[control.extra.get("theme", "LIGHT")])
    elif cmd == "SETMINIMAP" and rest:
        pass  # Scintilla has no minimap; accepted for API compatibility
    elif cmd == "SETFOLDING" and rest:
        control.extra["fold"] = bool(rest[0])
        editor.SetMarginWidth(1, manager.S(14) if rest[0] else 0)
    elif cmd == "SETCURSOR" and len(rest) == 2:
        position = editor.PositionFromLine(int(rest[0])) + int(rest[1])
        editor.SetSelectionStart(position)
        editor.SetCurrentPos(position)
        editor.EnsureCaretVisible()
        manager.fire(control.name, "CURSORCHANGE")
    elif cmd == "SELECT" and len(rest) == 1:
        # select the whole line
        line = int(rest[0])
        start = editor.PositionFromLine(line)
        end = editor.GetLineEndPosition(line)
        editor.SetSelection(start, end)
        editor.SetCurrentPos(end)
        editor.EnsureVisible(line)
        manager.fire(control.name, "SELECTIONCHANGE")
    elif cmd == "SELECT" and len(rest) == 4:
        start = editor.PositionFromLine(int(rest[0])) + int(rest[1])
        end = editor.PositionFromLine(int(rest[2])) + int(rest[3])
        editor.SetSelection(start, end)
        editor.SetCurrentPos(end)
        manager.fire(control.name, "SELECTIONCHANGE")
    elif cmd == "SELECTALL":
        editor.SelectAll()
        manager.fire(control.name, "SELECTIONCHANGE")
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
    elif cmd == "CLEARMARKS":
        _clear_marks(editor)
    elif cmd == "SETCARET" and rest:
        style = str(rest[0]).upper()
        if style not in ("BLOCK", "LINE"):
            raise RuntimeAbasicError(
                "ValueException",
                f"CODE.SETCARET: unknown caret style '{rest[0]}' "
                "(use BLOCK or LINE)", line)
        control.extra["caretstyle"] = style
        editor.SetCaretStyle(wx.stc.STC_CARETSTYLE_BLOCK
                             if style == "BLOCK"
                             else wx.stc.STC_CARETSTYLE_LINE)
    elif cmd == "UNDO":
        if editor.CanUndo():
            editor.Undo()
    elif cmd == "REDO":
        if editor.CanRedo():
            editor.Redo()
    elif cmd == "CUT":
        editor.Cut()
    elif cmd == "COPY":
        editor.Copy()
    elif cmd == "PASTE":
        editor.Paste()
    elif cmd == "DELETESELECTION":
        if editor.GetSelectedText():
            editor.Clear()
    elif cmd == "FIND" and len(rest) >= 1:
        _find(manager, control, rest)
    elif cmd == "REPLACE" and len(rest) >= 2:
        _replace_first(manager, control, rest)
    elif cmd == "REPLACEALL" and len(rest) >= 2:
        _replace_all(manager, control, rest)
    elif cmd == "SETSAVEPOINT":
        control.extra["modified"] = False
        editor.SetSavePoint()
    elif cmd == "FOLD" and rest:
        editor.FoldLine(editor.LineFromPosition(editor.GetCurrentPos()),
                        wx.stc.STC_FOLDACTION_CONTRACT)
    elif cmd == "UNFOLD" and rest:
        editor.FoldLine(editor.LineFromPosition(editor.GetCurrentPos()),
                        wx.stc.STC_FOLDACTION_EXPAND)
    elif cmd == "FOLDALL":
        editor.FoldAll(wx.stc.STC_FOLDACTION_CONTRACT)
    elif cmd == "UNFOLDALL":
        editor.FoldAll(wx.stc.STC_FOLDACTION_EXPAND)
    else:
        raise RuntimeAbasicError("GuiException",
                                 f"unknown CODE command {cmd}", line)
    return True


def _find(manager, control, rest):
    editor = control.widget
    needle = str(rest[0])
    case_sensitive = len(rest) > 1 and bool(rest[1])
    whole_word = len(rest) > 2 and bool(rest[2])
    use_regex = len(rest) > 3 and bool(rest[3])
    try:
        pattern = _search_pattern(needle, case_sensitive, whole_word,
                                  use_regex)
    except re.error as exc:
        raise RuntimeAbasicError("ValueException",
                                 f"CODE.FIND: {exc}", None) from None
    content = editor.GetText()
    start_offset = _flat_offset(content, editor.GetSelectionStart())
    match = pattern.search(content, start_offset) or \
        pattern.search(content, 0)
    if match:
        _setup_indicators(editor)
        _mark_all_matches(editor, pattern, match.start())
        editor.SetSelection(match.start(), match.end())
        editor.EnsureCaretVisible()
        manager.fire(control.name, "SELECTIONCHANGE")
        manager.fire(control.name, "CURSORCHANGE")
    else:
        _clear_marks(editor)


def _flat_offset(content, position):
    return position


def _replace_first(manager, control, rest):
    editor = control.widget
    needle, replacement = str(rest[0]), str(rest[1])
    case_sensitive = len(rest) > 2 and bool(rest[2])
    use_regex = len(rest) > 3 and bool(rest[3])
    try:
        pattern = _search_pattern(needle, case_sensitive, False, use_regex)
    except re.error as exc:
        raise RuntimeAbasicError("ValueException",
                                 f"CODE.REPLACE: {exc}", None) from None
    content = editor.GetText()
    match = pattern.search(content)
    if not match:
        return
    control.extra["suppress"] = control.extra.get("suppress", 0) + 1
    try:
        editor.SetTargetStart(match.start())
        editor.SetTargetEnd(match.end())
        editor.ReplaceTarget(match.expand(replacement))
        highlight(manager, control)
    finally:
        control.extra["suppress"] = max(
            0, control.extra.get("suppress", 1) - 1)


def _replace_all(manager, control, rest):
    editor = control.widget
    needle, replacement = str(rest[0]), str(rest[1])
    case_sensitive = len(rest) > 2 and bool(rest[2])
    use_regex = len(rest) > 3 and bool(rest[3])
    try:
        pattern = _search_pattern(needle, case_sensitive, False, use_regex)
    except re.error as exc:
        raise RuntimeAbasicError("ValueException",
                                 f"CODE.REPLACEALL: {exc}", None) from None
    content = editor.GetText()
    updated, count = pattern.subn(replacement, content)
    if count:
        set_text(manager, control, updated)


def _replace_lines(manager, control, index, mutator, allow_end=False):
    editor = control.widget
    if isinstance(index, float) or isinstance(index, str):
        index = int(index)
    lines = editor.GetText().split("\n") or [""]
    if not (0 <= index < len(lines) + (1 if allow_end else 0)):
        raise RuntimeAbasicError("IndexException",
                                 f"line {index} out of range")
    mutator(lines)
    set_text(manager, control, "\n".join(lines))


def function(manager, func, args, line=None):
    import wx.stc
    control = require_editor(manager, args, line, f"CODE.{func}")
    editor = control.widget
    if func == "GETLINE":
        return editor.GetCurrentLine()
    if func == "GETCOLUMN":
        return editor.GetColumn(editor.GetCurrentPos())
    if func == "GETSELECTED":
        selected = editor.GetSelectedText()
        return selected if selected else None
    if func == "LINECOUNT":
        return editor.GetLineCount()
    if func == "GETLINECONTENT" and len(args) > 1:
        index = int(args[1])
        if not (0 <= index < editor.GetLineCount()):
            raise RuntimeAbasicError("IndexException",
                                     f"line {index} out of range", line)
        return editor.GetLine(index).rstrip("\r\n")
    if func == "ISMODIFIED":
        return bool(control.extra.get("modified"))
    if func == "HASSELECTED":
        return editor.GetSelectionStart() != editor.GetSelectionEnd()
    raise RuntimeAbasicError("GuiException", f"unknown CODE function {func}",
                             line)
