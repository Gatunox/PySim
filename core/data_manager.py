import json
import logging
from pathlib import Path
from lib.jsonfile import write_json, set_aside
from typing import List, Type, TypeVar
from .models import Bank, ConnectionValue, Prefix, Keys, Card, MessageTemplate, TestSequence, TestMessage, SubfieldLayout

_DATA_DIR = Path(__file__).parent.parent / 'data'

logger = logging.getLogger(__name__)

# A Generic Type Variable for our BaseManager
T = TypeVar('T')

_save_errors: List[str] = []  # saves that failed, for the next screen to show


def take_save_error() -> str:
    """The oldest save that failed and was not shown yet, or ''."""
    return _save_errors.pop(0) if _save_errors else ""


class BaseManager:
    """A generic base class for loading/saving lists of dataclass objects from JSON."""
    def __init__(self, file_path: str, model_class: Type[T]):
        self.file_path = file_path
        self.model_class = model_class
        self.data: List[T] = []
        self.set_aside_to = None  # where an unreadable file was moved, for the user to see

    def load(self):
        logger.debug(f"Loading data from {self.file_path}")
        try:
            with open(self.file_path, 'r') as file:
                json_data = json.load(file)
                # Use the from_dict method on the specific model class
                self.data = [self.model_class.from_dict(item) for item in json_data]
        except FileNotFoundError:
            logger.warning(f"{self.file_path} not found. Starting fresh.")
            self.data = []
        except (json.JSONDecodeError, TypeError, ValueError, KeyError, AttributeError) as e:
            # Not JSON, or not the shape expected (a list of items): kept apart, so the next save
            # does not write the empty list over the user's data.
            self.set_aside_to = set_aside(self.file_path)
            logger.error(f"Could not read {self.file_path}: {e}. Kept as {self.set_aside_to}; starting fresh.")
            self.data = []

    def save(self):
        logger.debug(f"Saving data to {self.file_path}")
        try:
            write_json(self.file_path, [item.to_dict() for item in self.data], indent=4)
        except Exception as e:
            logger.error(f"Failed to save {self.file_path}: {e}")
            _save_errors.append(f"{Path(self.file_path).name} NOT saved: {getattr(e, 'strerror', None) or e}")

    def add_or_update(self, item_to_add, key_attr: str):
        """Adds a new item or updates an existing one based on a unique key attribute."""
        item_key = getattr(item_to_add, key_attr)
        for i, existing_item in enumerate(self.data):
            if getattr(existing_item, key_attr) == item_key:
                self.data[i] = item_to_add
                logger.debug(f"Updated item with {key_attr}={item_key} in {self.__class__.__name__}")
                return
        self.data.append(item_to_add)
        logger.debug(f"Added new item with {key_attr}={item_key} in {self.__class__.__name__}")

    def delete_item(self, key_value, key_attr: str):
        """Deletes an item from the list based on a unique key attribute."""
        original_len = len(self.data)
        self.data = [item for item in self.data if getattr(item, key_attr) != key_value]
        if len(self.data) < original_len:
            logger.debug(f"Deleted item with {key_attr}={key_value} from {self.__class__.__name__}")
            self.save()

# --- Specific Managers ---

class BankManager(BaseManager):
    def __init__(self, file_path: str = None):
        super().__init__(file_path or str(_DATA_DIR / 'banks.json'), Bank)

class CardManager(BaseManager):
    def __init__(self, file_path: str = None):
        super().__init__(file_path or str(_DATA_DIR / 'cards.json'), Card)

class ConnectionManager(BaseManager):
    def __init__(self, file_path: str = None):
        super().__init__(file_path or str(_DATA_DIR / 'connections.json'), ConnectionValue)

class PrefixManager(BaseManager):
    def __init__(self, file_path: str = None):
        super().__init__(file_path or str(_DATA_DIR / 'prefixes.json'), Prefix)

class KeyManager(BaseManager):
    def __init__(self, file_path: str = None):
        super().__init__(file_path or str(_DATA_DIR / 'keys.json'), Keys)

class MessageTemplateManager(BaseManager):
    def __init__(self, file_path: str = None):
        super().__init__(file_path or str(_DATA_DIR / 'message_templates.json'), MessageTemplate)

class TestSequenceManager(BaseManager):
    def __init__(self, file_path: str = None):
        super().__init__(file_path or str(_DATA_DIR / 'test_sequences.json'), TestSequence)

class TestMessageManager(BaseManager):
    def __init__(self, file_path: str = None):
        super().__init__(file_path or str(_DATA_DIR / 'test_messages.json'), TestMessage)

class SubfieldLayoutManager(BaseManager):
    def __init__(self, file_path: str = None):
        super().__init__(file_path or str(_DATA_DIR / 'subfield_layouts.json'), SubfieldLayout)
