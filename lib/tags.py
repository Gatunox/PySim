"""Tags on test messages, and finding the sequences whose test messages carry them."""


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

    A lone '-' removes them all.
    """
    if text.strip() == "-":
        return []
    tags = list(current)
    for item in text.split(","):
        item = item.strip()
        remove = item.startswith("-")
        for tag in parse_tags(item[1:] if remove else item):
            if remove and tag in tags:
                tags.remove(tag)
            elif not remove and tag not in tags:
                tags.append(tag)
    return tags
