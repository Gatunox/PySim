# file: cli/key_settings_menu_state.py (CREATED/UPDATED)

import logging
from .State import State, clear_screen_full as clear_screen
from .ui import ui
from lib.colors import paint_connection, paint_footer, paint_body, paint_title, paint_message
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
        clear_screen()
        print(f"Connection status: {paint_connection(context.get_connection_status())}\n")
        print(context.get_breadcrumbs_menu()); print("-" * ui.columns)
        
        hint_line_content = f"{action_hint}" if action_hint else ""
        if self.error:
            second_to_last_line = hint_line_content
            last_line = paint_message(self.error, ui.columns)
        else:
            second_to_last_line = ""
            last_line = hint_line_content
        
        main_content_height = ui.rows - 2
        main_content = []
        if title: main_content.extend([paint_title(title), ""])
        main_content.extend(body_content)
        padding = main_content_height - len(main_content)
        if padding > 0: main_content.extend([""] * padding)
        
        full_body = main_content[:main_content_height]
        full_body.append(second_to_last_line)
        full_body.append(last_line)
        
        print("\n".join(paint_body(full_body)))
        
        print("-" * ui.columns)
        command_str = " | ".join(filter(None, commands))
        footer_line = command_str.ljust(ui.columns - len(page_info)) + page_info
        print(paint_footer(footer_line))
        return input(f"{prompt}").strip().lower()

    @trace_calls
    def handle_input(self, context):
        context.add_breadcrumbs_menu("Key Settings")
        context.add_previous_state(self)
        
        while True:
            self.error = ""
            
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