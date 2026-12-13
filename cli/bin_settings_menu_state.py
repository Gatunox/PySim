# file: cli/bin_settings_menu_state.py

import copy

from .manage_list_state import ManageListState


class BINSettingsMenuState(ManageListState):
    """The BIN prefixes, one per FIID, with /New /Modify /Delete."""
    noun, plural, breadcrumb, title = "prefix", "prefixes", "BIN Prefixes", "Manage BIN Prefixes"

    def items(self, context): return sorted(context.prefix_manager.data, key=lambda p: p.fiid)

    def label(self, context, prefix):
        bank_name = next((b.name for b in context.bank_manager.data if b.fiid == prefix.fiid), "Unknown Bank")
        return f"FIID: {prefix.fiid} ({bank_name}) - {len(prefix.bins)} BINs"

    def start_new(self, context): return context.get_state('CreatePrefixMenuState')

    def start_modify(self, context, prefix):
        context.editing_manager = context.prefix_manager
        context.editing_item_index = context.prefix_manager.data.index(prefix)  # index in the whole list, not the sorted one shown
        context.active_work_in_progress = copy.deepcopy(prefix)
        return context.get_state('CreatePrefixMenuState')

    def delete_lines(self, context, prefix):
        return [f"  You are about to delete the prefix for FIID '{prefix.fiid}'.",
                f"  This will remove the configuration for all {len(prefix.bins)} associated BINs."]

    def delete(self, context, prefix):
        context.prefix_manager.delete_item(prefix.fiid, 'fiid')
        context.notice = f"Prefix for FIID '{prefix.fiid}' deleted."
