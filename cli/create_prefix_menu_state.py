# file: cli/create_prefix_menu_state.py (CORRECTED)

import logging
import copy
from .State import State, clear_screen_full as clear_screen
from .ui import ui
from lib.colors import paint_connection, paint_footer, paint_body, paint_title, paint_message
from core.models import Prefix, BINValue
from lib.validators import is_valid_fiid_length, is_numeric, is_valid_bin_length
from lib.log import get_logger, trace_calls

logger = get_logger(__name__)


class CreatePrefixMenuState(State):

    @trace_calls
    def __init__(self):
        self._reset_state()

    @trace_calls
    def __eq__(self, other): return isinstance(other, CreatePrefixMenuState)

    @trace_calls
    def _reset_state(self):
        self.page = 0
        self.error = ""
        self.is_editing = False
        self.temp_data = {'fiid': '', 'bins': []}

    @trace_calls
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

    @trace_calls
    def handle_input(self, context):
        self._reset_state()
        self.is_editing = context.editing_manager is not None
        
        if self.is_editing:
            prefix_obj = context.active_work_in_progress
            self.temp_data['fiid'] = prefix_obj.fiid
            self.temp_data['bins'] = [b.to_dict() for b in prefix_obj.bins]
        
        if self.is_editing:
            bank_name = next((b.name for b in context.bank_manager.data if b.fiid == prefix_obj.fiid), "Unknown Bank")
            breadcrumb = f"FIID: {prefix_obj.fiid} ({bank_name})"
        else:
            breadcrumb = "Create Prefix"
        context.add_breadcrumbs_menu(breadcrumb)
        context.add_previous_state(self)

        request_to_exit = False
        try:
            while not request_to_exit:
                exit_signal = None
                if self.page == 0: exit_signal = self._page_get_fiid(context)
                elif self.page == 1: exit_signal = self._page_manage_bins(context)
                elif self.page == 2: exit_signal = self._page_confirm(context)
                else: exit_signal = 'back'

                if exit_signal == 'back':
                    request_to_exit = True
                elif exit_signal == 'save_and_back':
                    context.active_work_in_progress = Prefix.from_dict(self.temp_data)
                    context.save_active_prefix()
                    print("\nPrefix configuration saved successfully!")
                    input("Press Enter to continue...")
                    request_to_exit = True

            return context.back_to_previous_state()
        finally:
            context.discard_active_work()

    @trace_calls
    def _page_get_fiid(self, context):
        if self.is_editing:
            self.page += 1
            return None

        title = "Step 1 of 2: Select FIID"
        available_fiids = [b.fiid for b in context.bank_manager.data]
        existing_prefix_fiids = [p.fiid for p in context.prefix_manager.data]
        fiids_to_select = sorted([f for f in available_fiids if f not in existing_prefix_fiids])
        
        if not fiids_to_select:
            body = ["  All available FIIDs already have a Prefix configuration."]
            self._render_screen(context, title, body, ["[B]ack"], "Info", "Press Enter to return...")
            return 'back'

        body = ["  Please select an FIID to configure:"]
        for i, fiid in enumerate(fiids_to_select):
            bank_name = next((b.name for b in context.bank_manager.data if b.fiid == fiid), "")
            body.append(f"  {i+1}. {fiid} ({bank_name})")

        commands = ["[B]ack (Cancel)"]
        page_info = "Select FIID"
        prompt = "Enter choice: "
        
        choice = self._render_screen(context, title, body, commands, page_info, prompt)
        self.error = ""
        if choice.lower() == 'b': return 'back'

        try:
            index = int(choice) - 1
            if 0 <= index < len(fiids_to_select):
                self.temp_data['fiid'] = fiids_to_select[index]
                self.page += 1
                return None
            else:
                self.error = "Invalid selection."
        except ValueError:
            self.error = "Invalid selection."
        return None

    @trace_calls
    def _page_manage_bins(self, context):
        title = f"Step 2 of 2: Manage BINs for FIID '{self.temp_data['fiid']}'"
        
        body = ["  Configured BINs:"]
        if not self.temp_data['bins']:
            body.append("    (No BINs added yet)")
        else:
            sorted_bins = sorted(self.temp_data['bins'], key=lambda b: b['digits'])
            for b_dict in sorted_bins:
                body.append(f"    - {b_dict['digits']}")

        action_hint = "Actions: /[A]dd BIN, /[D]elete BIN"
        prev_command = "[P]rev Step" if not self.is_editing else None
        # --- THE FIX: Added [B]ack (Cancel) to the commands ---
        commands = [cmd for cmd in [prev_command, "[D]one", "[B]ack (Cancel)"] if cmd]

        page_info = "Manage BINs"
        prompt = "Enter Action or Command: "
        
        choice = self._render_screen(context, title, body, commands, page_info, prompt, action_hint=action_hint)
        self.error = ""

        if choice.lower() == 'd': self.page += 1; return None
        if choice.lower() == 'b': return 'back'
        if choice.lower() == 'p' and not self.is_editing: self.page -= 1; return None

        if choice.lower().startswith('/a'):
            self._add_bin_flow(context, title, body)
        elif choice.lower().startswith('/d'):
            self._delete_bin_flow(context, title, body)
        elif choice.isdigit():
            self._add_bin(context, choice)
        else:
            self.error = "Invalid input."
        
        return None

    @trace_calls
    def _page_confirm(self, context):
        title = None
        body = [
            "  You are about to save this Prefix configuration:", "",
            f"    FIID: {self.temp_data.get('fiid')}",
            f"    BINs ({len(self.temp_data.get('bins',[]))}): {', '.join(b['digits'] for b in sorted(self.temp_data.get('bins',[]), key=lambda b: b['digits']))}"
        ]
        commands = ["[Y]es (Save)", "[N]o (Discard)"]
        page_info = "Final Confirmation"
        prompt = "Save these changes?: "

        choice = self._render_screen(context, title, body, commands, page_info, prompt)
        self.error = ""
        
        if choice.lower() in ['y', 'yes']: return 'save_and_back'
        if choice.lower() in ['n', 'no']: return 'back'
        
        self.error = "Invalid choice."
        return None

    @trace_calls
    def _add_bin_flow(self, context, title, body):
        bin_to_add = self._render_screen(context, title, body, ["[B]ack"], "Add BIN", "Enter new BIN to add: ")
        if bin_to_add.lower() != 'b': self._add_bin(context, bin_to_add)

    @trace_calls
    def _delete_bin_flow(self, context, title, body):
        if not self.temp_data['bins']: self.error = "No BINs to delete."; return
        bin_to_delete = self._render_screen(context, title, body, ["[B]ack"], "Delete BIN", "Enter BIN to delete: ")
        if bin_to_delete.lower() == 'b': return
        original_len = len(self.temp_data['bins'])
        self.temp_data['bins'] = [b for b in self.temp_data['bins'] if b['digits'] != bin_to_delete]
        if len(self.temp_data['bins']) == original_len: self.error = f"BIN '{bin_to_delete}' not found in the list."

    @trace_calls
    def _add_bin(self, context, bin_digits: str):
        try:
            new_bin = BINValue(digits=bin_digits)
            for prefix in context.prefix_manager.data:
                if self.is_editing and prefix.fiid == self.temp_data['fiid']: continue
                existing_bins = [b.digits for b in prefix.bins]
                if new_bin.digits in existing_bins: raise ValueError(f"BIN '{bin_digits}' is already assigned to FIID '{prefix.fiid}'.")
            current_bins = [b['digits'] for b in self.temp_data['bins']]
            if new_bin.digits in current_bins:
                raise ValueError(f"BIN '{bin_digits}' already exists for this FIID.")
            self.temp_data['bins'].append(new_bin.to_dict())
        except (ValueError, TypeError) as e: self.error = str(e)