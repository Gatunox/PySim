"""Screen size shared by every screen; set from Settings and kept in data/config.json."""
import json

CONFIG_FILE = "data/config.json"
MIN_ROWS, MAX_ROWS = 15, 50
MIN_COLUMNS, MAX_COLUMNS = 80, 200


class ScreenSize:
    def __init__(self):
        self.rows, self.columns = MIN_ROWS, MIN_COLUMNS
        self.load()

    def page_size(self, base: int) -> int:
        """Items per list page for a list that shows `base` items at the minimum height; extra rows add items."""
        return base + self.rows - MIN_ROWS

    def load(self):
        try:
            with open(CONFIG_FILE) as f:
                config = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return
        self.rows = min(max(int(config.get("max_rows", MIN_ROWS)), MIN_ROWS), MAX_ROWS)
        self.columns = min(max(int(config.get("max_columns", MIN_COLUMNS)), MIN_COLUMNS), MAX_COLUMNS)

    def save(self):
        try:
            with open(CONFIG_FILE) as f:
                config = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            config = {}
        config["max_rows"], config["max_columns"] = self.rows, self.columns
        with open(CONFIG_FILE, "w") as f:
            json.dump(config, f)


ui = ScreenSize()
