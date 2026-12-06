# file: cli/select_sequence_menu_state.py
import math
import copy
import textwrap
from .State import State, clear_screen_full as clear_screen
from .ui import ui
from lib.log import get_logger, trace_calls

logger = get_logger(__name__)


class SelectSequenceMenuState(State):
    @trace_calls
    def __init__(self, action: str):
        self._reset_state()
        self.action = action  # 'modify', 'delete', or 'copy'

    @trace_calls
    def __eq__(self, other):
        return isinstance(other, SelectSequenceMenuState) and self.action == other.action

    @trace_calls
    def _reset_state(self):
        self.phase = 0
        self.page = 0
        self.error = ""
        self.selected_group = None
        self.selected_subgroup = None

    @trace_calls
    def _render_screen(self, context, title, body_content, commands, page_info, prompt, body_top_right_text=None, action_hint=None):
        clear_screen()
        print(f"Connection status: {context.get_connection_status()}\n")
        print(context.get_breadcrumbs_menu()); print("-" * ui.columns)
        hint_line_content = f"{action_hint}" if action_hint else ""
        if self.error:
            second_to_last_line = hint_line_content
            last_line = f"Error: {self.error}"
        else:
            second_to_last_line = ""
            last_line = hint_line_content
        main_content_height = ui.rows - 2
        main_content = []
        if title:
            if isinstance(title, list):
                main_content.extend(title)
            else:
                main_content.append(title)
            main_content.append("")
        if body_top_right_text and body_content:
            first_line = body_content[0] if body_content else ""
            padded_first_line = first_line.ljust(ui.columns - len(body_top_right_text)) + body_top_right_text
            main_content.append(padded_first_line)
            main_content.extend(body_content[1:])
        else:
            main_content.extend(body_content)
        padding = main_content_height - len(main_content)
        if padding > 0: main_content.extend([""] * padding)
        full_body = main_content[:main_content_height]
        full_body.append(second_to_last_line)
        full_body.append(last_line)
        print("\n".join(full_body))
        print("-" * ui.columns)
        command_str = " | ".join(filter(None, commands))
        footer_line = command_str.ljust(ui.columns - len(page_info)) + page_info
        print(footer_line)
        return input(f"{prompt}").strip().lower()

    @trace_calls
    def handle_input(self, context):
        action_map = {
            'modify': 'Modify Sequence',
            'delete': 'Delete Sequence',
            'copy': 'Copy From Sequence'
        }
        breadcrumb = action_map.get(self.action, "Select Sequence")
        if self.phase == 0 and self.selected_group is None:
            context.add_breadcrumbs_menu(breadcrumb)
            context.add_previous_state(self)
        while True:
            selected_sequence = None
            if self.phase == 0:
                self._phase_select_group(context)
            elif self.phase == 1:
                self._phase_select_subgroup(context)
            elif self.phase == 2:
                selected_sequence = self._phase_select_sequence_name(context)
            if self.phase < 0:
                return context.back_to_previous_state()
            if selected_sequence:
                if self.action == 'copy':
                    context.returned_data = selected_sequence
                    return context.back_to_previous_state()
                full_sequence_list = sorted(context.test_sequence_manager.data, key=lambda s: s.name)
                selected_index = next((i for i, s in enumerate(full_sequence_list) if s.name == selected_sequence.name), -1)
                if selected_index == -1:
                    self.error = "Could not find selected sequence."
                    self._reset_state(); continue
                if self.action == 'modify':
                    context.editing_manager = context.test_sequence_manager
                    context.editing_item_index = selected_index
                    context.active_work_in_progress = copy.deepcopy(selected_sequence)
                    return context.get_state('CreateSequenceMenuState')
                elif self.action == 'delete':
                    if self._delete_confirm_phase(context, selected_sequence):
                        self._reset_state()
                        continue
                    else:
                        return context.back_to_previous_state()

    @trace_calls
    def _get_paginated_options(self, options: list):
        total_pages = math.ceil(len(options) / ui.page_size(10)) or 1
        self.page = min(self.page, total_pages - 1)
        start_index = self.page * ui.page_size(10)
        return options[start_index : start_index + ui.page_size(10)], total_pages

    @trace_calls
    def _phase_select_group(self, context):
        all_sequences = context.test_sequence_manager.data
        if not all_sequences:
            self._render_screen(context, "Select Group", ["  No test sequences configured."], ["[B]ack"], "Info", "Press Enter...")
            self.phase = -1
            return
        groups = sorted(list(set(s.name.split('.')[0] for s in all_sequences if '.' in s.name)))
        options_on_page, total_pages = self._get_paginated_options(groups)
        title = "Select a Group"
        body_content = [f"  {i+1}. {name}" for i, name in enumerate(options_on_page, start=self.page * ui.page_size(10))]
        nav_group = []
        if self.page > 0: nav_group.append("[<]Prev")
        if self.page < total_pages - 1: nav_group.append("Next[>]")
        commands = [" / ".join(nav_group) if nav_group else None, "[B]ack"]
        pagination_text = f"Page {self.page + 1}/{total_pages}" if total_pages > 1 else ""
        choice = self._render_screen(context, title, body_content, commands, "Select Group", "Enter number or command: ", body_top_right_text=pagination_text)
        self.error = ""
        if choice == 'b': self.phase = -1; return
        if choice == '<' and self.page > 0: self.page -= 1; return
        if choice == '>' and self.page < total_pages - 1: self.page += 1; return
        try:
            index = int(choice) - 1
            if 0 <= index < len(options_on_page):
                self.selected_group = options_on_page[index]
                self.page = 0; self.phase = 1
            else: self.error = "Invalid selection."
        except ValueError: self.error = "Invalid command."

    @trace_calls
    def _phase_select_subgroup(self, context):
        subgroups = sorted(list(set(s.name.split('.')[1] for s in context.test_sequence_manager.data if s.name.startswith(f"{self.selected_group}."))))
        options_on_page, total_pages = self._get_paginated_options(subgroups)
        title = [
            f"Group: {self.selected_group}",
            f"└─ Select a Sub-Group"
        ]
        body_content = [f"  {i+1}. {name}" for i, name in enumerate(options_on_page, start=self.page * ui.page_size(10))]
        nav_group = []
        if self.page > 0: nav_group.append("[<]Prev")
        if self.page < total_pages - 1: nav_group.append("Next[>]")
        commands = [" / ".join(nav_group) if nav_group else None, "[P]rev Step", "[B]ack"]
        pagination_text = f"Page {self.page + 1}/{total_pages}" if total_pages > 1 else ""
        choice = self._render_screen(context, title, body_content, commands, "Select Sub-Group", "Enter number or command: ", body_top_right_text=pagination_text)
        self.error = ""
        if choice == 'b': self.phase = -1; return
        if choice == 'p': self.page = 0; self.phase = 0; self.selected_group = None; return
        if choice == '<' and self.page > 0: self.page -= 1; return
        if choice == '>' and self.page < total_pages - 1: self.page += 1; return
        try:
            index = int(choice) - 1
            if 0 <= index < len(options_on_page):
                self.selected_subgroup = options_on_page[index]
                self.page = 0; self.phase = 2
            else: self.error = "Invalid selection."
        except ValueError: self.error = "Invalid command."

    @trace_calls
    def _phase_select_sequence_name(self, context):
        prefix = f"{self.selected_group}.{self.selected_subgroup}."
        sequences = sorted([s for s in context.test_sequence_manager.data if s.name.startswith(prefix)], key=lambda s: s.name)
        options_on_page, total_pages = self._get_paginated_options(sequences)
        title = [
            f"Group: {self.selected_group}",
            f"└─ Sub-Group: {self.selected_subgroup}",
            f"   └─ Select a Sequence"
        ]
        body_content = [f"  {i+1}. {s.name.replace(prefix, '')} ({len(s.step_names)} steps)" for i, s in enumerate(options_on_page, start=self.page * ui.page_size(10))]
        nav_group = []
        if self.page > 0: nav_group.append("[<]Prev")
        if self.page < total_pages - 1: nav_group.append("Next[>]")
        commands = [" / ".join(nav_group) if nav_group else None, "[P]rev Step", "[B]ack"]
        pagination_text = f"Page {self.page + 1}/{total_pages}" if total_pages > 1 else ""
        choice = self._render_screen(context, title, body_content, commands, "Select Sequence", "Enter number or command: ", body_top_right_text=pagination_text)
        self.error = ""
        if choice == 'b': self.phase = -1; return None
        if choice == 'p': self.page = 0; self.phase = 1; self.selected_subgroup = None; return None
        if choice == '<' and self.page > 0: self.page -= 1; return None
        if choice == '>' and self.page < total_pages - 1: self.page += 1; return None
        try:
            index = int(choice) - 1
            if 0 <= index < len(options_on_page):
                return options_on_page[index]
            else: self.error = "Invalid selection."
        except ValueError: self.error = "Invalid command."
        return None

    @trace_calls
    def _delete_confirm_phase(self, context, sequence):
        title = None
        raw_text = f"You are about to delete the sequence '{sequence.name}'. This will delete all {len(sequence.step_names)} associated steps."
        wrapped_text = textwrap.fill(raw_text, width=78)
        body_content = wrapped_text.split('\n')
        action_hint = "WARNING: This action cannot be undone."
        commands = ["[B]ack (Cancel)"]; page_info = "Delete Confirmation"; prompt = "Type 'delete' to confirm: "
        choice = self._render_screen(context, title, body_content, commands, page_info, prompt, action_hint=action_hint)
        if choice == 'delete':
            context.test_sequence_manager.delete_item(sequence.name, 'name')
            print(f"\nSequence '{sequence.name}' deleted successfully.")
            input("Press Enter to continue...")
            return True
        else:
            print("\nDeletion cancelled.")
            input("Press Enter to continue...")
            return False