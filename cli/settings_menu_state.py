# file: cli/settings_menu_state.py

from .State import State, clear_screen_full as clear_screen
from .ui import ui, MIN_ROWS, MAX_ROWS, MIN_COLUMNS, MAX_COLUMNS
from lib.colors import paint_connection, paint_footer, paint_body, paint_title, paint_error
from lib.log import get_logger, trace_calls
import json
import logging

logger = get_logger(__name__)


class SettingsMenuState(State):
    @trace_calls
    def __init__(self):
        self.error = ""

    @trace_calls
    def __eq__(self, other):
        return isinstance(other, SettingsMenuState)

    @trace_calls
    def _render_screen(self, context, body_content, commands, page_info, prompt):
        clear_screen()
        print(f"Connection status: {paint_connection(context.get_connection_status())}\n")
        print(context.get_breadcrumbs_menu()); print("-" * ui.columns)
        content_area_height = ui.rows - 2
        full_body = []; full_body.extend(body_content)
        padding = content_area_height - len(full_body)
        if padding > 0: full_body.extend([""] * padding)
        full_body = full_body[:content_area_height]
        print("\n".join(paint_body(full_body)))
        print("\n" + paint_error(f"Error: {self.error}") if self.error else "\n")
        print("-" * ui.columns)
        command_str = " | ".join(filter(None, commands))
        footer_line = command_str.ljust(ui.columns - len(page_info)) + page_info
        print(paint_footer(footer_line))
        return input(f"{prompt}").strip().lower()

    @trace_calls
    def handle_input(self, context):
        context.add_breadcrumbs_menu("Settings")
        context.add_previous_state(self)

        body_content = [
            paint_title("Settings Menu:"),
            "",
            "  1. Configure Max Rows",
            "  2. Configure Max Columns",
            "  3. View/Edit STAN",
            "  4. Set Default Timeout",
            "  5. Set Log Level",
            "  6. Report Bug/Enhancement",
            "  7. Show App Version"
        ]
        commands = ["[B]ack"]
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
                self._report_bug_enhancement()
            elif choice == "7":
                self._show_app_version()
            elif choice == "b":
                return context.back_to_previous_state()
            else:
                self.error = "Invalid choice. Please try again."

    def _configure_max_rows(self, context):
        value = self._read_size("max rows", ui.max_rows, MIN_ROWS, MAX_ROWS)
        if value is not None:
            ui.rows = value; ui.save()
            self.error = f"Max rows set to {value}"

    def _configure_max_columns(self, context):
        value = self._read_size("max columns", ui.columns, MIN_COLUMNS, MAX_COLUMNS)
        if value is not None:
            ui.columns = value; ui.save()
            self.error = f"Max columns set to {value}"

    def _read_size(self, label, current, minimum, maximum):
        """Asks for a screen size between minimum and maximum; returns None (and sets the error) otherwise."""
        try:
            value = int(input(f"Enter new {label} ({minimum}-{maximum}, current: {current}): "))
        except ValueError:
            self.error = "Invalid input."; return None
        if not minimum <= value <= maximum:
            self.error = f"{label.capitalize()} must be between {minimum} and {maximum}."; return None
        return value

    def _view_edit_stan(self, context):
        try:
            with open("data/stan.json", "r") as f:
                stan_data = json.load(f)
            current_stan = stan_data.get("stan", "Not Set")
            print(f"Current STAN: {current_stan}")
            new_stan = input("Enter new STAN (leave blank to keep): ")
            if new_stan:
                stan_data["stan"] = new_stan
                with open("data/stan.json", "w") as f:
                    json.dump(stan_data, f)
                self.error = "STAN updated."
            else:
                self.error = "STAN unchanged."
        except (FileNotFoundError, json.JSONDecodeError):
            self.error = "Error accessing STAN file."

    def _set_default_timeout(self, context):
        try:
            new_timeout = int(input("Enter new default timeout in seconds (current: 30): "))
            if new_timeout > 0:
                context.default_timeout = new_timeout  # Assume context has a way to store this
                self.error = f"Default timeout set to {new_timeout} seconds"
            else:
                self.error = "Timeout must be positive."
        except ValueError:
            self.error = "Invalid input."

    def _set_log_level(self, context):
        levels = {
            "trace": 5,  # Custom TRACE level from log.py
            "debug": logging.DEBUG,
            "info": logging.INFO,
            "warning": logging.WARNING,
            "error": logging.ERROR,
            "critical": logging.CRITICAL,
        }
        print("Available log levels: trace, debug, info, warning, error, critical")
        new_level = input("Enter new log level: ").lower()
        if new_level in levels:
            logging.getLogger().setLevel(levels[new_level])
            # Save to config file
            try:
                try:
                    with open("data/config.json", "r") as f:
                        config = json.load(f)
                except (FileNotFoundError, json.JSONDecodeError):
                    config = {}
                config["log_level"] = levels[new_level]
                with open("data/config.json", "w") as f:
                    json.dump(config, f)
                self.error = f"Log level set to {new_level.upper()}"
            except IOError:
                self.error = f"Log level set to {new_level.upper()}, but failed to save to config."
        else:
            self.error = "Invalid log level."

    def _report_bug_enhancement(self):
        print("To report a bug or request an enhancement, please email: support@example.com")
        self.error = "Thank you for your feedback!"

    def _show_app_version(self):
        app_version = "1.0.0"  # Assume this is the app version
        self.error = f"App Version: {app_version}"