# file: cli/select_card_menu_state.py (CORRECTED)

import logging
import math
import copy
from .State import State, draw_screen
from .ui import ui

from lib.log import get_logger, trace_calls
from lib.references import card_users, used_by_lines
from lib.emv_definitions import CARD_BRANDS

logger = logging.getLogger(__name__)


class SelectCardMenuState(State):
    """A state for selecting a card from a paginated list for modification or deletion."""

    @trace_calls
    def __init__(self, action: str):
        self.action = action  # 'modify' or 'delete'
        self.page = 0
        self.error = ""

    @trace_calls
    def __eq__(self, other):
        return isinstance(other, SelectCardMenuState) and self.action == other.action

    @trace_calls
    def _render_screen(self, context, title, body_content, commands, page_info, prompt, body_top_right_text=None, action_hint=None):
        """Renders the entire UI screen based on the Golden Rule specification."""
        draw_screen(context, body_content, title=title, top_right=body_top_right_text, hint=action_hint, message=self.error, commands=commands, page_info=page_info)
        return input(f"{prompt}").strip()
    @trace_calls
    def handle_input(self, context):
        breadcrumb = f"{self.action.title()} Card"
        context.add_breadcrumbs_menu(breadcrumb)
        context.add_previous_state(self)

        cards = sorted(context.card_manager.data, key=lambda c: c.name)
        if not cards:
            title = f"{self.action.title()} Card"
            body = [f"  No cards have been configured yet."]
            self._render_screen(context, title, body, ["[B]ack"], "Info", "Press Enter to return...")
            return context.back_to_previous_state()

        total_pages = math.ceil(len(cards) / ui.page_size(10)) or 1
        
        while True:
            start_index = self.page * ui.page_size(10)
            cards_on_page = cards[start_index : start_index + ui.page_size(10)]
            
            title = f"Select a Card to {self.action.title()}"
            body = [f"  {i+1}. {card.name} (PAN: {card.pan})" for i, card in enumerate(cards_on_page, start=start_index)]

            nav_group = "< >" if total_pages > 1 else None
            commands = [nav_group, "[B]ack"]
            page_info = "Select Card"
            prompt = "Enter number or command: "
            pagination_text = f"Page {self.page + 1}/{total_pages}" if total_pages > 1 else ""

            choice_str = self._render_screen(context, title, body, commands, page_info, prompt, body_top_right_text=pagination_text)
            self.error = ""
            choice = choice_str.lower()
            
            if choice == 'b': return context.back_to_previous_state()
            if choice == '<' and self.page > 0: self.page -= 1; continue
            if choice == '>' and self.page < total_pages - 1: self.page += 1; continue

            try:
                index = int(choice) - 1
                if 0 <= index < len(cards):
                    card_to_action = cards[index]
                    if self.action == 'modify':
                        # Find the actual index in the original list to prevent editing the wrong card
                        original_index = context.card_manager.data.index(card_to_action)

                        context.editing_manager = context.card_manager
                        context.editing_item_index = original_index
                        
                        # Convert card to dict to pass to the edit state, allowing us to add the card brand
                        work_in_progress_dict = card_to_action.to_dict()

                        # Flatten EMV data for easier access in the next state
                        if 'emv_data' in work_in_progress_dict and work_in_progress_dict['emv_data']:
                            emv_data = work_in_progress_dict.pop('emv_data')
                            work_in_progress_dict.update(emv_data)
                        
                        # Reverse-lookup the card brand from AID to populate the field
                        card_aid = work_in_progress_dict.get('aid')
                        if card_aid:
                            for brand_name, _, aid, _ in CARD_BRANDS:
                                if aid == card_aid:
                                    work_in_progress_dict['card_brand'] = brand_name
                                    break

                        context.active_work_in_progress = work_in_progress_dict
                        return context.get_state('CreateCardState')
                    elif self.action == 'delete':
                        if self._handle_delete(context, card_to_action):
                            return self.handle_input(context)
                        else:
                            continue
                else:
                    self.error = "Invalid selection number."
            except (ValueError, IndexError):
                self.error = "Invalid command."

    @trace_calls
    def _handle_delete(self, context, card):
        title = None
        users = card_users(card, context.test_message_manager.data)
        body = [f"  You are about to delete the card '{card.name}'.", "", *used_by_lines(users, "test message", ui.rows - 4)]
        action_hint = "WARNING: they will no longer find it. This action cannot be undone." if users else "WARNING: This action cannot be undone."
        commands = ["[B]ack (Cancel)"]
        page_info = "Delete Confirmation"
        prompt = "Type 'delete' to confirm: "
        
        context.add_breadcrumbs_menu(card.name)  # the path names the item
        choice = self._render_screen(context, title, body, commands, page_info, prompt, action_hint=action_hint)
        context.pop_breadcrumbs_menu()
        
        if choice.lower() == 'delete':
            context.card_manager.delete_item(card.name, 'name')
            context.notice = f"Card '{card.name}' deleted."
            return True
        else:
            context.notice = "Deletion cancelled."
            return False