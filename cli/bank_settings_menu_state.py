# file: cli/bank_settings_menu_state.py

from .State import State, draw_screen

from lib.log import get_logger, trace_calls

logger = get_logger(__name__)


class BankSettingsMenuState(State):
    @trace_calls
    def __init__(self):
        self.error = ""

    @trace_calls
    def __eq__(self, other):
        return isinstance(other, BankSettingsMenuState)

    @trace_calls
    def _render_screen(self, context, body_content, commands, page_info, prompt):
        """Renders the entire UI screen based on the provided specification."""
        draw_screen(context, body_content, message=self.error, commands=commands, page_info=page_info)
        return input(f"{prompt}").strip().lower()
    @trace_calls
    def handle_input(self, context):
        """
        Displays the bank settings menu, gets one input, and returns the next state.
        """
        context.add_breadcrumbs_menu("Banks")
        context.add_previous_state(self)

        body_content = [
            "Manage Banks", "",
            "  1. Create New Bank",
            "  2. Modify Existing Bank",
            "  3. Delete Existing Bank",
        ]
        
        commands = ["[B]ack"]
        page_info = "Bank Management"
        prompt = "Enter your choice: "

        while True:
            choice = self._render_screen(context, body_content, commands, page_info, prompt)
            self.error = ""

            if choice == "1":
                return context.get_state('CreateBankMenuState')
            elif choice == "2":
                # Calls the new selection state with 'modify' action
                return context.get_state('SelectBankMenuState', action='modify')
            elif choice == "3":
                # Calls the new selection state with 'delete' action
                return context.get_state('SelectBankMenuState', action='delete')
            elif choice == "b":
                return context.back_to_previous_state()
            else:
                self.error = "Invalid choice. Please try again."