"""Screen size shared by every screen, and the default response timeout; set from Settings and kept in data/config.json."""
import json

from lib.jsonfile import write_json
from lib.paths import CONFIG_FILE

MIN_ROWS, MAX_ROWS = 16, 50
PATH_LINES = 2  # every screen keeps two lines for the path; a shorter one leaves the second blank
MIN_COLUMNS, MAX_COLUMNS = 80, 200
DEFAULT_TIMEOUT = 30  # seconds Execute waits for each message, unless the run sets another


class ScreenSize:
    def __init__(self):
        self.max_rows, self.columns = MIN_ROWS, MIN_COLUMNS  # the setting
        self.default_timeout = DEFAULT_TIMEOUT
        self.header_extra_lines = PATH_LINES - 1  # lines the path takes beyond its first; the content area loses them
        self.load()

    @property
    def rows(self) -> int:
        """Rows for the content of a screen: the setting, less the extra lines a long path takes."""
        return self.max_rows - self.header_extra_lines

    @rows.setter
    def rows(self, value: int):
        self.max_rows = value

    def page_size(self, base: int) -> int:
        """Items per list page for a list that shows `base` items at the minimum height; extra rows add items."""
        return base + self.rows - (MIN_ROWS - (PATH_LINES - 1))

    def load(self):
        try:
            with open(CONFIG_FILE) as f:
                config = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return
        self.max_rows = min(max(int(config.get("max_rows", MIN_ROWS)), MIN_ROWS), MAX_ROWS)
        self.columns = min(max(int(config.get("max_columns", MIN_COLUMNS)), MIN_COLUMNS), MAX_COLUMNS)
        self.default_timeout = max(int(config.get("default_timeout", DEFAULT_TIMEOUT)), 1)

    def save(self):
        try:
            with open(CONFIG_FILE) as f:
                config = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            config = {}
        config["max_rows"], config["max_columns"], config["default_timeout"] = self.max_rows, self.columns, self.default_timeout
        write_json(CONFIG_FILE, config)


ui = ScreenSize()


def paginate_blocks(blocks: list[list[str]], rows: int) -> list[list[str]]:
    """Splits items that take one or more lines each into pages of at most `rows` lines, never splitting an item.

    Always returns at least one page.
    """
    pages, page = [], []
    for block in blocks:
        if page and len(page) + len(block) > rows:
            pages.append(page); page = []
        page.extend(block)
    pages.append(page)
    return pages
