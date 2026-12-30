"""Headless tests for the editor's help system (examples/editor.bas).

The help pages and the search builder are pure ABasic functions, so
they can be exercised without a display: the help-system section of
editor.bas is extracted and compiled into a scratch harness program.
"""

import os
import subprocess
import sys

from abasic.parser import parse

from abasic import CompileError, Interpreter

EDITOR_PATH = os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "examples", "editor.bas")
EDITOR1_PATH = os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "examples", "editor1.bas")


def build_help_harness(tmp_path, body, path=EDITOR_PATH):
    source = open(path, "r", encoding="utf-8").read()
    start = source.index("DEFDICT helpPages")
    end = source.index("SUB showHelp")
    harness = source[start:end] + body
    test_path = tmp_path / "helptest.bas"
    test_path.write_text(harness, encoding="utf-8")
    program = parse(harness)
    interp = Interpreter(program, script_path=str(test_path),
                         program_args=[str(test_path)])
    import io
    out = io.StringIO()
    interp.out = out
    interp.run()
    return out.getvalue()


def test_editor_compiles_with_the_search_help_feature(tmp_path):
    source = open(EDITOR_PATH, "r", encoding="utf-8").read()
    program = parse(source)
    assert program is not None


def test_help_search_finds_a_section_heading(tmp_path):
    out = build_help_harness(tmp_path, """
DEFSTR res
res = buildSearchResults("READDICT")
IF INSTR(res, "help://jsoncsv") >= 0 AND INSTR(res, "CSV.READDICT") >= 0 THEN
    PRINT "PASS"
ELSE
    PRINT "FAIL: " + res
ENDIF
""")
    assert "PASS" in out


def test_help_search_full_text_fallback_and_page_titles(tmp_path):
    out = build_help_harness(tmp_path, """
DEFSTR res
res = buildSearchResults("input")
IF INSTR(res, "help://console") >= 0 AND INSTR(res, "Console input and output") >= 0 THEN
    PRINT "PASS"
ELSE
    PRINT "FAIL: " + res
ENDIF
""")
    assert "PASS" in out


def test_help_search_without_a_match_reports_it(tmp_path):
    out = build_help_harness(tmp_path, """
DEFSTR res
res = buildSearchResults("xyzzy-nothing")
IF INSTR(res, "No topics match") >= 0 THEN
    PRINT "PASS"
ELSE
    PRINT "FAIL: " + res
ENDIF
""")
    assert "PASS" in out


def test_help_search_escapes_html_in_the_term(tmp_path):
    out = build_help_harness(tmp_path, """
DEFSTR res
res = buildSearchResults("<b>evil & stuff</b>")
IF INSTR(res, "&lt;b&gt;evil") >= 0 THEN
    PRINT "PASS"
ELSE
    PRINT "FAIL: " + res
ENDIF
""")
    assert "PASS" in out


def test_help_pages_include_the_console_page(tmp_path):
    out = build_help_harness(tmp_path, """
buildHelp()
IF helpPages.CONTAINS("console") THEN
    PRINT "PASS"
ELSE
    PRINT "FAIL"
ENDIF
""")
    assert "PASS" in out


def test_editor1_ships_the_same_help_system(tmp_path):
    out = build_help_harness(tmp_path, """
DEFSTR res
res = buildSearchResults("READDICT")
IF INSTR(res, "help://jsoncsv") >= 0 THEN
    PRINT "PASS"
ELSE
    PRINT "FAIL: " + res
ENDIF
""", path=EDITOR1_PATH)
    assert "PASS" in out


def test_editor_and_editor1_help_sections_do_not_drift():
    def section(path):
        source = open(path, "r", encoding="utf-8").read()
        start = source.index("DEFDICT helpPages")
        end = source.index("SUB showHelp")
        return source[start:end]
    assert section(EDITOR_PATH) == section(EDITOR1_PATH)


def test_help_window_has_a_visible_search_bar():
    source = open(EDITOR_PATH, "r", encoding="utf-8").read()
    assert 'WCONTROL wEditbox 180 6 200 22 "helpSearchBox" "helpSearchBar"' \
        in source
    assert 'SETTEXT "helpSearchGo", "Search"' in source
    assert 'SETTEXT "helpBack", "Back"' in source
    assert 'SETTEXT "helpHome", "Home"' in source
    source1 = open(EDITOR1_PATH, "r", encoding="utf-8").read()
    assert "helpSearchBox" in source1
