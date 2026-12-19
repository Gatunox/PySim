import logging
import queue
import json
import textwrap
import os

from cli.ui import ui, PATH_LINES
from pathlib import Path
from typing import Type
from datetime import date, datetime
from .data_manager import (
    BaseManager, BankManager, ConnectionManager, KeyManager, PrefixManager,
    CardManager, MessageTemplateManager, TestSequenceManager, TestMessageManager, SubfieldLayoutManager
)
from .models import ConnectionValue
from .network import IsoSimulator
from lib.jsonfile import write_json
from lib.definitions import use_layouts
from lib.references import rename_references, layout_users, rename_layout_references
from cli.State import State

from cli.bank_settings_menu_state import BankSettingsMenuState
from cli.bin_settings_menu_state import BINSettingsMenuState
from cli.card_settings_menu_state import CardSettingsMenuState
from cli.create_card_state import CreateCardState
from cli.create_message_template_state import CreateMessageTemplateState
from cli.configure_connection_menu_state import ConfigureConnectionMenuState
from cli.configure_menu_state import ConfigureMenuState
from cli.configure_template_message_menu_state import ConfigureTemplateMessageMenuState
from cli.configure_test_message_menu_state import ConfigureTestMessageMenuState
from cli.configure_sequence_menu_state import ConfigureSequenceMenuState
from cli.connection_menu_state import ConnectionMenuState
from cli.create_bank_menu_state import CreateBankMenuState
from cli.create_connection_menu_state import CreateConnectionMenuState
from cli.create_key_menu_state import CreateKeyMenuState
from cli.create_prefix_menu_state import CreatePrefixMenuState
from cli.create_subfield_layout_state import CreateSubfieldLayoutState
from cli.subfield_layout_settings_menu_state import SubfieldLayoutSettingsMenuState
from cli.create_sequence_menu_state import CreateSequenceMenuState
from cli.create_test_message_state import CreateTestMessageState
from cli.execute_menu_state import ExecuteMenuState
from cli.key_settings_menu_state import KeySettingsMenuState
from cli.main_menu_state import MainMenuState
from cli.select_connection_menu_state import SelectConnectionMenuState
from cli.settings_menu_state import SettingsMenuState

logger = logging.getLogger(__name__)

