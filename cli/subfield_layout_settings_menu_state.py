# file: cli/subfield_layout_settings_menu_state.py

import copy

from .manage_list_state import ManageListState
from .ui import ui
from lib.references import layout_users, used_by_lines


class SubfieldLayoutSettingsMenuState(ManageListState):
    """The subfield layouts, per network and DE, with /New /Modify /Copy /Delete."""
    noun, plural, breadcrumb, title = "layout", "subfield layouts", "Subfield Layouts", "Manage Subfield Layouts"
    can_copy = True

    def items(self, context): return sorted(context.subfield_layout_manager.data, key=lambda l: (l.network, l.de, l.name))

    def label(self, context, layout):
        count = len(layout.all_subfields)
        return f"{layout.network:<5} DE-{layout.de:<4} {layout.name} ({layout.layout_type}, {count} subfield{'' if count == 1 else 's'})"

    def start_new(self, context): return context.get_state('CreateSubfieldLayoutState')

    def start_modify(self, context, layout):
        context.editing_manager = context.subfield_layout_manager
        context.editing_item_index = context.subfield_layout_manager.data.index(layout)  # index in the whole list, not the sorted one shown
        context.active_work_in_progress = copy.deepcopy(layout)
        return context.get_state('CreateSubfieldLayoutState')

    def start_copy(self, context, layout):
        """The editor starts from the layout, on its network step, so the copy can be for another network."""
        context.active_work_in_progress = copy.deepcopy(layout)
        editor = context.get_state('CreateSubfieldLayoutState')
        editor.copy_source = f"{layout.network} DE-{layout.de} {layout.name}"
        return editor

    def delete_lines(self, context, layout):
        users = layout_users(layout, context.test_message_manager.data, context.message_template_manager.data)
        return ([f"  You are about to delete the {layout.network} DE-{layout.de} layout '{layout.name}'."]
                + ([""] + used_by_lines(users, "test message", ui.rows - 12) if users else []))

    def delete_warning(self, context, layout):
        if layout_users(layout, context.test_message_manager.data, context.message_template_manager.data):
            return "WARNING: Those test messages will need another layout for this DE. This cannot be undone."
        return "WARNING: This action cannot be undone."

    def delete(self, context, layout):
        context.subfield_layout_manager.delete_item(layout.key, 'key')
        context.notice = f"Layout '{layout.name}' deleted."
