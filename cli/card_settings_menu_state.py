# file: cli/card_settings_menu_state.py

from .manage_list_state import ManageListState
from .ui import ui

from lib.emv_definitions import CARD_BRANDS
from lib.references import card_users, used_by_lines
from lib.validators import is_expired


class CardSettingsMenuState(ManageListState):
    """The cards, with /New /Modify /Delete."""
    noun, plural, breadcrumb, title = "card", "cards", "Manage Cards", "Manage Cards"

    def items(self, context): return sorted(context.card_manager.data, key=lambda c: c.name)
    def label(self, context, card): return f"{card.name} (PAN: {card.pan})" + (" - expired" if is_expired(card.expiry_date) else "")
    def start_new(self, context): return context.get_state('CreateCardState')

    def start_modify(self, context, card):
        context.editing_manager = context.card_manager
        context.editing_item_index = context.card_manager.data.index(card)  # index in the whole list, not the sorted one shown
        work_in_progress = card.to_dict()
        if work_in_progress.get('emv_data'):  # the editor shows the EMV data as fields of their own
            work_in_progress.update(work_in_progress.pop('emv_data'))
        for brand, _, aid, _ in CARD_BRANDS:  # the brand, from the card's AID
            if work_in_progress.get('aid') and aid == work_in_progress['aid']:
                work_in_progress['card_brand'] = brand; break
        context.active_work_in_progress = work_in_progress
        return context.get_state('CreateCardState')

    def delete_lines(self, context, card):
        return [f"  You are about to delete the card '{card.name}'.", "",
                *used_by_lines(card_users(card, context.test_message_manager.data), "test message", ui.rows - 4)]

    def delete_warning(self, context, card):
        users = card_users(card, context.test_message_manager.data)
        return "WARNING: they will no longer find it. This action cannot be undone." if users else "WARNING: This action cannot be undone."

    def delete(self, context, card):
        context.card_manager.delete_item(card.name, 'name')
        context.notice = f"Card '{card.name}' deleted."
