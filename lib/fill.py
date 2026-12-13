"""ZEROS, BLANKS and SEQUENCE: a DE filled to its whole length (a variable DE to its maximum)."""

from core.types import TestCaseValueType

ZEROS, BLANKS, SEQUENCE = TestCaseValueType.ZEROS, TestCaseValueType.BLANKS, TestCaseValueType.SEQUENCE
DIGITS = "1234567890"
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
FILL_TYPES = (ZEROS, BLANKS, SEQUENCE)

# The fills each data type's validator accepts (lib/iso_elements.py); z and x+n take none.
FILLS_BY_DATA_TYPE = {
    "n":   [ZEROS, SEQUENCE],
    "b":   [ZEROS, SEQUENCE],
    "a":   [BLANKS, SEQUENCE],
    "an":  [ZEROS, BLANKS, SEQUENCE],
    "ans": [ZEROS, BLANKS, SEQUENCE],
    "a/n": [ZEROS, SEQUENCE],
}
NOT_FILLED = {1, 52, 55}  # bitmap, PIN block and EMV data are built, not filled


def fill_types(de_num: int, data_type: str) -> list:
    return [] if de_num in NOT_FILLED else FILLS_BY_DATA_TYPE.get(data_type, [])


def fill(value_type: TestCaseValueType, data_type: str, length: int) -> str:
    """The value: zeros, blanks, or 1234567890... in numeric and binary DEs and ABCDEF... in the rest."""
    if value_type == ZEROS:
        return "0" * length
    if value_type == BLANKS:
        return " " * length
    pattern = DIGITS if data_type in ("n", "b") else LETTERS
    return (pattern * (length // len(pattern) + 1))[:length]
