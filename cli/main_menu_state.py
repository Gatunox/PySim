# file: cli/main_menu_state.py

from .State import State, clear_screen_full as clear_screen
from .ui import ui
from lib.colors import paint_connection, paint_footer, paint_body, paint_title, paint_message
from lib.log import get_logger, trace_calls

logger = get_logger(__name__)


class MainMenuState(State):
    @trace_calls
    def __init__(self):
        self.error = ""

    @trace_calls
    def __eq__(self, other):
        return isinstance(other, MainMenuState)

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
        print("\n" + paint_message(self.error, ui.columns) if self.error else "\n")
        print("-" * ui.columns)
        command_str = " | ".join(filter(None, commands))
        footer_line = command_str.ljust(ui.columns - len(page_info)) + page_info
        print(paint_footer(footer_line))
        return input(f"{prompt}").strip().lower()

    @trace_calls
    def handle_input(self, context):
        context.path.clear()
        context.add_breadcrumbs_menu("PySim")
        context.previous_state.clear()
        context.add_previous_state(self)
        if getattr(context, "startup_notices", None):
            self.error = context.startup_notices.pop(0)  # a data file that could not be read, once

        body_content = [paint_title("Main Menu:"), "", "  1. Execute Tests", "  2. Configure Messages/Tests", "  3. Connections", "  4. Settings"]
        commands = ["[E]xit"]; page_info = "Main Menu"; prompt = "Enter your choice: "
        
        while True:
            choice = self._render_screen(context, body_content, commands, page_info, prompt)
            self.error = ""
            if choice == "1": return context.get_state('ExecuteMenuState')
            elif choice == "2": return context.get_state('ConfigureMenuState')
            elif choice == "3": return context.get_state('ConnectionMenuState')
            elif choice == "4": return context.get_state('SettingsMenuState')
            elif choice == "e":
                clear_screen(); print("\nExiting the program. Goodbye!"); return None
            else:
                self.error = "Invalid choice. Please try again."