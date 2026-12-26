"""End-to-end test of examples/calculator.bas chained operations."""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests.test_gui import build  # noqa: E402

SOURCE = open(os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "examples", "calculator.bas")).read()


def click(interp, name):
    interp.gui.fire(name, "CLICK")


def display(interp):
    return interp.gui._fn_gettext(["txtDisplay"], None)


def test_first_calculation(tmp_path, monkeypatch):
    interp = build(SOURCE, tmp_path, monkeypatch)
    for name in ("btn1", "btnPlus", "btn2", "btnEq"):
        click(interp, name)
    assert display(interp) == "3"


def test_operate_on_the_result(tmp_path, monkeypatch):
    interp = build(SOURCE, tmp_path, monkeypatch)
    for name in ("btn1", "btnPlus", "btn2", "btnEq"):
        click(interp, name)
    assert display(interp) == "3"
    for name in ("btnPlus", "btn3", "btnEq"):
        click(interp, name)
    assert display(interp) == "6"


def test_chain_after_result(tmp_path, monkeypatch):
    interp = build(SOURCE, tmp_path, monkeypatch)
    for name in ("btn1", "btnPlus", "btn2", "btnEq", "btnMul", "btn4",
                 "btnEq"):
        click(interp, name)
    assert display(interp) == "12"


def test_fresh_calculation_after_result(tmp_path, monkeypatch):
    interp = build(SOURCE, tmp_path, monkeypatch)
    for name in ("btn1", "btnPlus", "btn2", "btnEq"):
        click(interp, name)
    for name in ("btn5", "btnPlus", "btn6", "btnEq"):
        click(interp, name)
    assert display(interp) == "11"


def test_clear_resets_result(tmp_path, monkeypatch):
    interp = build(SOURCE, tmp_path, monkeypatch)
    for name in ("btn1", "btnPlus", "btn2", "btnEq", "btnC"):
        click(interp, name)
    assert display(interp) == ""
    for name in ("btn7", "btnMul", "btn6", "btnEq"):
        click(interp, name)
    assert display(interp) == "42"


def test_window_background_is_light(tmp_path, monkeypatch):
    interp = build(SOURCE, tmp_path, monkeypatch)
    frame = interp.gui.windows["mainWindow"].widget
    colour = frame.GetBackgroundColour()
    assert min(colour.Red(), colour.Green(), colour.Blue()) >= 230
