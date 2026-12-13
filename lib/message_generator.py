import logging
import random
from datetime import datetime, timezone

from core.models import TestMessage, TestCaseValue, TestCaseValueType, SubfieldLayout
from .definitions import ISO, get_definitions
from . import emv
from .crypto import calculate_pin_block_format_0
from . import subfields
from .iso_elements import ISOElementFactory
from .iso_message import ISOMessage
from .log import trace_calls
from .exceptions import MessageGenerationError

logger = logging.getLogger(__name__)

class MessageGenerator:
    @trace_calls
    def __init__(self, previous_request: ISOMessage = None, previous_response: ISOMessage = None,
                 subfield_layouts: dict[int, SubfieldLayout] = None, card=None, definitions=None, zpk_for=None):
        self.definitions = definitions or ISO  # the network's definitions; ISO's by default
        self.element_factory = ISOElementFactory(self.definitions)
        self.previous_request_elements = previous_request.elements if previous_request else {}
        self.previous_response_elements = previous_response.elements if previous_response else {}
        self.subfield_layouts = subfield_layouts or {}
        self.card = card
        self.zpk_for = zpk_for or (lambda pan: None)  # the ZPK of a PAN's bank, for DE-52

    @staticmethod
    def _find_template(context, test_message: TestMessage):
        template = next((t for t in context.message_template_manager.data if t.name == test_message.template_name), None)
        if not template:
            raise MessageGenerationError("Template not found",
                                         f"Template '{test_message.template_name}' used by test message '{test_message.name}' was not found.")
        return template

    @classmethod
    def generate_request(cls, context, test_message: TestMessage) -> ISOMessage:
        """Builds an outgoing request for a test message, using the next STAN."""
        template = cls._find_template(context, test_message)
        definitions = get_definitions(template.message_format)
        layouts = subfields.layouts_for_test_message(test_message, definitions)
        card = cls._find_card(context, test_message)
        message = cls(subfield_layouts=layouts, card=card, definitions=definitions, zpk_for=cls._zpk_finder(context)).generate(test_message, context.get_next_stan(), template.mti)
        if 55 in message.elements and card:  # the chip counts every cryptogram it generates
            card.emv_data.atc = emv.next_atc(card.emv_data.atc)
            context.card_manager.save()
        return message

    @classmethod
    def generate_response(cls, context, test_message: TestMessage, request_msg: ISOMessage) -> ISOMessage:
        """Builds a response to a received request; COPY values come from that request."""
        stan_element = request_msg.elements.get(11)
        stan = stan_element.value if stan_element else context.get_next_stan()
        return cls.generate_expected(context, test_message, stan, request_msg)

    @classmethod
    def generate_expected(cls, context, test_message: TestMessage, stan: str, previous_request: ISOMessage = None) -> ISOMessage:
        """Builds the message a test message describes with a given STAN, without using up a new STAN."""
        template = cls._find_template(context, test_message)
        definitions = get_definitions(template.message_format)
        layouts = subfields.layouts_for_test_message(test_message, definitions)
        card = cls._find_card(context, test_message)
        return cls(previous_request=previous_request, subfield_layouts=layouts, card=card,
                   definitions=definitions, zpk_for=cls._zpk_finder(context)).generate(test_message, stan, template.mti)

    @staticmethod
    def _zpk_finder(context):
        return lambda pan: zpk_for_pan(pan, getattr(getattr(context, "prefix_manager", None), "data", []),
                                       getattr(getattr(context, "key_manager", None), "data", []))

    @staticmethod
    def _find_card(context, test_message: TestMessage):
        if not test_message.card_name: return None
        return next((c for c in context.card_manager.data if c.name == test_message.card_name), None)

    @trace_calls
    def generate(self, step: TestMessage, stan: str, template_mti: str) -> ISOMessage:
        logger.debug(f"Generating message for MTI {template_mti} from step using template '{step.template_name}'")
        iso_message = ISOMessage(mti=template_mti, definitions=self.definitions)

        for de_num, tcv in step.element_values.items():
            if de_num in (52, 55) and tcv.value_type == TestCaseValueType.CALCULATED: continue  # built from the other elements, last
            final_value_str = self._resolve_value(de_num, tcv, stan)
            iso_element = self.element_factory.get_element(number=de_num, value=final_value_str)
            iso_message.add_data_element(iso_element)

        tcv = step.element_values.get(52)
        if tcv and tcv.value_type == TestCaseValueType.CALCULATED:
            iso_message.add_data_element(self.element_factory.get_element(number=52, value=self._pin_block(iso_message)))
        tcv = step.element_values.get(55)
        if tcv and tcv.value_type == TestCaseValueType.CALCULATED and (emv_data := self._emv_data(iso_message)):
            iso_message.add_data_element(self.element_factory.get_element(number=55, value=emv_data))
        return iso_message

    def _pin_block(self, iso_message: ISOMessage) -> str:
        """DE-52: the card's PIN in an ISO format 0 PIN block, encrypted under the ZPK of the bank whose BIN the PAN has."""
        if not self.card or not self.card.pin:
            raise MessageGenerationError("No PIN for DE-52", "DE-52 is CALCULATED, but the test message has no card with a PIN.", 52)
        pan = iso_message.elements[2].value if 2 in iso_message.elements else self.card.pan
        zpk = self.zpk_for(pan)
        if not zpk:
            raise MessageGenerationError("No ZPK for DE-52", f"DE-52: no ZPK for PAN {pan[:6]}...: add its BIN to a prefix (FIID), "
                                                             "and a ZPK for that FIID in Keys.", 52)
        try:
            return calculate_pin_block_format_0(self.card.pin, pan, zpk)
        except ValueError as e:
            raise MessageGenerationError("PIN block failed for DE-52", f"DE-52: {e}", 52)

    def _emv_data(self, iso_message: ISOMessage) -> str | None:
        """DE-55 with an ARQC for chip transactions; None (DE-55 left out) when DE-22 is not a chip entry mode."""
        value = lambda de, default="": iso_message.elements[de].value if de in iso_message.elements else default
        entry_mode = value(22)
        if not emv.is_chip_entry(entry_mode):
            logger.info(f"DE-55 left out: entry mode '{entry_mode}' is not chip (05 or 07).")
            return None
        if not self.card:
            raise MessageGenerationError("No card for DE-55", "DE-55 is CALCULATED, but the test message has no card to calculate the EMV data with.", 55)
        try:
            return emv.build_de55(self.card, value(4, "0"), value(49, emv.DEFAULT_CURRENCY), value(19, emv.DEFAULT_COUNTRY), value(3, "00"))
        except ValueError as e:
            raise MessageGenerationError("EMV data failed for DE-55", f"DE-55: {e}", 55)

    @trace_calls
    def _resolve_value(self, de_num: int, tcv: TestCaseValue, stan: str) -> str:
        value_type = tcv.value_type

        if value_type in (TestCaseValueType.FIXED, TestCaseValueType.FROM_CARD, TestCaseValueType.ZEROS,
                          TestCaseValueType.BLANKS, TestCaseValueType.SEQUENCE):  # fills keep the value made when chosen
            return tcv.value
        
        elif value_type == TestCaseValueType.CALCULATED:
            return self._get_calculated_value(de_num, stan)
        
        elif value_type == TestCaseValueType.COPY:
            prev_element = self.previous_request_elements.get(de_num)
            if not prev_element:
                short = f"COPY failed for DE-{de_num}"
                full = f"COPY failed: The test message requires copying DE-{de_num} from the previous request, but that element was not found in the received message."
                raise MessageGenerationError(short, full)
            return prev_element.value

        elif value_type == TestCaseValueType.INCREMENT:
            prev_element = self.previous_request_elements.get(de_num)
            if not prev_element:
                short = f"INCREMENT failed for DE-{de_num}"
                full = f"INCREMENT failed: The test message requires incrementing DE-{de_num} from the previous request, but that element was not found."
                raise MessageGenerationError(short, full)
            try:
                new_val_int = int(prev_element.value) + 1
                return str(new_val_int).zfill(len(prev_element.value))
            except ValueError:
                short = f"INCREMENT failed for DE-{de_num}"
                full = f"INCREMENT failed: The previous value '{prev_element.value}' for DE-{de_num} is not a valid number and cannot be incremented."
                raise MessageGenerationError(short, full)
        
        elif value_type == TestCaseValueType.RANDOM:
            try:
                de_def = self.definitions.iso_data_element_definitions[de_num]
                length = de_def[3]
                return str(random.randint(0, (10**length) - 1)).zfill(length)
            except (ValueError, TypeError, KeyError):
                short = f"RANDOM failed for DE-{de_num}"
                full = f"RANDOM failed: Could not generate a random value for DE-{de_num}. Check if it has a valid definition with a fixed length in the network's definitions."
                raise MessageGenerationError(short, full)

        elif value_type == TestCaseValueType.SUBFIELDS:
            layout = self.subfield_layouts.get(de_num)
            if not layout:
                short = f"No subfield layout for DE-{de_num}"
                full = f"DE-{de_num} is configured with SUBFIELDS, but no subfield layout was chosen for it."
                raise MessageGenerationError(short, full, de_num)
            return subfields.encode(layout, self._subfield_values(de_num, layout, tcv), de_num)

        short = f"Unsupported value type for DE-{de_num}"
        full = f"Value generation for type '{value_type.name}' on DE-{de_num} is not implemented in the MessageGenerator."
        raise MessageGenerationError(short, full)

    def _subfield_values(self, de_num: int, layout, tcv: TestCaseValue) -> dict[str, str]:
        """The subfield values to send: COPY ones from the same subfield of the request, RANDOM ones made now."""
        values = {}
        for sf_id, value in tcv.subfields.items():
            kind = tcv.subfield_types.get(sf_id, "FIXED")
            if kind == "COPY":
                prev_element = self.previous_request_elements.get(de_num)
                copied = subfields.decode(layout, prev_element.value, de_num).get(sf_id) if prev_element else None
                if copied is None:
                    raise MessageGenerationError(f"COPY failed for DE-{de_num} subfield {sf_id}",
                                                 f"COPY failed: subfield {sf_id} of DE-{de_num} is copied from the request, but the request has no such subfield.", de_num)
                values[sf_id] = copied
            elif kind == "RANDOM":
                length = layout.get_subfield(sf_id).length
                values[sf_id] = str(random.randint(0, 10 ** length - 1)).zfill(length)
            else:
                values[sf_id] = value
        return values

    @trace_calls
    def _get_calculated_value(self, de_num: int, stan: str) -> str:
        if de_num == 7:
            return datetime.now(timezone.utc).strftime('%m%d%H%M%S')
        if de_num == 11:
            return stan
        if de_num == 12:
            return datetime.now().strftime('%H%M%S')
        if de_num == 13:
            return datetime.now().strftime('%m%d')
        
        short = f"Unsupported calculation for DE-{de_num}"
        full = f"Dynamic calculation for DE-{de_num} is not implemented in _get_calculated_value."
        raise MessageGenerationError(short, full)

def zpk_for_pan(pan: str, prefixes: list, keys: list) -> str | None:
    """The ZPK for a PAN: the FIID of the longest BIN the PAN starts with, then that FIID's latest ZPK."""
    matches = [(len(b.digits), p.fiid) for p in prefixes for b in p.bins if pan.startswith(b.digits)]
    if not matches:
        return None
    fiid = max(matches)[1]
    zpks = next((k.zpks for k in keys if k.fiid == fiid), [])
    return zpks[-1].digits if zpks else None
