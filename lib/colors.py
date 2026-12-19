"""Terminal colors: ANSI codes, only when the output is a terminal and NO_COLOR is not set.

Screens are laid out in plain text first; colors are added afterwards, so they never change widths.
Use visible_len and pad on a line that may carry colors.
"""

import os
import re
import sys

ANSI = re.compile(r"\x1b\[[0-9;]*m")
CODES = {"green": "32", "yellow": "33", "red": "31", "blue": "34", "magenta": "35", "cyan": "36", "light cyan": "96", "gray": "90", "title": "1;36", "arrow": "1;32", "step": "1;97", "key": "1;4;33"}
STATUS_COLORS = {"Pass": "green", "Warning": "yellow", "Fail": "red"}
STATE_COLORS = {"Pending": "gray", "Skipped": "gray", "Not run": "gray", "Sent": "cyan", "Waiting": "cyan", "Cancelled": "yellow", "Failed": "red"}


def enabled() -> bool:
    return sys.stdout.isatty() and "NO_COLOR" not in os.environ


def paint(text: str, color: str) -> str:
    return f"\x1b[{CODES[color]}m{text}\x1b[0m" if text and enabled() else text


def paint_from(line: str, start: int, color: str) -> str:
    """The line with everything from `start` on painted."""
    return line[:start] + paint(line[start:], color)


def paint_status(status: str) -> str:
    """A step status, painted: Pending, Skipped and Not run gray, Sent and Waiting cyan, Cancelled yellow, Failed red;
    in 'Received - X' only the result: Pass green, Warning yellow, Fail red."""
    for state, color in STATE_COLORS.items():
        if status.startswith(state):
            return paint(status, color)
    return re.sub(r"\b(Pass|Warning|Fail)\b", lambda m: paint(m.group(1), STATUS_COLORS[m.group(1)]), status)


def paint_connection(status: str) -> str:
    """The connection status: green when connected, yellow while on the way (listening, initializing), red otherwise."""
    if status.startswith(("Connected", "Accepted client")):
        return paint(status, "green")
    if status.startswith(("Listening", "Initializing", "Connecting", "Attempting")):
        return paint(status, "yellow")
    return paint(status, "red")


NOTICES = re.compile(r"(set to |updated\.|unchanged\.|added\.|deleted\.|^Added step|^Deleted step|cancelled\.|saved\.|discarded\.|^App Version|^Report bugs)")


def paint_message(message: str, width: int) -> str:
    """The message line of a screen, cut to `width`: a notice (something done: 'DE-7 added.', 'Max rows set to 20')
    in green; a warning ('Warning: ...', nothing stopped) in yellow; an error in red, as 'Error: ...'."""
    if message.startswith("Warning: "):
        return paint(message[:width], "yellow")
    text = message.removeprefix("Error: ")
    if NOTICES.search(text):
        return paint(text[:width], "green")
    return paint(f"Error: {text}"[:width], "red")


def paint_title(title: str) -> str:
    """A screen title, in bold cyan."""
    return paint(title, "title")


def paint_footer(line: str) -> str:
    """The commands of a footer: [R]un Sequence becomes Run Sequence in yellow, its key (R) bold and underlined;
    the < and > of '< Page 1/2 >' the same. The brackets go only when there are colors, and the line keeps its width."""
    if not enabled():
        return line
    removed = len(re.findall(r"\[[A-Za-z]\]", line)) * 2
    line = re.sub(r"\[([A-Za-z])\](.*?)(?=\s\|\s|\s{2,}|$)", lambda m: paint(m.group(1), "key") + paint(m.group(2), "yellow"), line)
    line = re.sub(r"(?<!\S)([<>])(?=\s|$)", lambda m: paint(m.group(1), "key"), line)
    gaps = list(re.finditer(r"\s{2,}", line))
    at = gaps[-1].start() if gaps else len(line)
    return line[:at] + " " * removed + line[at:]


def paint_body(lines: list[str]) -> list[str]:
    """The options of a screen's lines, in yellow: the number of each option ('  1. Banks') and the commands
    of an 'Actions:' hint line (/new /modify...)."""
    return [re.sub(r"(?<!\S)/[A-Za-z][\w-]*", lambda m: paint(m.group(0), "yellow"), line) if line.startswith("Actions:")
            else re.sub(r"^(\s*)(\d+\.)(?=\s)", lambda m: m.group(1) + paint(m.group(2), "yellow"), line)
            for line in lines]


def paint_arrow(line: str) -> str:
    """The step direction in a line (← sent, → received), in bold green."""
    return re.sub("[→←]", lambda m: paint(m.group(0), "arrow"), line, count=1)


def paint_span(line: str, start: int, end: int, color: str) -> str:
    """The line with line[start:end] painted (cut to the line's length)."""
    end = min(end, len(line))
    return line if start >= end else line[:start] + paint(line[start:end], color) + line[end:]


def visible_len(text: str) -> int:
    return len(ANSI.sub("", text))


def pad(text: str, width: int) -> str:
    """ljust that does not count color codes."""
    return text + " " * max(0, width - visible_len(text))
