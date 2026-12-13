import importlib
import unittest
from types import SimpleNamespace
from unittest import mock

from cli.create_test_message_state import CreateTestMessageState
from core.models import MessageTemplate, TestCaseValue, TestMessage
from core.types import TestCaseValueType as T
from lib.definitions import ISO
from lib.fill import fill
from lib.message_generator import MessageGenerator
from lib.sequence_runner import COMPARED_VALUE_TYPES

editor_module = importlib.import_module("cli.create_test_message_state")
FILLS = [T.ZEROS, T.BLANKS, T.SEQUENCE]


class TestFill(unittest.TestCase):
    def test_values(self):
        self.assertEqual(fill(T.ZEROS, "n", 6), "000000")
        self.assertEqual(fill(T.BLANKS, "ans", 4), "    ")
        self.assertEqual(fill(T.SEQUENCE, "n", 12), "123456789012")
        self.assertEqual(fill(T.SEQUENCE, "b", 16), "1234567890123456")
        self.assertEqual(fill(T.SEQUENCE, "an", 30), "ABCDEFGHIJKLMNOPQRSTUVWXYZABCD")

    def test_each_de_offers_the_fills_its_data_type_takes(self):
        offered = lambda de: [t for t in ISO.value_type_permissions(de) if t in FILLS]
        self.assertEqual(offered(4), [T.ZEROS, T.SEQUENCE])  # n: no blanks
        self.assertEqual(offered(41), FILLS)                 # ans
        self.assertEqual(offered(35), [])                    # track 2
        for built in (1, 52, 55):                            # bitmap, PIN block, EMV data
            self.assertEqual(offered(built), [])

    def test_the_value_is_sent_and_compared_as_set(self):
        step = TestMessage("t", "tpl", element_values={41: TestCaseValue(T.BLANKS, " " * 8), 4: TestCaseValue(T.SEQUENCE, "123456789012")})
        elements = MessageGenerator().generate(step, "000001", "0200").elements
        self.assertEqual(elements[41].value, " " * 8)
        self.assertEqual(elements[4].value, "123456789012")
        self.assertTrue(set(FILLS) <= COMPARED_VALUE_TYPES)


@mock.patch.object(editor_module, "draw_screen")
class TestChoosingAFill(unittest.TestCase):
    def choose(self, de_num, content_number):
        editor = CreateTestMessageState()
        template = MessageTemplate("tpl", "0200", "ISO", [de_num])
        with mock.patch("builtins.input", side_effect=["/content", str(content_number)]):
            editor._configure_element(SimpleNamespace(), de_num, TestCaseValue(T.FIXED, ""), template)
        return editor.temp_data["element_values"][de_num]

    def test_fixed_and_variable_des_fill_to_their_length(self, _):
        self.assertEqual(self.choose(37, 9), TestCaseValue(T.SEQUENCE, "ABCDEFGHIJKL"))  # an, fixed 12
        self.assertEqual(self.choose(4, 7), TestCaseValue(T.ZEROS, "0" * 12))            # n, fixed 12
        self.assertEqual(self.choose(43, 8), TestCaseValue(T.BLANKS, " " * 40))          # ans, fixed 40
        self.assertEqual(self.choose(2, 9), TestCaseValue(T.SEQUENCE, "1234567890123456789"))  # n, up to 19

    def test_a_fill_the_de_does_not_take_is_refused(self, screen):
        editor = CreateTestMessageState()
        template = MessageTemplate("tpl", "0200", "ISO", [4])
        with mock.patch("builtins.input", side_effect=["/content", "8", "b"]):  # BLANKS in a numeric DE
            editor._configure_element(SimpleNamespace(), 4, TestCaseValue(T.FIXED, ""), template)
        self.assertNotIn(4, editor.temp_data["element_values"])
        self.assertIn("Invalid content type number", str(screen.call_args))


if __name__ == "__main__":
    unittest.main()
