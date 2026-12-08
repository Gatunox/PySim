# file: cli/create_bank_menu_state.py (CORRECTED)

import logging
import copy
from .State import State, clear_screen_full as clear_screen
from .ui import ui
from lib.colors import paint_connection, paint_footer, paint_body, paint_title, paint_message
from core.models import Bank
from lib.validators import is_valid_fiid_length
from lib.log import get_logger, trace_calls

logger = get_logger(__name__)


class CreateBankMenuState(State):

    @trace_calls
    def __init__(self):
        self._reset_state()

    @trace_calls
    def __eq__(self, other): return isinstance(other, CreateBankMenuState)

    @trace_calls
    def _reset_state(self):
        self.page = 0
        self.error = ""
        self.is_editing = False
        self.temp_data = {'name': '', 'fiid': ''}

    @trace_calls
    def _render_screen(self, context, title, body_content, commands, page_info, prompt):
        clear_screen(); print(f"Connection status: {paint_connection(context.get_connection_status())}\n"); print(context.get_breadcrumbs_menu()); print("-" * ui.columns)
        hint_line_content = ""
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

    @trace_calls
    def handle_input(self, context):
        self._reset_state()
        self.is_editing = context.editing_manager is not None
        
        if self.is_editing:
            self.temp_data = context.active_work_in_progress.to_dict()
        
        breadcrumb = f"{self.temp_data['name']} (FIID: {self.temp_data['fiid']})" if self.is_editing else "Create Bank"
        context.add_breadcrumbs_menu(breadcrumb)
        context.add_previous_state(self)

        request_to_exit = False
        try:
            while not request_to_exit:
                exit_signal = None
                if self.page == 0: exit_signal = self._page_get_name(context)
                elif self.page == 1: exit_signal = self._page_get_fiid(context)
                elif self.page == 2: exit_signal = self._page_confirm(context)
                else: exit_signal = 'back'

                if exit_signal == 'back':
                    request_to_exit = True
                elif exit_signal == 'save_and_back':
                    try:
                        context.active_work_in_progress = Bank(**self.temp_data)
                        context.save_active_bank()
                        print("\nBank saved successfully!")
                        input("Press Enter to continue...")
                    except (ValueError, TypeError) as e:
                        print(f"\nError: {e}")
                        input("Press Enter to continue...")
                    request_to_exit = True
            
            return context.back_to_previous_state()
        finally:
            context.discard_active_work()

    @trace_calls
    def _page_get_name(self, context):
        title = "Step 1 of 2: Enter Bank Name"
        current_val = self.temp_data.get('name', '')
        body = [f"  Bank Name: {current_val}"]
        
        nav_cmds = ["[N]ext Step"] if self.is_editing and current_val else []
        commands = nav_cmds + ["[B]ack (Cancel)"]
        
        page_info = "Field Entry"
        prompt = "Enter a unique bank name: "
        choice = self._render_screen(context, title, body, commands, page_info, prompt)
        self.error = ""
        if choice.lower() == 'b': return 'back'
        if choice.lower() == 'n' and self.is_editing:
            self.page += 1; return None

        value = choice if choice else current_val
        if not value.strip():
            self.error = "Bank name cannot be empty."; return None

        original_name = ""
        if self.is_editing:
            original_name = context.editing_manager.data[context.editing_item_index].name
        
        other_names = [b.name for b in context.bank_manager.data if b.name != original_name]
        if value in other_names:
            self.error = f"A bank named '{value}' already exists."; return None
        
        self.temp_data['name'] = value
        self.page += 1; return None

    @trace_calls
    def _page_get_fiid(self, context):
        title = f"Step 2 of 2: Enter FIID for '{self.temp_data.get('name')}'"
        current_val = self.temp_data.get('fiid', '')
        body = [f"  FIID (4 digits): {current_val}"]
        
        nav_cmds = ["[P]rev Step"]
        if current_val: nav_cmds.append("[D]one")
        commands = ["  ".join(nav_cmds), "[B]ack (Cancel)"]

        page_info = "Field Entry"
        prompt = "Enter value or command: "
        choice = self._render_screen(context, title, body, commands, page_info, prompt)
        self.error = ""
        if choice.lower() == 'b': return 'back'
        if choice.lower() == 'p': self.page -= 1; return None
        if choice.lower() == 'd' and current_val:
            self.page += 1; return None
        
        value = choice if choice else current_val
        
        # --- THE FIX: Check for empty value first ---
        if not value.strip():
            self.error = "FIID cannot be empty."
            return None

        try:
            is_valid_fiid_length(value)
            
            original_fiid = ""
            if self.is_editing:
                original_fiid = context.editing_manager.data[context.editing_item_index].fiid

            other_fiids = [b.fiid for b in context.bank_manager.data if b.fiid != original_fiid]
            if value in other_fiids:
                raise ValueError(f"The FIID '{value}' is already in use.")

            self.temp_data['fiid'] = value
            self.page += 1; return None
        except ValueError as e:
            self.error = str(e); return None

    @trace_calls
    def _page_confirm(self, context):
        title = None
        body = ["  Please review the bank details:", "", f"    Bank Name: {self.temp_data.get('name')}", f"    FIID:      {self.temp_data.get('fiid')}"]
        commands = ["[Y]es (Save)", "[N]o (Discard)"]
        page_info = "Final Confirmation"
        prompt = "Would you like to save this bank?: "

        choice = self._render_screen(context, title, body, commands, page_info, prompt)
        self.error = ""
        if choice.lower() in ['y', 'yes']: return 'save_and_back'
        if choice.lower() in ['n', 'no']: return 'back'
        self.error = "Invalid choice."
        return None