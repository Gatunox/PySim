# file: cli/select_connection_menu_state.py (CORRECTED)

import logging
import math
import copy
from .State import State, draw_screen
from .ui import ui

from core.models import ConnectionValue
from lib.log import get_logger, trace_calls

logger = logging.getLogger(__name__)


class SelectConnectionMenuState(State):
    """
    A state for selecting a connection to connect, modify, or delete.
    """
    @trace_calls
    def __init__(self, action: str):
        self.action = action
        self.page = 0
        self.error = ""

    @trace_calls
    def __eq__(self, other):
        return (isinstance(other, SelectConnectionMenuState) and self.action == other.action)

    @trace_calls
    def _render_screen(self, context, title, body_content, commands, page_info, prompt, body_top_right_text=None, action_hint=None):
        draw_screen(context, body_content, title=title, top_right=body_top_right_text, hint=action_hint, message=self.error, commands=commands, page_info=page_info)
        return input(f"{prompt}").strip().lower()
    @trace_calls
    def handle_input(self, context):
        breadcrumb_map = {'connect': 'Select Connection', 'modify': 'Modify Connection', 'delete': 'Delete Connection'}
        context.add_breadcrumbs_menu(breadcrumb_map.get(self.action, "Select Connection"))
        context.add_previous_state(self)
        connections = sorted(context.connection_manager.data, key=lambda c: c.name)
        if not connections:
            body = [f"  No connections available to {self.action}."]
            self._render_screen(context, f"{self.action.title()} Connection", body, ["[B]ack"], "Info", "Press Enter to return...")
            return context.back_to_previous_state()
        total_pages = math.ceil(len(connections) / ui.page_size(10)) or 1
        while True:
            self.error = ""
            start = self.page * ui.page_size(10); on_page = connections[start : start + ui.page_size(10)]
            title = f"Select a Connection to {self.action.title()}"; body = [f"  {i+1}. {conn}" for i, conn in enumerate(on_page, start=start)]
            nav = "[P]rev Page  [N]ext Page" if total_pages > 1 else None
            pagination_text = f"Page {self.page + 1}/{total_pages}" if total_pages > 1 else ""
            choice = self._render_screen(context, title, body, [nav, "[B]ack"], "Select Connection", "Enter selection: ", body_top_right_text=pagination_text)
            if choice == 'b': return context.back_to_previous_state()
            if choice in ['p', 'prev'] and self.page > 0: self.page -= 1; continue
            if choice in ['n', 'next'] and self.page < total_pages - 1: self.page += 1; continue
            try:
                index = int(choice) - 1
                if 0 <= index < len(connections):
                    connection = connections[index]
                    if self.action == 'connect':
                        context.disconnect()
                        context.connect(connection)
                        # --- THE FIX: Immediately return to the previous state (ConnectionMenuState) ---
                        return context.back_to_previous_state()
                    elif self.action == 'modify':
                        context.editing_manager = context.connection_manager; context.editing_item_index = context.connection_manager.data.index(connection)  # index in the whole list, not the sorted one shown
                        context.active_work_in_progress = copy.deepcopy(connection)
                        return context.get_state('CreateClientConnectionMenuState')
                    elif self.action == 'delete':
                        if self._handle_delete(context, connection): return self.handle_input(context)
                        else: continue
                else: self.error = "Invalid selection number."
            except ValueError: self.error = "Invalid command."

    @trace_calls
    def _handle_delete(self, context, connection):
        body = ["", f"  You are about to delete:", f"  '{connection.name}'", "", "This cannot be undone."]
        hint = "WARNING: This action cannot be undone."
        context.add_breadcrumbs_menu(connection.name)  # the path names the connection
        choice = self._render_screen(context, None, body, ["[B]ack"], "Confirmation", "Type 'delete' to confirm: ", action_hint=hint)
        context.pop_breadcrumbs_menu()
        if choice == 'delete':
            context.connection_manager.delete_item(connection.name, 'name')
            print(f"\nConnection '{connection.name}' deleted."); input("Press Enter...")
            return True
        else: self.error = "Deletion cancelled."; return False