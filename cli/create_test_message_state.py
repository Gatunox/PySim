import inspect
import math
from .State import State, draw_screen, page_nav
from .ui import ui
from core.models import TestMessage, TestCaseValue, TestCaseValueType
from lib.definitions import get_definitions
from lib.log import get_logger, trace_calls
from lib import subfields
from lib.fill import fill, FILL_TYPES, FILLS_BY_DATA_TYPE
from lib.colors import paint
from lib.tags import edit_tags, all_tags, fit_tag_lines
from lib.references import test_message_users, used_by_lines
from lib.exceptions import MessageGenerationError

logger = get_logger(__name__)


class CreateTestMessageState(State):
    """Handles creation, modification, or deletion of a TestMessage."""

    @trace_calls
    def __init__(self):
        self._reset_state()
        self.copy_source = ""  # set by the test message list before a copy: the name of the message copied
        self.start_at = None  # set by the view before /Modify: its page, which the elements open on

    @trace_calls
    def __eq__(self, other):
        return isinstance(other, CreateTestMessageState)

    @trace_calls
    def _reset_state(self):
        self.page = 0
        self.error = ""
        self.is_editing = False
        self.is_deleting = False
        self.temp_data = {
            "name": "",
            "template_name": "",
            "card_name": "",
            "element_values": {},
            "tags": [],
        }
        self.list_page = 0
        self.deleted_elements = set()

    @trace_calls
    def _render_screen(self, context, title, body_content, commands, page_info, prompt, body_top_right_text=None, action_hint=None):
        draw_screen(context, body_content, title=title, top_right=body_top_right_text, hint=action_hint, message=self.error, commands=commands, page_info=page_info)
        return input(f"{prompt}")
    @trace_calls
    def handle_input(self, context):
        self._reset_state()
        self.is_editing = context.editing_manager is not None
        # For edit, start at elements; for copy, start at name; for new, start at template; for delete, start at confirmation
        if self.is_editing:
            self.temp_data = {
                "name": context.active_work_in_progress.name,
                "template_name": context.active_work_in_progress.template_name,
                "card_name": context.active_work_in_progress.card_name,
                "element_values": context.active_work_in_progress.element_values.copy(),
                "tags": list(context.active_work_in_progress.tags),
            }
            self.page = 2  # Start at elements for edit
            self.list_page, self.start_at = self.start_at or 0, None  # opened from a view's page: the same page (or the last one)
        elif context.is_deleting:
            # For delete, use current test message and go to confirmation
            self.is_deleting = True
            self.temp_data = {
                "name": context.active_work_in_progress.name,
                "template_name": context.active_work_in_progress.template_name,
                "card_name": context.active_work_in_progress.card_name,
                "element_values": context.active_work_in_progress.element_values.copy(),
                "tags": list(context.active_work_in_progress.tags),
            }
            self.page = 3  # Start at confirmation for delete
        elif context.active_work_in_progress.template_name:
            # For copy, use the current test message name and truncate if needed
            base_name = context.active_work_in_progress.name
            new_name = base_name
            if len(new_name) > 50:
                new_name = "..." + new_name[-(50 - 3):]
            self.temp_data = {
                "name": new_name,
                "template_name": context.active_work_in_progress.template_name,
                "card_name": context.active_work_in_progress.card_name,
                "element_values": context.active_work_in_progress.element_values.copy(),
                "tags": list(context.active_work_in_progress.tags),
            }
            self.page = 1  # Start at name for copy
        copy_source, self.copy_source = self.copy_source, ""
        if self.is_deleting: breadcrumb = "Delete Test Message"
        elif self.is_editing: breadcrumb = "Modify Test Message"
        elif copy_source: breadcrumb = "Copy Test Message"
        else: breadcrumb = "Create Test Message"
        if self.is_deleting or self.is_editing or copy_source:  # the path names the message, as the list shows it
            template = next((t for t in context.message_template_manager.data if t.name == self.temp_data["template_name"]), None)
            breadcrumb += f" > {template.message_format if template else 'Unknown'} - {template.mti if template else 'Unknown'} - {copy_source or self.temp_data['name']}"
        context.add_breadcrumbs_menu(breadcrumb)
        context.add_previous_state(self)
        request_to_exit = False
        try:
            while not request_to_exit:
                exit_signal = None
                if self.page == 0:
                    exit_signal = self._page_select_template(context)
                elif self.page == 1:
                    exit_signal = self._page_enter_name(context)
                elif self.page == 2:
                    exit_signal = self._page_configure_elements(context)
                elif self.page == 3:
                    exit_signal = self._page_confirm(context)
                else:
                    exit_signal = "back"
                if exit_signal == "back":
                    request_to_exit = True
                elif exit_signal == "save_and_back":
                    context.active_work_in_progress = TestMessage(
                        name=self.temp_data["name"],
                        template_name=self.temp_data["template_name"],
                        card_name=self.temp_data["card_name"],
                        element_values=self.temp_data["element_values"],
                        tags=self.temp_data["tags"],
                    )
                    context.notice = "Test message saved." + context.save_active_test_message()
                    request_to_exit = True
                elif exit_signal == "delete_and_back":
                    context.delete_active_test_message()
                    context.notice = "Test message deleted."
                    request_to_exit = True
                elif exit_signal == "discard_and_back":
                    context.notice = "Changes discarded."
                    request_to_exit = True
            return context.back_to_previous_state()
        finally:
            context.discard_active_work()

    @trace_calls
    def _page_select_template(self, context):
        title = "Step 1 of 3: Select Template Message"
        templates = context.message_template_manager.data
        if not templates:
            self.error = "No message templates configured. Please create a template first."
            return "back"
        total_pages = math.ceil(len(templates) / ui.page_size(9)) or 1
        start = self.list_page * ui.page_size(9)
        templates_on_page = templates[start : start + ui.page_size(9)]
        body = ["  Available Templates:"]
        body.extend([f"    {i+1}. {t.mti} - {t.name}" for i, t in enumerate(templates_on_page, start=start)])
        nav_cmds = ["< >"] if total_pages > 1 else []
        commands = [" | ".join(nav_cmds), "[B]ack"]
        pagination_text = f"Page {self.list_page + 1}/{total_pages}" if total_pages > 1 else ""
        choice = self._render_screen(context, title, body, commands, "Select Template", "Enter number or command: ", body_top_right_text=pagination_text).lower()
        self.error = ""
        if choice in ["b", "back"]:
            return "discard_and_back"
        if choice in ["<", "prev"] and self.list_page > 0:
            self.list_page -= 1
            return None
        if choice in [">", "next"] and self.list_page < total_pages - 1:
            self.list_page += 1
            return None
        try:
            index = int(choice) - 1
            if 0 <= index < len(templates):
                self.temp_data["template_name"] = templates[index].name
                self.temp_data["name"] = templates[index].name
                # Initialize element_values with template required elements
                self.temp_data["element_values"] = {de_num: TestCaseValue(TestCaseValueType.FIXED, "") for de_num in templates[index].required_elements}
                self.page += 1
                return None
            self.error = "Invalid number."
        except ValueError:
            self.error = "Invalid input."
        return None

    @trace_calls
    def _page_enter_name(self, context):
        title = "Step 2 of 3: Enter New Name"
        existing_names = [tm.name for tm in context.test_message_manager.data]
        body = [f"  Name: {self.temp_data['name']}"]
        commands = ["[P]rev Step", "[N]ext Step", "[B]ack (Cancel)"]
        page_info = "Enter New Name"
        prompt = "Enter name or command: "
        choice = self._render_screen(context, title, body, commands, page_info, prompt).lower()
        self.error = ""
        if choice in ["b", "back"]:
            return "discard_and_back"
        if choice in ["p", "previous"] and not self.is_editing:
            self.page -= 1
            return None
        if choice in ["n", "next"] and not self.temp_data["name"]:
            self.error = "Name cannot be empty. Please enter a name or press N to confirm."
            return None
        if choice in ["n", "next"] and self.temp_data["name"]:
            if self.temp_data["name"] in existing_names and (not self.is_editing or self.temp_data["name"] != context.active_work_in_progress.name):
                self.error = "Name already exists."
                return None
            self.page += 1
            return None
        if not choice.strip():
            self.error = "Name cannot be empty."
            return None
        if len(choice) > 50:
            self.error = "Name too long (max 50 chars)."
            return None
        if choice in existing_names and (not self.is_editing or choice != context.active_work_in_progress.name):
            self.error = "Name already exists."
            return None
        self.temp_data["name"] = choice
        return None

    @trace_calls
    def _page_configure_elements(self, context):
        template = next((t for t in context.message_template_manager.data if t.name == self.temp_data["template_name"]), None)
        if not template:
            self.error = f"Template '{self.temp_data['template_name']}' not found."
            return "back"
        defs = get_definitions(template.message_format)

        while True:
            # Display template.required_elements plus user-added elements, excluding deleted elements
            element_nums = sorted(set(template.required_elements).union(self.temp_data["element_values"].keys()) - self.deleted_elements)
            title = f"Step 3 of 3: Configure {len(element_nums)} Data Elements"
            header = [f"    Template: {template.name}", *fit_tag_lines("    Tags:     ", self.temp_data['tags'], ui.columns, 3), ""]
            # Pages are filled by lines (an element can take more than one), in the room the title and header leave
            room = max(1, ui.rows - 2 - 2 - len(header))
            pages, lines = [], []
            for de_num in element_nums:
                block = self._element_lines(defs, de_num)
                if lines and len(lines) + len(block) > room:
                    pages.append(lines); lines = []
                lines.extend(block)
            pages.append(lines or ["    No data elements configured."])
            total_pages = len(pages)
            self.list_page = min(self.list_page, total_pages - 1)
            body = header + pages[self.list_page]
            nav_cmds = ["< >"] if total_pages > 1 else []
            commands = [" | ".join(nav_cmds), "[P]rev Step", "[D]one", "[B]ack (Cancel)"]
            pagination_text = f"Page {self.list_page + 1}/{total_pages}" if total_pages > 1 else ""
            action_hint = "Actions: /Add /Delete /Tags"
            choice = self._render_screen(context, title, body, commands, "Configure Elements", "Enter DE number or command: ", body_top_right_text=pagination_text, action_hint=action_hint).lower()
            self.error = ""
            
            if choice in ["b", "back"]:
                return "discard_and_back"
            if choice in ["p", "previous"]:
                self.page -= 1
                return None
            if choice in ["d", "done"]:
                self.page += 1
                return None
            if choice in ["<", "prev"] and self.list_page > 0:
                self.list_page -= 1
                continue
            if choice in [">", "next"] and self.list_page < total_pages - 1:
                self.list_page += 1
                continue
            if choice.startswith('/'):
                cmd = choice[1:].lower()
                if cmd in ['a', 'add']:
                    choice = input("Enter DE number to add: ").strip()
                    try:
                        de_num = int(choice)
                        if 2 <= de_num <= 128:
                            if de_num not in element_nums:
                                self.temp_data["element_values"][de_num] = TestCaseValue(TestCaseValueType.FIXED, "")
                                self.deleted_elements.discard(de_num)  # Remove from deleted if re-added
                                self.error = f"DE-{de_num} added."
                            else:
                                self.error = f"Error: DE-{de_num} already exists."
                        else:
                            self.error = "Error: DE must be between 2 and 128."
                    except ValueError:
                        self.error = "Error: Invalid DE number."
                    continue
                elif cmd in ['t', 'tags']:
                    self._edit_tags(context)
                    continue
                elif cmd in ['d', 'delete']:
                    choice = input("Enter DE number to delete: ").strip()
                    try:
                        de_num = int(choice)
                        if de_num in element_nums:
                            if de_num in self.temp_data["element_values"]:
                                del self.temp_data["element_values"][de_num]
                            self.deleted_elements.add(de_num)
                            self.error = f"DE-{de_num} deleted."
                        else:
                            self.error = f"Error: DE-{de_num} does not exist."
                    except ValueError:
                        self.error = "Error: Invalid DE number."
                    continue
                else:
                    self.error = f"Error: Unknown action '{choice}'."
                    continue
            try:
                de_num = int(choice)
                if de_num in element_nums:
                    original_page = self.list_page  # Store original page
                    current_tcv = self.temp_data["element_values"].get(de_num, TestCaseValue(TestCaseValueType.FIXED, ""))
                    self._configure_element(context, de_num, current_tcv, template)
                    self.list_page = original_page  # Restore original page
                else:
                    self.error = "Error: Invalid number."
                continue
            except ValueError:
                self.error = "Error: Invalid input."
                continue

    @trace_calls
    def _configure_element(self, context, de_num, current_tcv, template):
        defs = get_definitions(template.message_format)
        title = f"Configure DE-{de_num} - {defs.iso_data_element_definitions.get(de_num, ['Unknown'])[0]}"
        de_name, data_type, length_type, max_length = defs.iso_data_element_definitions.get(de_num, ["Unknown", "ans", "fixed", 0])
        if data_type == "b" and length_type == "fixed": max_length //= 4  # bits, typed as hex digits
        format_display = defs.iso_data_element_data_types.get(data_type, data_type)
        length_display = f"{length_type} ({max_length})" if length_type != "fixed" else f"fixed ({max_length})"
        allowed_types = defs.value_type_permissions(de_num)
        mti_response = int(template.mti[2]) in [1, 3, 5, 7]
        body = [
            f"  Format: {format_display}",
            f"  Length: {length_display}",
            f"  Content: {'CARD ' if current_tcv.value_type == TestCaseValueType.FROM_CARD else current_tcv.value_type.name}",
        ]
        # Determine content type display and actions
        type_options = {
            1: TestCaseValueType.FIXED,
            2: TestCaseValueType.CALCULATED,
            3: TestCaseValueType.COPY,
            4: TestCaseValueType.INCREMENT,
            5: TestCaseValueType.RANDOM,
            6: TestCaseValueType.SUBFIELDS,
            7: TestCaseValueType.ZEROS,
            8: TestCaseValueType.BLANKS,
            9: TestCaseValueType.SEQUENCE,
        }
        has_select = de_num in [2, 18, 19, 49, 50, 51]
        is_subfields = current_tcv.value_type == TestCaseValueType.SUBFIELDS
        layout = self._get_layout(defs, de_num, current_tcv) if is_subfields else None
        if is_subfields:
            layout_text = f"{layout.name} ({layout.layout_type})" if layout else "Not Set"
            body.append(f"  Subfields: {layout_text}"[:ui.columns])
        valid_options = []
        for i, (key, value_type) in enumerate(type_options.items(), 1):
            if value_type in allowed_types and (value_type != TestCaseValueType.COPY or mti_response):
                valid_options.append((i, value_type.name))

        select_action = "/Select" if has_select else ""
        content_action = "/Content" if len(valid_options) > 1 or any(opt[1] != "FIXED" for opt in valid_options) else ""
        layout_action = "/Layout" if is_subfields else ""
        subfields_action = ("/Subfields (/sf)" if has_select else "/Subfields") if layout else ""
        actions = " ".join(filter(None, [select_action, content_action, layout_action, subfields_action]))
        action_hint = f"Actions: {actions}" if actions else None

        content_display = "CARD " if current_tcv.value_type == TestCaseValueType.FROM_CARD else current_tcv.value_type.name
        value_display = self._value_display(current_tcv)
        value_length = len(value_display) if value_display != "Not Set" else 0
        value_line = f"  Value: [{value_length}] "
        remaining_space = ui.columns - len(value_line)
        if length_type in [".", "..", "..."] and value_length <= remaining_space:
            body.append(f"{value_line}[{value_display}]")
        else:
            body.append(f"{value_line}[{value_display[:remaining_space]}]")
            remaining = value_display[remaining_space:]
            while remaining:
                chunk = remaining[:60]
                body.append(f"               [{chunk}]")
                remaining = remaining[60:]
        commands = ["[B]ack"]
        page_info = "Configure Element"
        prompt = "Enter Value: " if (len(valid_options) == 1 and valid_options[0][1] == "FIXED" and not has_select) else "Enter Value or Action: "
        self.error = ""
        while True:
            choice = self._render_screen(context, title, body, commands, page_info, prompt, action_hint=action_hint)
            if choice in ["b", "back"]:
                return
            try:
                if choice.startswith("/"):
                    cmd = choice[1:].lower()
                    if cmd in ["s", "select"] and has_select:
                        value = self._select_card(context, template) if de_num == 2 else self._select_predefined_value(context, defs, de_num, max_length)
                        if value:
                            self.temp_data["element_values"][de_num] = TestCaseValue(value_type=TestCaseValueType.FIXED, value=value)
                            if de_num == 2:
                                self.temp_data["element_values"][de_num] = TestCaseValue(value_type=TestCaseValueType.FROM_CARD, value=value)
                            return
                        continue
                    elif is_subfields and cmd in ["l", "layout"]:
                        new_tcv = self._choose_layout(context, defs, de_num, current_tcv)
                        if new_tcv:
                            self.temp_data["element_values"][de_num] = new_tcv
                            self._configure_element(context, de_num, new_tcv, template)  # shows /Subfields
                            return
                        continue
                    elif layout and (cmd in ["sf", "subfields"] or (cmd == "s" and not has_select)):
                        self._configure_subfields(context, de_num, layout, current_tcv, mti_response)
                        return
                    elif cmd in ["c", "content"] and len(valid_options) > 0:
                        new_type = self._choose_content(context, f"Content of DE-{de_num}", [type_options[num] for num, _ in valid_options], content_display.strip(), data_type)
                        if not new_type:
                            continue
                        new_tcv = current_tcv if new_type == current_tcv.value_type == TestCaseValueType.SUBFIELDS \
                            else TestCaseValue(value_type=new_type)
                        if new_type in FILL_TYPES:
                            new_tcv.value = fill(new_type, data_type, max_length)
                        self.temp_data["element_values"][de_num] = new_tcv
                        if new_tcv.value_type == TestCaseValueType.SUBFIELDS:
                            self._configure_element(context, de_num, new_tcv, template)  # shows /Subfields
                        return
                    else:
                        self.error = f"Error: Invalid action."
                        continue
                else:
                    value = choice
                    if length_type == "fixed" and len(value) != max_length:
                        self.error = f"Error: Value must be exactly {max_length} characters long."
                        continue
                    elif length_type in [".", "..", "..."] and len(value) > max_length:
                        self.error = f"Error: Value cannot exceed {max_length} characters."
                        continue
                    if data_type == "n" and not value.isdigit():
                        self.error = f"Error: Value must be numeric only."
                        continue
                    validations = defs.iso_data_element_validations.get(de_num, [])
                    for validation_func in validations:
                        func = globals().get(validation_func)
                        if func and not (func(value, definitions=defs) if "definitions" in inspect.signature(func).parameters else func(value)):
                            self.error = f"Error: Value '{value}' is not valid for DE-{de_num} according to {validation_func}."
                            continue
                    self.temp_data["element_values"][de_num] = TestCaseValue(value_type=TestCaseValueType.FIXED, value=value)
                    self.error = ""
                    return
            except ValueError as e:
                self.error = f"Error: {str(e)}"
                continue

    def _definitions(self, context):
        """Definitions of the format of the test message's template (ISO's if the template is gone)."""
        template = next((t for t in context.message_template_manager.data if t.name == self.temp_data.get("template_name")), None)
        return get_definitions(template.message_format if template else "ISO")

    @staticmethod
    def _value_display(tcv) -> str:
        """Text shown for a DE value; SUBFIELDS values are shown as id=value pairs."""
        if tcv.value_type == TestCaseValueType.SUBFIELDS:
            return " ".join(f"{k}={kind if (kind := tcv.subfield_types.get(k)) in ('COPY', 'RANDOM') else v}"
                            for k, v in tcv.subfields.items()) or "Not Set"
        return tcv.value if tcv.value else "Not Set"

    def _get_layout(self, defs, de_num, tcv):
        """The subfield layout chosen for a SUBFIELDS value, or None."""
        if not tcv.layout:
            return None
        layout = defs.layout(de_num, tcv.layout)
        if not layout:
            self.error = f"Error: {defs.name} defines no subfield layout '{tcv.layout}' for DE-{de_num}."
        return layout

    def _choose_content(self, context, title, value_types, current, data_type):
        """Lists the contents allowed, one per line; returns the one chosen, or None."""
        about = {
            TestCaseValueType.FIXED: "a value you type",
            TestCaseValueType.CALCULATED: "worked out when the message is sent",
            TestCaseValueType.COPY: "taken from the request",
            TestCaseValueType.INCREMENT: "the request's value plus one",
            TestCaseValueType.RANDOM: "a random number, the whole length",
            TestCaseValueType.SUBFIELDS: "built from subfields",
            TestCaseValueType.ZEROS: "all zeros, the whole length",
            TestCaseValueType.BLANKS: "all spaces, the whole length",
            TestCaseValueType.SEQUENCE: f"{fill(TestCaseValueType.SEQUENCE, data_type, 10)}..., the whole length",
        }
        body = [f"  Current: {current}", ""]
        body += [f"    {i}. {t.name:<11} {about.get(t, '')}"[:ui.columns] for i, t in enumerate(value_types, start=1)]
        self.error = ""
        while True:
            choice = self._render_screen(context, title, body, ["[B]ack"], "Select Content", "Enter number: ").strip().lower()
            if choice in ["b", "back"]:
                return None
            if choice.isdigit() and 1 <= int(choice) <= len(value_types):
                return value_types[int(choice) - 1]
            self.error = f"Error: Enter a number from 1 to {len(value_types)}."

    def _choose_layout(self, context, defs, de_num, current_tcv):
        """Asks which of the DE's subfield layouts builds it; returns the new SUBFIELDS value, or None if nothing was chosen."""
        layouts = defs.layouts(de_num)
        if not layouts:
            self.error = f"Error: {defs.name} has no subfield layouts for DE-{de_num}; make one in Configure > Subfield Layouts."; return None
        body = [f"  Current: {current_tcv.layout or 'Not Set'}", ""]
        body += [f"    {i}. {l.name} ({l.layout_type})"[:ui.columns] for i, l in enumerate(layouts, start=1)]
        self.error = ""
        while True:
            choice = self._render_screen(context, f"Subfield layout for DE-{de_num}", body, ["[B]ack"], "Subfield Layout", "Enter number: ")
            if choice in ["b", "back"]:
                return None
            if choice.isdigit() and 1 <= int(choice) <= len(layouts):
                name = layouts[int(choice) - 1].name
                if name == current_tcv.layout:
                    return current_tcv
                return TestCaseValue(TestCaseValueType.SUBFIELDS, layout=name)  # values of another layout do not carry over
            self.error = "Error: Invalid number."

    @trace_calls
    def _configure_subfields(self, context, de_num, layout, current_tcv, mti_response):
        """Lists the subfields of a DE; a number configures one, like a DE. Saved as a SUBFIELDS value on Done."""
        is_mine = current_tcv.value_type == TestCaseValueType.SUBFIELDS
        values = dict(current_tcv.subfields) if is_mine else {}
        kinds = dict(current_tcv.subfield_types) if is_mine else {}  # id -> content; FIXED if absent
        page = 0
        self.error = ""
        while True:
            title = f"Subfields of DE-{de_num} - {layout.name} ({layout.layout_type})"
            total_pages = max(1, math.ceil(len(layout.all_subfields) / ui.page_size(9)))
            page = min(page, total_pages - 1)
            start = page * ui.page_size(9)
            body = []
            for i, sf in enumerate(layout.all_subfields[start:start + ui.page_size(9)], start=start + 1):
                length = f"{sf.data_type} {sf.length_type} {sf.length}" if sf.length_type != "fixed" else f"{sf.data_type} {sf.length}"
                label = f"    {i}. {sf.id:<4} {sf.name[:24]:<24} {'(' + length + ')':<14}"
                body.append(f"{label} - {self._subfield_display(sf.id, values, kinds)}"[:ui.columns])
            body.extend(["", f"  Value: [{self._subfields_preview(layout, values, kinds, de_num)}]"[:ui.columns]])
            pagination_text = f"Page {page + 1}/{total_pages}" if total_pages > 1 else ""
            commands = [page_nav(page, total_pages), "[D]one", "[B]ack (Cancel)"]
            choice = self._render_screen(context, title, body, commands, "Configure Subfields", "Enter a number to configure, an action, or command: ",
                                         body_top_right_text=pagination_text, action_hint="Actions: /Clear <number>").strip().lower()
            self.error = ""
            if choice in ["b", "back"]:
                return
            if choice in ["<", "prev"] and page > 0:
                page -= 1; continue
            if choice in [">", "next"] and page < total_pages - 1:
                page += 1; continue
            if choice in ["d", "done"]:
                if not values:
                    self.temp_data["element_values"][de_num] = TestCaseValue(TestCaseValueType.FIXED, "")
                    return
                missing = [sf.id for sf in layout.leading if sf.id not in values]
                if missing:
                    self.error = f"Error: Leading subfield(s) {', '.join(missing)} must have a value."; continue
                if not any(kinds.get(k) in ("COPY", "RANDOM") for k in values):  # else it is only built when sent
                    try:
                        subfields.encode(layout, values, de_num)
                    except MessageGenerationError as e:
                        self.error = f"Error: {e}"; continue
                order = [sf.id for sf in layout.all_subfields]
                ordered = {sf_id: values[sf_id] for sf_id in order if sf_id in values}
                ordered_kinds = {sf_id: kinds[sf_id] for sf_id in order if sf_id in values and kinds.get(sf_id, "FIXED") != "FIXED"}
                self.temp_data["element_values"][de_num] = TestCaseValue(TestCaseValueType.SUBFIELDS, subfields=ordered, layout=layout.name,
                                                                         subfield_types=ordered_kinds)
                return
            command, _, arg = choice.partition(" ")
            if command in ["/c", "/clear"]:
                arg = arg.strip()
                if not arg.isdigit() or not (1 <= int(arg) <= len(layout.all_subfields)):
                    self.error = f"Error: Enter /Clear and a subfield number from 1 to {len(layout.all_subfields)}, e.g. /Clear 1."; continue
                sf_id = layout.all_subfields[int(arg) - 1].id
                values.pop(sf_id, None); kinds.pop(sf_id, None)
                continue
            if not choice.isdigit() or not (1 <= int(choice) <= len(layout.all_subfields)):
                self.error = f"Error: Enter a subfield number from 1 to {len(layout.all_subfields)}."; continue
            self._configure_subfield(context, de_num, layout.all_subfields[int(choice) - 1], values, kinds, mti_response)

    @staticmethod
    def _subfield_display(sf_id, values, kinds) -> str:
        """'FIXED [12]', 'COPY', 'ZEROS [000]'... for a subfield; 'Not Set' when it has no value."""
        if sf_id not in values:
            return "Not Set"
        kind = kinds.get(sf_id, "FIXED")
        return kind if kind in ("COPY", "RANDOM") else f"{kind} [{values[sf_id]}]"

    @staticmethod
    def _subfields_preview(layout, values, kinds, de_num) -> str:
        """The DE as it will go out; with COPY or RANDOM subfields it is only known when the message is sent."""
        if not values:
            return ""
        if any(kinds.get(k) in ("COPY", "RANDOM") for k in values):
            return "built when the message is sent (COPY / RANDOM subfields)"
        try:
            return subfields.encode(layout, values, de_num)
        except MessageGenerationError as e:
            return f"(invalid: {e})"

    def _configure_subfield(self, context, de_num, sf, values, kinds, mti_response):
        """One subfield, like a DE: type its value, or /Content picks where it comes from; /Clear empties it."""
        defs = self._definitions(context)
        allowed = [TestCaseValueType.FIXED]
        if mti_response: allowed.append(TestCaseValueType.COPY)
        if sf.data_type == "n": allowed.append(TestCaseValueType.RANDOM)
        allowed += FILLS_BY_DATA_TYPE.get(sf.data_type, [])
        self.error = ""
        while True:
            kind = kinds.get(sf.id, "FIXED") if sf.id in values else "Not Set"
            value = values.get(sf.id, "") if kind not in ("COPY", "RANDOM", "Not Set") else ""
            length = f"{sf.length_type} ({sf.length})" if sf.length_type != "fixed" else f"fixed ({sf.length})"
            body = [f"  Format: {defs.iso_data_element_data_types.get(sf.data_type, sf.data_type)}",
                    f"  Length: {length}",
                    f"  Content: {kind}",
                    f"  Value: [{len(value)}] [{value or 'Not Set'}]"[:ui.columns]]
            choice = self._render_screen(context, f"DE-{de_num} subfield {sf.id} - {sf.name}", body, ["[B]ack"], "Configure Subfield",
                                         "Enter Value or Action: ", action_hint="Actions: /Content /Clear")
            self.error = ""
            if choice.strip().lower() in ["b", "back"]:
                return
            if choice.strip().lower() in ["/c", "/content"]:
                new_kind = self._choose_content(context, f"Content of DE-{de_num} subfield {sf.id}", allowed, kind, sf.data_type)
                if new_kind is None:
                    continue
                if new_kind == TestCaseValueType.FIXED:
                    if kinds.get(sf.id, "FIXED") != "FIXED":  # a value is typed next
                        values.pop(sf.id, None); kinds.pop(sf.id, None)
                    continue
                values[sf.id] = fill(new_kind, sf.data_type, sf.length) if new_kind in FILL_TYPES else ""
                kinds[sf.id] = new_kind.name
                return
            if choice.strip().lower() in ["/clear"]:
                values.pop(sf.id, None); kinds.pop(sf.id, None)
                return
            if choice.startswith("/"):
                self.error = "Error: Invalid action."; continue
            if (err := subfields.validate_subfield_value(sf, choice)):
                self.error = f"Error: {err}"; continue
            values[sf.id] = choice; kinds.pop(sf.id, None)
            return

    @trace_calls
    def _select_card(self, context, template):
        title = "Select Card for DE-2"
        cards = context.card_manager.data
        if not cards:
            self.error = f"Error: No cards configured. Please create a card first."
            return None
        body = ["  Available Cards:"]
        option_list = list(enumerate(cards))
        total_pages = math.ceil(len(option_list) / ui.page_size(9)) or 1
        start = self.list_page * ui.page_size(9)
        options_on_page = option_list[start : start + ui.page_size(9)]
        body = ["  Available Cards:"]
        body.extend([f"    {start + i + 1}. {c.name}" for i, c in enumerate(options_on_page)])
        nav_cmds = ["< >"] if total_pages > 1 else []
        commands = [" | ".join(nav_cmds), "[B]ack"]
        pagination_text = f"Page {self.list_page + 1}/{total_pages}" if total_pages > 1 else ""
        choice = self._render_screen(context, title, body, commands, "Select Card", "Enter number: ", body_top_right_text=pagination_text).lower()
        if choice in ["b", "back"]:
            return None
        if choice in ["<", "prev"] and self.list_page > 0:
            self.list_page -= 1
            return None
        if choice in [">", "next"] and self.list_page < total_pages - 1:
            self.list_page += 1
            return None
        try:
            index = int(choice) - 1
            if 0 <= index < len(option_list):
                card = option_list[index][1]
                self.temp_data["card_name"] = card.name
                pan_value = card.pan
                self.temp_data["element_values"][2] = TestCaseValue(value_type=TestCaseValueType.FROM_CARD, value=pan_value)
                for card_de_num, field in get_definitions(template.message_format).CARD_DE_MAP.items():
                    value = getattr(card, field)() if callable(getattr(card, field)) else getattr(card, field)
                    if value and card_de_num in template.required_elements:
                        self.temp_data["element_values"][card_de_num] = TestCaseValue(value_type=TestCaseValueType.FROM_CARD, value=str(value))
                if 55 in template.required_elements and card.emv_data.aid:  # chip data is built when the message is sent
                    self.temp_data["element_values"][55] = TestCaseValue(value_type=TestCaseValueType.CALCULATED)
                if 52 in template.required_elements and card.pin:  # so is the PIN block
                    self.temp_data["element_values"][52] = TestCaseValue(value_type=TestCaseValueType.CALCULATED)
                return pan_value
            self.error = f"Error: Invalid number."
        except ValueError:
            self.error = f"Error: Invalid input."
        return None

    @trace_calls
    def _select_predefined_value(self, context, defs, de_num, max_length):
        title = f"Select Value for DE-{de_num}"
        if de_num == 18:
            options = defs.iso_mcc_codes
        elif de_num == 19:
            options = defs.iso_country_numeric_codes
        elif de_num in [49, 50, 51]:
            options = defs.iso_currency_codes
        else:
            return None
        original_page = self.list_page  # Store original page from _page_configure_elements
        body = ["  Available Options:"]
        option_list = list(options.items())
        total_pages = math.ceil(len(option_list) / ui.page_size(9)) or 1
        self.list_page = 0
        while True:
            start = self.list_page * ui.page_size(9)
            options_on_page = option_list[start : start + ui.page_size(9)]
            body = ["  Available Options:"]
            for i, (code, desc) in enumerate(options_on_page):
                # Truncate description to 60 chars with "..." if needed
                desc_truncated = desc if len(desc) <= 60 else desc[:57] + "..."
                body.append(f"    {start + i + 1}. {code} - {desc_truncated}")
            nav_cmds = ["< >"] if total_pages > 1 else []
            commands = [" | ".join(nav_cmds), "[B]ack"]
            pagination_text = f"Page {self.list_page + 1}/{total_pages}" if total_pages > 1 else ""
            choice = self._render_screen(context, title, body, commands, "Select Value", "Enter number or command: ", body_top_right_text=pagination_text).lower()
            self.error = ""
            if choice in ["b", "back"]:
                self.list_page = original_page  # Restore original page
                return None
            if choice in ["<", "prev"] and self.list_page > 0:
                self.list_page -= 1
                continue
            if choice in [">", "next"] and self.list_page < total_pages - 1:
                self.list_page += 1
                continue
            try:
                index = int(choice) - 1
                if 0 <= index < len(option_list):
                    selected_code = option_list[index][0]
                    if len(selected_code) <= max_length:
                        self.list_page = original_page  # Restore original page
                        return selected_code
                    self.error = f"Error: Selected code '{selected_code}' exceeds maximum length of {max_length}."
                else:
                    self.error = f"Error: Invalid option number."
            except ValueError:
                self.error = f"Error: Invalid input."
            continue

    def _view_all_tags(self, context):
        """Every tag in use, in alphabetical order, one per line and page by page."""
        tags = all_tags(context.test_message_manager.data)
        per_page = max(1, ui.rows - 2 - 2 - 1)  # under the title and the heading line
        total_pages = max(1, math.ceil(len(tags) / per_page))
        page = 0
        self.error = ""
        while True:
            body = [f"  {len(tags)} tag(s) in use:"] + [f"    {paint(tag, 'blue')}" for tag in tags[page * per_page:(page + 1) * per_page]]
            pagination_text = f"Page {page + 1}/{total_pages}" if total_pages > 1 else ""
            choice = self._render_screen(context, "All Tags in Use", body, ["< >" if total_pages > 1 else "", "[B]ack"],
                                         "View Tags", "Enter command: ", body_top_right_text=pagination_text).strip().lower()
            if choice == "<" and page > 0: page -= 1
            elif choice == ">" and page < total_pages - 1: page += 1
            elif choice in ["b", "back", ""]: return

    def _element_lines(self, defs, de_num: int) -> list[str]:
        """The lines that show one DE in step 3: its name and content, and its value on more lines when long."""
        lines = []
        de_name = defs.iso_data_element_definitions.get(de_num, ["Unknown"])[0]
        de_name_padded = de_name.ljust(30, " ") if len(de_name) <= 30 else de_name[:27] + "..."
        current_value = self.temp_data["element_values"].get(de_num, TestCaseValue(TestCaseValueType.FIXED, ""))
        value_type = "CARD " if current_value.value_type == TestCaseValueType.FROM_CARD else current_value.value_type.name
        value_display = self._value_display(current_value)
        padding = "  " if de_num < 10 else " " if de_num < 100 else ""
        base_line = f"    {padding}{de_num}. {de_name_padded} - {value_type}"
        if len(value_type) + len(value_display) + 1 <= 38:
            lines.append(f"{base_line} [{value_display}]")
        else:
            lines.append(f"{base_line}")
            if len(value_display) > 60 and value_display != "Not Set" and current_value.value_type not in [TestCaseValueType.CALCULATED, TestCaseValueType.COPY, TestCaseValueType.INCREMENT, TestCaseValueType.RANDOM]:
                remaining = value_display
                while len(remaining) > 60:
                    chunk = remaining[:60]
                    lines.append(f"         [{chunk}]")
                    remaining = remaining[60:]
                if remaining:
                    lines.append(f"         [{remaining}]")
            elif value_display != "Not Set" and current_value.value_type not in [TestCaseValueType.CALCULATED, TestCaseValueType.COPY, TestCaseValueType.INCREMENT, TestCaseValueType.RANDOM]:
                lines.append(f"         [{value_display}]")
        return lines

    def _edit_tags(self, context):
        """A screen to edit the test message's tags: type tags to add them, -TAG to remove one, -1 the last one added."""
        self.error = ""
        while True:
            tags = self.temp_data["tags"]
            room = ui.rows - 2 - 2  # under the title
            body = ["  Tags of this test message:", *fit_tag_lines("    ", tags, ui.columns, room - 3)]
            others = [tag for tag in all_tags(context.test_message_manager.data) if tag not in tags]
            if others:  # in the lines left; the rest are summed up as +N tags, and /View lists them all
                body += ["", *fit_tag_lines("  Other tags in use: ", others, ui.columns, room - len(body) - 1)]
            hint = "Actions: /View;  Add: tag[, other tag], Remove: -tag or -1(Last) or -(all)"
            choice = self._render_screen(context, f"Tags of '{self.temp_data['name']}'"[:ui.columns], body[:room], ["[B]ack"],
                                         "Configure Tags", "Enter Tag[s] or action: ", action_hint=hint)
            self.error = ""  # an error is shown once
            if choice.strip().lower() in ["b", "back", ""]:
                return
            if choice.strip().lower() in ["/v", "/view"]:
                self._view_all_tags(context)
                continue
            if choice.strip().startswith("/"):
                self.error = f"Error: Unknown action '{choice.strip()}'."
                continue
            self.temp_data["tags"] = edit_tags(tags, choice)

    @trace_calls
    def _page_confirm(self, context):
        title = "Final Confirmation, Do you want to delete this message?" if self.is_deleting else "Final Confirmation, please review"
        commands = ["[Y]es (Delete)", "[N]o (Cancel)"] if self.is_deleting else ["[Y]es (Save)", "[N]o (Discard)"]
        self.list_page = 0  # Reset to page 1
        while True:
            body = [
                f"    Name:           {self.temp_data['name']}",
                f"    Template:       {self.temp_data['template_name']}",
                f"    Card:           {self.temp_data['card_name'] or 'None'}",
                *fit_tag_lines("    Tags:           ", self.temp_data['tags'], ui.columns, 3),
            ]
            users = test_message_users(self.temp_data['name'], context.test_sequence_manager.data) if self.is_deleting else []
            body += [*used_by_lines(users, "sequence", 4), "    Data Elements:"]
            element_list = sorted(self.temp_data["element_values"].items())
            per_page = max(1, ui.rows - 2 - 2 - len(body))  # the room the title and the lines above leave
            total_pages = max(1, math.ceil(len(element_list) / per_page))
            self.list_page = min(self.list_page, total_pages - 1)
            start = self.list_page * per_page
            elements_on_page = element_list[start : start + per_page]
            for de_num, tcv in elements_on_page:
                de_name = self._definitions(context).iso_data_element_definitions.get(de_num, ["Unknown"])[0]
                de_name_padded = de_name.ljust(30, " ") if len(de_name) <= 30 else de_name[:27] + "..."
                value_str = self._value_display(tcv) if (tcv.value or tcv.subfields) else ""
                display = f"      DE-{de_num:<3} {de_name_padded} - {tcv.value_type.name} {value_str}"
                body.append(display[:ui.columns])
            nav_cmds = ["< >"] if total_pages > 1 else []
            commands_with_nav = nav_cmds + commands
            pagination_text = f"Page {self.list_page + 1}/{total_pages}" if total_pages > 1 else ""
            page_info = "Final Confirmation"
            prompt = "Delete it? " if self.is_deleting else "Save it? "
            hint = "WARNING: they will no longer find it. This action cannot be undone." if users else None
            choice = self._render_screen(context, title, body, commands_with_nav, page_info, prompt, body_top_right_text=pagination_text, action_hint=hint).lower()
            self.error = ""
            if choice in ["y", "yes"]:
                return "delete_and_back" if self.is_deleting else "save_and_back"
            if choice in ["n", "no"]:
                return "discard_and_back"
            if choice in ["<", "prev"] and self.list_page > 0:
                self.list_page -= 1
                continue
            if choice in [">", "next"] and self.list_page < total_pages - 1:
                self.list_page += 1
                continue
            self.error = "Invalid command. Enter Y or N."
            continue