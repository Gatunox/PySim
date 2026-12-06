# file: cli/create_connection_menu_state.py (Full Code)

import ipaddress
import logging
import copy
from core.models import ConnectionValue
from .State import State, clear_screen_full as clear_screen
from .ui import ui
from lib.log import get_logger, trace_calls

logger = get_logger(__name__)

class CreateConnectionMenuState(State): # Renamed class
    @trace_calls
    def __init__(self):
        self._reset_state()

    @trace_calls
    def __eq__(self, other):
        return isinstance(other, CreateConnectionMenuState)

    @trace_calls
    def _reset_state(self):
        self.page = 0; self.error = ""
        self.is_editing = False; self.original_name = None
        self.temp_data = {'name': '', 'connection_type': 'client', 'ip': '', 'port': 0, 'header_format': '2H', 'header_endianness': 'big'}

    def _render_screen(self, context, title, body_content, commands, page_info, prompt, body_top_right_text=None, action_hint=None):
        clear_screen(); print(f"Connection status: {context.get_connection_status()}\n"); print(context.get_breadcrumbs_menu()); print("-" * ui.columns)
        hint = f"{action_hint}" if action_hint else ""
        if self.error: s_last, last = hint, f"Error: {self.error}"
        else: s_last, last = "", hint
        main_h = ui.rows - 2; main_c = []
        if title: main_c.extend([title, ""])
        main_c.extend(body_content)
        padding = main_h - len(main_c)
        if padding > 0: main_c.extend([""] * padding)
        full_body = main_c[:main_h] + [s_last, last]
        print("\n".join(full_body)); print("-" * ui.columns)
        command_str = " | ".join(filter(None, commands)); footer = command_str.ljust(ui.columns - len(page_info)) + page_info
        print(footer); return input(f"{prompt}").strip()

    @trace_calls
    def handle_input(self, context):
        self._reset_state()
        self.is_editing = context.editing_manager is not None
        if self.is_editing:
            conn = context.active_work_in_progress
            self.original_name = conn.name
            self.temp_data = conn.to_dict()
        breadcrumb = "Modify Connection" if self.is_editing else "Create Connection"
        context.add_breadcrumbs_menu(breadcrumb); context.add_previous_state(self)
        request_to_exit = False; next_state = self
        try:
            while not request_to_exit:
                exit_signal = None
                if self.page == 0: exit_signal = self._page_get_name(context)
                elif self.page == 1: exit_signal = self._page_get_type(context) # New step
                elif self.page == 2: exit_signal = self._page_get_ip(context)
                elif self.page == 3: exit_signal = self._page_get_port(context)
                elif self.page == 4: exit_signal = self._page_get_header(context)
                elif self.page == 5: exit_signal = self._page_confirm(context)
                else: exit_signal = 'back'
                if exit_signal == 'back': request_to_exit = True; next_state = context.back_to_previous_state()
                elif exit_signal == 'save_and_back':
                    context.save_active_connection(); print("\nConnection saved successfully!"); input("Press Enter to continue...")
                    request_to_exit = True; context.pop_breadcrumbs_menu(); next_state = context.back_to_previous_state()
                elif exit_signal == 'discard_and_back':
                    print("\nOperation discarded."); input("Press Enter to continue...")
                    request_to_exit = True; next_state = context.back_to_previous_state()
            return next_state
        finally: context.discard_active_work()

    def _page_get_name(self, context):
        title = "Step 1 of 5: Enter Connection Name"; body = [f"  Unique Name: {self.temp_data['name']}"]
        commands = ["[N]ext Step", "[B]ack (Cancel)"] if self.temp_data['name'] else ["[B]ack (Cancel)"]
        choice = self._render_screen(context, title, body, commands, "Field Entry", "Enter value or command: ")
        self.error = ""; value = choice if choice else self.temp_data['name']
        if choice.lower() == 'b': return 'discard_and_back'
        if choice.lower() == 'n':
            if value: self.page += 1
            else: self.error = "Name cannot be empty."
            return None
        if not value: self.error = "Name cannot be empty."; return None
        if len(value) > 50: self.error = "Name cannot exceed 50 characters."; return None
        other_names = [c.name for c in context.connection_manager.data]
        if self.is_editing and self.original_name in other_names: other_names.remove(self.original_name)
        if value in other_names: self.error = f"A connection named '{value}' already exists."; return None
        self.temp_data['name'] = value; self.page += 1; return None

    def _page_get_type(self, context):
        title = "Step 2 of 5: Select Connection Type"
        body = [f"  Current Type: {self.temp_data['connection_type'].title()}", "", "  1. Client (Connect to a remote server)", "  2. Server (Listen for incoming connections)"]
        commands = ["[P]rev Step", "[N]ext Step", "[B]ack (Cancel)"]
        choice = self._render_screen(context, title, body, commands, "Field Entry", "Enter choice or command: ")
        self.error = ""
        if choice.lower() == 'b': return 'discard_and_back'
        if choice.lower() == 'p': self.page -= 1; return None
        if choice.lower() == 'n': self.page += 1; return None
        if choice == '1': self.temp_data['connection_type'] = 'client'; self.page += 1
        elif choice == '2': self.temp_data['connection_type'] = 'server'; self.page += 1
        else: self.error = "Invalid choice."
        return None

    def _page_get_ip(self, context):
        conn_type = self.temp_data['connection_type']
        prompt_verb = "connect to" if conn_type == 'client' else "listen on"
        hint = "Hint: Use 0.0.0.0 to listen on all available network interfaces." if conn_type == 'server' else None
        title = f"Step 3 of 5: Enter IP Address to {prompt_verb}"
        body = [f"  Name: {self.temp_data['name']}", f"  Type: {conn_type.title()}", f"  IP:   {self.temp_data['ip']}"]
        commands = ["[P]rev Step", "[N]ext Step", "[B]ack (Cancel)"]
        choice = self._render_screen(context, title, body, commands, "Field Entry", "Enter value or command: ", action_hint=hint)
        self.error = ""; value = choice if choice else self.temp_data['ip']
        if choice.lower() == 'b': return 'discard_and_back'
        if choice.lower() == 'p': self.page -= 1; return None
        if choice.lower() == 'n':
            if value: self.page += 1
            else: self.error = "IP Address cannot be empty."
            return None
        try:
            ipaddress.ip_address(value); self.temp_data['ip'] = value; self.page += 1
        except ValueError: self.error = f"'{value}' is not a valid IP address."
        return None

    def _page_get_port(self, context):
        # This method and others below it do not need changes, but step numbers in titles do.
        title = "Step 4 of 5: Enter Port Number"; body = [f"  Name: {self.temp_data['name']}", f"  IP:   {self.temp_data['ip']}", f"  Port: {self.temp_data['port'] or ''}"]
        commands = ["[P]rev Step", "[N]ext Step", "[B]ack (Cancel)"]
        choice = self._render_screen(context, title, body, commands, "Field Entry", "Enter value or command: ")
        self.error = ""
        if choice.lower() == 'b': return 'discard_and_back'
        if choice.lower() == 'p': self.page -= 1; return None
        if choice.lower() == 'n': 
            if self.temp_data['port'] > 0: self.page += 1
            else: self.error = "Port must be a positive number."
            return None
        value_str = choice if choice else str(self.temp_data['port'])
        try:
            if not value_str.isdigit(): raise ValueError("Port must be a number.")
            port = int(value_str)
            if not (0 < port <= 65535): raise ValueError("Port must be between 1 and 65535.")
            self.temp_data['port'] = port; self.page += 1
        except (ValueError, TypeError) as e: self.error = str(e)
        return None
        
    def _page_get_header(self, context):
        title = "Step 5 of 5: Configure Message Header"; current_format = f"{self.temp_data['header_format']} / {self.temp_data['header_endianness']}"
        body = [f"  Current Header: {current_format}", "", "  Select New Format:", "  1. 2-byte Big-Endian (Standard)", "  2. 2-byte Little-Endian", "  3. 4-byte Big-Endian", "  4. 4-byte Little-Endian"]
        commands = ["[P]rev Step", "[D]one", "[B]ack (Cancel)"]
        choice = self._render_screen(context, title, body, commands, "Field Entry", "Enter choice or command: ")
        self.error = ""
        if choice.lower() == 'b': return 'discard_and_back'
        if choice.lower() == 'p': self.page -= 1; return None
        if choice.lower() == 'd': self.page += 1; return None
        if choice == '1': self.temp_data['header_format'] = '2H'; self.temp_data['header_endianness'] = 'big'
        elif choice == '2': self.temp_data['header_format'] = '2H'; self.temp_data['header_endianness'] = 'little'
        elif choice == '3': self.temp_data['header_format'] = '4I'; self.temp_data['header_endianness'] = 'big'
        elif choice == '4': self.temp_data['header_format'] = '4I'; self.temp_data['header_endianness'] = 'little'
        else: self.error = "Invalid choice."; return None
        return None

    def _page_confirm(self, context):
        title = None
        body = [f"  You are about to {'save' if self.is_editing else 'create'} the following connection:", "",
            f"    Name:    {self.temp_data['name']}", f"    Type:    {self.temp_data['connection_type'].title()}",
            f"    IP:      {self.temp_data['ip']}", f"    Port:    {self.temp_data['port']}",
            f"    Header:  {self.temp_data['header_format']} / {self.temp_data['header_endianness']}"]
        commands = ["[P]rev Step", "[Y]es (Save)", "[N]o (Discard)"]
        choice = self._render_screen(context, title, body, commands, "Final Confirmation", "Save these changes?: ")
        self.error = ""
        if choice.lower() == 'p': self.page -=1; return None
        if choice.lower() in ['y', 'yes']:
            try: context.active_work_in_progress = ConnectionValue.from_dict(self.temp_data); return 'save_and_back'
            except ValueError as e: self.error = str(e); self.page = 0; return None
        if choice.lower() in ['n', 'no']: return 'discard_and_back'
        self.error = "Invalid choice."; return None