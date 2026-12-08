# file: cli/main_menu_state.py

from .State import State, clear_screen_full as clear_screen, draw_screen
from lib.colors import paint_title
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
        draw_screen(context, body_content, message=self.error, commands=commands, page_info=page_info)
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