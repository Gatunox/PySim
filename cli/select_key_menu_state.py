# file: cli/select_key_menu_state.py (CORRECTED)

import logging
import math
from .State import State, clear_screen_full as clear_screen
from .ui import ui
from lib.colors import paint_connection, paint_footer, paint_body, paint_title, paint_message
from lib.crypto import calculate_kcv
from lib.log import get_logger, trace_calls

logger = logging.getLogger(__name__)


class SelectKeyMenuState(State):
    """A multi-phase state to select a FIID, then a ZPK for modification or deletion."""

    @trace_calls
    def __init__(self, action: str):
        self._reset_state()
        self.action = action

    @trace_calls
    def __eq__(self, other):
        return isinstance(other, SelectKeyMenuState) and self.action == other.action

    @trace_calls
    def _reset_state(self):
        self.phase = 0
        self.error = ""
        self.list_page = 0
        self.selected_fiid = None
        self.selected_keys_object = None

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
        breadcrumb = f"{self.action.title()} ZPK"
        context.add_breadcrumbs_menu(breadcrumb)
        context.add_previous_state(self)

        if self.phase == 0:
            self._reset_state()
        
        request_to_exit = False
        next_state = self
        while not request_to_exit:
            exit_signal = None
            if self.phase == 0: exit_signal = self._phase_select_fiid(context)
            elif self.phase == 1: exit_signal = self._phase_select_zpk(context)
            else: exit_signal = 'back'

            if exit_signal == 'back':
                request_to_exit = True
                next_state = context.back_to_previous_state()
            elif exit_signal == 'completed':
                request_to_exit = True
                next_state = context.back_to_previous_state()
            elif exit_signal == 'go_to_create':
                request_to_exit = True
                next_state = context.get_state('CreateKeyMenuState', fiid=self.selected_fiid)

        return next_state

    @trace_calls
    def _phase_select_fiid(self, context):
        fiids_with_keys = sorted([k.fiid for k in context.key_manager.data if k.zpks])
        
        if not fiids_with_keys:
            title = ""
            body = [f"  No ZPKs have been configured yet."]
            prompt = "Press Enter to return..."
            self._render_screen(context, title, body, ["[B]ack"], "Info", prompt)
            return 'back'
        # --- END OF FIX ---

        total_pages = math.ceil(len(fiids_with_keys) / ui.page_size(10)) or 1
        start_index = self.list_page * ui.page_size(10)
        fiids_on_page = fiids_with_keys[start_index : start_index + ui.page_size(10)]
        
        title = f"Step 1 of 2: Select FIID to {self.action.title()}"
        body = []
        for i, fiid in enumerate(fiids_on_page, start=start_index):
            bank_name = next((b.name for b in context.bank_manager.data if b.fiid == fiid), "Unknown Bank")
            body.append(f"  {i+1}. {fiid} ({bank_name})")

        nav_group = "[P]rev Page  [N]ext Page" if total_pages > 1 else None
        commands = [nav_group, "[B]ack"]
        page_info = "Select FIID"
        pagination_text = f"Page {self.list_page + 1}/{total_pages}"
        prompt = "Enter choice or command: "

        choice_str = self._render_screen(context, title, body, commands, page_info, prompt, body_top_right_text=pagination_text)
        self.error = ""
        choice = choice_str.lower()
        
        if choice == 'b': return 'back'
        if choice == 'p' and self.list_page > 0: self.list_page -= 1; return None
        if choice == 'n' and self.list_page < total_pages - 1: self.list_page += 1; return None

        try:
            index = int(choice) - 1
            if 0 <= index < len(fiids_with_keys):
                self.selected_fiid = fiids_with_keys[index]
                self.selected_keys_object = next((k for k in context.key_manager.data if k.fiid == self.selected_fiid), None)
                self.list_page = 0
                self.phase += 1
            else:
                self.error = "Invalid selection number."
        except ValueError:
            self.error = "Invalid command."
        return None

    @trace_calls
    def _phase_select_zpk(self, context):
        zpk_list = self.selected_keys_object.zpks
        total_pages = math.ceil(len(zpk_list) / ui.page_size(10)) or 1
        start_index = self.list_page * ui.page_size(10)
        zpks_on_page = zpk_list[start_index : start_index + ui.page_size(10)]
        
        title = f"Step 2 of 2: Select ZPK to {self.action.title()}"
        body = []
        for i, zpk_obj in enumerate(zpks_on_page, start=start_index):
            kcv, _ = calculate_kcv(zpk_obj.digits)
            body.append(f"  {i+1}. {zpk_obj.digits} (KCV: {kcv})")

        nav_group = "[P]rev Page  [N]ext Page" if total_pages > 1 else None
        commands = [nav_group, "[B]ack"]
        page_info = "Select ZPK"
        pagination_text = f"Page {self.list_page + 1}/{total_pages}"
        prompt = "Enter choice or command: "

        choice_str = self._render_screen(context, title, body, commands, page_info, prompt, body_top_right_text=pagination_text)
        self.error = ""
        choice = choice_str.lower()
        
        if choice == 'b': return 'back'
        if choice == 'p' and self.list_page > 0: self.list_page -= 1; return None
        if choice == 'n' and self.list_page < total_pages - 1: self.list_page += 1; return None

        try:
            index = int(choice) - 1
            if 0 <= index < len(zpk_list):
                zpk_to_action = zpk_list[index]
                if self.action == 'delete' or self.action == 'modify':
                    delete_result = self._handle_delete(context, zpk_to_action)
                    if delete_result == 'deleted_for_modify':
                        return 'go_to_create'
                    elif delete_result == 'deleted':
                        return 'completed'
                    else:
                        return None
            else:
                self.error = "Invalid selection number."
        except ValueError:
            self.error = "Invalid command."
        return None

    @trace_calls
    def _handle_delete(self, context, zpk_obj):
        """Returns 'deleted', 'deleted_for_modify', or 'cancelled'."""
        title = None
        action_text = "delete"
        if self.action == 'modify':
            action_text = "delete as the first step of modification"

        body = [f"  You are about to {action_text} the key:", f"  {zpk_obj.digits}"]
        
        commands = ["[B]ack (Cancel)"]
        page_info = "Delete Confirmation"
        action_hint = "WARNING: This action cannot be undone."
        prompt = "Type 'delete' to confirm: "
        
        context.add_breadcrumbs_menu(f"FIID: {self.selected_keys_object.fiid} - {zpk_obj.digits}")  # the path names the item
        choice = self._render_screen(context, title, body, commands, page_info, prompt, action_hint=action_hint)
        context.pop_breadcrumbs_menu()
        
        if choice == 'delete':
            self.selected_keys_object.zpks.remove(zpk_obj)
            if not self.selected_keys_object.zpks:
                context.key_manager.data.remove(self.selected_keys_object)
            context.key_manager.save()
            
            print(f"\nKey deleted successfully.")
            input("Press Enter to continue...")

            if self.action == 'modify':
                return 'deleted_for_modify'
            else:
                return 'deleted'
        else:
            self.error = "Deletion cancelled."
            return 'cancelled'