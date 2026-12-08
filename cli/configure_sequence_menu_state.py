import logging
import math
import copy
from .State import State, clear_screen_full as clear_screen
from .ui import ui, paginate_blocks
from core.models import TestSequence
from lib.log import get_logger, trace_calls
from lib.sequence_runner import step_label
from lib.colors import paint, pad, paint_arrow, paint_connection, paint_footer, paint_body, paint_title, paint_message
from lib.tags import parse_tags, all_tags, sequence_tags, sequences_with_tags, fit_tag_lines, wrap_with_tags

logger = get_logger(__name__)


class ConfigureSequenceMenuState(State):
    @trace_calls
    def __init__(self):
        self._reset_state()

    @trace_calls
    def __eq__(self, other):
        return isinstance(other, ConfigureSequenceMenuState)

    @trace_calls
    def _reset_state(self):
        self.error = ""
        self.list_page = 0
        self.view_page = 0
        self.current_group = None
        self.current_subgroup = None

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
            padded_first_line = pad(first_line, ui.columns - len(body_top_right_text)) + body_top_right_text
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
        return input(f"{prompt}").strip().lower()

    @trace_calls
    def handle_input(self, context):
        context.add_breadcrumbs_menu("Test Sequences")
        context.add_previous_state(self)
        self._reset_state()
        while True:
            if self.current_subgroup is not None:
                result = self._show_sequences(context)
            elif self.current_group is not None:
                result = self._show_subgroups(context)
            else:
                result = self._show_groups(context)
            if result is not None:
                return result

    def _show_groups(self, context):
        while True:
            sequences = sorted(context.test_sequence_manager.data, key=lambda s: s.name)
            groups = sorted(set(seq.name.split('.')[0] for seq in sequences if '.' in seq.name))
            total_pages = math.ceil(len(groups) / ui.page_size(9)) or 1
            self.list_page = min(self.list_page, total_pages - 1)
            start = self.list_page * ui.page_size(9)
            groups_on_page = groups[start : start + ui.page_size(9)]
            title = "Manage Test Sequences - Groups"
            body = []
            if not groups:
                body.append(" No groups exist.")
            else:
                body.append("  Available Groups:")
                body.extend([f"    {i+1}. {group}" for i, group in enumerate(groups_on_page, start=start)])
            nav_cmds = ["< >"] if total_pages > 1 else []
            commands = [" | ".join(nav_cmds), "[B]ack"]
            page_info = "Select Group"
            prompt = "Enter a number to select, an action, or command: "
            pagination_text = f"Page {self.list_page + 1}/{total_pages}" if total_pages > 1 else ""
            action_hint = "Actions: /new" if not groups else "Actions: /new /modify /copy /delete /tags"
            choice = self._render_screen(context, title, body, commands, page_info, prompt, body_top_right_text=pagination_text, action_hint=action_hint)
            self.error = ""
            if choice == "b":
                return context.back_to_previous_state()
            if choice in ("/t", "/tags"):
                result = self._show_tag_results(context)
                if result is not None:
                    return result
                continue
            if choice == "<" and self.list_page > 0:
                self.list_page -= 1
                continue
            if choice == ">" and self.list_page < total_pages - 1:
                self.list_page += 1
                continue
            if choice.startswith('/'):
                command = choice[1:]
                if command in ['n', 'new']:
                    new_name = input("Enter new group name: ").strip()
                    if not new_name:
                        self.error = "Name cannot be empty."
                        continue
                    if '.' in new_name or ' ' in new_name:
                        self.error = "Name cannot contain dots or spaces."
                        continue
                    if new_name in groups:
                        self.error = "Group already exists."
                        continue
                    self.current_group = new_name
                    self.list_page = 0
                    return
                elif command in ['m', 'modify']:
                    if not groups:
                        self.error = "No groups to modify."
                        continue
                    selected, _ = self._get_item_from_list("Enter number of group to modify: ", groups)
                    if not selected:
                        continue
                    new_name = input("Enter new group name: ").strip()
                    if not new_name or '.' in new_name or ' ' in new_name:
                        self.error = "Invalid name."
                        continue
                    if new_name in groups:
                        self.error = "Group already exists."
                        continue
                    prefix = selected + "."
                    new_prefix = new_name + "."
                    if any(s.name.startswith(new_prefix) for s in context.test_sequence_manager.data):
                        self.error = "New group name conflicts."
                        continue
                    for s in context.test_sequence_manager.data:
                        if s.name.startswith(prefix):
                            s.name = new_prefix + s.name[len(prefix):]
                    self.list_page = 0
                    continue
                elif command in ['c', 'copy']:
                    if not groups:
                        self.error = "No groups to copy."
                        continue
                    selected, _ = self._get_item_from_list("Enter number of group to copy: ", groups)
                    if not selected:
                        continue
                    new_name = input("Enter new group name: ").strip()
                    if not new_name or '.' in new_name or ' ' in new_name:
                        self.error = "Invalid name."
                        continue
                    if new_name in groups:
                        self.error = "Group already exists."
                        continue
                    prefix = selected + "."
                    new_prefix = new_name + "."
                    if any(s.name.startswith(new_prefix) for s in context.test_sequence_manager.data):
                        self.error = "New group name conflicts."
                        continue
                    to_append = []
                    for s in context.test_sequence_manager.data:
                        if s.name.startswith(prefix):
                            copied = copy.deepcopy(s)
                            copied.name = new_prefix + s.name[len(prefix):]
                            to_append.append(copied)
                    context.test_sequence_manager.data.extend(to_append)
                    context.test_sequence_manager.data.sort(key=lambda s: s.name)
                    self.list_page = 0
                    continue
                elif command in ['d', 'delete']:
                    if not groups:
                        self.error = "No groups to delete."
                        continue
                    selected, _ = self._get_item_from_list("Enter number of group to delete: ", groups)
                    if not selected:
                        continue
                    confirm = input(f"Are you sure you want to delete group '{selected}' and all its contents? (y/n): ").strip().lower()
                    if confirm != 'y':
                        continue
                    prefix = selected + "."
                    context.test_sequence_manager.data = [s for s in context.test_sequence_manager.data if not s.name.startswith(prefix)]
                    self.list_page = 0
                    continue
                else:
                    self.error = f"Unknown command '{choice}'"
                    continue
            try:
                index = int(choice) - 1
                if 0 <= index < len(groups):
                    self.current_group = groups[index]
                    self.list_page = 0
                    return
                self.error = "Invalid number."
            except ValueError:
                self.error = "Invalid input."
            continue

    def _show_subgroups(self, context):
        while True:
            sequences = sorted([seq for seq in context.test_sequence_manager.data if seq.name.startswith(self.current_group + ".")], key=lambda s: s.name)
            subgroups = sorted(set(seq.name.split('.')[1] for seq in sequences if len(seq.name.split('.')) > 1))
            total_pages = math.ceil(len(subgroups) / ui.page_size(9)) or 1
            self.list_page = min(self.list_page, total_pages - 1)
            start = self.list_page * ui.page_size(9)
            subgroups_on_page = subgroups[start : start + ui.page_size(9)]
            title = f"Manage Test Sequences - Subgroups in {self.current_group}"
            body = []
            if not subgroups:
                body.append(" No subgroups exist.")
            else:
                body.append("  Available Subgroups:")
                body.extend([f"    {i+1}. {subgroup}" for i, subgroup in enumerate(subgroups_on_page, start=start)])
            nav_cmds = ["< >"] if total_pages > 1 else []
            commands = [" | ".join(nav_cmds), "[B]ack"]
            page_info = "Select Subgroup"
            prompt = "Enter a number to select, an action, or command: "
            pagination_text = f"Page {self.list_page + 1}/{total_pages}" if total_pages > 1 else ""
            action_hint = "Actions: /new" if not subgroups else "Actions: /new /modify /copy /delete"
            choice = self._render_screen(context, title, body, commands, page_info, prompt, body_top_right_text=pagination_text, action_hint=action_hint)
            self.error = ""
            if choice == "b":
                self.current_group = None
                self.list_page = 0
                return
            if choice == "<" and self.list_page > 0:
                self.list_page -= 1
                continue
            if choice == ">" and self.list_page < total_pages - 1:
                self.list_page += 1
                continue
            if choice.startswith('/'):
                command = choice[1:]
                if command in ['n', 'new']:
                    new_name = input("Enter new subgroup name: ").strip()
                    if not new_name:
                        self.error = "Name cannot be empty."
                        continue
                    if '.' in new_name or ' ' in new_name:
                        self.error = "Name cannot contain dots or spaces."
                        continue
                    if new_name in subgroups:
                        self.error = "Subgroup already exists."
                        continue
                    self.current_subgroup = new_name
                    self.list_page = 0
                    return
                elif command in ['m', 'modify']:
                    if not subgroups:
                        self.error = "No subgroups to modify."
                        continue
                    selected, _ = self._get_item_from_list("Enter number of subgroup to modify: ", subgroups)
                    if not selected:
                        continue
                    new_name = input("Enter new subgroup name: ").strip()
                    if not new_name or '.' in new_name or ' ' in new_name:
                        self.error = "Invalid name."
                        continue
                    if new_name in subgroups:
                        self.error = "Subgroup already exists."
                        continue
                    prefix = f"{self.current_group}.{selected}."
                    new_prefix = f"{self.current_group}.{new_name}."
                    if any(s.name.startswith(new_prefix) for s in context.test_sequence_manager.data):
                        self.error = "New subgroup name conflicts."
                        continue
                    for s in context.test_sequence_manager.data:
                        if s.name.startswith(prefix):
                            s.name = new_prefix + s.name[len(prefix):]
                    self.list_page = 0
                    continue
                elif command in ['c', 'copy']:
                    if not subgroups:
                        self.error = "No subgroups to copy."
                        continue
                    selected, _ = self._get_item_from_list("Enter number of subgroup to copy: ", subgroups)
                    if not selected:
                        continue
                    new_name = input("Enter new subgroup name: ").strip()
                    if not new_name or '.' in new_name or ' ' in new_name:
                        self.error = "Invalid name."
                        continue
                    if new_name in subgroups:
                        self.error = "Subgroup already exists."
                        continue
                    prefix = f"{self.current_group}.{selected}."
                    new_prefix = f"{self.current_group}.{new_name}."
                    if any(s.name.startswith(new_prefix) for s in context.test_sequence_manager.data):
                        self.error = "New subgroup name conflicts."
                        continue
                    to_append = []
                    for s in context.test_sequence_manager.data:
                        if s.name.startswith(prefix):
                            copied = copy.deepcopy(s)
                            copied.name = new_prefix + s.name[len(prefix):]
                            to_append.append(copied)
                    context.test_sequence_manager.data.extend(to_append)
                    context.test_sequence_manager.data.sort(key=lambda s: s.name)
                    self.list_page = 0
                    continue
                elif command in ['d', 'delete']:
                    if not subgroups:
                        self.error = "No subgroups to delete."
                        continue
                    selected, _ = self._get_item_from_list("Enter number of subgroup to delete: ", subgroups)
                    if not selected:
                        continue
                    confirm = input(f"Are you sure you want to delete subgroup '{selected}' and all its contents? (y/n): ").strip().lower()
                    if confirm != 'y':
                        continue
                    prefix = f"{self.current_group}.{selected}."
                    context.test_sequence_manager.data = [s for s in context.test_sequence_manager.data if not s.name.startswith(prefix)]
                    self.list_page = 0
                    continue
                else:
                    self.error = f"Unknown command '{choice}'"
                    continue
            try:
                index = int(choice) - 1
                if 0 <= index < len(subgroups):
                    self.current_subgroup = subgroups[index]
                    self.list_page = 0
                    return
                self.error = "Invalid number."
            except ValueError:
                self.error = "Invalid input."
            continue

    def _show_sequences(self, context):
        while True:
            sequences = sorted([seq for seq in context.test_sequence_manager.data if seq.name.startswith(f"{self.current_group}.{self.current_subgroup}.")], key=lambda s: s.name)
            pages = self._sequence_pages(context, sequences, lambda seq: seq.name.split('.')[-1])
            total_pages = len(pages)
            self.list_page = min(self.list_page, total_pages - 1)
            title = f"Manage Test Sequences - {self.current_group}.{self.current_subgroup}"
            body = []
            if not sequences:
                body.append(" No sequences exist.")
            else:
                body.append("  Available Sequences:")
                body.extend(pages[self.list_page])
            nav_cmds = ["< >"] if total_pages > 1 else []
            commands = [" | ".join(nav_cmds), "[B]ack"]
            page_info = "Select Sequence"
            prompt = "Enter a number to view, an action, or command: "
            pagination_text = f"Page {self.list_page + 1}/{total_pages}" if total_pages > 1 else ""
            action_hint = "Actions: /new" if not sequences else "Actions: /new /modify /copy /delete"
            choice = self._render_screen(context, title, body, commands, page_info, prompt, body_top_right_text=pagination_text, action_hint=action_hint)
            self.error = ""
            if choice == "b":
                self.current_subgroup = None
                self.list_page = 0
                return
            if choice == "<" and self.list_page > 0:
                self.list_page -= 1
                continue
            if choice == ">" and self.list_page < total_pages - 1:
                self.list_page += 1
                continue
            if choice.startswith('/'):
                command = choice[1:]
                if command in ['n', 'new']:
                    context.editing_manager = None
                    prefix = f"{self.current_group}.{self.current_subgroup}."
                    context.active_work_in_progress = TestSequence(name=prefix, steps=[])
                    return context.get_state('CreateSequenceMenuState')
                elif command in ['m', 'modify', 'c', 'copy', 'd', 'delete']:
                    action_map = {'m': 'modify', 'modify': 'modify', 'c': 'copy', 'copy': 'copy', 'd': 'delete', 'delete': 'delete'}
                    action_word = action_map.get(command)
                    if not sequences:
                        self.error = f"No sequences to {action_word}."
                        continue
                    selected_sequence, index = self._get_item_from_list(f"Enter number of sequence to {action_word}: ", sequences)
                    if selected_sequence:
                        if action_word == 'modify':
                            return self._start_modify(context, selected_sequence, index)
                        elif action_word == 'copy':
                            copied_sequence = copy.deepcopy(selected_sequence)
                            parts = selected_sequence.name.split('.')
                            base_last = parts[-1] + " copy"
                            new_last = base_last
                            counter = 2
                            full_name = '.'.join(parts[:-1] + [new_last])
                            existing_names = set(seq.name for seq in context.test_sequence_manager.data)
                            while full_name in existing_names:
                                new_last = f"{base_last} {counter}"
                                full_name = '.'.join(parts[:-1] + [new_last])
                                counter += 1
                            copied_sequence.name = full_name
                            context.editing_manager = None  # Treat as new sequence
                            context.active_work_in_progress = copied_sequence
                            next_state = context.get_state('CreateSequenceMenuState')
                            next_state.is_editing = False
                            next_state.page = 0  # Start at name entry for copy
                            next_state.copy_source = selected_sequence.name  # named in the path; the copy keeps its steps
                            return next_state
                        elif action_word == 'delete':
                            context.active_work_in_progress = selected_sequence
                            context.is_deleting = True
                            return context.get_state('CreateSequenceMenuState')
                else:
                    self.error = f"Unknown command '{choice}'"
                continue
            try:
                view_index = int(choice) - 1
                if 0 <= view_index < len(sequences):
                    if self._page_view_sequence(context, sequences[view_index]) == 'modify':
                        return self._start_modify(context, sequences[view_index], view_index)
                else:
                    self.error = "Invalid number."
            except ValueError:
                self.error = "Invalid input."
            continue

    @staticmethod
    def _sequence_pages(context, sequences, label) -> list[list[str]]:
        """The numbered sequences, each with its tags (on more lines when they do not fit), in pages that fit
        under the title and the list's heading."""
        width = ui.columns - len(" Page 99/99")  # the heading line also holds the page number
        blocks = [wrap_with_tags(f"    {i+1}. {label(seq)}", sorted(sequence_tags(seq, context.test_message_manager.data)), width, len(f"    {i+1}. "), 3)
                  for i, seq in enumerate(sequences)]
        return paginate_blocks(blocks, max(1, ui.rows - 2 - 2 - 1))

    def _ask_tags(self, context) -> list[str]:
        """Asks for the tags to look for, showing the ones in use."""
        body = ["  Tags in use:", ""] + fit_tag_lines("    ", all_tags(context.test_message_manager.data), ui.columns, ui.rows - 2 - 2 - 2)
        text = self._render_screen(context, "Find Sequences by Tags", body, ["[B]ack"], "Find by Tags", "Enter tags separated by commas: ",
                                   action_hint="A sequence is listed when its test messages carry all the tags.")
        return [] if text == "b" else parse_tags(text)

    def _show_tag_results(self, context):
        """Lists the sequences whose test messages carry all the tags asked for; a number views one."""
        tags = self._ask_tags(context)
        page = 0
        while tags:
            sequences = sequences_with_tags(context.test_sequence_manager.data, context.test_message_manager.data, tags)
            pages = self._sequence_pages(context, sequences, lambda seq: seq.name)
            total_pages = len(pages)
            page = min(page, total_pages - 1)
            body = [f"  {len(sequences)} sequence(s) found:"]
            body.extend(pages[page])
            pagination_text = f"Page {page + 1}/{total_pages}" if total_pages > 1 else ""
            commands = ["< >" if total_pages > 1 else "", "[B]ack"]
            choice = self._render_screen(context, f"Tags: {paint(', '.join(tags), 'blue')}", body, commands, "Find by Tags",
                                         "Enter a number to view, an action, or command: ", body_top_right_text=pagination_text,
                                         action_hint="Actions: /tags (new search)")
            self.error = ""
            if choice == "b":
                return None
            if choice == "<" and page > 0:
                page -= 1; continue
            if choice == ">" and page < total_pages - 1:
                page += 1; continue
            if choice in ("/t", "/tags"):
                tags = self._ask_tags(context) or tags; page = 0; continue
            try:
                index = int(choice) - 1
                if 0 <= index < len(sequences):
                    if self._page_view_sequence(context, sequences[index]) == 'modify':
                        return self._start_modify(context, sequences[index], index)
                else:
                    self.error = "Invalid number."
            except ValueError:
                self.error = "Invalid input."
        return None

    def _start_modify(self, context, sequence: TestSequence, index: int):
        context.editing_manager = context.test_sequence_manager
        # the index in the whole list, which is what saving uses (the one passed in is the index in the list shown)
        context.editing_item_index = context.test_sequence_manager.data.index(sequence)
        context.active_work_in_progress = copy.deepcopy(sequence)
        context.get_state('CreateSequenceMenuState').is_editing = True
        return context.get_state('CreateSequenceMenuState')

    def _page_view_sequence(self, context, sequence: TestSequence):
        """Displays a read-only summary of a single test sequence with pagination."""
        title = "View Test Sequence"
        # Build list of steps for pagination
        steps = sequence.steps
        header = [
            f" Name: {sequence.name}",
            f" Role: {sequence.role.capitalize()}",
            *fit_tag_lines(" Tags: ", sorted(sequence_tags(sequence, context.test_message_manager.data)), ui.columns, 3),
        ]
        per_page = max(1, ui.rows - 2 - 2 - len(header))  # the room the title and the header leave
        total_pages = math.ceil(len(steps) / per_page) or 1
        self.view_page = min(self.view_page, total_pages - 1)
        while True:
            start = self.view_page * per_page
            steps_on_page = steps[start : start + per_page]
            body = list(header)
            body.extend([paint_arrow(f"    #{i+1}. {step_label(step, sequence.role, context.test_message_manager.data, context.message_template_manager.data)}"[:ui.columns])
                         for i, step in enumerate(steps_on_page, start=start)])
            nav_cmds = ["< >"] if total_pages > 1 else []
            commands = [" | ".join(nav_cmds), "[M]odify | [B]ack"]
            page_info = "View Mode"
            prompt = "Enter command: "
            pagination_text = f"Page {self.view_page + 1}/{total_pages}" if total_pages > 1 else ""
            choice = self._render_screen(context, title, body, commands, page_info, prompt, body_top_right_text=pagination_text).lower()
            self.error = ""
            if choice in ['b', 'back']:
                self.view_page = 0  # Reset view page on exit
                return None
            if choice in ['m', 'modify']:
                self.view_page = 0
                return 'modify'
            if choice in ['<', 'prev'] and self.view_page > 0:
                self.view_page -= 1
                continue  # Redraw with updated page
            if choice in ['>', 'next'] and self.view_page < total_pages - 1:
                self.view_page += 1
                continue  # Redraw with updated page
            self.error = "Invalid command."
            continue

    def _get_item_from_list(self, prompt: str, item_list: list) -> tuple[TestSequence | None, int]:
        """Helper to get a user's numerical choice from a list after the list is displayed."""
        if not item_list:
            self.error = "There are no items to select."
            return None, -1
        try:
            choice_str = input(prompt).strip()
            if not choice_str: return None, -1
            index = int(choice_str) - 1
            if 0 <= index < len(item_list):
                return item_list[index], index
            self.error = f"Invalid number. Please enter a value between 1 and {len(item_list)}."
            return None, -1
        except ValueError:
            self.error = "Invalid input. Please enter a number."
            return None, -1