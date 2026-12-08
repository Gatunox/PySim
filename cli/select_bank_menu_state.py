# file: cli/select_bank_menu_state.py (CORRECTED)

import logging
import math
import copy
from .State import State, clear_screen_full as clear_screen
from .ui import ui
from lib.colors import paint_connection, paint_footer, paint_body, paint_title, paint_message
from lib.log import get_logger, trace_calls

logger = logging.getLogger(__name__)


class SelectBankMenuState(State):
    """A state for selecting a Bank from a paginated list for modification or deletion."""

    @trace_calls
    def __init__(self, action: str):
        self.action = action
        self.page = 0
        self.error = ""

    @trace_calls
    def __eq__(self, other):
        return isinstance(other, SelectBankMenuState) and self.action == other.action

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
        return input(f"{prompt}").strip()

    @trace_calls
    def handle_input(self, context):
        breadcrumb = f"{self.action.title()} Bank"
        context.add_breadcrumbs_menu(breadcrumb)
        context.add_previous_state(self)

        banks = sorted(context.bank_manager.data, key=lambda b: b.name)
        if not banks:
            title = f"{self.action.title()} Bank"
            body = [f"  No banks have been configured yet."]
            self._render_screen(context, title, body, ["[B]ack"], "Info", "Press Enter to return...")
            return context.back_to_previous_state()

        total_pages = math.ceil(len(banks) / ui.page_size(10)) or 1
        
        while True:
            self.error = ""
            start_index = self.page * ui.page_size(10)
            banks_on_page = banks[start_index : start_index + ui.page_size(10)]
            
            title = f"Select a Bank to {self.action.title()}"
            body = [f"  {i+1}. {bank.name} (FIID: {bank.fiid})" for i, bank in enumerate(banks_on_page, start=start_index)]

            nav_group = "[P]rev Page  [N]ext Page" if total_pages > 1 else None
            commands = [nav_group, "[B]ack"]
            page_info = "Select Bank"
            prompt = "Enter number or command: "
            pagination_text = f"Page {self.page + 1}/{total_pages}" if total_pages > 1 else ""

            choice_str = self._render_screen(context, title, body, commands, page_info, prompt, body_top_right_text=pagination_text)
            choice = choice_str.lower()
            
            if choice == 'b': return context.back_to_previous_state()
            if choice == 'p' and self.page > 0: self.page -= 1; continue
            if choice == 'n' and self.page < total_pages - 1: self.page += 1; continue

            try:
                selected_index = int(choice) - 1
                if 0 <= selected_index < len(banks):
                    bank_to_action = banks[selected_index]
                    if self.action == 'modify':
                        # --- THE FIX: Use the new centralized editing context ---
                        context.editing_manager = context.bank_manager
                        context.editing_item_index = selected_index
                        context.active_work_in_progress = copy.deepcopy(bank_to_action)
                        return context.get_state('CreateBankMenuState')
                    elif self.action == 'delete':
                        if self._handle_delete(context, bank_to_action):
                            return self.handle_input(context)
                        else:
                            continue
                else:
                    self.error = "Invalid selection number."
            except (ValueError, IndexError):
                self.error = "Invalid command."
        return context.back_to_previous_state()

    @trace_calls
    def _handle_delete(self, context, bank):
        # --- THE FIX: Updated UI elements to match spec ---
        title = None
        body = [f"  You are about to delete the bank '{bank.name}' (FIID: {bank.fiid})."]
        action_hint = "WARNING: This action cannot be undone."
        commands = ["[B]ack (Cancel)"]
        page_info = "Delete Confirmation"
        prompt = "Type 'delete' to confirm: "
        
        context.add_breadcrumbs_menu(f"{bank.name} (FIID: {bank.fiid})")  # the path names the item
        choice = self._render_screen(context, title, body, commands, page_info, prompt, action_hint=action_hint)
        context.pop_breadcrumbs_menu()
        # --- END OF FIX ---
        
        if choice.lower() == 'delete':
            context.bank_manager.delete_item(bank.name, 'name')
            print(f"\nBank '{bank.name}' deleted successfully.")
            input("Press Enter to continue...")
            return True
        else:
            print("\nDeletion cancelled.")
            input("Press Enter to continue...")
            return False