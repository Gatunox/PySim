"""The lines that show one step's message on the results screen: its MTI and data elements, with subfields,
and what differs from the expected message when the step was validated."""

import textwrap

from . import subfields
from .colors import paint
from .exceptions import MessageGenerationError
from .sequence_runner import mismatched_elements

NAME_WIDTH = 24


def message_lines(message, width: int, expected=None, test_message=None, layouts=None) -> list[str]:
    """MTI, then one entry per data element ('  DE-3   Processing Code         000000'), long values wrapped.
    With the expected message (a validated step): a mismatched value in red with the expected one under it (plain),
    a missing element and an extra one in yellow."""
    layouts = layouts or {}
    mismatched = set(mismatched_elements(expected, message, test_message, layouts)) if expected is not None and test_message else set()
    expected_keys = set(expected.elements) - {1} if expected is not None else set()
    received_keys = set(message.elements) - {1}
    mti_note = f" (expected {expected.mti})" if expected is not None and expected.mti != message.mti else ""
    lines = [paint(f"  MTI    {message.mti}{mti_note}", "red") if mti_note else f"  MTI    {message.mti}"]
    for de_num in sorted(received_keys | (expected_keys - received_keys)):
        element = message.elements.get(de_num) or expected.elements[de_num]
        label = f"  DE-{de_num:<4}{(element.name or '')[:NAME_WIDTH - 1]:<{NAME_WIDTH}}"
        if de_num not in message.elements:
            lines.append(paint(f"{label}missing", "yellow")); continue
        color = "red" if de_num in mismatched else "yellow" if expected is not None and de_num not in expected_keys else None
        entry = _value_lines(label, element.value, width)
        if color == "yellow" and len(entry[-1]) + 8 <= width:
            entry[-1] += " (extra)"
        lines += [paint(line, color) for line in entry] if color else entry
        if de_num in mismatched:
            lines += _value_lines(" " * (len(label) - 9) + "expected ", expected.elements[de_num].value, width)
        lines += _subfield_lines(layouts.get(de_num), element.value, len(label), width)
    return lines


def _value_lines(label: str, value: str, width: int) -> list[str]:
    chunks = textwrap.wrap(value, max(1, width - len(label)), drop_whitespace=False, break_on_hyphens=False) or [""]
    return [label + chunks[0]] + [" " * len(label) + chunk for chunk in chunks[1:]]


def _subfield_lines(layout, value: str, value_at: int, width: int) -> list[str]:
    if layout is None:
        return []
    try:
        values = subfields.decode(layout, value)
    except MessageGenerationError:
        return []
    lines = []
    for sf_id, sf_value in values.items():
        sf_def = layout.get_subfield(sf_id)
        lines += _value_lines(f"      .{sf_id} {(sf_def.name if sf_def else '')}"[:value_at - 1].ljust(value_at), sf_value, width)
    return lines
