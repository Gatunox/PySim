import logging
import math
import copy
from .State import State, clear_screen_full as clear_screen
from .ui import ui
from lib.colors import paint_arrow, paint_connection, paint_footer, paint_body, paint_title, paint_message
from core.models import TestSequence
from lib.sequence_runner import step_label, step_mti, is_response_step, ANY_RESPONSE, APPROVE, DECLINE, WILDCARD_ROLES
from lib.log import get_logger, trace_calls

logger = get_logger(__name__)


class CreateSequenceMenuState(State):
    """Handles creation, modification, or deletion of a TestSequence."""

    @trace_calls
    def __init__(self):
        self._reset_state()
        self.copy_source = ""  # set by the sequence list before a copy: the name of the sequence copied

    @trace_calls
    def __eq__(self, other):
        return isinstance(other, CreateSequenceMenuState)

    @trace_calls
    def _reset_state(self):
        self.page = 0
        self.error = ""
        self.is_editing = False
        self.is_deleting = False
        self.temp_data = {"name": "", "steps": [], "role": "acquirer"}
        self.list_page = 0
        self.name_prefix = ""  # "group.subgroup." of a sequence created from a subgroup

    @trace_calls
    def _render_screen(self, context, title, body_content, commands, page_info, prompt, body_top_right_text=None, action_hint=None):
        clear_screen()
        print(f"Connection status: {paint_connection(context.get_connection_status())}\n")
        print(context.get_breadcrumbs_menu())
        print("-" * ui.columns)
        hint_line_content = f"{action_hint}" if action_hint else ""
        if self.error:
            second_to_last_line, last_line = hint_line_content, paint_message(self.error, ui.columns)
        else:
            second_to_last_line, last_line = "", hint_line_content
        main_content_height = ui.rows - 2
        main_content = []
        if title:
            main_content.extend([paint_title(title), ""])
        if body_top_right_text and body_content:
            first_line = body_content[0] if body_content else ""
            padded_first_line = first_line.ljust(ui.columns - len(body_top_right_text)) + body_top_right_text
            main_content.append(padded_first_line)
            main_content.extend(body_content[1:])
        else:
            main_content.extend(body_content)
        padding = main_content_height - len(main_content)
        if padding > 0:
            main_content.extend([""] * padding)
        full_body = main_content[:main_content_height] + [second_to_last_line, last_line]
        print("\n".join(paint_body(full_body)))
        print("-" * ui.columns)
        command_str = " | ".join(filter(None, commands))
        footer_line = command_str.ljust(ui.columns - len(page_info)) + page_info
        print(paint_footer(footer_line))
        return input(f"{prompt}").strip()

    @trace_calls
    def handle_input(self, context):
        self._reset_state()
        self.is_editing = context.editing_manager is not None
        if self.is_editing:
            self.temp_data = {"name": context.active_work_in_progress.name, "steps": copy.deepcopy(context.active_work_in_progress.steps),
                              "role": context.active_work_in_progress.role}
            self.page = 1
        elif context.is_deleting:
            self.is_deleting = True
            self.temp_data = {"name": context.active_work_in_progress.name, "steps": copy.deepcopy(context.active_work_in_progress.steps),
                              "role": context.active_work_in_progress.role}
            self.page = 2  # Start at confirmation for delete
        copy_source, self.copy_source = self.copy_source, ""
        if not (self.is_editing or self.is_deleting or copy_source) and context.active_work_in_progress:
            # a new sequence is created in the subgroup it was started from: the name typed is its last part
            self.name_prefix = context.active_work_in_progress.name if context.active_work_in_progress.name.endswith(".") else ""
        if copy_source and not (self.is_editing or self.is_deleting):  # a copy starts from the copied sequence's name and steps
            self.temp_data = {"name": context.active_work_in_progress.name, "steps": copy.deepcopy(context.active_work_in_progress.steps),
                              "role": context.active_work_in_progress.role}
        if self.is_deleting: breadcrumb = "Delete Test Sequence"
        elif self.is_editing: breadcrumb = "Modify Test Sequence"
        elif copy_source: breadcrumb = "Copy Test Sequence"
        else: breadcrumb = "Create Test Sequence"
        if self.is_editing or self.is_deleting or copy_source:  # the path names the sequence
            breadcrumb += f" > {copy_source or self.temp_data['name']}"
        context.add_breadcrumbs_menu(breadcrumb)
        context.add_previous_state(self)
        request_to_exit = False
        try:
            while not request_to_exit:
                exit_signal = None
                if self.page == 0:
                    exit_signal = self._page_enter_name(context)
                elif self.page == 1:
                    exit_signal = self._page_manage_steps(context)
                elif self.page == 2:
                    exit_signal = self._page_confirm(context)
                else:
                    exit_signal = "back"
                if exit_signal == "back":
                    request_to_exit = True
                elif exit_signal == "save_and_back":
                    context.active_work_in_progress = TestSequence(
                        name=self.temp_data["name"],
                        steps=self.temp_data["steps"],
                        role=self.temp_data["role"],
                    )
                    context.save_active_sequence()
                    print("\nTest sequence saved successfully!")
                    input("Press Enter to continue...")
                    request_to_exit = True
                elif exit_signal == "delete_and_back":
                    context.delete_active_sequence()
                    print("\nTest sequence deleted successfully!")
                    input("Press Enter to continue...")
                    request_to_exit = True
                elif exit_signal == "discard_and_back":
                    print("\nChanges discarded.")
                    input("Press Enter to continue...")
                    request_to_exit = True
            return context.back_to_previous_state()
        finally:
            context.discard_active_work()

    @trace_calls
    def _page_enter_name(self, context):
        title = "Step 1 of 2: Enter New Name"
        existing_names = [seq.name for seq in context.test_sequence_manager.data]
        if self.name_prefix:
            body = [f"  Group: {self.name_prefix[:-1]}", f"  Name:  {self.temp_data['name'][len(self.name_prefix):]}"]
        else:
            body = [f"  Name: {self.temp_data['name']}"]
        commands = ["[N]ext", "[P]revious", "[B]ack (Cancel)"]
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
        if self.name_prefix:
            if "." in choice:
                self.error = "The name cannot contain dots; the group and subgroup are added."
                return None
            choice = self.name_prefix + choice
        if choice in existing_names and (not self.is_editing or choice != context.active_work_in_progress.name):
            self.error = "Name already exists."
            return None
        self.temp_data["name"] = choice
        return None

    @trace_calls
    def _page_manage_steps(self, context):
        title = f"Step 2 of 2: Configure {len(self.temp_data['steps'])} Steps"
        role = self.temp_data['role']
        total_pages = max(1, math.ceil(len(self.temp_data['steps']) / ui.page_size(7)))
        self.list_page = min(self.list_page, total_pages - 1)
        start = self.list_page * ui.page_size(7)
        steps_on_page = self.temp_data['steps'][start : start + ui.page_size(7)]
        body = [f"  Role: {role.capitalize()}", "", f"  Steps ({len(self.temp_data['steps'])}):"]
        body.extend([paint_arrow(f"    #{start + i + 1}. {self._label(context, step)}"[:ui.columns]) for i, step in enumerate(steps_on_page)])
        nav_cmds = ["< >"] if total_pages > 1 else []
        commands = [" | ".join(nav_cmds), "Done", "Previous", "Back (Cancel)"]
        pagination_text = f"Page {self.list_page + 1}/{total_pages}" if total_pages > 1 else ""
        wildcards = "/Any (response)" if role == "acquirer" else "/Approve /Decline"
        action_hint = f"Actions: /Add {wildcards} /Delete /Role"
        choice = self._render_screen(context, title, body, commands, "Configure Steps", "Enter command: ", body_top_right_text=pagination_text, action_hint=action_hint).lower()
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
            return None
        if choice in [">", "next"] and self.list_page < total_pages - 1:
            self.list_page += 1
            return None
        if choice.startswith('/'):
            cmd = choice[1:].lower()
            if cmd in ['a', 'add']:
                # Redirect to ConfigureTestMessageMenuState to select a test message
                context.add_previous_state(self)
                context.add_breadcrumbs_menu("Select Test Message")
                next_state = context.get_state('ConfigureTestMessageMenuState')
                next_state.select_mode = True  # a number picks the message
                next_state.handle_input(context)
                if context.path and context.path[-1] == "Select Test Message":  # back on this screen: drop it from the path
                    context.pop_breadcrumbs_menu()
                selected_message = context.returned_data
                context.returned_data = None
                if selected_message:
                    self.temp_data['steps'].append(selected_message.name)
                    self.error = f"Added step: {selected_message.name}"
            elif cmd in ['any', 'approve', 'decline']:
                self._add_wildcard(context, {'any': ANY_RESPONSE, 'approve': APPROVE, 'decline': DECLINE}[cmd])
            elif cmd in ['r', 'role']:
                other = "issuer" if role == "acquirer" else "acquirer"
                if any(WILDCARD_ROLES.get(step) == role for step in self.temp_data['steps']):
                    self.error = f"Delete the {role} wildcard steps first: an {other} sequence cannot use them."
                else:
                    self.temp_data['role'] = other
            elif cmd in ['d', 'delete']:
                choice = input("Enter step number to delete: ").strip()
                try:
                    step_num = int(choice)
                    if 1 <= step_num <= len(self.temp_data['steps']):
                        deleted_step = self.temp_data['steps'].pop(step_num - 1)
                        self.error = f"Deleted step: {deleted_step}"
                    else:
                        self.error = "Invalid step number."
                except ValueError:
                    self.error = "Invalid input."
            else:
                self.error = f"Unknown action '{choice}'."
            return None
        self.error = "Invalid input."
        return None

    def _label(self, context, step: str) -> str:
        return step_label(step, self.temp_data['role'], context.test_message_manager.data, context.message_template_manager.data)

    def _add_wildcard(self, context, wildcard: str):
        """Adds a wildcard step, which stands for the response to the request step before it."""
        role = self.temp_data['role']
        if WILDCARD_ROLES[wildcard] != role:
            self.error = f"'{wildcard[2:]}' is for {WILDCARD_ROLES[wildcard]} sequences."
            return
        steps = self.temp_data['steps']
        last_mti = step_mti(steps[-1], context.test_message_manager.data, context.message_template_manager.data) if steps else None
        if not last_mti or is_response_step(last_mti):
            self.error = f"'{wildcard[2:]}' goes right after a request step."
            return
        steps.append(wildcard)
        self.error = f"Added step: {wildcard}"

    @trace_calls
    def _page_confirm(self, context):
        title = "Final Confirmation, Do you want to delete this sequence?" if self.is_deleting else "Final Confirmation, please review"
        commands = ["Yes", "No"] if self.is_deleting else ["Save", "Cancel"]
        self.list_page = 0  # Reset to page 1
        while True:
            body = [
                f"    Name:           {self.temp_data['name']}",
                f"    Role:           {self.temp_data['role'].capitalize()}",
                "    Steps:",
            ]
            total_pages = max(1, math.ceil(len(self.temp_data['steps']) / ui.page_size(8)))
            self.list_page = min(self.list_page, total_pages - 1)
            start = self.list_page * ui.page_size(8)
            steps_on_page = self.temp_data['steps'][start : start + ui.page_size(8)]
            for i, step in enumerate(steps_on_page, start=start):
                body.append(paint_arrow(f"      #{i+1}. {self._label(context, step)}"[:ui.columns]))
            nav_cmds = ["< >"] if total_pages > 1 else []
            commands_with_nav = nav_cmds + commands
            pagination_text = f"Page {self.list_page + 1}/{total_pages}" if total_pages > 1 else ""
            page_info = "Final Confirmation"
            prompt = "Enter command: "
            choice = self._render_screen(context, title, body, commands_with_nav, page_info, prompt, body_top_right_text=pagination_text).lower()
            self.error = ""
            if self.is_deleting:
                if choice in ["y", "yes"]:
                    return "delete_and_back"
                if choice in ["n", "no"]:
                    return "discard_and_back"
            else:
                if choice in ["s", "save"]:
                    return "save_and_back"
                if choice in ["c", "cancel"]:
                    return "discard_and_back"
            if choice in ["<", "prev"] and self.list_page > 0:
                self.list_page -= 1
                continue
            if choice in [">", "next"] and self.list_page < total_pages - 1:
                self.list_page += 1
                continue
            self.error = f"Error: Invalid command. Please enter {'y, n' if self.is_deleting else 's, c'}, <, or >."
            continue