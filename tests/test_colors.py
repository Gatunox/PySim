import unittest
from unittest import mock

from lib import colors
from lib.colors import ANSI, pad, paint_status, visible_len
from lib.tags import fit_tag_lines, wrap_with_tags

TAGS = ["CASHBACK", "COMPRA", "CONTACTLESS", "CUOTAS SIN INTERES", "EMV", "INTERNACIONAL", "NO PRESENCIAL"]


@mock.patch.object(colors, "enabled", return_value=True)
class TestColors(unittest.TestCase):
    def test_status_results_are_painted(self, _):
        self.assertEqual(paint_status("Received - Pass"), "Received - \x1b[32mPass\x1b[0m")
        self.assertEqual(paint_status("Received - Warning"), "Received - \x1b[33mWarning\x1b[0m")
        self.assertEqual(paint_status("Received - Fail"), "Received - \x1b[31mFail\x1b[0m")
        self.assertEqual(paint_status("Failed: Timeout"), "\x1b[31mFailed: Timeout\x1b[0m")
        self.assertEqual(paint_status("Sent"), "Sent")

    def test_pad_ignores_color_codes(self, _):
        line = pad(paint_status("Received - Pass"), 20)
        self.assertEqual(visible_len(line), 20)

    def test_wrapped_tags_are_painted_and_keep_their_layout(self, _):
        lines = wrap_with_tags("  1. a  name  with  double  spaces and more words to wrap", TAGS, 50, 5)
        plain = [ANSI.sub("", line) for line in lines]
        with mock.patch.object(colors, "enabled", return_value=False):
            self.assertEqual(plain, wrap_with_tags("  1. a  name  with  double  spaces and more words to wrap", TAGS, 50, 5))
        painted = "".join(ANSI.sub(lambda m: "|", line) for line in lines)
        self.assertIn("|[CASHBACK", painted)  # the paint starts at the bracket, not in the name
        self.assertTrue(all(visible_len(line) <= 50 for line in lines))

    def test_tag_lines_paint_the_tags_only(self, _):
        lines = fit_tag_lines("    Tags: ", TAGS, 40, 3)
        self.assertTrue(lines[0].startswith("    Tags: \x1b[34m"))
        self.assertEqual(fit_tag_lines("    Tags: ", [], 40, 3), ["    Tags: None"])


class TestNoColor(unittest.TestCase):
    def test_no_codes_when_output_is_not_a_terminal(self):
        with mock.patch.object(colors.sys.stdout, "isatty", return_value=False):
            self.assertEqual(paint_status("Received - Fail"), "Received - Fail")

    def test_no_codes_with_no_color(self):
        with mock.patch.object(colors.sys.stdout, "isatty", return_value=True), mock.patch.dict(colors.os.environ, {"NO_COLOR": "1"}):
            self.assertEqual(paint_status("Received - Fail"), "Received - Fail")
