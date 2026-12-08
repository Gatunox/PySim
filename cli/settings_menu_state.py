# file: cli/settings_menu_state.py

from .State import State, draw_screen
from .ui import ui, MIN_ROWS, MAX_ROWS, MIN_COLUMNS, MAX_COLUMNS
from lib.colors import paint_title
from lib import log
from lib.log import get_logger, trace_calls
import json
import logging
import os
import subprocess
from lib.jsonfile import write_json
from lib.paths import CONFIG_FILE

logger = get_logger(__name__)

ISSUES_URL = "https://github.com/Gatunox/PySim/issues"


class SettingsMenuState(State):
    @trace_calls
    def __init__(self):
        self.error = ""

    @trace_calls
    def __eq__(self, other):
        return isinstance(other, SettingsMenuState)

    @trace_calls
    def _render_screen(self, context, body_content, commands, page_info, prompt, hint=""):
        draw_screen(context, body_content, hint=hint, message=self.error, commands=commands, page_info=page_info)
        return input(f"{prompt}").strip().lower()
    @trace_calls
    def handle_input(self, context):
        context.add_breadcrumbs_menu("Settings")
        context.add_previous_state(self)

        self.body_content = body_content = [
            paint_title("Settings Menu:"),
            "",
            "  1. Configure Max Rows",
            "  2. Configure Max Columns",
            "  3. View/Edit Next STAN",
            "  4. Set Default Timeout",
            "  5. Set Log Level",
            _mask_line(),
            "  7. Report Bug/Enhancement",
            "  8. Show App Version"
        ]
        commands = ["[B]ack"]
        self.context = context
        page_info = "Settings Menu"
        prompt = "Enter your choice: "

        while True:
            choice = self._render_screen(context, body_content, commands, page_info, prompt)
            self.error = ""
            if choice == "1":
                self._configure_max_rows(context)
            elif choice == "2":
                self._configure_max_columns(context)
            elif choice == "3":
                self._view_edit_stan(context)
            elif choice == "4":
                self._set_default_timeout(context)
            elif choice == "5":
                self._set_log_level(context)
            elif choice == "6":
                self._toggle_mask_card_data()
            elif choice == "7":
                self._report_bug_enhancement()
            elif choice == "8":
                self._show_app_version()
            elif choice == "b":
                return context.back_to_previous_state()
            else:
                self.error = "Invalid choice. Please try again."

    def _ask(self, prompt, hint=""):
        """Asks for a value on the Settings screen itself, with `hint` above the prompt."""
        return self._render_screen(self.context, self.body_content, ["[B]ack"], "Settings Menu", prompt, hint)

    def _configure_max_rows(self, context):
        value = self._read_number("max rows", ui.max_rows, MIN_ROWS, MAX_ROWS)
        if value is not None:
            ui.rows = value; ui.save()
            self.error = f"Max rows set to {value}"

    def _configure_max_columns(self, context):
        value = self._read_number("max columns", ui.columns, MIN_COLUMNS, MAX_COLUMNS)
        if value is not None:
            ui.columns = value; ui.save()
            self.error = f"Max columns set to {value}"

    def _read_number(self, label, current, minimum, maximum=None):
        """Asks for a number from minimum (to maximum); returns None (and sets the error) otherwise; blank keeps it."""
        limits = f"{minimum}-{maximum}" if maximum else f"{minimum} or more"
        choice = self._ask(f"Enter new {label} ({limits}, current: {current}): ", "Leave blank to keep the current value.")
        if not choice:
            self.error = f"{label.capitalize()} unchanged."; return None
        try:
            value = int(choice)
        except ValueError:
            self.error = "Invalid input."; return None
        if value < minimum or (maximum and value > maximum):
            self.error = f"{label.capitalize()} must be {'between ' + str(minimum) + ' and ' + str(maximum) if maximum else str(minimum) + ' or more'}."; return None
        return value

    def _view_edit_stan(self, context):
        choice = self._ask("Enter next STAN: ", f"Next STAN: {context.peek_next_stan()}. Leave blank to keep it.")
        if not choice:
            self.error = "STAN unchanged."
        elif not choice.isdigit() or len(choice) > 6:
            self.error = "STAN must be up to 6 digits."
        else:
            context.set_next_stan(int(choice))
            self.error = f"Next STAN set to {context.peek_next_stan()}"

    def _set_default_timeout(self, context):
        value = self._read_number("default timeout in seconds", ui.default_timeout, 1)
        if value is not None:
            ui.default_timeout = value; ui.save()
            self.error = f"Default timeout set to {value} seconds"

    def _set_log_level(self, context):
        levels = {
            "trace": 5,  # Custom TRACE level from log.py
            "debug": logging.DEBUG,
            "info": logging.INFO,
            "warning": logging.WARNING,
            "error": logging.ERROR,
            "critical": logging.CRITICAL,
        }
        new_level = self._ask("Enter new log level: ", f"Levels: {', '.join(levels)}.").lower()
        if new_level in levels:
            logging.getLogger().setLevel(levels[new_level])
            # Save to config file
            try:
                try:
                    with open(CONFIG_FILE, "r") as f:
                        config = json.load(f)
                except (FileNotFoundError, json.JSONDecodeError):
                    config = {}
                config["log_level"] = levels[new_level]
                write_json(CONFIG_FILE, config)
                self.error = f"Log level set to {new_level.upper()}"
            except IOError:
                self.error = f"Log level set to {new_level.upper()}, but failed to save to config."
        else:
            self.error = "Invalid log level."

    def _toggle_mask_card_data(self):
        log.set_mask_card_data(not log.mask_card_data)
        self.body_content[self.body_content.index(_mask_line(not log.mask_card_data))] = _mask_line()
        state = "masked" if log.mask_card_data else "shown"
        try:
            try:
                with open(CONFIG_FILE, "r") as f:
                    config = json.load(f)
            except (FileNotFoundError, json.JSONDecodeError):
                config = {}
            config["mask_card_data"] = log.mask_card_data
            write_json(CONFIG_FILE, config)
            self.error = f"PAN, tracks and PIN block are {state} in the logs."
        except IOError:
            self.error = f"PAN, tracks and PIN block are {state} in the logs, but failed to save to config."

    def _report_bug_enhancement(self):
        self.error = f"Report bugs and ideas at {ISSUES_URL}"

    def _show_app_version(self):
        self.error = f"App Version: {app_version()}"


def _mask_line(on=None) -> str:
    on = log.mask_card_data if on is None else on
    return f"  6. Mask Card Data in Logs (now {'On' if on else 'Off'})"


def app_version() -> str:
    """The version of the checkout PySim runs from: its last commit and date, or 'unknown' outside git."""
    try:
        return subprocess.run(["git", "log", "-1", "--format=%h (%cs)"], cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                              capture_output=True, text=True, timeout=5).stdout.strip() or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"
