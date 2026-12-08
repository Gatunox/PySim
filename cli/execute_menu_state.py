import logging
import math
import sys
import time
import select
import textwrap

try:
    import msvcrt
except ImportError:
    msvcrt = None

from .State import State, clear_screen_full as clear_screen
from .ui import ui, paginate_blocks
from core.models import TestMessage
from lib.message_generator import MessageGenerator
from lib.transaction_logger import log_transaction
from lib.iso_message import ISOMessage
from lib.formats import get_format
from lib.sequence_runner import plan_steps, validate_message, step_mti, step_arrow, step_label, APPROVE, WILDCARD_ROLES
from lib import subfields
from lib.colors import paint, paint_status, pad, paint_arrow, paint_span, paint_connection, paint_footer, paint_body, paint_title, paint_error
from lib.tags import parse_tags, all_tags, sequences_with_tags, sequence_tags, wrap_with_tags, fit_tag_lines
from lib.definitions import get_definitions
from lib.log import get_logger, trace_calls
from lib.exceptions import MessageGenerationError

logger = get_logger(__name__)

EXECUTION_STEPS_PER_PAGE = 8  # at the minimum screen height; more rows show more steps
MAX_REPETITIONS = 10
DEFAULT_TIMEOUT = 30  # seconds to wait for each response
MAX_ITEM_LINES = 3  # a sequence with its tags takes at most this many lines in a list; the rest are +N tags

