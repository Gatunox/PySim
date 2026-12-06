import unittest

from lib.exceptions import MessageGenerationError
from lib.iso_elements import ISODataElement
from lib.iso_message import ISOMessage


class TestISODataElement(unittest.TestCase):
    def test_number_too_low(self):
        with self.assertRaises(MessageGenerationError):
            ISODataElement(0, "1")

    def test_number_too_high(self):
        with self.assertRaises(MessageGenerationError):
            ISODataElement(129, "1")

    def test_non_numeric_in_numeric_field(self):
        with self.assertRaises(MessageGenerationError):
            ISODataElement(3, "00000x")

    def test_wrong_fixed_length(self):
        with self.assertRaises(MessageGenerationError):
            ISODataElement(3, "000")

    def test_variable_too_long(self):
        with self.assertRaises(MessageGenerationError):
            ISODataElement(2, "4" * 20)

    def test_fixed_value(self):
        self.assertEqual(ISODataElement(3, "000000").get_value(), "000000")

    def test_llvar_value(self):
        self.assertEqual(ISODataElement(32, "123456").get_value(), "06123456")

    def test_de25_de26_fixed(self):
        # DE-25/26 used to have a malformed length type (" fixed").
        self.assertEqual(ISODataElement(25, "00").get_value(), "00")
        self.assertEqual(ISODataElement(26, "12").get_value(), "12")


class TestISOMessageRoundtrip(unittest.TestCase):
    def test_parse_back_with_de25_de26_and_secondary_bitmap(self):
        msg = ISOMessage("0200")
        for num, value in [(3, "000000"), (11, "000123"), (25, "00"),
                           (26, "12"), (32, "123456"), (70, "301")]:
            msg.add_data_element(ISODataElement(num, value))

        parsed = ISOMessage.from_bytes(msg.get_message_bytes())

        self.assertEqual(parsed.mti, "0200")
        self.assertEqual({k: v.value for k, v in parsed.elements.items()},
                         {k: v.value for k, v in msg.elements.items()})


if __name__ == "__main__":
    unittest.main()
