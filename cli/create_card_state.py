# file: cli/create_card_state.py (CORRECTED)

import logging
import copy
import math
from .State import State, clear_screen_full as clear_screen
from .ui import ui
from lib.colors import paint_connection, paint_footer, paint_body, paint_title, paint_message
from core.models import Card, CardType, CardEMVData
from lib.emv_definitions import CARD_BRANDS
from lib.validators import (
    is_valid_pan, is_valid_expiry, is_valid_cvv,
    is_valid_atc, is_valid_crypto_version, is_valid_hex_key,
    is_hexadecimal
)
from lib.log import get_logger, trace_calls

logger = get_logger(__name__)


class CreateCardState(State):
    @trace_calls
    def __init__(self):
        self._reset_state()

    @trace_calls
    def __eq__(self, other): return isinstance(other, CreateCardState)

    @trace_calls
    def _reset_state(self):
        self.dynamic_fields = []
        self.page = 0
        self.confirm_page_index = 0
        self.field_index = 0
        self.field_index_changed = False
        self.error = ""
        self.temp_data = {}
        self.is_editing = False

    @trace_calls
    def _render_screen(self, context, title, body_content, commands, page_info, prompt, body_top_right_text=None, action_hint=None):
        clear_screen(); print(f"Connection status: {paint_connection(context.get_connection_status())}\n"); print(context.get_breadcrumbs_menu()); print("-" * ui.columns)
        hint_line_content = f"{action_hint}" if action_hint else ""
        if self.error: second_to_last_line, last_line = hint_line_content, paint_message(self.error, ui.columns)
        else: second_to_last_line, last_line = "", hint_line_content
        main_content_height = ui.rows - 2; main_content = []
        if title: main_content.extend([paint_title(title), ""])
        if body_top_right_text and body_content:
            first_line = body_content[0] if body_content else ""
            padded_first_line = first_line.ljust(ui.columns - len(body_top_right_text)) + body_top_right_text
            main_content.append(padded_first_line)
            main_content.extend(body_content[1:])
        else:
            main_content.extend(body_content)
        padding = main_content_height - len(main_content)
        if padding > 0: main_content.extend([""] * padding)
        full_body = main_content[:main_content_height] + [second_to_last_line, last_line]
        print("\n".join(paint_body(full_body))); print("-" * ui.columns)
        command_str = " | ".join(filter(None, commands)); footer_line = command_str.ljust(ui.columns - len(page_info)) + page_info
        print(paint_footer(footer_line)); return input(f"{prompt}").strip()

    @trace_calls
    def handle_input(self, context):
        logger.debug("handle_input for CreateCardState")
        self._reset_state()
        self.is_editing = context.editing_manager is not None
        
        if self.is_editing:
            self.temp_data = context.active_work_in_progress
        else:
            self.temp_data = {
                'name': '', 'pan': '', 'expiry_date': '', 'card_type': CardType.OTHER.name, 'emv_data': {}
            }

        self._build_dynamic_fields()

        breadcrumb = self.temp_data['name'] if self.is_editing else "Create Card"
        context.add_breadcrumbs_menu(breadcrumb)
        context.add_previous_state(self)

        request_to_exit = False
        try:
            while not request_to_exit:
                exit_signal = None
                if self.page == 0: exit_signal = self._page_field_entry(context)
                elif self.page == 1: exit_signal = self._page_confirm(context)
                else: exit_signal = 'back'
                
                if exit_signal == 'back':
                    request_to_exit = True
                elif exit_signal == 'save_and_back':
                    self._build_and_save_card(context)
                    request_to_exit = True
            
            return context.back_to_previous_state()
        finally:
            context.discard_active_work()
            
    @trace_calls
    def _build_dynamic_fields(self):
        def validate_discretionary_data(data_to_validate):
            """Validator for discretionary data based on Track 2 format constraints."""
            if not data_to_validate.isdigit():
                raise ValueError("Discretionary Data must only contain digits.")

            pan = self.temp_data.get('pan', '')
            if not pan:
                raise ValueError("PAN is required to calculate max length. Please go back and enter a PAN.")

            max_len = 37 - (len(pan) + 1 + 4 + 3)
            if len(data_to_validate) > max_len:
                raise ValueError(f"Discretionary Data is too long. Max length is {max_len} for the current PAN.")

        base_fields = [
            ('name', 'Card Name', '_handle_text_input', lambda x: x.strip() != "", False),
            ('card_brand', 'Card Brand', '_handle_product_selection', None, False),
            ('pan', 'PAN', '_handle_text_input', is_valid_pan, False),
            ('expiry_date', 'Expiry (YYMM)', '_handle_text_input', is_valid_expiry, False),
            ('cvv', 'CVV', '_handle_text_input', is_valid_cvv, True),
            ('service_code', 'Service Code', '_handle_text_input', lambda x: len(x) == 3 and x.isdigit(), False),
            ('discretionary_data', 'Discretionary Data', '_handle_text_input', validate_discretionary_data, True),
        ]
        emv_fields = [
            ('atc', 'ATC', '_handle_text_input', is_valid_atc, True),
            ('crypto_ver', 'Cryptogram Ver', '_handle_text_input', is_valid_crypto_version, True),
            ('issuer_app_data', 'Issuer App Data (Hex)', '_handle_text_input', is_hexadecimal, True),
            ('icvv', 'iCVV', '_handle_text_input', is_valid_cvv, True),
            ('ac_key', 'AC Key', '_handle_text_input', is_valid_hex_key, True),
            ('smi_key', 'SMI Key', '_handle_text_input', is_valid_hex_key, True),
            ('smc_key', 'SMC Key', '_handle_text_input', is_valid_hex_key, True),
        ]
        self.dynamic_fields = base_fields
        s_code = self.temp_data.get('service_code', '')
        if s_code and s_code.startswith(('2', '6')): self.dynamic_fields.extend(emv_fields)
        self.field_index_changed = False

    @trace_calls
    def _rebuild_fields_and_preserve_index(self):
        current_key = self.dynamic_fields[self.field_index][0]
        self._build_dynamic_fields()
        try: self.field_index = [f[0] for f in self.dynamic_fields].index(current_key)
        except ValueError:
            if self.field_index >= len(self.dynamic_fields): self.field_index = len(self.dynamic_fields) - 1

    @trace_calls
    def _build_and_save_card(self, context):
        emv_dict = {}
        emv_keys = ['aid', 'app_name', 'atc', 'crypto_ver', 'issuer_app_data', 'icvv', 'ac_key', 'smi_key', 'smc_key']
        
        temp_data_copy = self.temp_data.copy()
        for key in temp_data_copy:
            if key in emv_keys:
                emv_dict[key] = self.temp_data.pop(key)

        self.temp_data['emv_data'] = emv_dict
        self.temp_data.pop('card_brand', None)
        try:
            card_to_save = Card.from_dict(self.temp_data.copy())
            context.active_work_in_progress = card_to_save
            context.save_active_card()
            print("\nCard saved successfully!")
        except (ValueError, TypeError) as e: print(f"\nError creating card: {e}")
        input("Press Enter to continue...")

    @trace_calls
    def _page_field_entry(self, context):
        if self.field_index_changed:
            self._rebuild_fields_and_preserve_index()
        
        if self.field_index >= len(self.dynamic_fields):
            self.page = 1
            return None

        key, prompt, handler_name, validator, optional = self.dynamic_fields[self.field_index]
        handler_func = getattr(self, handler_name)
        return handler_func(context, key, prompt, validator, optional)

    @trace_calls
    def _handle_text_input(self, context, key, prompt, validator, optional):
        title = f"Field {self.field_index + 1} of {len(self.dynamic_fields)}: {prompt}"
        current_val = self.temp_data.get(key, '')
        body = [f"  {prompt}: {current_val}"]
        
        nav_group = []
        if self.field_index > 0: nav_group.append("[P]rev Field")
        if self.field_index < len(self.dynamic_fields) - 1: nav_group.append("[N]ext Field")
        
        commands = ["  ".join(nav_group) if nav_group else None]
        # --- THE FIX: Only show [S]kip when creating, not when editing ---
        if optional and not self.is_editing:
            commands.append("[S]kip")
        if self.is_editing:
            commands.append("[D]one (Confirm)")
        commands.append("[B]ack (Discard)")
        
        page_info = "Field Entry"
        choice = self._render_screen(context, title, body, commands, page_info, "Enter value or command: ")
        self.error = ""
        
        if self.is_editing and choice.lower() == 'd':
            self.page = 1; return None
        if choice.lower() == 'b': return 'back'
        # Skippping is only valid in create mode.
        if optional and not self.is_editing and choice.lower() == 's':
            self.temp_data.pop(key, None); self.field_index += 1; return None
        if choice.lower() == 'p' and self.field_index > 0: self.field_index -= 1; return None
        if choice.lower() == 'n' and self.field_index < len(self.dynamic_fields) - 1:
            if not self.temp_data.get(key, '') and not optional: self.error = "Value is required to proceed."; return None
            self.field_index += 1; return None
            
        value_to_set = choice if choice else current_val
        if not value_to_set and not optional:
            self.error = f"{prompt} cannot be empty."; return None

        if value_to_set:
            if validator:
                try: validator(value_to_set)
                except ValueError as e: self.error = str(e); return None
            if key == 'name':
                original_name = context.editing_manager.data[context.editing_item_index].name if self.is_editing else ""
                other_names = [c.name for c in context.card_manager.data if c.name != original_name]
                if value_to_set in other_names:
                    self.error = "A card with this name already exists."; return None
            
            self.temp_data[key] = value_to_set
            if key == 'service_code': self.field_index_changed = True
        
        if not self.is_editing:
            self.field_index += 1
        return None

    @trace_calls
    def _handle_product_selection(self, context, key, prompt, validator, optional):
        title = f"Field {self.field_index + 1} of {len(self.dynamic_fields)}: {prompt}"
        current_val = self.temp_data.get('card_brand', 'Not Set')
        body = [f"  {prompt}: {current_val}"]
        
        nav_group = []
        if self.field_index > 0: nav_group.append("[P]rev Field")
        if self.field_index < len(self.dynamic_fields) - 1: nav_group.append("[N]ext Field")
        
        commands = ["  ".join(nav_group) if nav_group else None]
        if self.is_editing: commands.append("[D]one (Confirm)")
        commands.append("[B]ack (Discard)")

        action_hint = "Actions: /[S]elect Brand"
        page_info = "Field Entry"
        choice = self._render_screen(context, title, body, commands, page_info, "Enter command: ", action_hint=action_hint)
        self.error = ""
        
        if self.is_editing and choice.lower() == 'd':
            self.page = 1; return None
        if choice.lower() == 'b': return 'back'
        if choice.lower() == 'p' and self.field_index > 0: self.field_index -= 1
        elif choice.lower() == 'n' and self.field_index < len(self.dynamic_fields) - 1:
            if not self.temp_data.get('card_brand'): self.error = "A Card Brand must be selected."; return None
            self.field_index += 1
        elif choice.lower() == '/s': # Handle as slash command
            selection = self._select_from_list(context, "Card Brand")
            if selection:
                product_details = next(p for p in CARD_BRANDS if p[0] == selection)
                _, card_type_char, aid, app_name = product_details
                self.temp_data.update({'card_brand': selection, 'card_type': CardType(card_type_char).name, 'aid': aid, 'app_name': app_name})
                if not self.is_editing:
                    self.field_index += 1
        else: self.error = "Invalid command."

        if not self.is_editing and self.field_index >= len(self.dynamic_fields):
            self.page = 1
        return None

    @trace_calls
    def _select_from_list(self, context, prompt):
        list_page = 0; options = [prod[0] for prod in CARD_BRANDS]
        total_pages = math.ceil(len(options) / ui.page_size(10)) or 1
        while True:
            title = f"Select a {prompt}"
            start = list_page * ui.page_size(10); page_opts = options[start : start + ui.page_size(10)]
            current_val = self.temp_data.get('card_brand')
            body = [f"  Current Selection: {current_val or 'Not Set'}", ""]
            for i, name in enumerate(page_opts, start=start): body.append(f"  {i+1}. {name}")
            
            nav_group = "[P]rev Page  [N]ext Page" if total_pages > 1 else None
            commands = [nav_group, "[C]ancel"]
            page_info = f"Page {list_page+1}/{total_pages}"
            choice = self._render_screen(context, title, body, commands, page_info, "Enter number or command: ")
            self.error = ""
            if choice.lower() == 'c': return None
            if choice.lower() in ['p', 'prev'] and list_page > 0: list_page -= 1; continue
            if choice.lower() in ['n', 'next'] and list_page < total_pages - 1: list_page += 1; continue
            try:
                selection_index = int(choice) - 1
                if 0 <= selection_index < len(options): return options[selection_index]
                else: self.error = "Invalid selection number."
            except (ValueError, IndexError): self.error = "Invalid selection."

    @trace_calls
    def _page_confirm(self, context):
        while True:
            fields_to_display = []
            for key, prompt, _, _, _ in self.dynamic_fields:
                value = self.temp_data.get(key, '')
                if value:
                    p = 'Card Brand' if key == 'card_brand' else prompt
                    fields_to_display.append(f"  {p}: {value}")
            list_height = ui.rows - 4
            total_pages = math.ceil(len(fields_to_display) / list_height) or 1
            self.confirm_page_index = min(self.confirm_page_index, total_pages - 1)
            start_index = self.confirm_page_index * list_height
            page_fields = fields_to_display[start_index : start_index + list_height]
            
            body = ["  Please review the card details:", ""]
            body.extend(page_fields)
            
            nav_group = "[P]rev Page  [N]ext Page" if total_pages > 1 else None
            action_group = "[Y]es (Save) | [N]o (Discard)"
            commands = [nav_group, action_group]
            body_pagination_text = f"Page {self.confirm_page_index + 1}/{total_pages}" if total_pages > 1 else ""
            footer_page_info = "Final Confirmation"
            prompt = "Would you like to save this card?: "
            
            choice = self._render_screen(context, None, body, commands, footer_page_info, prompt, body_top_right_text=body_pagination_text)
            self.error = ""
            if choice.lower() in ['y', 'yes']: return 'save_and_back'
            if choice.lower() in ['n', 'no']:
                print("\nCard creation discarded."); input("Press Enter to continue..."); return 'back'
            if total_pages > 1:
                if choice.lower() in ['p', 'prev'] and self.confirm_page_index > 0: self.confirm_page_index -= 1; continue
                if choice.lower() in ['n', 'next'] and self.confirm_page_index < total_pages - 1: self.confirm_page_index += 1; continue
            self.error = "Invalid choice."