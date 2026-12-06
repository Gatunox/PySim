# file: cli/create_message_template_state.py (CORRECTED)

import logging
import math
import copy
from .State import State, clear_screen_full as clear_screen
from .ui import ui
from core.types import TestCaseMessageFormat 
from core.models import MessageTemplate
from lib.iso_definitions import iso_message_types, iso_data_element_definitions
from lib.log import get_logger, trace_calls

logger = get_logger(__name__)


class CreateMessageTemplateState(State):
    @trace_calls
    def __init__(self):
        self._reset_state()

    @trace_calls
    def __eq__(self, other): return isinstance(other, CreateMessageTemplateState)

    @trace_calls
    def _reset_state(self):
        self.page = 0; self.error = ""; self.is_editing = False
        self.element_page = 0; self.mti_list_page = 0
        self.temp_data = {}

    @trace_calls
    def _render_screen(self, context, title, body_content, commands, page_info, prompt, body_top_right_text=None, action_hint=None):
        clear_screen(); print(f"Connection status: {context.get_connection_status()}\n"); print(context.get_breadcrumbs_menu()); print("-" * ui.columns)
        hint_line_content = f"{action_hint}" if action_hint else ""
        if self.error: second_to_last_line, last_line = hint_line_content, f"Error: {self.error}"
        else: second_to_last_line, last_line = "", hint_line_content
        main_content_height = ui.rows - 2; main_content = []
        if title: main_content.extend([title, ""])
        if body_top_right_text and body_content:
            first_line = body_content[0] if body_content else ""
            padded_first_line = first_line.ljust(ui.columns - len(body_top_right_text)) + body_top_right_text
            main_content.append(padded_first_line)
            main_content.extend(body_content[1:])
        else:
            main_content.extend(body_content)
        padding = main_content_height - len(main_content)
        if padding > 0: main_content.extend([""] * padding)
        full_body = main_content[:main_content_height] + [second_to_last_line, last_line]
        print("\n".join(full_body)); print("-" * ui.columns)
        command_str = " | ".join(filter(None, commands)); footer_line = command_str.ljust(ui.columns - len(page_info)) + page_info
        print(footer_line); return input(f"{prompt}").strip()

    @trace_calls
    def handle_input(self, context):
        self._reset_state()
        self.is_editing = context.editing_manager is not None
        
        # FIX: Always load data from the context, never create a blank slate here.
        # The calling state (ConfigureTemplateMessageMenuState) is responsible for providing
        # the correct starting data (blank for new, copied for copy, original for modify).
        self.temp_data = context.active_work_in_progress.to_dict()
        self.temp_data.setdefault('subfield_layouts', {})

        # Set the correct starting page based on the operation.
        # New operations start at the beginning (page 0).
        # Modify and Copy operations start at the name screen (page 1).
        if self.is_editing or self.temp_data.get('name'):
            self.page = 1
        else:
            self.page = 0

        breadcrumb = "Modify Template" if self.is_editing else "Create Template"
        if self.is_editing:
            breadcrumb += f" > {self.temp_data['message_format']} - {self.temp_data['mti']} - {self.temp_data['name']}"
            room = ui.columns - len(context.get_breadcrumbs_menu() + " > ")
            if len(breadcrumb) > room: breadcrumb = breadcrumb[:room - 3] + "..."
        context.add_breadcrumbs_menu(breadcrumb); context.add_previous_state(self)
        request_to_exit = False
        try:
            while not request_to_exit:
                exit_signal = None
                if self.page == 0: exit_signal = self._page_get_format(context)
                elif self.page == 1: exit_signal = self._page_get_name(context)
                elif self.page == 2: exit_signal = self._page_get_mti(context)
                elif self.page == 3: exit_signal = self._page_get_elements(context)
                elif self.page == 4: exit_signal = self._page_confirm(context)
                else: exit_signal = 'back' # Should not be reached, but safe fallback
                
                if exit_signal == 'back': request_to_exit = True
                elif exit_signal == 'save_and_back':
                    context.active_work_in_progress = MessageTemplate.from_dict(self.temp_data)
                    context.save_active_template()
                    print("\nTemplate saved successfully!")
                    input("Press Enter to continue...")
                    request_to_exit = True
                elif exit_signal == 'discard_and_back':
                    print("\nChanges discarded.")
                    input("Press Enter to continue...")
                    request_to_exit = True
            return context.back_to_previous_state()
        finally:
            context.discard_active_work()
        
    @trace_calls
    def _page_get_format(self, context):
        title = "Step 1 of 4: Select Message Format"
        formats = { "1": (TestCaseMessageFormat.ISO, True), "2": (TestCaseMessageFormat.MDS, True), "3": (TestCaseMessageFormat.BNET, True), "4": (TestCaseMessageFormat.VISA, True) }
        body = [f"  {k}. {fmt.name}{'' if impl else ' (Not Implemented)'}" for k, (fmt, impl) in formats.items()]
        commands = ["[B]ack (Cancel)"]; page_info = "Select Format"; prompt = "Enter choice or command: "
        choice = self._render_screen(context, title, body, commands, page_info, prompt).lower()
        self.error = ""
        if choice == 'b': return 'discard_and_back'
        selected_format, implemented = formats.get(choice, (None, False))
        if not selected_format: self.error = "Invalid choice."; return None
        if not implemented: self.error = "This format is not yet implemented."; return None
        self.temp_data['message_format'] = selected_format.name; self.page += 1
        return None

    @trace_calls
    def _page_get_name(self, context):
        title = f"Step 2 of 4: Enter Template Name"; body = [f"  Unique Message Name: {self.temp_data['name']}"]
        nav_cmds = ["[P]rev Step", "[N]ext Step"];
        # Cannot go back from name if it's an edit or a copy
        if self.is_editing or context.active_work_in_progress.name:
             nav_cmds.remove("[P]rev Step")

        commands = ["  ".join(nav_cmds), "[B]ack (Cancel)"]; page_info = "Field Entry"; prompt = "Enter value or command: "
        choice = self._render_screen(context, title, body, commands, page_info, prompt)
        choice_lower = choice.lower()

        self.error = ""
        if choice_lower == 'b': return 'discard_and_back'
        if choice_lower == 'p' and not self.is_editing and not context.active_work_in_progress.name: self.page -= 1; return None
        
        value = choice if choice_lower not in ['p', 'n', 'b'] else self.temp_data['name']
        if not value.strip(): self.error = "Template name cannot be empty."; return None

        original_name = ""
        if self.is_editing:
            original_name = context.editing_manager.data[context.editing_item_index].name
            
        other_names = [t.name for t in context.message_template_manager.data if t.name != original_name]
        if value in other_names: self.error = f"A template with the name '{value}' already exists."; return None
        
        self.temp_data['name'] = value
        if choice_lower == 'n' or (self.is_editing and value): self.page += 1
        return None

    @trace_calls
    def _page_get_mti(self, context):
        while True:
            title = f"Step 3 of 4: Enter MTI for '{self.temp_data['name']}'"
            mti = self.temp_data['mti']; mti_desc = f" ({iso_message_types.get(mti, 'N/A')})" if mti else ""
            body = [f"  Message Type Indicator (MTI): {mti}{mti_desc}"]
            action_hint = "Actions: /[S]elect MTI"; nav_cmds = ["[P]rev Step", "[N]ext Step"]
            commands = ["  ".join(nav_cmds), "[B]ack (Cancel)"]; page_info = "Field Entry"; prompt = "Enter value or command: "
            choice = self._render_screen(context, title, body, commands, page_info, prompt, action_hint=action_hint).lower()
            self.error = ""
            if choice == 'b': return 'discard_and_back'
            if choice == 'p': self.page -= 1; return None
            if choice == '/s':
                if self._select_mti_from_list(context):
                    # Only advance if a selection was actually made
                    if self.temp_data.get('mti'):
                         self.page += 1
                         return None
                continue # Re-render after list selection
            
            value = choice if choice not in ['p', 'n', 'b', '/s'] else mti
            if not value.strip(): self.error = "MTI cannot be empty."; continue
            if value not in iso_message_types: self.error = f"'{value}' is not a valid standard MTI."; continue
            
            self.temp_data['mti'] = value
            if choice == 'n' or (self.is_editing and value): self.page += 1; return None
            
    @trace_calls
    def _select_mti_from_list(self, context):
        mti_list = list(iso_message_types.items()); total_pages = math.ceil(len(mti_list) / ui.page_size(10))
        while True:
            start = self.mti_list_page * ui.page_size(10); mtis_on_page = mti_list[start : start + ui.page_size(10)]
            title = None 
            body = ["Select an MTI from the list", ""]
            pagination_text = f"Page {self.mti_list_page+1}/{total_pages}" if total_pages > 1 else ""
            page_lines = [f"  {i+1}. {mti} ({desc})" for i, (mti, desc) in enumerate(mtis_on_page, start=start)]
            if pagination_text and page_lines:
                first_line = page_lines[0]; padded_first_line = first_line.ljust(ui.columns - len(pagination_text)) + pagination_text
                body.append(padded_first_line); body.extend(page_lines[1:])
            else:
                body.extend(page_lines)
            nav_cmds = ["[P]rev Page"] if self.mti_list_page > 0 else []
            if self.mti_list_page < total_pages - 1: nav_cmds.append("[N]ext Page")
            commands = [" | ".join(nav_cmds), "[B]ack"]; page_info = "Select MTI"
            choice_str = self._render_screen(context, title, body, commands, page_info, "Enter number or command: ")
            choice = choice_str.lower()
            self.error = ""
            if choice == 'b': return False
            if choice == 'p' and self.mti_list_page > 0: self.mti_list_page -= 1; continue
            if choice == 'n' and self.mti_list_page < total_pages - 1: self.mti_list_page += 1; continue
            try:
                self.temp_data['mti'] = mti_list[int(choice_str) - 1][0]
                return True
            except (ValueError, IndexError): self.error = "Invalid selection."
    
    @trace_calls
    def _page_get_elements(self, context):
        while True: # Main loop for this page
            title = "Step 4 of 4: Configure Required Data Elements"
            elements = sorted(self.temp_data['required_elements']); total_pages = math.ceil(len(elements) / ui.page_size(10)) or 1
            self.element_page = min(self.element_page, total_pages - 1); start_index = self.element_page * ui.page_size(10)
            elements_on_page = elements[start_index : start_index + ui.page_size(10)]
            
            body = [f"  Data Elements ({len(elements)} Added)"]
            for i, de_num in enumerate(elements_on_page, start=start_index):
                de_name = iso_data_element_definitions.get(de_num, ["Unknown"])[0]
                layout_name = self.temp_data['subfield_layouts'].get(de_num)
                layout_text = f" - Subfields: {layout_name}" if layout_name else ""
                body.append(f"    {i+1}. DE-{de_num:<3} ({de_name}){layout_text}"[:ui.columns])
            
            action_hint = "Actions: /delete /layout"
            nav_cmds = ["[P]rev Page"] if self.element_page > 0 else ["[P]rev Step"]
            if self.element_page < total_pages - 1: nav_cmds.append("[N]ext Page")
            nav_cmds.append("[D]one")
            
            commands = [" | ".join(nav_cmds), "[B]ack (Cancel)"]; page_info = "Configure Elements"
            pagination_text = f"Page {self.element_page + 1}/{total_pages}" if total_pages > 1 else ""
            prompt = "Enter element number, command or an action: "
            choice = self._render_screen(context, title, body, commands, page_info, prompt, body_top_right_text=pagination_text, action_hint=action_hint).lower()
            
            self.error = ""
            if choice == 'b': return 'discard_and_back'
            if choice == 'd': self.page += 1; return None
            if choice == 'p':
                if self.element_page > 0: self.element_page -= 1
                else: self.page -= 1
                return None
            if choice == 'n' and self.element_page < total_pages - 1: self.element_page += 1; return None
                
            if choice.startswith('/'):
                cmd = choice[1:]
                if cmd in ['d', 'del', 'delete']:
                    delete_prompt = "Enter element number to delete: "
                    del_choice_str = self._render_screen(context, title, body, ["[B]ack"], "Delete Element", delete_prompt, body_top_right_text=pagination_text, action_hint=action_hint)
                    if del_choice_str.lower() == 'b': continue
                    if not del_choice_str.isdigit():
                        self.error = "Invalid number."; continue
                    
                    try:
                        de_num_to_del = int(del_choice_str)
                        if de_num_to_del not in self.temp_data['required_elements']: raise ValueError(f"DE-{de_num_to_del} is not in the list to delete.")
                        self.temp_data['required_elements'].remove(de_num_to_del)
                        self.temp_data['subfield_layouts'].pop(de_num_to_del, None)
                    except (ValueError, IndexError) as e:
                        self.error = str(e)
                    continue
                elif cmd in ['l', 'layout']:
                    self._assign_subfield_layout(context, title, body, pagination_text, action_hint)
                    continue
                else: self.error = f"Unknown action '/{cmd}'."
            elif choice.isdigit():
                try:
                    de_num = int(choice)
                    if de_num not in iso_data_element_definitions: raise ValueError(f"DE-{de_num} is not a valid standard element.")
                    if not (2 <= de_num <= 128): raise ValueError("DE must be between 2 and 128.")
                    if de_num in self.temp_data['required_elements']: raise ValueError(f"DE-{de_num} is already in the list.")
                    self.temp_data['required_elements'].append(de_num)
                    self.temp_data['required_elements'].sort()
                except ValueError as e: self.error = str(e)
            elif choice: self.error = f"Invalid input '{choice}'. Please enter a number or a valid action."

    @trace_calls
    def _assign_subfield_layout(self, context, title, body, pagination_text, action_hint):
        """Asks for a DE and assigns (or removes) the subfield layout used to build it."""
        de_choice = self._render_screen(context, title, body, ["[B]ack"], "Subfield Layout", "Enter element number for the layout: ",
                                        body_top_right_text=pagination_text, action_hint=action_hint)
        if de_choice.lower() == 'b': return
        if not de_choice.isdigit() or int(de_choice) not in self.temp_data['required_elements']:
            self.error = "Enter a DE number from the list."; return
        de_num = int(de_choice)
        layouts = context.subfield_layout_manager.data
        if not layouts:
            self.error = "No subfield layouts defined in data/subfield_layouts.json."; return
        current = self.temp_data['subfield_layouts'].get(de_num)
        layout_body = [f"  Current: {current or 'None'}", "", "    0. None (plain value)"]
        layout_body += [f"    {i}. {l.name} ({l.layout_type})"[:ui.columns] for i, l in enumerate(layouts, start=1)]
        choice = self._render_screen(context, f"Subfield layout for DE-{de_num}", layout_body, ["[B]ack"], "Subfield Layout", "Enter number: ")
        if choice.lower() == 'b': return
        if choice == '0':
            self.temp_data['subfield_layouts'].pop(de_num, None); return
        if choice.isdigit() and 1 <= int(choice) <= len(layouts):
            self.temp_data['subfield_layouts'][de_num] = layouts[int(choice) - 1].name; return
        self.error = "Invalid selection."

    @trace_calls
    def _format_elements_for_display(self, elements: list, prefix: str) -> list:
        if not elements: return [prefix]
        lines, current_line = [], prefix; sorted_elems = [str(e) for e in sorted(elements)]
        if not sorted_elems: return [prefix]
        current_line += sorted_elems[0]
        for elem_str in sorted_elems[1:]:
            if len(current_line) + len(elem_str) + 2 > ui.columns:
                lines.append(current_line); current_line = " " * len(prefix) + elem_str
            else:
                current_line += ", " + elem_str
        lines.append(current_line)
        return lines

    @trace_calls
    def _page_confirm(self, context):
        title = None
        element_lines = self._format_elements_for_display(self.temp_data['required_elements'], "    Elements: ")
        body = [ "  Please review the template:", "", f"    Name:     {self.temp_data['name']}", f"    MTI:      {self.temp_data['mti']}", f"    Format:   {self.temp_data['message_format']}"]
        body.extend(element_lines)
        for de_num, layout_name in sorted(self.temp_data['subfield_layouts'].items()):
            body.append(f"    DE-{de_num} subfields: {layout_name}"[:ui.columns])
        commands = ["[S]ave and Exit", "[C]ancel"]; page_info = "Final Confirmation"
        prompt = "Would you like to save these changes?: "
        choice = self._render_screen(context, title, body, commands, page_info, prompt).lower()
        self.error = ""
        if choice in ['s', 'save']: return 'save_and_back'
        if choice in ['c', 'cancel']: return 'discard_and_back'
        self.error = "Invalid choice. Please enter 's' or 'c'."
        return None