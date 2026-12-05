"""Tests for the sample project."""

from main import add, divide, Calculator


def test_add():
    assert add(2, 3) == 5
    assert add(-1, 1) == 0


def test_divide():
    assert divide(10, 2) == 5.0


def test_calculator():
    calc = Calculator()
    assert calc.calculate("add", 1, 2) == 3
    assert len(calc.get_history()) == 1
