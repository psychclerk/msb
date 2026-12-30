"""The wCodeEditor's ABasic highlighting must mirror the real API.

The keyword/builtin lists in abasic/gui/codeeditor.py are checked
against the live implementation (lexer keywords, built-in names, the
stdlib module registry and the GUI command sets) so the editor can
never silently drift away from what actually runs.
"""

from abasic.builtins import BUILTIN_NAMES
from abasic.lexer import KEYWORDS
from abasic.compiler import create_module_names
from abasic.gui import codeeditor


def test_keywords_mirror_the_lexer():
    assert codeeditor.ABASIC_KEYWORDS == set(KEYWORDS)


def test_every_builtin_function_is_highlighted():
    assert set(BUILTIN_NAMES) <= codeeditor.ABASIC_WORDS


def test_every_stdlib_module_is_highlighted():
    modules = create_module_names() | {"FILEDIALOG", "COLORDIALOG",
                                       "FONTDIALOG"}
    assert modules <= set(codeeditor.ABASIC_MODULES)


def test_gui_command_sets_are_highlighted():
    from abasic.interpreter import (GUI_CONTROL_COMMANDS,
                                    GUI_MENU_COMMANDS, GUI_WINDOW_COMMANDS)
    assert set(GUI_WINDOW_COMMANDS) <= codeeditor.ABASIC_WORDS
    assert set(GUI_CONTROL_COMMANDS) <= codeeditor.ABASIC_WORDS
    assert set(GUI_MENU_COMMANDS) <= codeeditor.ABASIC_WORDS


def test_module_member_lists_cover_the_implemented_api():
    members = codeeditor.ABASIC_MEMBERS
    for api in ("STRING.REPEAT", "STRING.TONUMBER", "JSON.STRINGIFY",
                "DB.EXEC", "DB.MIGRATE", "TASK.AWAIT", "JOBS.SPAWN",
                "REGEX.FINDALL", "URL.PARSE", "PASSWORD.STRENGTH",
                "ZIP.EXTRACT", "CONFIG.SET", "PROCESS.OUTPUT",
                "CLIPBOARD.SETTEXT", "TIMER.MILLIS", "ENV.SETVAR",
                "DIR.CURRENT", "CSV.READDICT", "LOG.SETLEVEL",
                "PRINT.PDFSAVE", "HTTP.STREAM", "WSOCKET.ON"):
        module, member = api.split(".")
        assert member in members, api


def test_value_object_methods_are_highlighted_as_members():
    for method in ("ADD", "READLINE", "WRITELINE", "QUERY", "EXECUTE",
                   "CLOSE", "EOF", "COUNT", "CONTAINS", "KEYS"):
        assert method in codeeditor.ABASIC_MEMBERS


def test_console_statements_are_highlighted():
    assert {"CLS", "COLOR", "BEEP", "SOUND"} <= codeeditor.ABASIC_WORDS
