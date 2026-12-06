# file: cli/connection_menu_state.py (Final Corrected Version)

import logging
import time
import queue
import threading
from .State import State, clear_screen_full as clear_screen
from .ui import ui
from lib.log import get_logger, trace_calls

logger = get_logger(__name__)


class ConnectionMenuState(State):
    @trace_calls
    def __init__(self):
        self.error = ""
        self.status_message = ""

    @trace_calls
    def __eq__(self, other):
        return isinstance(other, ConnectionMenuState)

    def _listen_for_input(self, input_queue: queue.Queue):
        """Target function for the input thread. Blocks until input is received."""
        try:
            user_input = input()
            input_queue.put(user_input.strip().lower())
        except (EOFError, KeyboardInterrupt):
            input_queue.put('b')

    @trace_calls
    def _render_screen(self, context, title, body_content, commands, page_info, prompt, body_top_right_text=None, action_hint=None, block_for_input=True):
        clear_screen()
        print(f"Connection status: {context.get_connection_status()}\n")
        print(context.get_breadcrumbs_menu()); print("-" * ui.columns)
        
        hint_line_content = f"{action_hint}" if action_hint else ""
        if self.error:
            second_to_last_line, last_line = hint_line_content, f"Error: {self.error}"
        elif self.status_message:
            second_to_last_line, last_line = "", self.status_message
        else:
            second_to_last_line, last_line = "", hint_line_content
        
        main_content_height = ui.rows - 2
        main_content = []
        if title: main_content.extend([title, ""])
        main_content.extend(body_content)
        padding = main_content_height - len(main_content)
        if padding > 0: main_content.extend([""] * padding)
        
        full_body = main_content[:main_content_height] + [second_to_last_line, last_line]
        
        print("\n".join(full_body))
        print("-" * ui.columns)
        command_str = " | ".join(filter(None, commands))
        footer_line = command_str.ljust(ui.columns - len(page_info)) + page_info
        print(footer_line)
        
        if block_for_input:
            return input(f"{prompt}").strip().lower()
        else:
            print(f"{prompt}", end='', flush=True)

    @trace_calls
    def handle_input(self, context):
        context.add_breadcrumbs_menu("Connection")
        context.add_previous_state(self)
        
        self.error = ""
        self.status_message = ""

        # --- PHASE 1: Handle a pending CLIENT connection attempt ---
        is_connecting_as_client = (
            context.simulator and not context.is_connected() and
            context.simulator.connection.connection_type == 'client'
        )
        if is_connecting_as_client:
            self.status_message = "Attempting to connect..."
            start_time = time.time()
            while time.time() - start_time < 10 and not context.is_connected() and not context.error_message:
                context.process_network_events()
                time.sleep(0.1)
            context.process_network_events()
            if context.is_connected(): self.status_message = "Successfully connected."
            else: self.error = context.error_message or "Connection attempt timed out."; context.disconnect()
            context.clear_error()

        # --- PHASE 2: Handle the unique SERVER LISTENING state ---
        is_server_listening = (
            context.simulator and context.simulator.connection.connection_type == 'server' and
            not context.is_connected()
        )
        if is_server_listening:
            input_queue = queue.Queue()
            input_thread = threading.Thread(target=self._listen_for_input, args=(input_queue,), daemon=True)
            input_thread.start()
            
            redraw_needed = True
            was_listening = True
            body_content = [] # Initialize body_content to be used later

            while True:
                context.process_network_events()
                
                if was_listening and context.is_connected():
                    self.status_message = "Client connected."
                    was_listening = False
                    redraw_needed = True

                if redraw_needed:
                    title = "Connection Menu"
                    if was_listening:
                        body_content = ["  1. Stop Listening", "  2. Configure"]
                    else: # Now connected
                        body_content = ["  1. Disconnect", "  2. Configure"]
                    
                    self._render_screen(context, title, body_content, ["[B]ack"], "Menu", "Enter your choice: ", block_for_input=False)
                    redraw_needed = False
                    self.status_message = ""

                choice = None
                try: 
                    choice = input_queue.get_nowait()
                except queue.Empty: 
                    time.sleep(0.1)
                    continue
                
                if choice:
                    if choice == '1': 
                        # Provide immediate feedback to the user before the blocking call
                        self.status_message = "Stopping Listening..." if was_listening else "Disconnecting..."
                        self._render_screen(context, "Connection Menu", body_content, ["[B]ack"], "Menu", "", block_for_input=False)

                        # Now perform the actual action
                        context.disconnect()
                        self.status_message = "Stopped listening." if was_listening else "Disconnected."

                    elif choice == '2': 
                        return context.get_state('ConfigureConnectionMenuState')
                    elif choice == 'b': 
                        return context.back_to_previous_state()
                    else:
                        self.error = "Invalid choice. Please try again."
                    break
        
        # --- PHASE 3: The standard, blocking loop for all other stable states ---
        while True:
            title = "Connection Menu"
            connect_option = "1. Disconnect" if context.simulator else "1. Connect"
            body_content = [f"  {connect_option}", "  2. Configure"]
            
            choice = self._render_screen(context, title, body_content, ["[B]ack"], "Menu", "Enter your choice: ")

            self.error = ""
            self.status_message = ""

            if choice == "1":
                if context.simulator:
                    self.status_message = "Disconnecting..."
                    self._render_screen(context, title, body_content, ["[B]ack"], "Menu", "", block_for_input=False)
                    context.disconnect()
                    self.status_message = "Disconnected."
                    continue
                else:
                    return context.get_state('SelectConnectionMenuState', action='connect')
            elif choice == "2":
                return context.get_state('ConfigureConnectionMenuState')
            elif choice == "b":
                return context.back_to_previous_state()
            else:
                self.error = "Invalid choice. Please try again."