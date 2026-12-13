# file: cli/select_connection_menu_state.py (CORRECTED)

import logging
import math
from .State import State, draw_screen
from .ui import ui

from lib.log import trace_calls

logger = logging.getLogger(__name__)


class SelectConnectionMenuState(State):
    """The connections, to pick the one to connect."""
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
        context.add_breadcrumbs_menu("Select Connection")
        context.add_previous_state(self)
        connections = sorted(context.connection_manager.data, key=lambda c: c.name)
        if not connections:
            body = [f"  No connections available to {self.action}."]
            self._render_screen(context, f"{self.action.title()} Connection", body, ["[B]ack"], "Info", "Press Enter to return...")
            return context.back_to_previous_state()
        total_pages = math.ceil(len(connections) / ui.page_size(10)) or 1
        while True:
            start = self.page * ui.page_size(10); on_page = connections[start : start + ui.page_size(10)]
            title = f"Select a Connection to {self.action.title()}"; body = [f"  {i+1}. {conn}" for i, conn in enumerate(on_page, start=start)]
            nav = "< >" if total_pages > 1 else None
            pagination_text = f"Page {self.page + 1}/{total_pages}" if total_pages > 1 else ""
            choice = self._render_screen(context, title, body, [nav, "[B]ack"], "Select Connection", "Enter selection: ", body_top_right_text=pagination_text)
            self.error = ""
            if choice == 'b': return context.back_to_previous_state()
            if choice in ['<', 'prev'] and self.page > 0: self.page -= 1; continue
            if choice in ['>', 'next'] and self.page < total_pages - 1: self.page += 1; continue
            try:
                index = int(choice) - 1
                if 0 <= index < len(connections):
                    connection = connections[index]
                    if self.action == 'connect':
                        context.disconnect()
                        context.connect(connection)
                        # --- THE FIX: Immediately return to the previous state (ConnectionMenuState) ---
                        return context.back_to_previous_state()
                else: self.error = "Invalid selection number."
            except ValueError: self.error = "Invalid command."
