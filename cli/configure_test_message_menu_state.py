import logging
import math
import copy
from .State import State, clear_screen_full as clear_screen
from .ui import ui
from core.models import TestMessage
from core.types import TestCaseValueType
from lib.log import get_logger, trace_calls
from lib.definitions import get_definitions
from lib.colors import paint_from, pad, paint_connection, paint_footer, paint_body, paint_title, paint_message
from lib.tags import parse_tags, all_tags, wrap_with_tags, fit_tag_lines

logger = get_logger(__name__)


class ConfigureTestMessageMenuState(State):
    """A state for managing test messages: listing, viewing, creating, modifying, copying, and deleting."""

    @trace_calls
    def __init__(self):
        self._reset_state()
        self.select_mode = False  # set by a sequence's /add: a number picks the message and goes back with it
        self.tag_filter = []  # only messages with all these tags are listed; kept while you edit them

    def _reset_state(self):
        self.error = ""
        self.test_message_list_page = 0
        self.view_page = 0

    @trace_calls
    def __eq__(self, other):
        return isinstance(other, ConfigureTestMessageMenuState)

    @trace_calls
    def _render_screen(self, context, title, body_content, commands, page_info, prompt, body_top_right_text=None, action_hint=None):
        clear_screen()
        print(f"Connection status: {paint_connection(context.get_connection_status())}\n")
        print(context.get_breadcrumbs_menu())
        print("-" * ui.columns)
        hint_line_content = f"{action_hint}" if action_hint else ""
        if self.error:
            second_to_last_line = hint_line_content
            last_line = paint_message(self.error, ui.columns)
        else:
            second_to_last_line = ""
            last_line = hint_line_content
        main_content_height = ui.rows - 2
        main_content = []
        if title: main_content.extend([paint_title(title), ""])
        if body_top_right_text and body_content:
            first_line = body_content[0] if body_content else ""
            padded_first_line = pad(first_line, ui.columns - len(body_top_right_text)) + body_top_right_text
            main_content.append(padded_first_line)
            main_content.extend(body_content[1:])
        else:
            main_content.extend(body_content)
        padding = main_content_height - len(main_content)
        if padding > 0: main_content.extend([""] * padding)
        full_body = main_content[:main_content_height] + [second_to_last_line, last_line]
        print("\n".join(paint_body(full_body)))
        print("-" * ui.columns)
        command_str = " | ".join(filter(None, commands))
        footer_line = command_str.ljust(ui.columns - len(page_info)) + page_info
        print(paint_footer(footer_line))
        return input(f"{prompt}").strip()

    def _get_item_from_list(self, prompt: str, item_list: list) -> tuple[TestMessage | None, int]:
        """Helper to get a user's numerical choice from a list after the list is displayed."""
        if not item_list:
            self.error = "There are no test messages to select."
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

    def _format_elements_for_display(self, elements: dict, prefix: str) -> list:
        """Helper to format a dict of elements for display, wrapping lines."""
        if not elements: return [prefix]
        lines, current_line = [], prefix
        sorted_elems = [f"DE{de}:{val.value_type.name}" for de, val in sorted(elements.items())]
        if not sorted_elems: return [prefix]
        current_line += sorted_elems[0]
        for elem_str in sorted_elems[1:]:
            if len(current_line) + len(elem_str) + 2 > ui.columns:
                lines.append(current_line)
                current_line = " " * len(prefix) + elem_str
            else:
                current_line += ", " + elem_str
        lines.append(current_line)
        return lines

    @trace_calls
    def _page_view_test_message(self, context, test_message: TestMessage):
        """Displays a read-only summary of a single test message with pagination."""
        template = next((tpl for tpl in context.message_template_manager.data if tpl.name == test_message.template_name), None)
        template_name = template.name if template else test_message.template_name
        title = "View Test Message"
        # Build dictionary of elements with line-based keys for pagination
        display_elements = {}
        for de_num in sorted(test_message.element_values.keys()):
            tcv = test_message.element_values[de_num]
            value_type = "CARD " if tcv.value_type.name == "FROM_CARD" else tcv.value_type.name
            value_display = tcv.value if tcv.value else "Not Set"
            de_name = get_definitions(template.message_format if template else "ISO").iso_data_element_definitions.get(de_num, ["Unknown"])[0]
            de_name_padded = de_name.ljust(30, " ") if len(de_name) <= 30 else de_name[:27] + "..."
            padding = "  " if de_num < 10 else " " if de_num < 100 else ""
            base_line = f"    {padding}{de_num}. {de_name_padded} - {value_type}"
            base_length = len(base_line) + 2  # +2 for the opening "[" and space
            remaining_space = ui.columns - base_length
            if len(value_display) <= remaining_space and value_display != "Not Set" and tcv.value_type not in [TestCaseValueType.CALCULATED, TestCaseValueType.COPY, TestCaseValueType.INCREMENT, TestCaseValueType.RANDOM]:
                display_elements[f"{de_num}.0"] = f"{base_line} [{value_display}]"
            else:
                display_elements[f"{de_num}.0"] = base_line
                if len(value_display) > 60 and value_display != "Not Set" and tcv.value_type not in [TestCaseValueType.CALCULATED, TestCaseValueType.COPY, TestCaseValueType.INCREMENT, TestCaseValueType.RANDOM]:
                    remaining = value_display
                    line_num = 1
                    while len(remaining) > 60:
                        chunk = remaining[:60]
                        display_elements[f"{de_num}.{line_num}"] = f"         [{chunk}]"
                        remaining = remaining[60:]
                        line_num += 1
                    if remaining:
                        display_elements[f"{de_num}.{line_num}"] = f"         [{remaining}]"
                elif value_display != "Not Set" and tcv.value_type not in [TestCaseValueType.CALCULATED, TestCaseValueType.COPY, TestCaseValueType.INCREMENT, TestCaseValueType.RANDOM]:
                    display_elements[f"{de_num}.1"] = f"         [{value_display}]"

        header = [
            f" Name: {test_message.name}",
            f" Template: {template_name}",
            f" Card: {test_message.card_name or 'None'}",
            *fit_tag_lines(" Tags: ", test_message.tags, ui.columns, 3)
        ]
        # Element lines that fit under the title (2 lines) and the header, so none is cut off the screen
        per_page = max(1, ui.rows - 2 - 2 - len(header))
        total_lines = len(display_elements)
        total_pages = math.ceil(total_lines / per_page) or 1
        self.view_page = min(self.view_page, total_pages - 1)

        while True:
            # Render elements for the current page
            start_idx = self.view_page * per_page
            keys_on_page = list(display_elements.keys())[start_idx:start_idx + per_page]
            body = list(header)
            for key in keys_on_page:
                body.append(display_elements[key])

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

    def _list_pages(self, context, test_messages) -> list[list[str]]:
        """The list's lines split into pages. A message whose tags do not fit on its line goes on to the next ones,
        so pages are filled by lines, never splitting a message across two pages."""
        width = ui.columns - len(" Page 99/99")  # the first line of a page also holds the page number
        rows = ui.page_size(10)
        pages, page = [], []
        for i, t in enumerate(test_messages):
            template = next((tpl for tpl in context.message_template_manager.data if tpl.name == t.template_name), None)
            number = f" {i+1}. "
            text = f"{number}{template.message_format if template else 'Unknown'} - {template.mti if template else 'Unknown'} - {t.name}"
            lines = wrap_with_tags(text, t.tags, width, len(number), 3)  # the rest are summed up as +N tags
            if page and len(page) + len(lines) > rows:
                pages.append(page); page = []
            page.extend(lines)
        pages.append(page)
        return pages

    def _ask_tag_filter(self, context):
        """Sets the tags the list is filtered by; an empty line shows every test message again."""
        body = ["  Tags in use:", ""] + fit_tag_lines("    ", all_tags(context.test_message_manager.data), ui.columns, ui.rows - 2 - 2 - 2)
        text = self._render_screen(context, "Filter Test Messages by Tags", body, ["[B]ack"], "Filter by Tags",
                                   "Enter tags separated by commas (Enter shows all): ",
                                   action_hint="Only the test messages with all the tags are listed.")
        if text.strip().lower() != "b":
            self.tag_filter = parse_tags(text)
            self.test_message_list_page = 0

    def _start_modify(self, context, test_message: TestMessage, index: int):
        context.editing_manager = context.test_message_manager
        # the index in the whole list, which is what saving uses (the one passed in is the index in the sorted list shown)
        context.editing_item_index = context.test_message_manager.data.index(test_message)
        context.active_work_in_progress = copy.deepcopy(test_message)
        context.get_state('CreateTestMessageState').is_editing = True
        return context.get_state('CreateTestMessageState')

    @trace_calls
    def handle_input(self, context):
        logger.debug("handle_input for ConfigureTestMessageMenuState")
        context.add_breadcrumbs_menu("Test Messages")
        context.add_previous_state(self)
        self._reset_state()
        selecting, self.select_mode = self.select_mode, False
        while True:
            self.error = ""
            test_messages = sorted((t for t in context.test_message_manager.data if set(self.tag_filter) <= set(t.tags)), key=lambda t: t.name)
            heading = "Select Test Message" if selecting else "Manage Test Messages"
            title = paint_from(f"{heading} - Tags: {', '.join(self.tag_filter)}"[:ui.columns], len(f"{heading} - Tags: "), "blue") if self.tag_filter else heading
            pages = self._list_pages(context, test_messages)
            total_pages = len(pages)
            self.test_message_list_page = min(self.test_message_list_page, total_pages - 1)
            body_content = []
            if not test_messages:
                body_content.append("\n No test messages have all these tags." if self.tag_filter else "\n No test messages exist.")
                action_hint = "Actions: /new /tags" if self.tag_filter else "Actions: /new"
            else:
                body_content.extend(pages[self.test_message_list_page])
                action_hint = "Actions: /new /modify /copy /delete /tags"
            pagination_text = f"Page {self.test_message_list_page + 1}/{total_pages}" if total_pages > 1 else ""
            nav_cmds = []
            if self.test_message_list_page > 0: nav_cmds.append("<")
            if self.test_message_list_page < total_pages - 1: nav_cmds.append(">")
            commands = [" ".join(nav_cmds), "[B]ack"]
            page_info = "Menu"
            prompt = "Enter a number to view, an action, or command: "
            if selecting:  # only picking: no actions that leave this list
                action_hint, prompt = "Actions: /tags", "Enter the number of the message to add, an action, or command: "
            choice = self._render_screen(context, title, body_content, commands, page_info, prompt, body_top_right_text=pagination_text, action_hint=action_hint).lower()
            if choice == 'b':
                return context.back_to_previous_state()
            if choice == '<':
                if self.test_message_list_page > 0: self.test_message_list_page -= 1
                continue
            if choice == '>':
                if self.test_message_list_page < total_pages - 1: self.test_message_list_page += 1
                continue
            if choice.startswith('/'):
                command = choice[1:]
                if selecting and command not in ['t', 'tags']:
                    self.error = f"Unknown command '{choice}'"; continue
                if command in ['t', 'tags']:
                    self._ask_tag_filter(context)
                    continue
                if command in ['n', 'new']:
                    context.editing_manager = None
                    context.active_work_in_progress = TestMessage(name="", template_name="", card_name="", element_values={})
                    return context.get_state('CreateTestMessageState')
                elif command in ['m', 'modify', 'c', 'copy']:
                    action_map = {'m': 'modify', 'modify': 'modify', 'c': 'copy', 'copy': 'copy'}
                    action_word = action_map.get(command)
                    selected_test_message, index = self._get_item_from_list(f"Enter number of test message to {action_word}: ", test_messages)
                    if selected_test_message:
                        if action_word == 'modify':
                            return self._start_modify(context, selected_test_message, index)
                        elif action_word == 'copy':
                            copied_test_message = copy.deepcopy(selected_test_message)
                            # Ensure unique name by appending " copy" or " copy N"
                            base_name = f"{selected_test_message.name} copy"
                            new_name = base_name
                            counter = 2
                            existing_names = [tm.name for tm in context.test_message_manager.data]
                            while new_name in existing_names:
                                new_name = f"{base_name} {counter}"
                                counter += 1
                            copied_test_message.name = new_name
                            context.editing_manager = None  # Treat as new message
                            context.active_work_in_progress = copied_test_message
                            next_state = context.get_state('CreateTestMessageState')
                            next_state.is_editing = False
                            next_state.page = 1  # Start at name entry
                            next_state.copy_source = selected_test_message.name  # named in the path
                            return next_state
                elif command in ['d', 'delete']:
                    selected_test_message, index = self._get_item_from_list("Enter number of test message to delete: ", test_messages)
                    if selected_test_message:
                        context.active_work_in_progress = selected_test_message
                        context.is_deleting = True
                        return context.get_state('CreateTestMessageState')
                else:
                    self.error = f"Unknown command '{choice}'"
            elif choice.isdigit():
                try:
                    view_index = int(choice) - 1
                    if 0 <= view_index < len(test_messages) and selecting:
                        context.returned_data = test_messages[view_index]
                        return context.back_to_previous_state()
                    if 0 <= view_index < len(test_messages):
                        if self._page_view_test_message(context, test_messages[view_index]) == 'modify':
                            return self._start_modify(context, test_messages[view_index], view_index)
                    else:
                        self.error = "Invalid number."
                except ValueError:
                    self.error = f"Invalid input '{choice}'"
            elif choice:
                self.error = f"Invalid command. Use actions like /new, /modify, etc."