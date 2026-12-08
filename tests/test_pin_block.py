import unittest
from types import SimpleNamespace

from core.models import BINValue, Card, Keys, MessageTemplate, Prefix, TestCaseValue, TestMessage, ZPKValue
from core.types import CardType, TestCaseValueType as V
from lib.crypto import calculate_pin_block_format_0
from lib.exceptions import MessageGenerationError
from lib.message_generator import MessageGenerator, zpk_for_pan

PAN = "4566123478940001"
OLD_ZPK, ZPK, OTHER_ZPK = "0123456789ABCDEFFEDCBA9876543210", "11111111111111112222222222222222", "33333333333333334444444444444444"
PREFIXES = [Prefix(fiid="0011", bins=[BINValue("456612")]), Prefix(fiid="0012", bins=[BINValue("45661234")])]
KEYS = [Keys(fiid="0011", zpks=[ZPKValue(OTHER_ZPK)]), Keys(fiid="0012", zpks=[ZPKValue(OLD_ZPK), ZPKValue(ZPK)])]


class TestZpkForPan(unittest.TestCase):
    def test_longest_bin_then_latest_zpk(self):
        self.assertEqual(zpk_for_pan(PAN, PREFIXES, KEYS), ZPK)
        self.assertEqual(zpk_for_pan("4566129999999999", PREFIXES, KEYS), OTHER_ZPK)
        self.assertIsNone(zpk_for_pan("5100000000000000", PREFIXES, KEYS))
        self.assertIsNone(zpk_for_pan(PAN, PREFIXES, []))  # a BIN, but no ZPK for its FIID


class TestDe52(unittest.TestCase):
    def context(self, pin="1234", prefixes=PREFIXES):
        card = Card(name="Visa 1", pan=PAN, expiry_date="2912", card_type=CardType.VISA, pin=pin)
        return SimpleNamespace(
            message_template_manager=SimpleNamespace(data=[MessageTemplate(name="req", mti="0200", message_format="ISO", required_elements=[2, 11, 52])]),
            card_manager=SimpleNamespace(data=[card], save=lambda: None), prefix_manager=SimpleNamespace(data=prefixes),
            key_manager=SimpleNamespace(data=KEYS), get_next_stan=lambda: "000001")

    TM = TestMessage(name="buy", template_name="req", card_name="Visa 1", element_values={
        2: TestCaseValue(V.FROM_CARD, PAN), 11: TestCaseValue(V.CALCULATED), 52: TestCaseValue(V.CALCULATED)})

    def test_de52_is_the_pin_block_under_the_bins_zpk(self):
        message = MessageGenerator.generate_request(self.context(), self.TM)
        self.assertEqual(message.elements[52].value, calculate_pin_block_format_0("1234", PAN, ZPK))

    def test_no_pin_or_no_zpk_is_a_clear_error(self):
        with self.assertRaises(MessageGenerationError) as e:
            MessageGenerator.generate_request(self.context(pin=""), self.TM)
        self.assertEqual(e.exception.short_message, "No PIN for DE-52")
        with self.assertRaises(MessageGenerationError) as e:
            MessageGenerator.generate_request(self.context(prefixes=[]), self.TM)
        self.assertEqual(e.exception.short_message, "No ZPK for DE-52")


class TestDe52OnTheWire(unittest.TestCase):
    def test_eight_bytes_in_every_format(self):
        from lib.definitions import get_definitions
        from lib.formats import FORMATS
        from lib.iso_elements import ISOElementFactory
        from lib.iso_message import ISOMessage
        for name, wire in FORMATS.items():
            definitions = get_definitions(name)
            message = ISOMessage("0200", definitions)
            factory = ISOElementFactory(definitions)
            message.add_data_element(factory.get_element(11, "000001"))
            message.add_data_element(factory.get_element(52, "D0FCA59E3AAA6D7F"))
            self.assertEqual(wire.unpack(wire.pack(message)).elements[52].value, "D0FCA59E3AAA6D7F", name)
