# file: cli/configure_template_message_menu_state.py
import logging
import math
import copy
from .State import State, clear_screen_full as clear_screen
from .ui import ui
from lib.colors import paint_connection, paint_footer, paint_body, paint_title, paint_message
from core.models import MessageTemplate
from lib.log import get_logger, trace_calls

logger = get_logger(__name__)


class ConfigureTemplateMessageMenuState(State):
    """A state for managing message templates: listing, creating, modifying, copying, and deleting."""
    
    @trace_calls
    def __init__(self, select_mode=False):
        self.select_mode = select_mode
        self._reset_state()

    def _reset_state(self):
        self.error = ""
        self.template_list_page = 0

    @trace_calls
    def __eq__(self, other):
        return isinstance(other, ConfigureTemplateMessageMenuState)

    @trace_calls
    def _render_screen(self, context, title, body_content, commands, page_info, prompt, body_top_right_text=None, action_hint=None):
        clear_screen()
        print(f"Connection status: {paint_connection(context.get_connection_status())}\n")
        print(context.get_breadcrumbs_menu()); print("-" * ui.columns)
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
        print("\n".join(paint_body(full_body)))
        print("-" * ui.columns)
        command_str = " | ".join(filter(None, commands))
        footer_line = command_str.ljust(ui.columns - len(page_info)) + page_info
        print(paint_footer(footer_line))
        return input(f"{prompt}").strip()

    def _get_item_from_list(self, prompt: str, item_list: list) -> tuple[MessageTemplate | None, int]:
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
            else:
                self.error = f"Invalid number. Please enter a value between 1 and {len(item_list)}."
                return None, -1
        except ValueError:
            self.error = "Invalid input. Please enter a number."
            return None, -1

    def _delete_template(self, context, template_to_delete: MessageTemplate):
        """Handles the confirmation and deletion of a template."""
        t = template_to_delete
        context.add_breadcrumbs_menu(f"Delete Template > {t.message_format} - {t.mti} - {t.name}")
        body = ["  You are about to delete this template."]
        confirm_choice = self._render_screen(context, None, body, ["[B]ack (Cancel)"], "Delete Confirmation",
                                             "Are you sure? (y/n): ", action_hint="WARNING: This action cannot be undone.")
        context.pop_breadcrumbs_menu()
        if confirm_choice.lower() == 'y':
            context.message_template_manager.delete(template_to_delete.name)
            print("\nTemplate deleted.")
            input("Press Enter to continue...")
        else:
            print("\nDeletion cancelled.")

    def _format_elements_for_display(self, elements: list, prefix: str) -> list:
        """Helper to format a list of elements for display, wrapping lines."""
        if not elements: return [prefix]
        lines, current_line = [], prefix
        sorted_elems = [str(e) for e in sorted(elements)]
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

    def _page_view_template(self, context, template: MessageTemplate):
        """Displays a read-only summary of a single template."""
        title = "View Template"
        element_lines = self._format_elements_for_display(template.required_elements, "    Elements: ")
        body = [ 
            f"  Viewing Template: {template.name}", "",
            f"    Name:     {template.name}",
            f"    MTI:      {template.mti}",
            f"    Format:   {template.message_format}"
        ]
        body.extend(element_lines)
        commands = ["[M]odify | [B]ack"]
        page_info = "View Mode"
        prompt = "Enter command: "
        self.error = ""
        while True:
            choice = self._render_screen(context, title, body, commands, page_info, prompt).lower()
            self.error = ""
            if choice in ['b', 'back']: return None
            if choice in ['m', 'modify']: return 'modify'
            self.error = "Invalid command."

    def _start_modify(self, context, template: MessageTemplate, index: int):
        context.editing_manager = context.message_template_manager
        context.editing_item_index = index
        context.active_work_in_progress = copy.deepcopy(template)
        return context.get_state('CreateMessageTemplateState')

    @trace_calls
    def handle_input(self, context):
        logger.debug("handle_input for ConfigureTemplateMessageMenuState")
        context.add_breadcrumbs_menu("Messages")
        context.add_previous_state(self)
        self._reset_state()

        while True:
            self.error = ""
            templates = context.message_template_manager.data
            
            title = "Manage Message Templates"
            total_pages = math.ceil(len(templates) / ui.page_size(10)) or 1
            start_index = self.template_list_page * ui.page_size(10)
            templates_on_page = templates[start_index : start_index + ui.page_size(10)]
            
            body_content = []
            if not templates:
                body_content.append("\n No templates exist.")
                action_hint = "Actions: /new"
            else:
                body_content.extend([f"  {i+1}. {t.message_format} - {t.mti} - {t.name}" for i, t in enumerate(templates_on_page, start=start_index)])
                action_hint = "Actions: /new /modify /copy /delete"

            pagination_text = f"Page {self.template_list_page + 1}/{total_pages}" if total_pages > 1 else ""
            nav_cmds = []
            if self.template_list_page > 0: nav_cmds.append("<")
            if self.template_list_page < total_pages - 1: nav_cmds.append(">")
            commands = ["  ".join(nav_cmds), "[B]ack"]
            page_info = "Menu"
            prompt = "Enter a number to view, an action, or command: "
            
            choice = self._render_screen(context, title, body_content, commands, page_info, prompt, body_top_right_text=pagination_text, action_hint=action_hint).lower()

            if choice == 'b':
                return context.back_to_previous_state()
            
            if choice == '<':
                if self.template_list_page > 0: self.template_list_page -= 1
                continue
            if choice == '>':
                if self.template_list_page < total_pages - 1: self.template_list_page += 1
                continue

            if choice.startswith('/'):
                command = choice[1:]
                if command in ['n', 'new']:
                    context.editing_manager = None
                    context.active_work_in_progress = MessageTemplate(name="", mti="", message_format="ISO", required_elements=[])
                    return context.get_state('CreateMessageTemplateState')

                elif command in ['m', 'modify', 'c', 'copy', 'd', 'delete']:
                    action_map = {'m': 'modify', 'modify': 'modify', 'c': 'copy', 'copy': 'copy', 'd': 'delete', 'delete': 'delete'}
                    action_word = action_map.get(command)
                    
                    selected_template, index = self._get_item_from_list(f"Enter number of template to {action_word}: ", templates)
                    if selected_template:
                        if action_word == 'modify':
                            return self._start_modify(context, selected_template, index)
                        
                        elif action_word == 'copy':
                            context.editing_manager = None
                            copied_template = copy.deepcopy(selected_template)
                            # Append " copy" to the name
                            copied_template.name = f"{selected_template.name} copy"
                            context.active_work_in_progress = copied_template
                            next_state = context.get_state('CreateMessageTemplateState')
                            next_state.copy_source = selected_template.name  # named in the path
                            return next_state

                        elif action_word == 'delete':
                            self._delete_template(context, selected_template)
                else:
                    self.error = f"Unknown command '{choice}'"
            elif choice.isdigit():
                try:
                    view_index = int(choice) - 1
                    if 0 <= view_index < len(templates):
                        if self._page_view_template(context, templates[view_index]) == 'modify':
                            return self._start_modify(context, templates[view_index], view_index)
                    else:
                        self.error = "Invalid number."
                except ValueError:
                    self.error = f"Invalid input '{choice}'"
            elif choice:
                self.error = f"Invalid command. Use actions like /new, /modify, etc."