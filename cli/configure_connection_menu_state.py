# file: cli/configure_connection_menu_state.py

import copy

from .manage_list_state import ManageListState


class ConfigureConnectionMenuState(ManageListState):
    """The connections, with /New /Modify /Delete."""
    noun, plural, breadcrumb, title = "connection", "connections", "Configure", "Configure Connections"

    def items(self, context): return sorted(context.connection_manager.data, key=lambda c: c.name)
    def label(self, context, connection): return str(connection)
    def start_new(self, context): return context.get_state('CreateClientConnectionMenuState')

    def start_modify(self, context, connection):
        context.editing_manager = context.connection_manager
        context.editing_item_index = context.connection_manager.data.index(connection)  # index in the whole list, not the sorted one shown
        context.active_work_in_progress = copy.deepcopy(connection)
        return context.get_state('CreateClientConnectionMenuState')

    def delete_lines(self, context, connection): return [f"  You are about to delete the connection '{connection.name}'."]

    def delete(self, context, connection):
        context.connection_manager.delete_item(connection.name, 'name')
        context.notice = f"Connection '{connection.name}' deleted."
