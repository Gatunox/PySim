"""Writing JSON files safely: a save cut halfway (a crash, Ctrl+C, a full disk) never leaves a broken file."""

import json
import os


def write_json(path: str, data, indent: int | None = None):
    """Writes `data` to a temporary file next to `path`, then puts it in place in one step."""
    tmp = f"{path}.tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=indent)
    os.replace(tmp, path)


def set_aside(path: str) -> str:
    """Renames a file that could not be read to '<path>.corrupt' (keeping an older one), so nothing writes over it."""
    target = f"{path}.corrupt"
    n = 1
    while os.path.exists(target):
        n += 1; target = f"{path}.corrupt{n}"
    os.replace(path, target)
    return target
