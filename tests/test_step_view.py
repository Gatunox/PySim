import unittest
from unittest import mock

from core.models import TestCaseValue, TestMessage
from core.types import TestCaseValueType
from lib import colors
from lib.colors import ANSI
from lib.step_view import message_lines
from tests.test_sequence_runner import msg

TM = TestMessage(name="resp", template_name="resp", element_values={
    3: TestCaseValue(TestCaseValueType.COPY), 7: TestCaseValue(TestCaseValueType.CALCULATED),
    11: TestCaseValue(TestCaseValueType.CALCULATED), 39: TestCaseValue(TestCaseValueType.FIXED, "00")})


def plain(lines):
    return [ANSI.sub("", line) for line in lines]


class TestStepView(unittest.TestCase):
    def test_a_sent_message_lists_mti_and_elements(self):
        lines = plain(message_lines(msg("0200", de3="000000", de11="000123"), 80))
        self.assertEqual(lines[0], "  MTI    0200")
        self.assertTrue(lines[1].startswith("  DE-3   ") and lines[1].endswith("000000"))
        self.assertTrue(lines[2].startswith("  DE-11  ") and lines[2].endswith("000123"))

    def test_long_values_wrap_under_the_value(self):
        lines = plain(message_lines(msg("0200", de48="A" * 100), 60))
        at = lines[1].index("AAAA")
        self.assertEqual("".join(line[at:] for line in lines[1:]), "A" * 100)
        self.assertTrue(all(len(line) <= 60 for line in lines))
        self.assertTrue(lines[2].startswith(" " * at))

    @mock.patch.object(colors, "enabled", return_value=True)
    def test_differences_with_the_expected_message(self, _):
        expected = msg("0210", de3="000000", de7="1205101010", de11="000123", de39="00")
        received = msg("0210", de3="000000", de7="0101000000", de11="000123", de39="05", de38="ABC123")
        lines = message_lines(received, 80, expected, TM)
        text = plain(lines)
        de39 = text.index(next(t for t in text if t.startswith("  DE-39")))
        self.assertTrue(text[de39].endswith("05") and text[de39 + 1].strip() == "expected 00")
        self.assertTrue(lines[de39].startswith("\x1b[31m"))  # red
        self.assertTrue(next(t for t in text if t.startswith("  DE-38")).endswith("ABC123 (extra)"))
        self.assertFalse(next(l for l in lines if "DE-7 " in l).startswith("\x1b"))  # CALCULATED: not compared
        missing = message_lines(msg("0210", de3="000000", de11="000123"), 80, expected, TM)
        self.assertIn("missing", next(t for t in plain(missing) if t.startswith("  DE-39")))

    def test_a_different_mti_shows_the_expected_one(self):
        lines = plain(message_lines(msg("0110", de11="000123"), 80, msg("0210", de11="000123"), TM))
        self.assertEqual(lines[0], "  MTI    0110 (expected 0210)")


if __name__ == "__main__":
    unittest.main()
