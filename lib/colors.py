"""Terminal colors: ANSI codes, only when the output is a terminal and NO_COLOR is not set.

Screens are laid out in plain text first; colors are added afterwards, so they never change widths.
Use visible_len and pad on a line that may carry colors.
"""

import os
import re
import sys

ANSI = re.compile(r"\x1b\[[0-9;]*m")
CODES = {"green": "32", "yellow": "33", "red": "31", "blue": "34"}
STATUS_COLORS = {"Pass": "green", "Warning": "yellow", "Fail": "red"}


def enabled() -> bool:
    return sys.stdout.isatty() and "NO_COLOR" not in os.environ


def paint(text: str, color: str) -> str:
    return f"\x1b[{CODES[color]}m{text}\x1b[0m" if text and enabled() else text


def paint_from(line: str, start: int, color: str) -> str:
    """The line with everything from `start` on painted."""
    return line[:start] + paint(line[start:], color)


def paint_status(status: str) -> str:
    """A step status with its result painted: Pass green, Warning yellow, Fail and 'Failed: ...' red."""
    if status.startswith("Failed"):
        return paint(status, "red")
    return re.sub(r"\b(Pass|Warning|Fail)\b", lambda m: paint(m.group(1), STATUS_COLORS[m.group(1)]), status)


def visible_len(text: str) -> int:
    return len(ANSI.sub("", text))


def pad(text: str, width: int) -> str:
    """ljust that does not count color codes."""
    return text + " " * max(0, width - visible_len(text))
