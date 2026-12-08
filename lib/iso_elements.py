# file: lib/iso_elements.py

import inspect
import logging
from abc import ABC, abstractmethod
from .definitions import ISO
from . import validators
from .log import trace_calls
from .exceptions import MessageGenerationError

logger = logging.getLogger(__name__)

# A mapping from ISO data type codes to their validation function and a user-friendly name.
# This makes the validation logic clean and easy to extend.
# Format: { 'type_code': (validator_function, description) }
CONTENT_VALIDATOR_MAP = {
    'n':   (validators.is_numeric, "numeric"),
    'b':   (validators.is_hexadecimal, "hexadecimal for binary field"),
    'a':   (validators.is_alpha_with_blanks, "alphabetic (with blanks)"),
    'an':  (validators.is_alpha_numeric, "alphanumeric"),
    'ans': (validators.is_printable_ans, "alphanumeric and special"),
    'z':   (validators.is_track2_data, "Track 2"),
    'x+n': (validators.is_credit_debit_amount, "credit/debit amount (e.g. C123)"),
    'a/n': (validators.is_alpha_or_numeric, "all alphabetic or all numeric"),
    # Add more mappings here as you implement more validators for types like 's', 'as', 'ns'
}

class Element(ABC):
    @abstractmethod
    @trace_calls
    def get_value(self) -> str: pass

class ElementFactory(ABC):
    @abstractmethod
    @trace_calls
    def get_element(self, *args, **kwargs) -> Element: pass

class ISOElementFactory(ElementFactory):
    """Builds elements with one network's definitions (ISO's by default)."""
    def __init__(self, definitions=None):
        self.definitions = definitions or ISO

    @trace_calls
    def get_element(self, number: int, value: str, name: str = None) -> Element:
        return ISODataElement(number, value, name, self.definitions)

class ISODataElement(Element):
    @trace_calls
    def __init__(self, number: int, value: str, name: str = None, definitions=None):
        if not (1 <= number <= 128):
            raise MessageGenerationError("Element number is invalid.", f"Element number '{number}' is not valid.")
        
        self.number = number; self.value = value
        self.definitions = definitions or ISO

        try:
            definition = self.definitions.iso_data_element_definitions[number]
            self.default_name, self.data_type, self.length_type, self.length = definition
        except KeyError:
            raise MessageGenerationError(f"No definition found for element.", f"No definition found for ISO data element {number}.", de_num=number)
            
        self.name = name if name else self.default_name
        self._validate()

    @trace_calls
    def _validate(self):
        self._validate_content_type()
        self._validate_length()
        self._run_custom_validators()

    @trace_calls
    def _validate_content_type(self):
        # Check if a specific validator is defined for this element's data type
        if self.data_type in CONTENT_VALIDATOR_MAP:
            validator_func, type_description = CONTENT_VALIDATOR_MAP[self.data_type]
            
            # Run the validator
            if not validator_func(self.value):
                short = f"Element requires {type_description} content."
                full = f"DE-{self.number} ({self.name}) requires {type_description} content, but got '{self.value}'"
                raise MessageGenerationError(short, full, self.number, self.name)
        
        # Note: Types not in the map ('p') are currently not validated for content,
        # which is safer than having incorrect validation. You can add them to the map
        # as you build out their specific validators.

    @trace_calls
    def _validate_length(self):
        length = self.length // 4 if self.data_type == "b" and self.length_type == "fixed" else self.length  # bits, as hex digits
        if self.length_type == "fixed" and len(self.value) != length:
            short = "Element has an invalid length."
            full = f"DE-{self.number} ({self.name}) requires fixed length {length}, but got length {len(self.value)} for value '{self.value}'"
            raise MessageGenerationError(short, full, self.number, self.name)
        if self.length_type != "fixed" and len(self.value) > self.length:
            short = "Element value is too long."
            full = f"DE-{self.number} ({self.name}) has max length {self.length}, but got length {len(self.value)} for value '{self.value}'"
            raise MessageGenerationError(short, full, self.number, self.name)

    @trace_calls
    def _run_custom_validators(self):
        """Runs the custom validation functions the network's definitions list for this DE."""
        if self.number in self.definitions.iso_data_element_validations:
            validator_names = self.definitions.iso_data_element_validations[self.number]
            if not validator_names:
                return
            
            for name in validator_names:
                validator_func = getattr(validators, name, None)
                if not validator_func:
                    logger.warning(f"Validator function '{name}' not found for DE-{self.number}.")
                    continue
                try:
                    if "definitions" in inspect.signature(validator_func).parameters:
                        validator_func(self.value, definitions=self.definitions)  # checks codes against the network's tables
                    else:
                        validator_func(self.value)
                except ValueError as e:
                    short_message = str(e)
                    full_detail = f"DE-{self.number} ({self.name}): Validation failed - {short_message} (Value: '{self.value}')"
                    raise MessageGenerationError( short_message, full_detail, self.number, self.name)
                
    @trace_calls
    def get_value(self) -> str:
        if self.length_type == "fixed":
            if self.data_type == 'n': return self.value.zfill(self.length)
            return self.value.ljust(self.length, ' ')
        else:
            if self.length_type in ('llvar', '..'): indicator_size = 2
            elif self.length_type in ('lllvar', '...'): indicator_size = 3
            else: raise ValueError(f"Unsupported LVAR type: {self.length_type} for DE-{self.number}")
            len_indicator = str(len(self.value)).zfill(indicator_size)
            return len_indicator + self.value

    @trace_calls
    def __str__(self):
        return f"DE-{self.number} ({self.name}): '{self.value}'"