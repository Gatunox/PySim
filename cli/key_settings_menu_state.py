# file: cli/key_settings_menu_state.py (CREATED/UPDATED)

import logging
from .State import State, draw_screen

from lib.log import get_logger, trace_calls

logger = logging.getLogger(__name__)


class KeySettingsMenuState(State):
    @trace_calls
    def __init__(self):
        self.error = ""

    @trace_calls
    def __eq__(self, other):
        return isinstance(other, KeySettingsMenuState)

    @trace_calls
    def _render_screen(self, context, title, body_content, commands, page_info, prompt, body_top_right_text=None, action_hint=None):
        """Renders the entire UI screen based on the Golden Rule specification."""
        draw_screen(context, body_content, title=title, top_right=body_top_right_text, hint=action_hint, message=self.error, commands=commands, page_info=page_info)
        return input(f"{prompt}").strip().lower()
    @trace_calls
    def handle_input(self, context):
        context.add_breadcrumbs_menu("Key Settings")
        context.add_previous_state(self)
        
        while True:
            
            title = "Key Management"
            body_content = [
                "  1. Add New ZPK",
                "  2. Modify Existing ZPK",
                "  3. Delete Existing ZPK",
            ]
            commands = ["[B]ack"]
            page_info = "Menu"
            prompt = "Enter your choice: "

            choice = self._render_screen(context, title, body_content, commands, page_info, prompt)
            self.error = ""

            if choice == "1":
                return context.get_state('CreateKeyMenuState')
            elif choice == "2":
                return context.get_state('SelectKeyMenuState', action='modify')
            elif choice == "3":
                return context.get_state('SelectKeyMenuState', action='delete')
            elif choice == "b":
                return context.back_to_previous_state()
            else:
                self.error = "Invalid choice. Please try again."