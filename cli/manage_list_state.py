# file: cli/manage_list_state.py

import math

from .State import State, draw_screen, page_nav, confirm_delete
from .ui import ui


class ManageListState(State):
    """The list of the items of one kind (banks, prefixes...) with the actions on them:
    /New, /Modify <n>, /Delete <n> (and /Copy <n> where can_copy); a number alone modifies that item."""

    noun = "item"           # as the screen says it: "bank"
    plural = "items"
    breadcrumb = "Items"
    title = "Manage Items"
    can_copy = False

    def __init__(self):
        self.page = 0
        self.error = ""

    def __eq__(self, other):
        return type(self) is type(other)

    # What each kind of item fills in
    def items(self, context) -> list: raise NotImplementedError
    def label(self, context, item) -> str: raise NotImplementedError
    def start_new(self, context): raise NotImplementedError
    def start_modify(self, context, item): raise NotImplementedError  # the editor's state, or None to stay on the list
    def start_copy(self, context, item): raise NotImplementedError    # only where can_copy
    def delete_lines(self, context, item) -> list[str]: return [f"  You are about to delete the {self.noun} '{self.label(context, item)}'."]
    def delete_warning(self, context, item) -> str: return "WARNING: This action cannot be undone."
    def delete(self, context, item): raise NotImplementedError

    def handle_input(self, context):
        context.add_breadcrumbs_menu(self.breadcrumb)
        context.add_previous_state(self)
        while True:
            items = self.items(context)
            per_page = ui.page_size(10); pages = math.ceil(len(items) / per_page) or 1; self.page = min(self.page, pages - 1)
            start = self.page * per_page
            body = [f"  {i+1}. {self.label(context, item)}"[:ui.columns] for i, item in enumerate(items[start:start + per_page], start=start)]
            draw_screen(context, body or [f"  No {self.plural} have been configured yet."], title=self.title,
                        hint=(f"Actions: /New /Modify {'/Copy ' if self.can_copy else ''}/Delete" if items else "Actions: /New"), message=self.error,
                        commands=[page_nav(self.page, pages), "[B]ack"], page_info="Menu")
            choice = input("Enter a number to modify, an action, or command: " if items else "Enter an action or command: ").strip().lower()
            self.error = ""
            words = choice.split()
            if choice == 'b': return context.back_to_previous_state()
            if choice == '<' and self.page > 0: self.page -= 1
            elif choice == '>' and self.page < pages - 1: self.page += 1
            elif choice in ('/n', '/new'):
                context.editing_manager = None; context.active_work_in_progress = None
                return self.start_new(context)
            elif choice.isdigit() or (words and words[0] in ('/m', '/modify')):
                if (item := self._pick(items, choice if choice.isdigit() else " ".join(words[1:]), "modify")) is not None:
                    if (next_state := self.start_modify(context, item)) is not None: return next_state
            elif self.can_copy and words and words[0] in ('/c', '/copy'):
                if (item := self._pick(items, " ".join(words[1:]), "copy")) is not None:
                    context.editing_manager = None
                    return self.start_copy(context, item)
            elif words and words[0] in ('/d', '/delete'):
                if (item := self._pick(items, " ".join(words[1:]), "delete")) is not None:
                    context.add_breadcrumbs_menu(self.label(context, item))  # the path names the item
                    confirmed = confirm_delete(context, self.delete_lines(context, item), self.delete_warning(context, item))
                    context.pop_breadcrumbs_menu()
                    if confirmed:
                        if (next_state := self.delete(context, item)) is not None: return next_state
            elif choice:
                self.error = "Invalid command."

    def _pick(self, items, text, verb):
        """The item numbered `text`, asked for when empty; None (with the error set) for none."""
        if not items: self.error = f"There are no {self.plural} to {verb}."; return None
        if not text: text = input(f"Enter the number of the {self.noun} to {verb}: ").strip()
        if text.isdigit() and 1 <= int(text) <= len(items): return items[int(text) - 1]
        if text: self.error = f"Enter a number from 1 to {len(items)}."
        return None
