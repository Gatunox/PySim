# file: cli/select_prefix_menu_state.py (CORRECTED)

import logging
import math
import copy
from .State import State, clear_screen_full as clear_screen
from .ui import ui
from lib.colors import paint_connection, paint_footer, paint_body, paint_title, paint_message

logger = logging.getLogger(__name__)


class SelectPrefixMenuState(State):
    """A state for selecting a Prefix (by FIID) for modification or deletion."""

    def __init__(self, action: str):
        self._reset_state()
        self.action = action

    def __eq__(self, other):
        return isinstance(other, SelectPrefixMenuState) and self.action == other.action

    def _reset_state(self):
        self.error = ""
        self.list_page = 0

    def _render_screen(self, context, title, body_content, commands, page_info, prompt, body_top_right_text=None, action_hint=None):
        clear_screen(); print(f"Connection status: {paint_connection(context.get_connection_status())}\n"); print(context.get_breadcrumbs_menu()); print("-" * ui.columns)
        hint_line_content = f"{action_hint}" if action_hint else ""
        if self.error: second_to_last_line, last_line = hint_line_content, paint_message(self.error, ui.columns)
        else: second_to_last_line, last_line = "", hint_line_content
        main_content_height = ui.rows - 2; main_content = []
        if title: main_content.extend([paint_title(title), ""])
        main_content.extend(body_content)
        padding = main_content_height - len(main_content)
        if padding > 0: main_content.extend([""] * padding)
        full_body = main_content[:main_content_height] + [second_to_last_line, last_line]
        print("\n".join(paint_body(full_body))); print("-" * ui.columns)
        command_str = " | ".join(filter(None, commands)); footer_line = command_str.ljust(ui.columns - len(page_info)) + page_info
        print(paint_footer(footer_line)); return input(f"{prompt}").strip()

    def handle_input(self, context):
        breadcrumb = f"{self.action.title()} Prefix"
        context.add_breadcrumbs_menu(breadcrumb)
        context.add_previous_state(self)

        while True:
            prefixes = sorted(context.prefix_manager.data, key=lambda p: p.fiid)
            
            if not prefixes:
                title = f"{self.action.title()} Prefix"
                body = [f"  No Prefixes have been configured yet."]
                self._render_screen(context, title, body, ["[B]ack"], "Info", "Press Enter to return...")
                return context.back_to_previous_state()

            total_pages = math.ceil(len(prefixes) / ui.page_size(10)) or 1
            
            start_index = self.list_page * ui.page_size(10)
            prefixes_on_page = prefixes[start_index : start_index + ui.page_size(10)]
            
            title = f"Select a Prefix to {self.action.title()}"
            body = []
            for i, prefix in enumerate(prefixes_on_page, start=start_index):
                body.append(f"  {i+1}. {self._label(context, prefix)} - {len(prefix.bins)} BINs")

            nav_group = "[P]rev Page  [N]ext Page" if total_pages > 1 else None
            commands = [nav_group, "[B]ack"]
            page_info = "Select Prefix"
            pagination_text = f"Page {self.list_page + 1}/{total_pages}"
            prompt = "Enter choice or command: "

            choice_str = self._render_screen(context, title, body, commands, page_info, prompt, body_top_right_text=pagination_text)
            self.error = ""
            choice = choice_str.lower()
            
            if choice == 'b': return context.back_to_previous_state()
            if choice == 'p' and self.list_page > 0: self.list_page -= 1; continue
            if choice == 'n' and self.list_page < total_pages - 1: self.list_page += 1; continue

            try:
                index = int(choice) - 1
                if 0 <= index < len(prefixes):
                    prefix_to_action = prefixes[index]
                    # --- THE FIX: Implement the 'modify' action ---
                    if self.action == 'modify':
                        context.editing_manager = context.prefix_manager
                        context.editing_item_index = context.prefix_manager.data.index(prefix_to_action)  # index in the whole list, not the sorted one shown
                        context.active_work_in_progress = copy.deepcopy(prefix_to_action)
                        return context.get_state('CreatePrefixMenuState')
                    elif self.action == 'delete':
                        if self._handle_delete(context, prefix_to_action):
                            continue # Redisplay the (now updated) list
                        else:
                            return context.back_to_previous_state()
                else:
                    self.error = "Invalid selection number."
            except ValueError:
                self.error = "Invalid command."

    @staticmethod
    def _label(context, prefix) -> str:
        bank_name = next((b.name for b in context.bank_manager.data if b.fiid == prefix.fiid), "Unknown Bank")
        return f"FIID: {prefix.fiid} ({bank_name})"

    def _handle_delete(self, context, prefix):
        title = None
        body = [
            f"  You are about to delete the prefix for FIID '{prefix.fiid}'.",
            f"  This will remove the configuration for all {len(prefix.bins)} associated BINs."
        ]
        action_hint = "WARNING: This action cannot be undone."
        commands = ["[B]ack (Cancel)"]
        page_info = "Delete Confirmation"
        prompt = "Type 'delete' to confirm: "
        
        context.add_breadcrumbs_menu(self._label(context, prefix))  # the path names the item
        choice = self._render_screen(context, title, body, commands, page_info, prompt, action_hint=action_hint)
        context.pop_breadcrumbs_menu()
        
        if choice.lower() == 'delete':
            context.prefix_manager.delete_item(prefix.fiid, 'fiid')
            print(f"\nPrefix for FIID '{prefix.fiid}' deleted successfully.")
            input("Press Enter to continue...")
            return True
        else:
            print("\nDeletion cancelled.")
            input("Press Enter to continue...")
            return False