class ExecuteMenuState(State):
    """A multi-phase state for selecting and executing a test sequence."""
    
    @trace_calls
    def __init__(self):
        self._reset_state()
        self.resume = False  # set before opening Connect, to come back to the same sequence

    @trace_calls
    def __eq__(self, other): return isinstance(other, ExecuteMenuState)

    @trace_calls
    def _reset_state(self):
        self.phase = 0; self.error = ""; self.list_page = 0
        self.selected_group = None; self.selected_subgroup = None; self.active_sequence = None
        self.list_pages = 1  # pages of the list last drawn
        self.search_tags = []  # set while browsing the sequences found by tags (phase 5)
        self.timeout_option = 'default'; self.custom_timeout = 30; self.step_statuses = {}
        self.is_cancelled = False; self.step_list_page = 0
        self.execution_page = 0; self.active_wait_index = None; self.wait_start_time = None; self.wait_timeout = None
        self.execution_role = 'acquirer'
        self.config_mode = None
        self._current_step = 0
        self.repetitions = 1; self.current_run = 0; self.run_statuses = []

    def _render_screen(self, context, title, body_content, commands, page_info, prompt, body_top_right_text=None, action_hint=None, block_for_input=True):
        clear_screen(); print(f"Connection status: {paint_connection(context.get_connection_status())}\n"); print(context.get_breadcrumbs_menu()); print("-" * ui.columns)
        hint = f"{action_hint}" if action_hint else ""
        if self.error: s_last, last = hint, paint_error(self.error)
        else: s_last, last = "", hint
        main_h = ui.rows - 2; main_c = []
        if title:
            if isinstance(title, list): main_c.extend([paint_title(title[0])] + title[1:])
            else: main_c.append(paint_title(title))
            main_c.append("")
        if body_top_right_text and body_content:
            first = body_content[0] if body_content else ""; padded_first = pad(first, ui.columns - len(body_top_right_text)) + body_top_right_text
            main_c.append(padded_first); main_c.extend(body_content[1:])
        else:
            main_c.extend(body_content)
        padding = main_h - len(main_c)
        if padding > 0: main_c.extend([""] * padding)
        full_body = main_c[:main_h] + [s_last, last]
        print("\n".join(paint_body(full_body))); print("-" * ui.columns)
        cmd_str = " | ".join(filter(None, commands)); footer = cmd_str.ljust(ui.columns - len(page_info)) + page_info
        print(paint_footer(footer))
        if block_for_input:
            choice = input(f"{prompt}").strip()
            self.error = ""  # an error is shown once, on the screen drawn right after it was set
            return choice
        else: print(f"{prompt}", end='', flush=True); return None

    @trace_calls
    def handle_input(self, context):
        breadcrumb = "Execute Tests"; context.add_breadcrumbs_menu(breadcrumb); context.add_previous_state(self)
        if self.resume: self._wait_for_connection(context)
        else: self._reset_state()
        self.resume = False
        while True:
            context.process_network_events()
            if self.phase == 0: self._phase_select_group(context)
            elif self.phase == 1: self._phase_select_subgroup(context)
            elif self.phase == 2: self._phase_select_sequence(context)
            elif self.phase == 3: self._phase_configure_run(context)
            elif self.phase == 4: self._phase_execute(context); return context.back_to_previous_state()
            elif self.phase == 5: self._phase_select_by_tags(context)
            elif self.phase == 6:  # Connect, then back to the same sequence
                self.phase = 3; self.resume = True; self.error = ""
                return context.get_state('SelectConnectionMenuState', action='connect')
            else: return context.back_to_previous_state()

    def _render_selection_list(self, context, title, items, page_info_text, prompt_text, action_hint=None, tags=None):
        """Numbered items, each followed by its tags (tags[i]) when given; long ones go on to the next lines.
        Pages hold the lines that fit under the title."""
        width = ui.columns - len(" Page 99/99")  # the first line of a page also holds the page number
        blocks = [wrap_with_tags(f"  {i+1}. {item}", tags[i] if tags else [], width, len(f"  {i+1}. "), MAX_ITEM_LINES) for i, item in enumerate(items)]
        title_lines = (len(title) if isinstance(title, list) else 1) + 1 if title else 0
        page_list = paginate_blocks(blocks, max(1, ui.rows - 2 - title_lines))
        self.list_pages = pages = len(page_list); self.list_page = min(self.list_page, pages - 1)
        body = page_list[self.list_page]
        nav = "[P]rev Page  [N]ext Page" if pages > 1 else None; cmds = [nav, "[B]ack"]; page_info = page_info_text
        p_text = f"Page {self.list_page + 1}/{pages}" if pages > 1 else ""
        return self._render_screen(context, title, body, cmds, page_info, prompt_text, body_top_right_text=p_text, action_hint=action_hint)

    def _handle_list_choice(self, choice_str, items):
        if choice_str.lower() == 'b': return 'back'
        if choice_str in ['p', 'prev'] and self.list_page > 0: self.list_page -= 1; return None
        if choice_str in ['n', 'next'] and self.list_page < self.list_pages - 1: self.list_page += 1; return None
        try:
            index = int(choice_str) - 1
            if 0 <= index < len(items):
                return items[index]
            self.error = "Invalid selection."
        except ValueError: self.error = "Invalid command."
        return None

    def _wait_for_connection(self, context):
        """Back from Connect: waits, as the Connection menu does, until the connection is up, listening or failed."""
        if not context.simulator or context.is_connected(): return
        is_client = context.simulator.connection.connection_type == 'client'  # a failed connection clears context.simulator
        print("\nConnecting...", flush=True)
        start = time.time()
        while time.time() - start < 10 and not (context.is_connected() or context.connection_info or context.error_message):
            context.process_network_events(); time.sleep(0.1)
        context.process_network_events()
        if is_client and not context.is_connected():
            self.error = f"Could not connect: {context.error_message or 'timed out'}"
            context.disconnect()

    @trace_calls
    def _phase_select_group(self, context):
        all_sequences = context.test_sequence_manager.data
        if not all_sequences:
            self._render_screen(context, "No Test Sequences Configured", ["  Please create test sequences first."], "Info", "Press Enter to return...")
            self.phase = -1
            return
        groups = sorted(set(s.name.split('.')[0] for s in all_sequences if '.' in s.name))
        title = "Select Group"
        choice = self._render_selection_list(context, title, groups, "Select Group", "Enter number or command: ",
                                             action_hint="Actions: /tags (find sequences by tags)").lower()
        if choice in ('/t', '/tags'):
            tags = self._ask_tags(context)
            if tags: self.search_tags = tags; self.list_page = 0; self.phase = 5
            return
        if (selected := self._handle_list_choice(choice, groups)) == 'back':
            self.phase = -1
        elif selected is not None:
            self.selected_group = selected; self.list_page = 0; self.phase = 1

    @trace_calls
    def _phase_select_subgroup(self, context):
        subgroups = sorted(set(s.name.split('.')[1] for s in context.test_sequence_manager.data if s.name.startswith(f"{self.selected_group}.")))
        title = [f"Group: {self.selected_group}", "└─ Select a Sub-Group"]
        choice = self._render_selection_list(context, title, subgroups, "Select Sub-Group", "Enter number or command: ").lower()
        if (selected := self._handle_list_choice(choice, subgroups)) == 'back':
            self.list_page = 0; self.phase = 0; self.selected_group = None
        elif selected is not None:
            self.selected_subgroup = selected; self.list_page = 0; self.phase = 2

    @trace_calls
    def _phase_select_sequence(self, context):
        prefix = f"{self.selected_group}.{self.selected_subgroup}."
        sequences = sorted([s for s in context.test_sequence_manager.data if s.name.startswith(prefix)], key=lambda s: s.name)
        title = [f"Group: {self.selected_group}", f"└─ Sub-Group: {self.selected_subgroup}", "   └─ Select a Sequence"]
        choice = self._render_selection_list(context, title, [f"{s.name.replace(prefix, '')} ({len(s.steps)} steps)" for s in sequences], "Select Sequence", "Enter number or command: ",
                                             tags=self._tags_of(context, sequences)).lower()
        if (selected := self._handle_list_choice(choice, sequences)) == 'back':
            self.list_page = 0; self.phase = 1; self.selected_subgroup = None
        elif selected is not None:
            self.active_sequence = selected; self.phase = 3

    @staticmethod
    def _tags_of(context, sequences) -> list[list[str]]:
        return [sorted(sequence_tags(s, context.test_message_manager.data)) for s in sequences]

    def _ask_tags(self, context) -> list[str]:
        """Asks for the tags to look for, showing the ones in use."""
        in_use = all_tags(context.test_message_manager.data)
        body = ["  Tags in use:", ""] + ["    " + line for line in textwrap.wrap(", ".join(in_use) or "None", ui.columns - 6)]
        text = self._render_screen(context, "Find Sequences by Tags", body, ["[B]ack"], "Find by Tags",
                                   "Enter tags separated by commas: ", action_hint="A sequence is listed when its test messages carry all the tags.")
        return [] if text.lower() == 'b' else parse_tags(text)

    @trace_calls
    def _phase_select_by_tags(self, context):
        sequences = sequences_with_tags(context.test_sequence_manager.data, context.test_message_manager.data, self.search_tags)
        title = [f"Tags: {paint(', '.join(self.search_tags), 'blue')}", f"└─ {len(sequences)} sequence(s) found"]
        choice = self._render_selection_list(context, title, [f"{s.name} ({len(s.steps)} steps)" for s in sequences],
                                             "Select Sequence", "Enter number or command: ", action_hint="Actions: /tags (new search)",
                                             tags=self._tags_of(context, sequences)).lower()
        if choice in ('/t', '/tags'):
            if tags := self._ask_tags(context): self.search_tags = tags; self.list_page = 0
            return
        if (selected := self._handle_list_choice(choice, sequences)) == 'back':
            self.list_page = 0; self.phase = 0; self.search_tags = []
        elif selected is not None:
            self.active_sequence = selected; self.phase = 3

    @trace_calls
    def _phase_configure_run(self, context):
        self.execution_role = self.active_sequence.role  # set when the sequence is configured
        body = ["  Configuration Options:", "", f"    Role:    {self.execution_role.capitalize()}", f"    Timeout: {self.timeout_option.capitalize()}{f' ({self.custom_timeout}s)' if self.timeout_option == 'custom' else f' ({DEFAULT_TIMEOUT}s)' if self.timeout_option == 'default' else ''}", ""]
        tags = sorted(sequence_tags(self.active_sequence, context.test_message_manager.data))
        body[-1:-1] = fit_tag_lines("    Tags:    ", tags, ui.columns, MAX_ITEM_LINES)
        steps = self.active_sequence.steps; per_page = max(1, ui.rows - 2 - len(body) - 1)  # the lines left under the options and the steps heading
        pages = math.ceil(len(steps) / per_page) or 1; self.step_list_page = min(self.step_list_page, pages - 1)
        page_text = f"Page {self.step_list_page + 1}/{pages}" if pages > 1 else ""
        body.append(f"  Steps of {self.active_sequence.name}:".ljust(ui.columns - len(page_text)) + page_text)
        start = self.step_list_page * per_page
        for i, name in enumerate(steps[start:start + per_page], start=start):
            label = step_label(name, self.execution_role, context.test_message_manager.data, context.message_template_manager.data)
            line = f"    #{i+1}. {label}"[:ui.columns]
            name_at = len(f"    #{i+1}. ") + 2  # after the arrow
            body.append(paint_arrow(paint_span(line, name_at, name_at + len(name), "step")))
        nav = "[P]rev Page  [N]ext Page" if pages > 1 else None
        can_connect = not context.is_connected() and not context.simulator
        cmds = ["[R]un Sequence", "[C]onnect" if can_connect else None, nav, "[B]ack"]; page_info = "Preparation"; prompt = "Enter action or command: "
        hint = f"Actions: /timeout;  Run: R [times], up to {MAX_REPETITIONS} (R alone runs once)"
        choice = self._render_screen(context, None, body, cmds, page_info, prompt, action_hint=hint).lower()
        if choice == 'b': self.phase = 5 if self.search_tags else 2; self.step_list_page = 0; return
        if choice in ('p', 'prev') and self.step_list_page > 0: self.step_list_page -= 1; return
        if choice in ('n', 'next') and self.step_list_page < pages - 1: self.step_list_page += 1; return
        words = choice.split()
        if words and words[0] in ('r', 'run'):
            if len(words) > 2 or (len(words) == 2 and not (words[1].isdigit() and 1 <= int(words[1]) <= MAX_REPETITIONS)):
                self.error = f"Repetitions must be a number from 1 to {MAX_REPETITIONS}."; return
            self.repetitions = int(words[1]) if len(words) == 2 else 1
            context.process_network_events()  # a client may have connected while this screen waited for input
            if context.is_connected(): self.phase = 4
            elif context.simulator: self.error = "No client connected yet. Wait for it to connect, then run again."
            else: self.error = "Not connected. Press C to connect."
            return
        if choice in ('c', 'connect') and can_connect: self.phase = 6; return
        if choice in ('/t', '/timeout'): self._configure_timeout(context)
        else: self.error = "Invalid choice."

    def _configure_timeout(self, context):
        title = None; body = ["  Timeout Options:", "", f"    1. Default ({DEFAULT_TIMEOUT}s)", "    2. Custom", "    3. None"]
        cmds = ["[B]ack"]; page_info = "Timeout Setup"; prompt = "Enter number: "
        choice = self._render_screen(context, title, body, cmds, page_info, prompt).lower()
        if choice == 'b': return
        if choice == '1': self.timeout_option = 'default'
        elif choice == '3': self.timeout_option = 'none'
        elif choice == '2':
            self.timeout_option = 'custom'
            custom_choice = self._render_screen(context, None, ["  Enter custom timeout (seconds):"], ["[B]ack"], "Custom Timeout", "Enter value: ")
            if custom_choice.lower() == 'b': return
            try: self.custom_timeout = int(custom_choice)
            except ValueError: self.error = "Invalid number."
        else: self.error = "Invalid choice."

    @trace_calls
    def _phase_execute(self, context):
        self.run_statuses = []
        for run in range(self.repetitions):
            self.current_run = run; self.execution_page = 0
            self.step_statuses = {i: "Pending" for i in range(len(self.active_sequence.steps))}
            self.run_statuses.append(self.step_statuses)
            if not self._execute_sequence(context): break  # a failed or stopped run ends the repetitions
        self._show_results(context)

    def _execute_sequence(self, context) -> bool:
        """Runs the sequence as request/response exchanges: a request step followed by a response step is one exchange.

        Returns False when a step failed or the run was stopped."""
        test_messages = [next((tm for tm in context.test_message_manager.data if tm.name == name), None)
                         for name in self.active_sequence.steps]
        steps = self.active_sequence.steps
        mtis = [steps[k] if steps[k] in WILDCARD_ROLES else self._mti_for(context, tm) for k, tm in enumerate(test_messages)]
        for kind, i, j in plan_steps(mtis):
            if self.is_cancelled: return False
            self.execution_page = i // ui.page_size(EXECUTION_STEPS_PER_PAGE)
            if kind == "orphan":
                self.step_statuses[i] = "Skipped: response without request"
                continue
            if j is not None and WILDCARD_ROLES.get(steps[j], self.execution_role) != self.execution_role:
                self.step_statuses[j] = f"Skipped: {WILDCARD_ROLES[steps[j]]} only"
                j = None  # a wildcard of the other role: the request runs alone
            if test_messages[i] is None:
                self.step_statuses[i] = "Failed: Test message not found"
                self.error = f"Test message '{self.active_sequence.steps[i]}' not found."
                return False
            self._current_step = i
            try:
                if self.execution_role == 'acquirer':
                    ok = self._run_acquirer_exchange(context, i, j, test_messages)
                else:
                    ok = self._run_issuer_exchange(context, i, j, test_messages)
            except MessageGenerationError as e:
                self.step_statuses[self._current_step] = f"Failed: {e.short_message}"
                self.error = e.full_detail
                ok = False
            except Exception as e:
                logger.error(f"Unexpected error executing step {self._current_step + 1}: {e}", exc_info=True)
                self.step_statuses[self._current_step] = "Failed: Error"
                self.error = f"Error: {str(e)[:72]}"
                ok = False
            if not ok: return False
        return not self.is_cancelled

    def _run_acquirer_exchange(self, context, i, j, test_messages) -> bool:
        """Sends the request of step i. With response step j (a test message or Any response) it waits for the reply;
        without one it goes on at once."""
        request_tm = test_messages[i]; layouts = self._layouts_for(context, request_tm, test_messages[j] if j is not None else None)
        request_msg = MessageGenerator.generate_request(context, request_tm)
        request_bytes = self._format_for(context, request_tm).pack(request_msg)
        self.step_statuses[i] = "Sent"
        self._draw_execution_screen(context, 'running')
        if j is None:
            context.send_message(request_bytes)
            log_transaction(self.active_sequence.name, request_msg, None, "Sent", self.execution_role, "", layouts)
            return True
        self._discard_received(context)  # replies to earlier requests must not pair with this one
        received_bytes = self._send_and_wait(context, i, request_bytes)
        if self.is_cancelled:
            self.step_statuses[i] = "Cancelled"; return False
        if received_bytes is None:
            self.step_statuses[i] = "Failed: Timeout" if context.is_connected() else "Failed: Disconnected"
            self.error = "Timeout waiting for response." if context.is_connected() else "Connection lost."
            log_transaction(self.active_sequence.name, request_msg, None, "Timeout", self.execution_role, "", layouts)
            return False
        self._current_step = j
        if test_messages[j] is None:  # Any response: accepted as it comes
            response_msg = self._format_for(context, request_tm).unpack(received_bytes)
            status, detail = "Pass", ""
        else:
            response_msg = self._format_for(context, test_messages[j]).unpack(received_bytes)
            expected = MessageGenerator.generate_response(context, test_messages[j], request_msg)
            status, detail = validate_message(expected, response_msg, test_messages[j])
        self.step_statuses[j] = f"Received - {status}"
        log_transaction(self.active_sequence.name, request_msg, response_msg, status, self.execution_role, detail, layouts)
        return True

    def _run_issuer_exchange(self, context, i, j, test_messages) -> bool:
        """Waits for the request of step i and validates it. With response step j (a test message, Approve or Decline)
        it answers; without one it sends nothing."""
        request_tm = test_messages[i]; layouts = self._layouts_for(context, request_tm, test_messages[j] if j is not None else None)
        self.step_statuses[i] = "Waiting"
        self._draw_execution_screen(context, 'running')
        request_bytes = self._wait_for_request(context, i)
        if self.is_cancelled:
            self.step_statuses[i] = "Cancelled"; return False
        if request_bytes is None:
            self.step_statuses[i] = "Failed: Timeout" if context.is_connected() else "Failed: Disconnected"
            self.error = "Timeout waiting for request." if context.is_connected() else "Connection lost."
            return False
        request_msg = self._format_for(context, request_tm).unpack(request_bytes)
        stan_element = request_msg.elements.get(11)
        expected = MessageGenerator.generate_expected(context, request_tm, stan_element.value if stan_element else "000000")
        status, detail = validate_message(expected, request_msg, request_tm)
        self.step_statuses[i] = f"Received - {status}"
        if j is None:
            log_transaction(self.active_sequence.name, request_msg, None, status, self.execution_role, detail, layouts)
            return True
        self._current_step = j
        if test_messages[j] is None:  # Approve or Decline: the request answered with itself
            response_msg = ISOMessage.create_echo_response(request_msg, "00" if self.active_sequence.steps[j] == APPROVE else "05")
            response_format = self._format_for(context, request_tm)
        else:
            response_msg = MessageGenerator.generate_response(context, test_messages[j], request_msg)
            response_format = self._format_for(context, test_messages[j])
        context.send_message(response_format.pack(response_msg))
        self.step_statuses[j] = "Sent"
        log_transaction(self.active_sequence.name, request_msg, response_msg, status, self.execution_role, detail, layouts)
        return True

    def _discard_received(self, context):
        if context.simulator:
            while context.simulator.get_received_message() is not None: pass

    def _format_for(self, context, test_message):
        """The wire format of the test message's template (PySim's ASCII ISO when the template is missing)."""
        template = next((t for t in context.message_template_manager.data if t.name == test_message.template_name), None)
        return get_format(template.message_format if template else "ISO")

    def _mti_for(self, context, test_message) -> str | None:
        if test_message is None: return None
        template = next((t for t in context.message_template_manager.data if t.name == test_message.template_name), None)
        return template.mti if template else None

    def _show_results(self, context):
        """Keeps the final step statuses on screen until the user goes back."""
        execution_status = 'stopped' if self.is_cancelled else 'finished'
        total_pages = math.ceil(len(self.active_sequence.steps) / ui.page_size(EXECUTION_STEPS_PER_PAGE)) or 1
        while True:
            choice = self._draw_execution_screen(context, execution_status, block_for_input=True).lower()
            if choice == 'b': return
            if choice.isdigit() and len(self.run_statuses) > 1:
                if 1 <= int(choice) <= len(self.run_statuses):
                    self.current_run = int(choice) - 1; self.step_statuses = self.run_statuses[self.current_run]; self.execution_page = 0
                else: self.error = f"Run must be from 1 to {len(self.run_statuses)}."
                continue
            if choice == '<' and self.execution_page > 0: self.execution_page -= 1; self.error = ""
            elif choice == '>' and self.execution_page < total_pages - 1: self.execution_page += 1; self.error = ""
            elif choice: self.error = "Invalid command."

    def _layouts_for(self, context, *test_messages) -> dict:
        """Subfield layouts chosen in the exchange's test messages, used to show subfields in the log."""
        layouts = {}
        for test_message in filter(None, test_messages):
            template = next((t for t in context.message_template_manager.data if t.name == test_message.template_name), None)
            try:
                layouts.update(subfields.layouts_for_test_message(test_message, get_definitions(template.message_format if template else "ISO")))
            except MessageGenerationError:
                pass
        return layouts

    def _poll_for_stop_command(self) -> bool:
        if msvcrt:
            if msvcrt.kbhit():
                input_char = msvcrt.getch().decode('utf-8').lower()
                return input_char == 's'
        else:
            if select.select([sys.stdin], [], [], 0)[0]:
                input_char = sys.stdin.read(1).lower()
                return input_char == 's'
        return False

    def _wait_for_request(self, context, step_index: int) -> bytes | None:
        self.wait_timeout = DEFAULT_TIMEOUT if self.timeout_option == 'default' else self.custom_timeout if self.timeout_option == 'custom' else None
        self.wait_start_time = time.time(); self.active_wait_index = step_index; last_redraw_time = 0
        try:
            while not self.is_cancelled:
                if self._poll_for_stop_command(): self.is_cancelled = True; break
                if (current_time := time.time()) - last_redraw_time >= 1.0:
                    self._draw_execution_screen(context, 'running'); last_redraw_time = current_time
                time.sleep(0.1); context.process_network_events()
                if not context.is_connected(): break
                if context.simulator:
                    if received_data := context.simulator.get_received_message(): return received_data
                if self.wait_timeout is not None and time.time() - self.wait_start_time >= self.wait_timeout: break
        finally:
            self.active_wait_index = None; self.wait_start_time = None
        return None

    @trace_calls
    def _send_and_wait(self, context, step_index: int, message_bytes: bytes) -> bytes | None:
        context.send_message(message_bytes)
        
        self.wait_timeout = DEFAULT_TIMEOUT if self.timeout_option == 'default' else self.custom_timeout if self.timeout_option == 'custom' else None
        self.wait_start_time = time.time(); self.active_wait_index = step_index; last_redraw_time = 0
        
        try:
            while not self.is_cancelled:
                if self._poll_for_stop_command(): self.is_cancelled = True; break
                if (current_time := time.time()) - last_redraw_time >= 1.0:
                    self._draw_execution_screen(context, 'running'); last_redraw_time = current_time
                time.sleep(0.1); context.process_network_events()
                if not context.is_connected(): break
                if context.simulator:
                    if received_data := context.simulator.get_received_message(): return received_data
                if self.wait_timeout is not None and time.time() - self.wait_start_time >= self.wait_timeout: break
        finally:
            self.active_wait_index = None; self.wait_start_time = None
        return None

    @trace_calls
    def _draw_execution_screen(self, context, execution_status, action_hint=None, block_for_input=False):
        steps = self.active_sequence.steps; total_pages = math.ceil(len(steps) / ui.page_size(EXECUTION_STEPS_PER_PAGE)) or 1
        page_text = f"Page {self.execution_page + 1}/{total_pages}"; final_action_hint = action_hint
        pagination_controls, commands, prompt = "", [], ""
        run_text = f" (run {self.current_run + 1} of {self.repetitions})" if self.repetitions > 1 else ""

        if execution_status == 'running':
            title = "Executing Sequence:"; prompt = "Enter command: "; commands = ["[S]top"]
        elif execution_status == 'stopping':
            title = "Executing Sequence:"
            prompt = "Please Wait :"
            final_action_hint = "Stopping execution..."
            commands = ["[S]top"]
        else:
            title = "Execution Finished:" if execution_status == 'finished' else "Execution Stopped:"
            prompt = "Enter command : "; commands = ["[B]ack"]
            if len(self.run_statuses) > 1: commands.append(f"Run [1-{len(self.run_statuses)}]")
            if not self.error and total_pages > 1 and not final_action_hint: final_action_hint = "Actions: use < or > for page navigation"
            
            if total_pages <= 1: pagination_controls = ""
            elif self.execution_page == 0: pagination_controls = f"{page_text} >"
            elif self.execution_page == total_pages - 1: pagination_controls = f"< {page_text}  "
            else: pagination_controls = f"< {page_text} >"

        body = [pad(paint_title(title), ui.columns - len(pagination_controls)) + pagination_controls, f"  {self.active_sequence.name}{run_text}", "", "Steps:"]
        start_index = self.execution_page * ui.page_size(EXECUTION_STEPS_PER_PAGE)
        steps_on_page = steps[start_index : start_index + ui.page_size(EXECUTION_STEPS_PER_PAGE)]
        for i, step in enumerate(steps_on_page, start=start_index):
            arrow = step_arrow(self.execution_role, step_mti(step, context.test_message_manager.data, context.message_template_manager.data))
            status = self.step_statuses.get(i); main_line = f"  #{i+1}. {arrow} {paint(step, 'step')}"
            main_line = paint_arrow(main_line)
            if status: main_line += f" ({paint_status(status)})"
            body.append(main_line)
            
            if self.active_wait_index == i and execution_status == 'running':
                current_status = self.step_statuses.get(i, ""); wait_text = "Waiting for response..." if "Sent" in current_status else "Waiting for request..."
                remaining_time_str = ""
                if self.wait_timeout is not None and self.wait_start_time is not None:
                    if (remaining := self.wait_timeout - (time.time() - self.wait_start_time)) >= 0:
                        remaining_time_str = f" {math.ceil(remaining)}s"
                body.append(f"   └─({paint(wait_text + remaining_time_str, 'cyan')})")
                
        return self._render_screen(context, None, body, commands, "Execution", prompt, action_hint=final_action_hint, block_for_input=block_for_input)