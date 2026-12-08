"""Tags on test messages, and finding the sequences whose test messages carry them."""

import textwrap

from .colors import paint, paint_from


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

    '-1' removes the last tag added. A lone '-' removes them all.
    """
    if text.strip() == "-":
        return []
    tags = list(current)
    for item in text.split(","):
        item = item.strip()
        remove = item.startswith("-")
        if remove and item[1:].strip() == "1":
            if tags:
                tags.pop()
            continue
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
        nonlocal tags_len
        tags_len = len(f"[{', '.join(shown)}]")
        full = f"{text} [{', '.join(tag.replace(' ', keep) for tag in shown)}]" if shown else text
        lines = textwrap.wrap(full, width, subsequent_indent=" " * indent, break_on_hyphens=False) or [""]
        return [line.replace(keep, " ") for line in lines]

    tags_len = 0
    lines, shown = wrap(tags), len(tags)
    while max_lines and len(lines) > max_lines and shown > 0:
        shown -= 1
        hidden = len(tags) - shown
        lines = wrap(tags[:shown] + [f"+{hidden} tag{'' if hidden == 1 else 's'}"])
    return _paint_tags(lines, tags_len, indent) if tags else lines


def _paint_tags(lines: list[str], tags_len: int, indent: int) -> list[str]:
    """Paints blue the last `tags_len` characters of the text (the tags), which the lines hold in pieces."""
    full = " ".join([lines[0]] + [line[indent:] for line in lines[1:]])  # the tags have single spaces only
    tags_start = len(full) - tags_len
    painted, offset = [], 0
    for n, line in enumerate(lines):
        piece = line if n == 0 else line[indent:]
        start = full.index(piece, offset)
        if start + len(piece) <= tags_start:
            painted.append(line)
        else:
            cut = max(0, tags_start - start)
            painted.append(paint_from(line, (0 if n == 0 else indent) + cut, "blue"))
        offset = start + len(piece)
    return painted


def tag_lines(label: str, tags: list[str], width: int) -> list[str]:
    """`label` followed by the tags (or None), split into lines of at most `width`, aligned under the first tag."""
    keep = " "
    text = label + (", ".join(tag.replace(" ", keep) for tag in tags) or "None")
    lines = [line.replace(keep, " ") for line in textwrap.wrap(text, width, subsequent_indent=" " * len(label), break_on_hyphens=False)]
    return [paint_from(line, len(label), "blue") for line in lines] if tags else lines


def fit_tag_lines(label: str, tags: list[str], width: int, max_lines: int) -> list[str]:
    """tag_lines in at most `max_lines` lines: the tags that do not fit are summed up as '+N tags' at the end."""
    lines = tag_lines(label, tags, width)
    shown = len(tags)
    while len(lines) > max_lines and shown > 0:
        shown -= 1
        lines = tag_lines(label, tags[:shown] + [f"+{len(tags) - shown} tag{'' if len(tags) - shown == 1 else 's'}"], width)
    return lines[:max_lines]
