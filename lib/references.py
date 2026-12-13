"""Who uses a template, a card, a test message or a subfield layout, and keeping those references when one is renamed.

Test messages name their template and their card, and the subfield layout of each SUBFIELDS DE;
sequences name their test messages as steps.
"""


def template_users(name: str, test_messages: list) -> list[str]:
    """The test messages built on the template `name`."""
    return sorted(t.name for t in test_messages if t.template_name == name)


def card_users(card, test_messages: list) -> list[str]:
    """The test messages that use `card` (older ones name it by its PAN)."""
    return sorted(t.name for t in test_messages if t.card_name and t.card_name in (card.name, card.pan))


def test_message_users(name: str, sequences: list) -> list[str]:
    """The sequences that have the test message `name` as a step."""
    return sorted(s.name for s in sequences if name in s.steps)


def rename_references(attr: str, old: str, new: str, items: list) -> int:
    """Renames `old` to `new` in each item's `attr` (a name, or a list of names); returns how many items changed."""
    changed = 0
    for item in items:
        value = getattr(item, attr)
        if isinstance(value, list) and old in value:
            setattr(item, attr, [new if v == old else v for v in value])
        elif value == old:
            setattr(item, attr, new)
        else:
            continue
        changed += 1
    return changed


def used_by_lines(users: list[str], what: str, room: int) -> list[str]:
    """Lines for a delete confirmation: 'Used by 3 test messages:' and their names, in at most `room` lines."""
    if not users:
        return []
    lines = [f"  Used by {len(users)} {what}{'' if len(users) == 1 else 's'}:"]
    names = [f"    {u}" for u in users]
    if len(names) > room - 1:
        names = names[:max(room - 2, 0)] + [f"    ... and {len(users) - max(room - 2, 0)} more"]
    return lines + names


def _layout_values(layout, test_messages: list, templates: list):
    """(test message, its DE value) for each test message whose DE is built with `layout` (same network, DE and name)."""
    formats = {t.name: (t.message_format or "ISO").upper() for t in templates}
    for t in test_messages:
        tcv = t.element_values.get(layout.de)
        if tcv and tcv.layout == layout.name and formats.get(t.template_name) == layout.network:
            yield t, tcv


def layout_users(layout, test_messages: list, templates: list) -> list[str]:
    """The test messages that build a DE with the subfield layout."""
    return sorted(t.name for t, _ in _layout_values(layout, test_messages, templates))


def rename_layout_references(layout, new_name: str, test_messages: list, templates: list) -> int:
    """Points the test messages that use `layout` to `new_name`; returns how many changed."""
    values = [tcv for _, tcv in _layout_values(layout, test_messages, templates)]
    for tcv in values:
        tcv.layout = new_name
    return len(values)
