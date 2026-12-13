import math
import sys
import time
import select
import textwrap

try:
    import msvcrt
except ImportError:
    msvcrt = None

from .State import State, draw_screen, page_nav
from .ui import ui, paginate_blocks
from lib.message_generator import MessageGenerator
from lib.transaction_logger import log_transaction
from lib.iso_message import ISOMessage
from lib.formats import get_format
from lib.sequence_runner import plan_steps, validate_message, step_mti, step_arrow, step_label, sequence_result, is_reply, is_awaited_request, APPROVE, WILDCARD_ROLES, delay_seconds
from lib import subfields
from lib.step_view import message_lines
from lib.colors import paint, paint_status, paint_arrow, paint_span, paint_title
from lib.tags import parse_tags, all_tags, sequences_with_tags, sequence_tags, wrap_with_tags, fit_tag_lines
from lib.definitions import get_definitions
from lib.log import get_logger, trace_calls
from lib.exceptions import MessageGenerationError

logger = get_logger(__name__)

EXECUTION_STEPS_PER_PAGE = 8  # at the minimum screen height; more rows show more steps
MAX_REPETITIONS = 10
MAX_ITEM_LINES = 3  # a sequence with its tags takes at most this many lines in a list; the rest are +N tags

class ExecuteMenuState(State):
    """A multi-phase state for selecting and executing a test sequence."""
    
    @trace_calls
    def __init__(self):
        self._reset_state()
        self.resume = False  # set before opening Connect, to come back to the same sequence
        self.headless = False  # set by `pysim.py run`: no screen is drawn and no key is read

    @trace_calls
    def __eq__(self, other): return isinstance(other, ExecuteMenuState)

    @trace_calls
    def _reset_state(self):
        self.phase = 0; self.error = ""; self.list_page = 0
        self.selected_group = None; self.selected_subgroup = None; self.active_sequence = None
        self.list_pages = 1  # pages of the list last drawn
        self.search_tags = []  # set while browsing the sequences found by tags (phase 5)
        self.timeout_option = 'default'; self.custom_timeout = ui.default_timeout; self.step_statuses = {}
        self.is_cancelled = False; self.step_list_page = 0
        self.execution_page = 0; self.active_wait_index = None; self.wait_start_time = None; self.wait_timeout = None
        self.execution_role = 'acquirer'; self.ignored = 0  # messages set aside while waiting for the current step
        self.echoes = 0  # echo requests (0800) answered during the run
        self.last_format = None  # the wire format of the last message built or read
        self.config_mode = None
        self._current_step = 0
        self.repetitions = 1; self.current_run = 0; self.run_statuses = []
        self.step_messages = {}; self.run_messages = []  # per step: (message, expected, test message, layouts)
        self.batch = []; self.batch_name = ""; self.batch_from = 0; self.batch_index = 0  # the sequences /all runs, one after another
        self.batch_results = []  # per sequence of the batch: what its results screen needs

    def _render_screen(self, context, title, body_content, commands, page_info, prompt, body_top_right_text=None, action_hint=None, block_for_input=True):
        draw_screen(context, body_content, title=title, top_right=body_top_right_text, hint=action_hint, message=self.error, commands=commands, page_info=page_info)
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
            elif self.phase == 7: self._phase_configure_batch(context)
            elif self.phase == 8: self._phase_execute_batch(context); return context.back_to_previous_state()
            elif self.phase == 6:  # Connect, then back to the same sequence (or batch)
                self.phase = 7 if self.batch else 3; self.resume = True; self.error = ""
                return context.get_state('SelectConnectionMenuState', action='connect')
            else: return context.back_to_previous_state()

    def _render_selection_list(self, context, title, items, page_info_text, prompt_text, action_hint=None, tags=None):
        """Numbered items, each followed by its tags (tags[i]) when given; long ones go on to the next lines.
        Pages hold the lines that fit under the title."""
        width = ui.columns
        blocks = [wrap_with_tags(f"  {i+1}. {item}", tags[i] if tags else [], width, len(f"  {i+1}. "), MAX_ITEM_LINES) for i, item in enumerate(items)]
        title_lines = (len(title) if isinstance(title, list) else 1) + 1 if title else 0
        page_list = paginate_blocks(blocks, max(1, ui.rows - 2 - title_lines))
        self.list_pages = pages = len(page_list); self.list_page = min(self.list_page, pages - 1)
        body = page_list[self.list_page]
        nav = "< >" if pages > 1 else None; cmds = [nav, "[B]ack"]; page_info = page_info_text
        p_text = f"Page {self.list_page + 1}/{pages}" if pages > 1 else ""
        return self._render_screen(context, title, body, cmds, page_info, prompt_text, body_top_right_text=p_text, action_hint=action_hint)

    def _handle_list_choice(self, choice_str, items):
        if choice_str.lower() == 'b': return 'back'
        if choice_str in ['<', 'prev'] and self.list_page > 0: self.list_page -= 1; return None
        if choice_str in ['>', 'next'] and self.list_page < self.list_pages - 1: self.list_page += 1; return None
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
        choice = self._render_selection_list(context, title, subgroups, "Select Sub-Group", "Enter number or command: ",
                                             action_hint=f"Actions: /all (run every sequence of {self.selected_group})").lower()
        if choice in ('/a', '/all'):
            self._start_batch([s for s in context.test_sequence_manager.data if s.name.startswith(f"{self.selected_group}.")], self.selected_group); return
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
                                             action_hint=f"Actions: /all (run every sequence of {prefix[:-1]})", tags=self._tags_of(context, sequences)).lower()
        if choice in ('/a', '/all'):
            self._start_batch(sequences, prefix[:-1]); return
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
                                             "Select Sequence", "Enter number or command: ", action_hint="Actions: /tags (new search) /all (run every one found)",
                                             tags=self._tags_of(context, sequences)).lower()
        if choice in ('/t', '/tags'):
            if tags := self._ask_tags(context): self.search_tags = tags; self.list_page = 0
            return
        if choice in ('/a', '/all'):
            self._start_batch(sequences, f"tags {', '.join(self.search_tags)}"); return
        if (selected := self._handle_list_choice(choice, sequences)) == 'back':
            self.list_page = 0; self.phase = 0; self.search_tags = []
        elif selected is not None:
            self.active_sequence = selected; self.phase = 3

    @trace_calls
    def _phase_configure_run(self, context):
        self.execution_role = self.active_sequence.role  # set when the sequence is configured
        body = ["  Configuration Options:", "", f"    Role:    {self.execution_role.capitalize()}", f"    Timeout: {self._timeout_text()}", ""]
        tags = sorted(sequence_tags(self.active_sequence, context.test_message_manager.data))
        body[-1:-1] = fit_tag_lines("    Tags:    ", tags, ui.columns, MAX_ITEM_LINES)
        steps = self.active_sequence.steps; per_page = max(1, ui.rows - 2 - len(body) - 1)  # the lines left under the options and the steps heading
        pages = math.ceil(len(steps) / per_page) or 1; self.step_list_page = min(self.step_list_page, pages - 1)
        body.append(f"  Steps of {self.active_sequence.name}:")
        start = self.step_list_page * per_page
        for i, name in enumerate(steps[start:start + per_page], start=start):
            label = step_label(name, self.execution_role, context.test_message_manager.data, context.message_template_manager.data)
            line = f"    #{i+1}. {label}"[:ui.columns]
            name_at = len(f"    #{i+1}. ") + 2  # after the arrow
            body.append(paint_arrow(paint_span(line, name_at, name_at + len(name), "step")))
        nav = page_nav(self.step_list_page, pages)
        can_connect = not context.is_connected() and not context.simulator
        cmds = ["[R]un Sequence", "[C]onnect" if can_connect else None, nav, "[B]ack"]; page_info = "Preparation"; prompt = "Enter action or command: "
        hint = f"Actions: /timeout;  Run: R [times], up to {MAX_REPETITIONS} (R alone runs once)"
        choice = self._render_screen(context, None, body, cmds, page_info, prompt, action_hint=hint).lower()
        if choice == 'b': self.phase = 5 if self.search_tags else 2; self.step_list_page = 0; return
        if choice in ('<', 'prev') and self.step_list_page > 0: self.step_list_page -= 1; return
        if choice in ('>', 'next') and self.step_list_page < pages - 1: self.step_list_page += 1; return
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

    def _timeout_text(self) -> str:
        return f"{self.timeout_option.capitalize()}{f' ({self.custom_timeout}s)' if self.timeout_option == 'custom' else f' ({ui.default_timeout}s)' if self.timeout_option == 'default' else ''}"

    def _start_batch(self, sequences, name):
        if not sequences: self.error = "No sequences to run."; return
        self.batch = sorted(sequences, key=lambda s: s.name); self.batch_name = name
        self.batch_from = self.phase; self.step_list_page = 0; self.phase = 7

    @trace_calls
    def _phase_configure_batch(self, context):
        """Like a sequence's preparation, for the sequences /all runs: their roles and steps, the timeout, R to run them all."""
        body = ["  Configuration Options:", "", f"    Run:     every sequence {'with ' if self.batch_from == 5 else 'of '}{self.batch_name}", f"    Timeout: {self._timeout_text()}", ""]
        per_page = max(1, ui.rows - 2 - len(body) - 1)
        pages = math.ceil(len(self.batch) / per_page); self.step_list_page = min(self.step_list_page, pages - 1)
        body.append(f"  Sequences ({len(self.batch)}):")
        start = self.step_list_page * per_page
        for i, sequence in enumerate(self.batch[start:start + per_page], start=start):
            body.append(f"    #{i+1}. {sequence.name} ({sequence.role.capitalize()}, {len(sequence.steps)} steps)"[:ui.columns])
        nav = page_nav(self.step_list_page, pages)
        can_connect = not context.is_connected() and not context.simulator
        cmds = ["[R]un All", "[C]onnect" if can_connect else None, nav, "[B]ack"]
        choice = self._render_screen(context, None, body, cmds, "Preparation", "Enter action or command: ",
                                     action_hint="Actions: /timeout;  Run: R runs each sequence once, in this order").lower()
        if choice == 'b': self.phase = self.batch_from; self.batch = []; self.step_list_page = 0; return
        if choice in ('<', 'prev') and self.step_list_page > 0: self.step_list_page -= 1; return
        if choice in ('>', 'next') and self.step_list_page < pages - 1: self.step_list_page += 1; return
        if choice in ('r', 'run'):
            context.process_network_events()
            if context.is_connected(): self.phase = 8
            elif context.simulator: self.error = "No client connected yet. Wait for it to connect, then run again."
            else: self.error = "Not connected. Press C to connect."
            return
        if choice in ('c', 'connect') and can_connect: self.phase = 6; return
        if choice in ('/t', '/timeout'): self._configure_timeout(context)
        else: self.error = "Invalid choice."

    @trace_calls
    def _phase_execute_batch(self, context):
        """Runs the sequences one after another; a stop or a lost connection leaves the rest not run. Then shows the summary."""
        self.batch_results = []
        for self.batch_index, sequence in enumerate(self.batch):
            if self.is_cancelled or not context.is_connected():
                self.batch_results.append({"result": "Not run"}); continue
            self.active_sequence = sequence; self.execution_role = sequence.role; self.repetitions = 1; self.error = ""
            self._run_repetitions(context)
            self.batch_results.append({"result": sequence_result(list(self.step_statuses.values())),
                                       "sequence": sequence, "role": sequence.role, "run_statuses": self.run_statuses,
                                       "run_messages": self.run_messages, "cancelled": self.is_cancelled, "error": self.error})
        self.error = ""
        self._show_batch_summary(context)

    def _show_batch_summary(self, context):
        """Each sequence of the batch with its result; its number opens its results screen."""
        stopped = self.is_cancelled; page = 0
        while True:
            title = "Batch Stopped:" if stopped else "Batch Finished:"
            lines = []
            for i, (sequence, outcome) in enumerate(zip(self.batch, self.batch_results)):
                result = f" ({outcome['result']})"
                lines.append(f"  {i+1}. {sequence.name}"[:ui.columns - len(result)] + f" ({paint_status(outcome['result'])})")
            per_page = max(1, ui.rows - 2 - 3); pages = math.ceil(len(lines) / per_page); page = min(page, pages - 1)
            body = [paint_title(title), f"  {self.batch_name}", ""] + lines[page * per_page:(page + 1) * per_page]
            nav = page_nav(page, pages)
            choice = self._render_screen(context, None, body, [nav, "[B]ack"], "Batch Results", "Enter number or command: ",
                                         action_hint="See a sequence's results: enter its number").lower()
            if choice == 'b': return
            if choice in ('<', 'prev') and page > 0: page -= 1
            elif choice in ('>', 'next') and page < pages - 1: page += 1
            elif choice.isdigit() and 1 <= int(choice) <= len(self.batch):
                outcome = self.batch_results[int(choice) - 1]
                if "sequence" not in outcome: self.error = f"{self.batch[int(choice) - 1].name} was not run."; continue
                self.active_sequence = outcome["sequence"]; self.execution_role = outcome["role"]; self.repetitions = 1
                self.run_statuses = outcome["run_statuses"]; self.run_messages = outcome["run_messages"]
                self.current_run = 0; self.step_statuses = self.run_statuses[0]; self.step_messages = self.run_messages[0]
                self.is_cancelled = outcome["cancelled"]; self.error = outcome["error"]
                self._show_results(context)
                self.is_cancelled = stopped; self.error = ""
            elif choice.isdigit(): self.error = f"Sequence must be from 1 to {len(self.batch)}."
            elif choice: self.error = "Invalid choice."

    def _configure_timeout(self, context):
        title = None; body = ["  Timeout Options:", "", f"    1. Default ({ui.default_timeout}s)", "    2. Custom", "    3. None"]
        cmds = ["[B]ack"]; page_info = "Timeout Setup"; prompt = "Enter number: "
        choice = self._render_screen(context, title, body, cmds, page_info, prompt).lower()
        if choice == 'b': return
        if choice == '1': self.timeout_option = 'default'
        elif choice == '3': self.timeout_option = 'none'
        elif choice == '2':
            custom_choice = self._render_screen(context, None, ["  Enter custom timeout (seconds):"], ["[B]ack"], "Custom Timeout", "Enter value: ")
            if custom_choice.lower() == 'b': return
            if not custom_choice.isdigit() or int(custom_choice) < 1:
                self.error = "Timeout must be a whole number of seconds, 1 or more."; return
            self.timeout_option = 'custom'; self.custom_timeout = int(custom_choice)
        else: self.error = "Invalid choice."

    @trace_calls
    def _phase_execute(self, context):
        self._run_repetitions(context)
        self._show_results(context)

    def _run_repetitions(self, context):
        self.run_statuses = []; self.run_messages = []; self.echoes = 0
        if context.simulator: context.simulator.run_active = True  # Execute reads every message, echoes included
        try:
            for run in range(self.repetitions):
                self.current_run = run; self.execution_page = 0
                self.step_statuses = {i: "Pending" for i in range(len(self.active_sequence.steps))}
                self.step_messages = {}
                self.run_statuses.append(self.step_statuses); self.run_messages.append(self.step_messages)
                if not self._execute_sequence(context): break  # a failed or stopped run ends the repetitions
        finally:
            if context.simulator:
                context.simulator.run_active = False
                if self.last_format: context.simulator.echo_format = self.last_format  # echoes between runs get it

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
            if (seconds := delay_seconds(steps[i])) is not None:
                if not self._pause(context, i, seconds): return False
                continue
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
        self.step_statuses[i] = "Sent"; self.step_messages[i] = (request_msg, None, None, layouts)
        self._draw_execution_screen(context, 'running')
        if j is None:
            context.send_message(request_bytes)
            log_transaction(self.active_sequence.name, request_msg, None, "Sent", self.execution_role, "", layouts)
            return True
        response_format = self._format_for(context, test_messages[j] if test_messages[j] is not None else request_tm)
        self._discard_received(context, response_format)  # replies to earlier requests must not pair with this one
        received_bytes = self._send_and_wait(context, i, request_bytes, lambda m: self._accepts(context, response_format, m, lambda msg: is_reply(request_msg, msg)))
        if self.is_cancelled:
            self.step_statuses[i] = "Cancelled"; return False
        if received_bytes is None:
            self.step_statuses[i] = "Failed: Timeout" if context.is_connected() else "Failed: Disconnected"
            self.error = f"Timeout waiting for response{self._ignored_note()}." if context.is_connected() else "Connection lost."
            log_transaction(self.active_sequence.name, request_msg, None, "Timeout", self.execution_role, "", layouts)
            return False
        self._current_step = j
        if test_messages[j] is None:  # Any response: accepted as it comes
            response_msg = self._format_for(context, request_tm).unpack(received_bytes)
            status, detail = "Pass", ""
            self.step_messages[j] = (response_msg, None, None, layouts)
        else:
            response_msg = self._format_for(context, test_messages[j]).unpack(received_bytes)
            expected = MessageGenerator.generate_response(context, test_messages[j], request_msg)
            status, detail = validate_message(expected, response_msg, test_messages[j])
            self.step_messages[j] = (response_msg, expected, test_messages[j], layouts)
        self.step_statuses[j] = f"Received - {status}"
        log_transaction(self.active_sequence.name, request_msg, response_msg, status, self.execution_role, detail, layouts)
        return True

    def _run_issuer_exchange(self, context, i, j, test_messages) -> bool:
        """Waits for the request of step i and validates it. With response step j (a test message, Approve or Decline)
        it answers; without one it sends nothing."""
        request_tm = test_messages[i]; layouts = self._layouts_for(context, request_tm, test_messages[j] if j is not None else None)
        self.step_statuses[i] = "Waiting"
        self._draw_execution_screen(context, 'running')
        request_format = self._format_for(context, request_tm); request_mti = self._mti_for(context, request_tm)
        request_bytes = self._wait_for_request(context, i, lambda m: self._accepts(context, request_format, m, lambda msg: is_awaited_request(request_mti, msg)))
        if self.is_cancelled:
            self.step_statuses[i] = "Cancelled"; return False
        if request_bytes is None:
            self.step_statuses[i] = "Failed: Timeout" if context.is_connected() else "Failed: Disconnected"
            self.error = f"Timeout waiting for request{self._ignored_note()}." if context.is_connected() else "Connection lost."
            return False
        request_msg = self._format_for(context, request_tm).unpack(request_bytes)
        stan_element = request_msg.elements.get(11)
        expected = MessageGenerator.generate_expected(context, request_tm, stan_element.value if stan_element else "000000")
        status, detail = validate_message(expected, request_msg, request_tm)
        self.step_statuses[i] = f"Received - {status}"; self.step_messages[i] = (request_msg, expected, request_tm, layouts)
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
        self.step_statuses[j] = "Sent"; self.step_messages[j] = (response_msg, None, None, layouts)
        log_transaction(self.active_sequence.name, request_msg, response_msg, status, self.execution_role, detail, layouts)
        return True

    def _pause(self, context, i: int, seconds: int) -> bool:
        """A delay step: waits `seconds` (S stops the run), answering echo requests; other messages stay for the next steps."""
        self.step_statuses[i] = "Waiting"
        self.wait_timeout = seconds; self.wait_start_time = time.time(); self.active_wait_index = i; self.ignored = 0; last_redraw_time = 0
        try:
            while not self.is_cancelled and time.time() - self.wait_start_time < seconds:
                if self._poll_for_stop_command(): self.is_cancelled = True; break
                if (current_time := time.time()) - last_redraw_time >= 1.0:
                    self._draw_execution_screen(context, 'running'); last_redraw_time = current_time
                time.sleep(0.1); context.process_network_events()
                self._answer_queued_echoes(context)
        finally:
            self.active_wait_index = None; self.wait_start_time = None
        if self.is_cancelled:
            self.step_statuses[i] = "Cancelled"; return False
        self.step_statuses[i] = "Done"
        return True

    def _answer_queued_echoes(self, context):
        """Answers the echo requests (0800) received so far, in the last format used; keeps the rest, in order."""
        if not context.simulator or not self.last_format: return
        kept = []
        while (data := context.simulator.get_received_message()) is not None:
            try:
                answered = self._answered_echo(context, self.last_format.unpack(data), self.last_format)
            except Exception:
                answered = False
            if not answered: kept.append(data)
        context.simulator.requeue(kept)

    def _accepts(self, context, message_format, data: bytes, test) -> bool:
        """Whether a received message is the one the step waits for; an 0800 it does not wait for is answered,
        others are logged and set aside. One that cannot be read is taken, so the step shows why."""
        try:
            message = message_format.unpack(data)
        except Exception:
            return True
        if test(message): return True
        if self._answered_echo(context, message, message_format): return False
        stan = message.elements.get(11)
        logger.warning(f"Ignored a {message.mti} (DE-11 {stan.value if stan else 'none'}) while waiting for step {self.active_wait_index + 1}.")
        self.ignored += 1
        return False

    def _ignored_note(self) -> str:
        return f" ({self.ignored} other message{'s' if self.ignored > 1 else ''} ignored; see pysim.log)" if self.ignored else ""

    def _answered_echo(self, context, message, message_format) -> bool:
        if message.mti != "0800" or not context.simulator: return False
        context.simulator.answer_echo(message, message_format); self.echoes += 1
        return True

    def _discard_received(self, context, message_format):
        """Drops what came in before a request is sent, answering the echo requests (0800) among it."""
        if context.simulator:
            while (data := context.simulator.get_received_message()) is not None:
                try:
                    self._answered_echo(context, message_format.unpack(data), message_format)
                except Exception:
                    pass

    def _format_for(self, context, test_message):
        """The wire format of the test message's template (PySim's ASCII ISO when the template is missing)."""
        template = next((t for t in context.message_template_manager.data if t.name == test_message.template_name), None)
        self.last_format = get_format(template.message_format if template else "ISO")
        return self.last_format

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
                    self.current_run = int(choice) - 1; self.execution_page = 0
                    self.step_statuses = self.run_statuses[self.current_run]; self.step_messages = self.run_messages[self.current_run]
                else: self.error = f"Run must be from 1 to {len(self.run_statuses)}."
                continue
            words = choice.split()
            if words and words[0] in ('v', 'view'):
                self._view_step(context, words[1:]); continue
            if choice == '<' and self.execution_page > 0: self.execution_page -= 1; self.error = ""
            elif choice == '>' and self.execution_page < total_pages - 1: self.execution_page += 1; self.error = ""
            elif choice: self.error = "Invalid command."

    def _view_step(self, context, args):
        """Shows the message of step `args[0]` of the run on screen, paged, until the user goes back."""
        steps = self.active_sequence.steps
        if len(args) != 1 or not args[0].isdigit() or not 1 <= int(args[0]) <= len(steps):
            self.error = f"Enter V and a step number from 1 to {len(steps)}, e.g. V 1."; return
        index = int(args[0]) - 1
        if index not in self.step_messages:
            self.error = f"Step #{index + 1} has no message ({self.step_statuses.get(index, 'Pending')})."; return
        message, expected, test_message, layouts = self.step_messages[index]
        lines = message_lines(message, ui.columns, expected, test_message, layouts)
        arrow = step_arrow(self.execution_role, step_mti(steps[index], context.test_message_manager.data, context.message_template_manager.data))
        run_text = f" (run {self.current_run + 1} of {len(self.run_statuses)})" if len(self.run_statuses) > 1 else ""
        heading = f"Step #{index + 1} of {self.active_sequence.name}{run_text}"
        step_line = paint_arrow(f"  {arrow} {paint(steps[index], 'step')} ({paint_status(self.step_statuses[index])})")
        per_page = max(1, ui.rows - 2 - 3); pages = math.ceil(len(lines) / per_page); page = 0  # under the heading, the step and a blank line
        while True:
            nav = page_nav(page, pages)
            body = [paint_title(heading), step_line, ""] + lines[page * per_page:(page + 1) * per_page]
            choice = self._render_screen(context, None, body, [nav, "[B]ack"], "Step Message", "Enter command: ").lower()
            if choice == 'b': return
            if choice in ('<', 'prev') and page > 0: page -= 1
            elif choice in ('>', 'next') and page < pages - 1: page += 1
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
        if self.headless: return False
        if msvcrt:
            if msvcrt.kbhit():
                input_char = msvcrt.getch().decode('utf-8').lower()
                return input_char == 's'
        else:
            if select.select([sys.stdin], [], [], 0)[0]:
                input_char = sys.stdin.read(1).lower()
                return input_char == 's'
        return False

    def _wait_for_request(self, context, step_index: int, accept) -> bytes | None:
        self.wait_timeout = ui.default_timeout if self.timeout_option == 'default' else self.custom_timeout if self.timeout_option == 'custom' else None
        self.wait_start_time = time.time(); self.active_wait_index = step_index; self.ignored = 0; last_redraw_time = 0
        try:
            while not self.is_cancelled:
                if self._poll_for_stop_command(): self.is_cancelled = True; break
                if (current_time := time.time()) - last_redraw_time >= 1.0:
                    self._draw_execution_screen(context, 'running'); last_redraw_time = current_time
                time.sleep(0.1); context.process_network_events()
                if not context.is_connected(): break
                if context.simulator:
                    while (received_data := context.simulator.get_received_message()) is not None:
                        if accept(received_data): return received_data
                if self.wait_timeout is not None and time.time() - self.wait_start_time >= self.wait_timeout: break
        finally:
            self.active_wait_index = None; self.wait_start_time = None
        return None

    @trace_calls
    def _send_and_wait(self, context, step_index: int, message_bytes: bytes, accept) -> bytes | None:
        context.send_message(message_bytes)
        
        self.wait_timeout = ui.default_timeout if self.timeout_option == 'default' else self.custom_timeout if self.timeout_option == 'custom' else None
        self.wait_start_time = time.time(); self.active_wait_index = step_index; self.ignored = 0; last_redraw_time = 0
        
        try:
            while not self.is_cancelled:
                if self._poll_for_stop_command(): self.is_cancelled = True; break
                if (current_time := time.time()) - last_redraw_time >= 1.0:
                    self._draw_execution_screen(context, 'running'); last_redraw_time = current_time
                time.sleep(0.1); context.process_network_events()
                if not context.is_connected(): break
                if context.simulator:
                    while (received_data := context.simulator.get_received_message()) is not None:
                        if accept(received_data): return received_data
                if self.wait_timeout is not None and time.time() - self.wait_start_time >= self.wait_timeout: break
        finally:
            self.active_wait_index = None; self.wait_start_time = None
        return None

    @trace_calls
    def _draw_execution_screen(self, context, execution_status, action_hint=None, block_for_input=False):
        if self.headless: return None
        steps = self.active_sequence.steps; total_pages = math.ceil(len(steps) / ui.page_size(EXECUTION_STEPS_PER_PAGE)) or 1
        final_action_hint = action_hint
        commands, prompt = [], ""
        run_text = f" (run {self.current_run + 1} of {self.repetitions})" if self.repetitions > 1 else ""
        if self.batch and execution_status in ('running', 'stopping'): run_text += f"  [sequence {self.batch_index + 1} of {len(self.batch)}]"

        if execution_status == 'running':
            title = "Executing Sequence:"; prompt = "Enter command: "; commands = ["[S]top"]
        elif execution_status == 'stopping':
            title = "Executing Sequence:"
            prompt = "Please Wait :"
            final_action_hint = "Stopping execution..."
            commands = ["[S]top"]
        else:
            title = "Execution Finished:" if execution_status == 'finished' else "Execution Stopped:"
            prompt = "Enter command: "; commands = ["[B]ack"]
            commands.insert(0, "[V]iew Step")
            if len(self.run_statuses) > 1: commands.append(f"Run [1-{len(self.run_statuses)}]")
            commands.insert(1, page_nav(self.execution_page, total_pages))
            if not final_action_hint:
                final_action_hint = "View a step's message: V <step>"

        body = [paint_title(title), f"  {self.active_sequence.name}{run_text}", "", "Steps:"]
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
                if delay_seconds(step) is not None: wait_text = "Paused..."
                remaining_time_str = ""
                if self.wait_timeout is not None and self.wait_start_time is not None:
                    if (remaining := self.wait_timeout - (time.time() - self.wait_start_time)) >= 0:
                        remaining_time_str = f" {math.ceil(remaining)}s"
                ignored_text = f", {self.ignored} other message{'s' if self.ignored > 1 else ''} ignored" if self.ignored else ""
                ignored_text += f", {self.echoes} echo{'es' if self.echoes > 1 else ''} answered" if self.echoes else ""
                body.append(f"   └─({paint(wait_text + remaining_time_str + ignored_text, 'cyan')})")
                
        return self._render_screen(context, None, body, commands, "Execution", prompt, action_hint=final_action_hint, block_for_input=block_for_input)