# file: cli/configure_menu_state.py
from .State import State, draw_screen

from lib.log import get_logger, trace_calls

logger = get_logger(__name__)


class ConfigureMenuState(State):
    @trace_calls
    def __init__(self):
        self.error = ""

    @trace_calls
    def __eq__(self, other):
        return isinstance(other, ConfigureMenuState)

    @trace_calls
    def _render_screen(self, context, title, body_content, commands, page_info, prompt, body_top_right_text=None, action_hint=None):
        """Renders the entire UI screen based on the Golden Rule specification."""
        draw_screen(context, body_content, title=title, top_right=body_top_right_text, hint=action_hint, message=self.error, commands=commands, page_info=page_info)
        return input(f"{prompt}").strip().lower()
    @trace_calls
    def handle_input(self, context):
        context.add_breadcrumbs_menu("Configure")
        context.add_previous_state(self)
        title = "Configuration Menu"
        body_content = [
            "  1. Banks",
            "  2. Prefixes (BINs)",
            "  3. Keys (ZPKs)",
            "  4. Cards",
            "  5. Message Templates",
            "  6. Test Messages",
            "  7. Test Sequences",
            "  8. Subfield Layouts",
        ]
        commands = ["[B]ack"]
        page_info = "Menu"
        prompt = "Enter your choice: "
        while True:
            choice = self._render_screen(context, title, body_content, commands, page_info, prompt)
            self.error = ""
            if choice == "1":
                return context.get_state('BankSettingsMenuState')
            elif choice == "2":
                return context.get_state('BINSettingsMenuState')
            elif choice == "3":
                return context.get_state('KeySettingsMenuState')
            elif choice == "4":
                return context.get_state('CardSettingsMenuState')
            elif choice == "5":
                return context.get_state('ConfigureTemplateMessageMenuState')
            elif choice == "6":
                return context.get_state('ConfigureTestMessageMenuState')
            elif choice == "7":
                return context.get_state('ConfigureSequenceMenuState')
            elif choice == "8":
                return context.get_state('SubfieldLayoutSettingsMenuState')
            elif choice == "b":
                return context.back_to_previous_state()
            else:
                self.error = "Invalid choice. Please try again."