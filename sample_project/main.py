"""Sample Python project for testing the analyzer."""


def add(a: int, b: int) -> int:
    """Add two numbers."""
    return a + b


def divide(a: float, b: float) -> float:
    """Divide a by b."""
    return a / b  # Potential ZeroDivisionError


def complex_function(x, y, z):
    """A function with moderate complexity for testing."""
    result = 0
    if x > 0:
        if y > 0:
            result = x + y
        elif y < -10:
            result = x - y
        else:
            result = x * 2
    elif x < 0:
        if z:
            result = z
        else:
            result = -1
    else:
        for i in range(10):
            if i % 2 == 0:
                result += i
            else:
                result -= i
    return result


class Calculator:
    """A simple calculator class."""

    def __init__(self):
        self.history = []

    def calculate(self, operation: str, a: float, b: float) -> float:
        if operation == "add":
            result = a + b
        elif operation == "subtract":
            result = a - b
        elif operation == "multiply":
            result = a * b
        elif operation == "divide":
            if b == 0:
                raise ValueError("Cannot divide by zero")
            result = a / b
        else:
            raise ValueError(f"Unknown operation: {operation}")

        self.history.append((operation, a, b, result))
        return result

    def get_history(self):
        return self.history


import subprocess
import os


def unsafe_function(user_input):
    """Function with security issues for Bandit to catch."""
    # Security issue: shell injection
    os.system("echo " + user_input)  # noqa: S605

    # Security issue: subprocess with shell=True
    subprocess.call(user_input, shell=True)  # noqa: S602

    # Security issue: eval
    result = eval(user_input)  # noqa: S307
    return result


def poorly_typed_function(data):
    """Function with type issues for mypy."""
    x = data + 1
    y: str = 42  # type: ignore  # Type error
    return x, y
