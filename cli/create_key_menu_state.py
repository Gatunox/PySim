# file: cli/create_key_menu_state.py (UPDATED)

import logging
import math
from .State import State, clear_screen_full as clear_screen
from .ui import ui
from lib.colors import paint_connection, paint_footer, paint_body, paint_title, paint_message
from core.models import ZPKValue, Keys
from lib.validators import is_valid_zpk_length, is_hexadecimal
from lib.crypto import calculate_kcv
from lib.log import get_logger, trace_calls

logger = logging.getLogger(__name__)


class CreateKeyMenuState(State):
    @trace_calls
    def __init__(self, fiid: str = None):
        self._reset_state()
        # --- THE FIX: Accept an optional pre-selected FIID ---
        if fiid:
            self.selected_fiid = fiid
            self.page = 1 # Skip the FIID selection page

    @trace_calls
    def __eq__(self, other):
        return isinstance(other, CreateKeyMenuState)

    @trace_calls
    def _reset_state(self):
        self.page = 0
        self.error = ""
        self.warning = ""
        self.list_page = 0
        self.selected_fiid = None
        self.new_zpk_value = ""
        self.kcv = ""

    @trace_calls
    def _render_screen(self, context, title, body_content, commands, page_info, prompt, body_top_right_text=None, action_hint=None):
        """Renders the entire UI screen based on the Golden Rule specification."""
        clear_screen()
        print(f"Connection status: {paint_connection(context.get_connection_status())}\n")
        print(context.get_breadcrumbs_menu()); print("-" * ui.columns)
        
        hint_line_content = f"{self.warning or action_hint or ''}"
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
        logger.debug("handle_input for CreateKeyMenuState")
        context.add_breadcrumbs_menu("Add ZPK")
        context.add_previous_state(self)

        # Do not reset state here, as __init__ sets it up
        
        request_to_exit = False
        next_state = self
        while not request_to_exit:
            exit_signal = None
            if self.page == 0: exit_signal = self._page_select_fiid(context)
            elif self.page == 1: exit_signal = self._page_get_zpk(context)
            elif self.page == 2: exit_signal = self._page_confirm(context)
            else: exit_signal = 'back'
            
            if exit_signal == 'back':
                request_to_exit = True
                next_state = context.back_to_previous_state()
            elif exit_signal == 'save_and_back':
                keys_object = next((k for k in context.key_manager.data if k.fiid == self.selected_fiid), None)
                if keys_object is None:
                    keys_object = Keys(fiid=self.selected_fiid)
                    context.key_manager.data.append(keys_object)
                
                zpk_to_add = ZPKValue(digits=self.new_zpk_value)
                keys_object.zpks.append(zpk_to_add)
                
                context.key_manager.save()
                print("\nNew ZPK added successfully!")
                input("Press Enter to continue...")
                request_to_exit = True
                next_state = context.back_to_previous_state()
                
        return next_state

    @trace_calls
    def _page_select_fiid(self, context):
        available_fiids = sorted(list(set([b.fiid for b in context.bank_manager.data])))
        
        if not available_fiids:
            title = "Add ZPK"
            body = ["  No Banks have been configured yet.", "  Please create a Bank from the Settings menu first."]
            self._render_screen(context, title, body, ["[B]ack"], "Error", "")
            input("Press Enter to continue...")
            return 'back'

        total_pages = math.ceil(len(available_fiids) / ui.page_size(10)) or 1
        start_index = self.list_page * ui.page_size(10)
        fiids_on_page = available_fiids[start_index : start_index + ui.page_size(10)]
        
        title = "Step 1 of 2: Select FIID"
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
        self.warning = ""
        choice = choice_str.lower()
        
        if choice == 'b': return 'back'
        if choice == 'p' and self.list_page > 0: self.list_page -= 1; return None
        if choice == 'n' and self.list_page < total_pages - 1: self.list_page += 1; return None

        try:
            index = int(choice) - 1
            if 0 <= index < len(available_fiids):
                self.selected_fiid = available_fiids[index]
                self.page += 1
            else:
                self.error = "Invalid selection number."
        except ValueError:
            self.error = "Invalid command."
        return None

    @trace_calls
    def _page_get_zpk(self, context):
        # --- THE FIX: Dynamic title based on context ---
        step_num = "1" if self.selected_fiid else "2"
        total_steps = "1" if self.selected_fiid else "2"
        title = f"Step {step_num} of {total_steps}: Enter ZPK"

        kcv_display = f"(KCV: {self.kcv})" if self.kcv else ""
        body = [f"  FIID: {self.selected_fiid}", f"  ZPK:  {self.new_zpk_value} {kcv_display}"]
        
        # --- THE FIX: Only show 'Prev Step' if it's possible ---
        nav_cmds = []
        if not self.selected_fiid:
            nav_cmds.append("[P]rev Step")
        if self.kcv: nav_cmds.append("[D]one")
        
        commands = [" | ".join(nav_cmds), "[B]ack (Cancel)"]

        page_info = "Field Entry"
        prompt = "Enter 32-character ZPK: "
        
        choice = self._render_screen(context, title, body, commands, page_info, prompt)
        self.error = ""
        self.warning = ""
        
        if choice.lower() == 'p': 
            if not self.selected_fiid: # Only allow 'prev' if not in modify-shortcut mode
                 self.page -= 1
            self.kcv = ""; self.new_zpk_value = ""; return None
        if choice.lower() == 'b': return 'back'
        if choice.lower() == 'd' and self.kcv: self.page += 1; return None

        try:
            if not is_valid_zpk_length(choice) or not is_hexadecimal(choice):
                raise ValueError("ZPK must be a 32-character hexadecimal string.")
            
            keys_object = next((k for k in context.key_manager.data if k.fiid == self.selected_fiid), None)
            if keys_object and choice.upper() in [z.digits for z in keys_object.zpks]:
                raise ValueError("This exact key already exists for this FIID.")
            
            self.new_zpk_value = choice.upper()
            self.kcv, self.warning = calculate_kcv(self.new_zpk_value)
            if self.kcv == "ERROR":
                self.error = self.warning
                self.kcv = ""
                self.warning = ""

        except ValueError as e:
            self.error = str(e)
            self.new_zpk_value = ""
            self.kcv = ""
        return None

    @trace_calls
    def _page_confirm(self, context):
        title = None
        body = [
            "  You are about to add the following key:", "",
            f"    FIID: {self.selected_fiid}",
            f"    ZPK:  {self.new_zpk_value}",
            f"    KCV:  {self.kcv}",
        ]
        
        nav_cmds = ["[Y]es (Save)", "[N]o (Discard)"]
        if not self.selected_fiid: # Only allow going back if not in modify-shortcut mode
             nav_cmds.append("[P]rev Step")

        commands = nav_cmds
        page_info = "Final Confirmation"
        prompt = "Save this key?: "

        choice = self._render_screen(context, title, body, commands, page_info, prompt, action_hint=self.warning)
        self.error = ""
        
        if choice.lower() == 'p': self.page -= 1; self.warning = ""; return None
        if choice.lower() in ['y', 'yes']: return 'save_and_back'
        if choice.lower() in ['n', 'no']: return 'back'
        
        self.error = "Invalid choice."
        return None