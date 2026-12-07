"""Tags on test messages, and finding the sequences whose test messages carry them."""

import textwrap


def parse_tags(text: str) -> list[str]:
    """Tags from text separated by commas, upper case, without blanks or repeats: "compra, emv" -> ["COMPRA", "EMV"]."""
    tags = []
    for tag in text.split(","):
        tag = " ".join(tag.split()).upper()
        if tag and tag not in tags:
            tags.append(tag)
    return tags


def sequence_tags(sequence, test_messages) -> set[str]:
    """The tags of every test message the sequence runs."""
    by_name = {tm.name: tm for tm in test_messages}
    return {tag for step in sequence.steps if step in by_name for tag in by_name[step].tags}


def sequences_with_tags(sequences, test_messages, tags) -> list:
    """The sequences that carry all the tags, sorted by name."""
    wanted = set(tags)
    return sorted((s for s in sequences if wanted <= sequence_tags(s, test_messages)), key=lambda s: s.name)


def all_tags(test_messages) -> list[str]:
    """Every tag in use, sorted."""
    return sorted({tag for tm in test_messages for tag in tm.tags})


def edit_tags(current: list[str], text: str) -> list[str]:
    """Adds the tags typed and removes the ones typed with a leading '-': "EMV, -DEMO" adds EMV and removes DEMO.

    '-2' removes the second tag of `current`. A lone '-' removes them all.
    """
    if text.strip() == "-":
        return []
    tags = list(current)
    by_number = {str(n): tag for n, tag in enumerate(current, 1)}
    for item in text.split(","):
        item = item.strip()
        remove = item.startswith("-")
        if remove and item[1:].strip() in by_number:
            item = "-" + by_number[item[1:].strip()]
        for tag in parse_tags(item[1:] if remove else item):
            if remove and tag in tags:
                tags.remove(tag)
            elif not remove and tag not in tags:
                tags.append(tag)
    return tags


def wrap_with_tags(text: str, tags: list[str], width: int, indent: int, max_lines: int = 0) -> list[str]:
    """`text [TAG, TAG]` split into lines of at most `width`; later lines start with `indent` spaces.

    A tag is never split across lines unless it is wider than a whole line. With `max_lines`, the tags that
    do not fit in that many lines are summed up as '+N tags' at the end.
    """
    def wrap(shown: list[str]) -> list[str]:
        keep = "\u00a0"  # holds a tag's words together while wrapping
        full = f"{text} [{', '.join(tag.replace(' ', keep) for tag in shown)}]" if shown else text
        lines = textwrap.wrap(full, width, subsequent_indent=" " * indent, break_on_hyphens=False) or [""]
        return [line.replace(keep, " ") for line in lines]

    lines, shown = wrap(tags), len(tags)
    while max_lines and len(lines) > max_lines and shown > 0:
        shown -= 1
        hidden = len(tags) - shown
        lines = wrap(tags[:shown] + [f"+{hidden} tag{'' if hidden == 1 else 's'}"])
    return lines


def tag_lines(label: str, tags: list[str], width: int) -> list[str]:
    """`label` followed by the tags (or None), split into lines of at most `width`, aligned under the first tag."""
    keep = " "
    text = label + (", ".join(tag.replace(" ", keep) for tag in tags) or "None")
    return [line.replace(keep, " ") for line in textwrap.wrap(text, width, subsequent_indent=" " * len(label), break_on_hyphens=False)]


def fit_tag_lines(label: str, tags: list[str], width: int, max_lines: int) -> list[str]:
    """tag_lines in at most `max_lines` lines: the tags that do not fit are summed up as '+N tags' at the end."""
    lines = tag_lines(label, tags, width)
    shown = len(tags)
    while len(lines) > max_lines and shown > 0:
        shown -= 1
        lines = tag_lines(label, tags[:shown] + [f"+{len(tags) - shown} tag{'' if len(tags) - shown == 1 else 's'}"], width)
    return lines[:max_lines]