class Context:
    def __init__(self):
        self._state_cache = {}
        self.previous_state: list[State] = []
        self.path: list[str] = []
        self.current_state: State | None = None
        self.error_message: str = ""
        self.notice: str = ""  # a notice for the next screen drawn: something done ('Bank saved.') or an error
        self.simulator: IsoSimulator | None = None
        self.event_queue = queue.Queue()
        self.is_connected_flag: bool = False
        self.connection_info: str = ""
        self.shared_data = {}
        self.stan_file_path = str(Path(__file__).parent.parent / 'data' / 'stan.json')
        self.stan_counter = 0
        self.last_stan_date = date.today()
        self._load_stan()
        self.bank_manager = BankManager()
        self.connection_manager = ConnectionManager()
        self.key_manager = KeyManager()
        self.prefix_manager = PrefixManager()
        self.card_manager = CardManager()
        self.message_template_manager = MessageTemplateManager()
        self.test_sequence_manager = TestSequenceManager()
        self.test_message_manager = TestMessageManager()
        self.subfield_layout_manager = SubfieldLayoutManager()
        use_layouts(lambda: self.subfield_layout_manager.data)  # the layouts test messages can pick
        self.editing_manager: BaseManager | None = None
        self.editing_item_index: int | None = None
        self.active_work_in_progress: object | None = None
        self.returned_data: object | None = None
        self.is_deleting: bool = False
        
        self._state_map = {
            'BankSettingsMenuState': BankSettingsMenuState,
            'BINSettingsMenuState': BINSettingsMenuState,
            'CardSettingsMenuState': CardSettingsMenuState,
            'CreateCardState': CreateCardState,
            'CreateMessageTemplateState': CreateMessageTemplateState,
            'ConfigureConnectionMenuState': ConfigureConnectionMenuState,
            'ConfigureMenuState': ConfigureMenuState,
            'ConfigureSequenceMenuState': ConfigureSequenceMenuState,
            'ConfigureTemplateMessageMenuState': ConfigureTemplateMessageMenuState,
            'ConfigureTestMessageMenuState': ConfigureTestMessageMenuState,
            'ConnectionMenuState': ConnectionMenuState,
            'CreateBankMenuState': CreateBankMenuState,
            'CreateClientConnectionMenuState': CreateConnectionMenuState,
            'CreateKeyMenuState': CreateKeyMenuState,
            'CreatePrefixMenuState': CreatePrefixMenuState,
            'CreateSubfieldLayoutState': CreateSubfieldLayoutState,
            'SubfieldLayoutSettingsMenuState': SubfieldLayoutSettingsMenuState,
            'CreateSequenceMenuState': CreateSequenceMenuState,
            'CreateTestMessageState': CreateTestMessageState,
            'ExecuteMenuState': ExecuteMenuState,
            'KeySettingsMenuState': KeySettingsMenuState,
            'MainMenuState': MainMenuState,
            'SelectConnectionMenuState': SelectConnectionMenuState,
            'SettingsMenuState': SettingsMenuState,
        }

        self.load_all_data()
        self.current_state = self.get_state('MainMenuState')

    def _load_stan(self):
        if not os.path.exists(self.stan_file_path):
            logger.info("stan.json not found. Initializing with default values.")
            self._save_stan()
            return
        try:
            with open(self.stan_file_path, 'r') as f:
                data = json.load(f)
                self.stan_counter = int(data.get('stan_counter', 0))
                date_str = data.get('last_stan_date', date.today().isoformat())
                self.last_stan_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        except (json.JSONDecodeError, ValueError) as e:
            logger.warning(f"Error loading STAN from file: {e}. Resetting to defaults.")
            self.stan_counter = 0
            self.last_stan_date = date.today()

    def _save_stan(self):
        data = {
            'stan_counter': self.stan_counter,
            'last_stan_date': self.last_stan_date.isoformat()
        }
        os.makedirs(os.path.dirname(self.stan_file_path), exist_ok=True)
        write_json(self.stan_file_path, data, indent=4)

    def peek_next_stan(self) -> str:
        """The STAN the next message will carry (without using it)."""
        counter = 0 if date.today() > self.last_stan_date else self.stan_counter
        return f"{(counter + 1) % 1000000:06d}"

    def set_next_stan(self, stan: int):
        """Makes `stan` the STAN of the next message (for today: the counter starts over each day)."""
        self.stan_counter = (stan - 1) % 1000000
        self.last_stan_date = date.today()
        self._save_stan()

    def get_next_stan(self) -> str:
        today = date.today()
        if today > self.last_stan_date:
            self.stan_counter = 0
            self.last_stan_date = today
        self.stan_counter = (self.stan_counter + 1) % 1000000
        self._save_stan()
        return f"{self.stan_counter:06d}"

    def get_state(self, state_name: str, **kwargs) -> State:
        state_class: Type[State] = self._state_map.get(state_name)
        if not state_class:
            raise ValueError(f"Unknown state: {state_name}")
        if state_name in self._state_cache:
            state_instance = self._state_cache[state_name]
            state_instance.__init__(**kwargs)
        else:
            state_instance = state_class(**kwargs)
            self._state_cache[state_name] = state_instance
        return state_instance

    def run(self):
        try:
            while self.current_state:
                self.process_network_events()
                next_state = self.current_state.handle_input(self)
                self.current_state = next_state
        except Exception as e:
            logger.critical("A fatal error occurred in the main loop: %s", e, exc_info=True)
            raise  # for pysim.py to show it and end with an error code
        finally:
            self.disconnect()

    def connect(self, connection: ConnectionValue):
        if self.simulator and self.simulator.is_alive():
            self.disconnect()
        logger.info(f"Context: Initializing connection '{connection.name}' as type '{connection.connection_type}'")
        self.simulator = IsoSimulator(connection, self.event_queue)
        self.simulator.start()

    def disconnect(self):
        if self.simulator and self.simulator.is_alive():
            logger.info("Context: Sending stop signal to network thread.")
            self.simulator.stop()
            self.simulator.join(timeout=2.0)
        self.simulator = None
        self.is_connected_flag = False
        self.connection_info = ""
        self.clear_error()
        logger.info("Context: Disconnect complete.")

    def process_network_events(self):
        """Applies every network event waiting in the queue (connected, listening, disconnected, errors)."""
        while True:
            try:
                event, payload = self.event_queue.get_nowait()
                logger.debug(f"Context received event: {event} with payload: {payload}")
                if event == 'listening':
                    self.is_connected_flag = False
                    self.connection_info = f"Listening on {payload}"
                    self.clear_error()
                elif event == 'connected':
                    self.is_connected_flag = True
                    if self.simulator and self.simulator.connection.connection_type == 'server':
                        self.connection_info = f"Accepted client {payload}"
                    else:
                        self.connection_info = f"Connected to {payload}"
                    self.clear_error()
                elif event == 'disconnected':
                    if self.simulator and self.simulator.connection.connection_type == 'server':
                        self.is_connected_flag = False
                        self.connection_info = f"Listening on {self.simulator.connection.ip}:{self.simulator.connection.port}"
                    else:
                        self.disconnect()
                elif event == 'connection_error':
                    if self.simulator: self.simulator.stop()  # its thread ends and frees the socket
                    self.is_connected_flag = False
                    self.error_message = payload
                    self.simulator = None
            except queue.Empty:
                return

    def get_connection_status(self) -> str:
        if self.error_message:
            return self.error_message
        if self.simulator:
            if self.is_connected_flag:
                return self.connection_info
            else:
                return self.connection_info or "Initializing..."
        return "Disconnected"

    def send_message(self, message: bytes):
        if self.simulator and self.simulator.is_alive():
            self.simulator.queue_message_for_sending(message)
        else:
            logger.error("Cannot send message: Not connected.")
            self.error_message = "Not connected."

    def _save_item(self, manager: BaseManager, item_to_save: object, key_attr: str) -> str:
        """Saves the item; when it was renamed, what uses it follows the new name. Returns a note of what was updated."""
        note = ""
        if self.editing_manager and self.editing_item_index is not None:
            original_item = self.editing_manager.data[self.editing_item_index]
            old, new = getattr(original_item, key_attr), getattr(item_to_save, key_attr)
            if old != new:
                self.editing_manager.delete_item(old, key_attr)
                note = self._rename_references(manager, old, new)
        manager.add_or_update(item_to_save, key_attr)
        manager.save()
        self.discard_active_work()
        return note

    def _rename_references(self, manager: BaseManager, old: str, new: str) -> str:
        """Renames `old` to `new` where test messages name a template or card, or sequences name a test message."""
        if manager is self.message_template_manager: users, attr, what = self.test_message_manager, "template_name", "test message"
        elif manager is self.card_manager: users, attr, what = self.test_message_manager, "card_name", "test message"
        elif manager is self.test_message_manager: users, attr, what = self.test_sequence_manager, "steps", "sequence"
        else: return ""
        changed = rename_references(attr, old, new, users.data)
        if not changed: return ""
        users.save()
        return f" {changed} {what}{'' if changed == 1 else 's'} updated."

    def save_active_bank(self):
        if self.active_work_in_progress:
            self._save_item(self.bank_manager, self.active_work_in_progress, 'name')

    def save_active_card(self) -> str:
        if self.active_work_in_progress:
            return self._save_item(self.card_manager, self.active_work_in_progress, 'name')

    def save_active_connection(self):
        if self.active_work_in_progress:
            self._save_item(self.connection_manager, self.active_work_in_progress, 'name')

    def save_active_prefix(self):
        if self.active_work_in_progress:
            self._save_item(self.prefix_manager, self.active_work_in_progress, 'fiid')

    def save_active_template(self) -> str:
        if self.active_work_in_progress:
            return self._save_item(self.message_template_manager, self.active_work_in_progress, 'name')

    def save_active_sequence(self):
        if self.active_work_in_progress:
            self._save_item(self.test_sequence_manager, self.active_work_in_progress, 'name')

    def save_active_test_message(self) -> str:
        if self.active_work_in_progress:
            return self._save_item(self.test_message_manager, self.active_work_in_progress, 'name')

    def save_active_subfield_layout(self) -> str:
        """Saves the layout; renamed, the test messages that use it follow the new name."""
        if not self.active_work_in_progress:
            return ""
        new, note = self.active_work_in_progress, ""
        old = self.editing_manager.data[self.editing_item_index] if self.editing_manager and self.editing_item_index is not None else None
        if old and old.key != new.key:
            users = layout_users(old, self.test_message_manager.data, self.message_template_manager.data)
            if users and (old.network, old.de) == (new.network, new.de):
                rename_layout_references(old, new.name, self.test_message_manager.data, self.message_template_manager.data)
                self.test_message_manager.save()
                note = f" {len(users)} test message{'' if len(users) == 1 else 's'} updated."
            elif users:
                note = f" {len(users)} test message{'' if len(users) == 1 else 's'} still use{'s' if len(users) == 1 else ''} it on {old.network} DE-{old.de}."
        return self._save_item(self.subfield_layout_manager, new, 'key') + note

    def delete_active_test_message(self):
        if self.active_work_in_progress:
            self.test_message_manager.delete_item(self.active_work_in_progress.name, 'name')
            self.discard_active_work()

    def discard_active_work(self):
        self.editing_manager = None
        self.editing_item_index = None
        self.active_work_in_progress = None
        self.returned_data = None
        self.is_deleting = False

    def load_all_data(self):
        self.bank_manager.load()
        self.connection_manager.load()
        self.key_manager.load()
        self.prefix_manager.load()
        self.message_template_manager.load()
        self.test_sequence_manager.load()
        self.card_manager.load()
        self.test_message_manager.load()
        self.subfield_layout_manager.load()
        managers = [self.bank_manager, self.connection_manager, self.key_manager, self.prefix_manager, self.message_template_manager,
                    self.test_sequence_manager, self.card_manager, self.test_message_manager, self.subfield_layout_manager]
        self.startup_notices = [f"{Path(m.file_path).name} could not be read; kept as {Path(m.set_aside_to).name}"
                                for m in managers if m.set_aside_to]

    def is_connected(self) -> bool: return self.is_connected_flag
    def clear_error(self): self.error_message = ""
    def add_previous_state(self, state: State):
        if not self.previous_state or self.previous_state[-1] != state:
            self.previous_state.append(state)

    def back_to_previous_state(self) -> State:
        if len(self.previous_state) > 1:
            self.previous_state.pop()
            self.pop_breadcrumbs_menu()
        return self.previous_state[-1] if self.previous_state else self.get_state('MainMenuState')

    def add_breadcrumbs_menu(self, label: str):
        if not self.path or self.path[-1] != label:
            self.path.append(label)
        self._fit_breadcrumbs()

    def get_breadcrumbs_menu(self) -> str: return "\n".join(self._breadcrumb_lines())

    def pop_breadcrumbs_menu(self):
        if self.path: self.path.pop()
        self._fit_breadcrumbs()

    def _breadcrumb_lines(self) -> list[str]:
        """The path, going on to the next lines when it does not fit in the screen's width; at least PATH_LINES
        lines, the ones it does not use left blank, so screens keep their layout."""
        lines = textwrap.wrap(" ".join(f"> {label}" for label in self.path[1:]) or ">", ui.columns, break_on_hyphens=False)  # the root (PySim) shows as >
        return lines + [""] * (PATH_LINES - len(lines))

    def _fit_breadcrumbs(self):
        # every line the path takes beyond the first comes out of the screen's content, so the screen keeps its height
        ui.header_extra_lines = len(self._breadcrumb_lines()) - 1