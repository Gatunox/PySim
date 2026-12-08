# file: cli/bin_settings_menu_state.py (CREATED/UPDATED)

import logging
from .State import State, draw_screen


logger = logging.getLogger(__name__)


class BINSettingsMenuState(State):

    def __init__(self):
        self.error = ""

    def __eq__(self, other):
        return isinstance(other, BINSettingsMenuState)

    def _render_screen(self, context, title, body_content, commands, page_info, prompt, body_top_right_text=None, action_hint=None):
        draw_screen(context, body_content, title=title, top_right=body_top_right_text, hint=action_hint, message=self.error, commands=commands, page_info=page_info)
        return input(f"{prompt}").strip().lower()
    def handle_input(self, context):
        context.add_breadcrumbs_menu("BIN Prefixes")
        context.add_previous_state(self)
        
        while True:
            self.error = ""
            
            title = "BIN Prefix Management"
            body_content = [
                "  1. Create New Prefix",
                "  2. Modify Existing Prefix",
                "  3. Delete Existing Prefix",
            ]
            commands = ["[B]ack"]
            page_info = "Menu"
            prompt = "Enter your choice: "

            choice = self._render_screen(context, title, body_content, commands, page_info, prompt)

            if choice == "1":
                return context.get_state('CreatePrefixMenuState')
            elif choice == "2":
                return context.get_state('SelectPrefixMenuState', action='modify')
            elif choice == "3":
                return context.get_state('SelectPrefixMenuState', action='delete')
            elif choice == "b":
                return context.back_to_previous_state()
            else:
                self.error = "Invalid choice. Please try again."