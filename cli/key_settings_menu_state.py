# file: cli/key_settings_menu_state.py

from .State import confirm_delete
from .manage_list_state import ManageListState

from lib.crypto import calculate_kcv


class KeySettingsMenuState(ManageListState):
    """The ZPKs of every FIID, with /New /Modify /Delete. A ZPK is modified by deleting it and entering it again."""
    noun, plural, breadcrumb, title = "ZPK", "ZPKs", "Key Settings", "Manage Keys (ZPKs)"

    def items(self, context):
        return [(keys, zpk) for keys in sorted(context.key_manager.data, key=lambda k: k.fiid) for zpk in keys.zpks]

    def label(self, context, item):
        keys, zpk = item
        bank_name = next((b.name for b in context.bank_manager.data if b.fiid == keys.fiid), "Unknown Bank")
        return f"FIID: {keys.fiid} ({bank_name}) - {zpk.digits} (KCV: {calculate_kcv(zpk.digits)[0]})"

    def start_new(self, context): return context.get_state('CreateKeyMenuState')

    def start_modify(self, context, item):
        keys, zpk = item
        context.add_breadcrumbs_menu(f"FIID: {keys.fiid} - {zpk.digits}")  # the path names the key
        confirmed = confirm_delete(context, ["  You are about to delete as the first step of modification the key:", f"  {zpk.digits}"])
        context.pop_breadcrumbs_menu()
        if not confirmed: return None
        self.delete(context, item)
        return context.get_state('CreateKeyMenuState', fiid=keys.fiid)

    def delete_lines(self, context, item):
        return ["  You are about to delete the key:", f"  {item[1].digits}"]

    def delete(self, context, item):
        keys, zpk = item
        keys.zpks.remove(zpk)
        if not keys.zpks: context.key_manager.data.remove(keys)
        context.key_manager.save()
        context.notice = "Key deleted."
