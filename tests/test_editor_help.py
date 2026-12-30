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


def build_help_harness(tmp_path, body):
    source = open(EDITOR_PATH, "r", encoding="utf-8").read()
    start = source.index("DEFDICT helpPages")
    end = source.index("SUB showHelp")
    harness = source[start:end] + body
    path = tmp_path / "helptest.bas"
    path.write_text(harness, encoding="utf-8")
    program = parse(harness)
    interp = Interpreter(program, script_path=str(path),
                         program_args=[str(path)])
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
