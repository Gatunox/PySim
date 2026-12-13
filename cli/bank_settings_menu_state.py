# file: cli/bank_settings_menu_state.py

import copy

from .manage_list_state import ManageListState


class BankSettingsMenuState(ManageListState):
    """The banks, with /New /Modify /Delete."""
    noun, plural, breadcrumb, title = "bank", "banks", "Banks", "Manage Banks"

    def items(self, context): return sorted(context.bank_manager.data, key=lambda b: b.name)
    def label(self, context, bank): return f"{bank.name} (FIID: {bank.fiid})"
    def start_new(self, context): return context.get_state('CreateBankMenuState')

    def start_modify(self, context, bank):
        context.editing_manager = context.bank_manager
        context.editing_item_index = context.bank_manager.data.index(bank)  # index in the whole list, not the sorted one shown
        context.active_work_in_progress = copy.deepcopy(bank)
        return context.get_state('CreateBankMenuState')

    def delete(self, context, bank):
        context.bank_manager.delete_item(bank.name, 'name')
        context.notice = f"Bank '{bank.name}' deleted."
