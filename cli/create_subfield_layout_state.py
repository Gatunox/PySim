# file: cli/create_subfield_layout_state.py
"""Creates, modifies or copies a subfield layout: network, DE, name, type, then its subfields."""

import math

from .State import State, draw_screen, page_nav
from .ui import ui
from core.models import SubfieldDef, SubfieldLayout, SUBFIELD_LENGTH_TYPES
from lib.definitions import NETWORKS, get_definitions
from lib.subfields import resolve_token_format, LENGTH_DIGITS

STEPS = 5
TYPES = [("positional", "subfields one after another, in order"),
         ("bitmap", "a hex bitmap, then the subfields whose bit is set (ids are bit numbers)"),
         ("token", "BASE24 tokens: '& ' header, then '! ' + id(2) + length(5) + ' ' + data"),
         ("token", "custom tokens: prefix + id + length + separator + data")]
DATA_TYPES = ["n", "a", "an", "ans", "a/n", "b", "z", "x+n"]


class CreateSubfieldLayoutState(State):

    def __init__(self):
        self.copy_source = ""  # set by the list before a copy: the layout copied, as the path names it
        self._reset_state()

    def __eq__(self, other): return isinstance(other, CreateSubfieldLayoutState)

    def _reset_state(self):
        self.page = 0
        self.error = ""
        self.list_page = 0
        self.is_editing = False
        self.original_key = None
        self.data = {"network": "ISO", "de": 0, "name": "", "layout_type": "", "bitmap_bits": 0, "token_format": None}
        self.subs = []  # [{id, name, data_type, length_type, length, leading}], leading ones first when saved

    def _render_screen(self, context, title, body, commands, page_info, prompt, top_right=None, hint=None):
        draw_screen(context, body, title=title, top_right=top_right, hint=hint, message=self.error, commands=commands, page_info=page_info)
        return input(prompt).strip()

    def handle_input(self, context):
        self._reset_state()
        self.is_editing = context.editing_manager is not None
        copy_source, self.copy_source = self.copy_source, ""
        layout = context.active_work_in_progress
        if layout:  # modifying or copying: start from it
            self.data = {"network": layout.network, "de": layout.de, "name": layout.name, "layout_type": layout.layout_type,
                         "bitmap_bits": layout.bitmap_bits, "token_format": layout.token_format}
            self.subs = [{**sf.to_dict(), "leading": True} for sf in layout.leading] + [{**sf.to_dict(), "leading": False} for sf in layout.subfields]
            if self.is_editing:
                self.original_key = layout.key
            else:
                self.data["name"] = f"{layout.name} copy"
        breadcrumb = (f"Modify Subfield Layout > {layout.network} DE-{layout.de} {layout.name}" if self.is_editing
                      else f"Copy Subfield Layout > {copy_source}" if copy_source else "Create Subfield Layout")
        context.add_breadcrumbs_menu(breadcrumb)
        context.add_previous_state(self)
        try:
            while True:
                pages = [self._page_network, self._page_de, self._page_name, self._page_type, self._page_subfields, self._page_confirm]
                signal = pages[self.page](context)
                if signal == "back":
                    break
                if signal == "save":
                    context.active_work_in_progress = self._layout()
                    note = context.save_active_subfield_layout()
                    context.notice = f"Layout '{self.data['name']}' saved.{note}"
                    break
            return context.back_to_previous_state()
        finally:
            context.discard_active_work()

    # ── steps
    def _step(self, context, number, title, body, prompt, hint=None, first=False):
        """Draws a wizard step; returns the answer, or None after a P, N or B (the step to go to is set)."""
        commands = ([] if first else ["[P]rev Step"]) + ["[N]ext Step", "[B]ack (Cancel)"]
        choice = self._render_screen(context, f"Step {number} of {STEPS}: {title}", body, commands, title, prompt, hint=hint)
        self.error = ""
        lower = choice.lower()
        if lower == "b": self.page = None; return None
        if lower == "p" and not first: self.page -= 1; return None
        if lower == "n":
            if (err := self._check(number)): self.error = err
            else: self.page += 1
            return None
        return choice

    def _check(self, number) -> str:
        """Why the step's value cannot be kept, or ''."""
        if number == 2 and not self.data["de"]: return "Enter a DE number."
        if number == 3 and not self.data["name"]: return "Enter a name."
        if number == 4 and not self.data["layout_type"]: return "Pick a type."
        return ""

    def _leave(self):
        return "back" if self.page is None else None

    def _page_network(self, context):
        body = [f"  Current: {self.data['network']}", ""] + [f"    {i}. {n}" for i, n in enumerate(NETWORKS, start=1)]
        choice = self._step(context, 1, "Network", body, "Enter a number or command: ", first=True,
                            hint="Only test messages of this network can use the layout.")
        if choice is None: return self._leave()
        if choice.isdigit() and 1 <= int(choice) <= len(NETWORKS):
            self.data["network"] = NETWORKS[int(choice) - 1]; self.page += 1
        else:
            self.error = f"Enter a number from 1 to {len(NETWORKS)}."

    def _page_de(self, context):
        defs = get_definitions(self.data["network"])
        de = self.data["de"]
        current = f"DE-{de} {defs.element(de)[0]}" if de and defs.element(de) else "Not Set"
        choice = self._step(context, 2, "Data Element", [f"  Current: {current}"], "Enter a DE number or command: ")
        if choice is None: return self._leave()
        if not choice.isdigit() or int(choice) < 2 or not defs.element(int(choice)):
            self.error = f"{self.data['network']} defines no DE-{choice}."; return
        self.data["de"] = int(choice); self.page += 1

    def _page_name(self, context):
        choice = self._step(context, 3, "Name", [f"  Current: {self.data['name'] or 'Not Set'}"], "Enter the name or command: ")
        if choice is None:
            if self.page == 3 and (err := self._name_taken(context, self.data["name"])): self.error, self.page = err, 2
            return self._leave()
        if (err := self._name_taken(context, choice)): self.error = err; return
        self.data["name"] = choice; self.page += 1

    def _name_taken(self, context, name) -> str:
        key = (self.data["network"], self.data["de"], name)
        if key != self.original_key and any(l.key == key for l in context.subfield_layout_manager.data):
            return f"{self.data['network']} DE-{self.data['de']} already has a layout named '{name}'."
        return ""

    def _page_type(self, context):
        body = [f"  Current: {self._type_text()}", ""] + [f"    {i}. {t:<11} {about}"[:ui.columns] for i, (t, about) in enumerate(TYPES, start=1)]
        choice = self._step(context, 4, "Layout Type", body, "Enter a number or command: ")
        if choice is None: return self._leave()
        if not choice.isdigit() or not 1 <= int(choice) <= len(TYPES):
            self.error = f"Enter a number from 1 to {len(TYPES)}."; return
        number = int(choice)
        bits, fmt = 0, None
        if number == 2:
            text = input("Bitmap bits (8, 16, 24... up to 64): ").strip()
            if not text.isdigit() or int(text) % 8 or not 8 <= int(text) <= 64:
                self.error = "The bitmap bits must be a multiple of 8 from 8 to 64."; return
            bits = int(text)
        elif number == 3:
            fmt = "base24"
        elif number == 4:
            prefix = input("Token prefix (Enter for none): ")
            id_length = input("Id length (digits or letters of each token id): ").strip()
            length_digits = input("Length digits (of each token's length): ").strip()
            separator = input("Separator after the length (Enter for none): ")
            if not (id_length.isdigit() and length_digits.isdigit() and int(id_length) >= 1 and int(length_digits) >= 1):
                self.error = "The id length and the length digits must be numbers from 1."; return
            fmt = {"prefix": prefix, "id_length": int(id_length), "length_digits": int(length_digits), "separator": separator}
        self.data.update(layout_type=TYPES[number - 1][0], bitmap_bits=bits, token_format=fmt)
        if (err := self._subfields_error()):
            self.error = f"Type set, but the subfields do not fit it: {err}"
        self.page += 1

    def _type_text(self) -> str:
        kind, fmt = self.data["layout_type"], self.data["token_format"]
        if kind == "bitmap": return f"bitmap ({self.data['bitmap_bits']} bits)"
        if kind == "token" and fmt == "base24": return "token (BASE24)"
        if kind == "token":
            return (f"token (prefix '{fmt['prefix']}', id length {fmt['id_length']}, "
                    f"length digits {fmt['length_digits']}, separator '{fmt['separator']}')")
        return kind or "Not Set"

    def _page_subfields(self, context):
        per_page = ui.page_size(8)
        pages = max(1, math.ceil(len(self.subs) / per_page)); self.list_page = min(self.list_page, pages - 1)
        start = self.list_page * per_page
        body = [f"  {self.data['network']} DE-{self.data['de']} {self.data['name']} - {self._type_text()}"[:ui.columns], ""]
        body += [f"    {i}. {self._sub_text(s)}"[:ui.columns] for i, s in enumerate(self.subs[start:start + per_page], start=start + 1)]
        if not self.subs: body.append("    No subfields yet.")
        commands = [page_nav(self.list_page, pages), "[P]rev Step", "[D]one", "[B]ack (Cancel)"]
        choice = self._render_screen(context, f"Step 5 of {STEPS}: Subfields", body, commands, "Subfields",
                                     "Enter a number to modify, an action, or command: ",
                                     top_right=f"Page {self.list_page + 1}/{pages}" if pages > 1 else None,
                                     hint="Actions: /Add /Delete <n> /Up <n>")
        self.error = ""
        lower = choice.lower(); command, _, arg = lower.partition(" ")
        if lower == "b": return "back"
        if lower == "p": self.page -= 1; return
        if lower == "<" and self.list_page > 0: self.list_page -= 1; return
        if lower == ">" and self.list_page < pages - 1: self.list_page += 1; return
        if lower == "d":
            if not self.subs: self.error = "Add at least one subfield."; return
            if (err := self._subfields_error()): self.error = err; return
            self.page += 1; return
        if command in ("/a", "/add"):
            sub = {"id": "", "name": "", "data_type": "ans", "length_type": "fixed", "length": 1, "leading": False}
            if self._edit_subfield(context, sub, None): self.subs.append(sub)
            return
        if lower.isdigit() or command in ("/d", "/delete", "/u", "/up"):
            number = lower if lower.isdigit() else arg.strip()
            if not number.isdigit() or not 1 <= int(number) <= len(self.subs):
                self.error = f"Enter a subfield number from 1 to {len(self.subs)}." if self.subs else "There are no subfields yet."; return
            index = int(number) - 1
            if lower.isdigit(): self._edit_subfield(context, self.subs[index], index)
            elif command in ("/d", "/delete"): self.subs.pop(index)
            elif command in ("/u", "/up") and index > 0: self.subs[index - 1], self.subs[index] = self.subs[index], self.subs[index - 1]
            return
        self.error = "Invalid command."

    @staticmethod
    def _sub_text(s) -> str:
        length = f"{s['data_type']} {s['length']}" if s["length_type"] == "fixed" else f"{s['data_type']} {s['length_type']} {s['length']}"
        return f"{s['id']:<4} {s['name'][:28]:<28} ({length}){'  leading' if s['leading'] else ''}"

    def _edit_subfield(self, context, sub, index) -> bool:
        """The subfield's form: a number changes that field. Done keeps it (True), Back drops the changes."""
        work = dict(sub)
        while True:
            body = [f"    1. Id:          {work['id'] or 'Not Set'}",
                    f"    2. Name:        {work['name'] or 'Not Set'}",
                    f"    3. Data type:   {work['data_type']} ({get_definitions(self.data['network']).iso_data_element_data_types.get(work['data_type'], '')})",
                    f"    4. Length type: {work['length_type']}",
                    f"    5. Length:      {work['length']}{'' if work['length_type'] == 'fixed' else ' (maximum)'}"]
            can_lead = self.data["layout_type"] != "positional"
            if can_lead:
                body.append(f"    6. Leading:     {'Yes (travels first, by position, before the ' + self.data['layout_type'] + ')' if work['leading'] else 'No'}")
            title = f"Subfield {work['id'] or '(new)'}" + (f" - {work['name']}" if work["name"] else "")
            choice = self._render_screen(context, title, body, ["[D]one", "[B]ack (Cancel)"], "Subfield", "Enter a number to change it, or command: ",
                                         hint="Lengths: fixed, or variable with a 1 (.), 2 (..) or 3 (...) digit length.").lower()
            self.error = ""
            if choice == "b": return False
            if choice == "d":
                if (err := self._subfield_error(work, index)): self.error = err; continue
                sub.update(work); return True
            if choice == "1": work["id"] = input("Id: ").strip().upper()
            elif choice == "2": work["name"] = input("Name: ").strip()
            elif choice == "3":
                text = input(f"Data type ({', '.join(DATA_TYPES)}): ").strip().lower()
                if text in DATA_TYPES: work["data_type"] = text
                else: self.error = f"Enter one of {', '.join(DATA_TYPES)}."
            elif choice == "4":
                text = input("Length type (fixed, ., .., ...): ").strip().lower()
                if text in SUBFIELD_LENGTH_TYPES: work["length_type"] = text
                else: self.error = "Enter fixed, ., .. or ...."
            elif choice == "5":
                text = input("Length: ").strip()
                if text.isdigit() and int(text) >= 1: work["length"] = int(text)
                else: self.error = "Enter a number from 1."
            elif choice == "6" and can_lead:
                work["leading"] = not work["leading"]
            else:
                self.error = f"Enter a number from 1 to {6 if can_lead else 5}."

    def _subfield_error(self, s, index) -> str:
        """Why the subfield does not fit the layout, or ''."""
        if not s["id"]: return "Enter an id."
        if any(o["id"] == s["id"] for i, o in enumerate(self.subs) if i != index): return f"Subfield {s['id']} already exists."
        if s["length_type"] != "fixed" and s["length"] > 10 ** LENGTH_DIGITS[s["length_type"]] - 1:
            return f"A '{s['length_type']}' length goes up to {10 ** LENGTH_DIGITS[s['length_type']] - 1}."
        if s["leading"]: return ""
        if self.data["layout_type"] == "bitmap" and (not s["id"].isdigit() or not 1 <= int(s["id"]) <= self.data["bitmap_bits"]):
            return f"In a bitmap layout the id is the bit number, from 1 to {self.data['bitmap_bits']}."
        if self.data["layout_type"] == "token" and len(s["id"]) != resolve_token_format(self.data["token_format"])["id_length"]:
            return f"Token ids are {resolve_token_format(self.data['token_format'])['id_length']} characters long."
        return ""

    def _subfields_error(self) -> str:
        return next((f"Subfield {s['id']}: {err}" for i, s in enumerate(self.subs) if (err := self._subfield_error(s, i))), "")

    def _layout(self) -> SubfieldLayout:
        defs = lambda leading: [SubfieldDef(**{k: v for k, v in s.items() if k != "leading"}) for s in self.subs if s["leading"] == leading]
        d = self.data
        return SubfieldLayout(d["name"], d["layout_type"], defs(False), d["bitmap_bits"], d["token_format"],
                              defs(True) if d["layout_type"] != "positional" else [], d["network"], d["de"])

    def _page_confirm(self, context):
        try:
            layout = self._layout()
        except ValueError as e:
            self.error = str(e); self.page -= 1; return
        body = [f"    Network: {layout.network}", f"    DE:      {layout.de}", f"    Name:    {layout.name}",
                f"    Type:    {self._type_text()}"[:ui.columns], "    Subfields:"]
        body += [f"      {self._sub_text(s)}"[:ui.columns] for s in self.subs[:max(1, ui.rows - 14)]]
        if len(self.subs) > max(1, ui.rows - 14): body.append(f"      ... and {len(self.subs) - max(1, ui.rows - 14)} more")
        choice = self._render_screen(context, "Final Confirmation, please review", body, ["[P]rev Step", "[Y]es (Save)", "[N]o (Discard)"],
                                     "Final Confirmation", "Save it? ").lower()
        self.error = ""
        if choice in ("y", "yes"): return "save"
        if choice in ("n", "no"): return "back"
        if choice == "p": self.page -= 1; return
        self.error = "Invalid command. Enter Y or N."
