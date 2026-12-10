import unittest
from unittest import mock

from lib import colors
from lib.colors import ANSI, pad, paint_body, paint_arrow, paint_connection, paint_message, paint_footer, paint_status, paint_title, paint_span, visible_len
from lib.tags import fit_tag_lines, wrap_with_tags

TAGS = ["CASHBACK", "COMPRA", "CONTACTLESS", "CUOTAS SIN INTERES", "EMV", "INTERNACIONAL", "NO PRESENCIAL"]


@mock.patch.object(colors, "enabled", return_value=True)
class TestColors(unittest.TestCase):
    def test_status_results_are_painted(self, _):
        self.assertEqual(paint_status("Received - Pass"), "Received - \x1b[32mPass\x1b[0m")
        self.assertEqual(paint_status("Received - Warning"), "Received - \x1b[33mWarning\x1b[0m")
        self.assertEqual(paint_status("Received - Fail"), "Received - \x1b[31mFail\x1b[0m")
        self.assertEqual(paint_status("Failed: Timeout"), "\x1b[31mFailed: Timeout\x1b[0m")
        self.assertEqual(paint_status("Sent"), "\x1b[36mSent\x1b[0m")
        self.assertEqual(paint_status("Waiting"), "\x1b[36mWaiting\x1b[0m")
        self.assertEqual(paint_status("Pending"), "\x1b[90mPending\x1b[0m")
        self.assertEqual(paint_status("Skipped: issuer only"), "\x1b[90mSkipped: issuer only\x1b[0m")
        self.assertEqual(paint_status("Cancelled"), "\x1b[33mCancelled\x1b[0m")
        self.assertEqual(paint_status("Not run"), "\x1b[90mNot run\x1b[0m")
        self.assertEqual(paint_status("Pass"), "\x1b[32mPass\x1b[0m")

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


@mock.patch.object(colors, "enabled", return_value=True)
class TestScreenColors(unittest.TestCase):
    def test_connection_status(self, _):
        self.assertEqual(paint_connection("Connected to 127.0.0.1:2234"), "\x1b[32mConnected to 127.0.0.1:2234\x1b[0m")
        self.assertEqual(paint_connection("Accepted client 127.0.0.1:5000"), "\x1b[32mAccepted client 127.0.0.1:5000\x1b[0m")
        self.assertEqual(paint_connection("Listening on 0.0.0.0:2234"), "\x1b[33mListening on 0.0.0.0:2234\x1b[0m")
        self.assertEqual(paint_connection("Disconnected"), "\x1b[31mDisconnected\x1b[0m")
        self.assertEqual(paint_connection("[Errno 61] Connection refused"), "\x1b[31m[Errno 61] Connection refused\x1b[0m")

    def test_arrows(self, _):
        self.assertEqual(paint_arrow("  #1. ← buy (0200)"), "  #1. \x1b[1;32m←\x1b[0m buy (0200)")
        self.assertEqual(paint_arrow("  #2. → * Any response"), "  #2. \x1b[1;32m→\x1b[0m * Any response")

    def test_span(self, _):
        self.assertEqual(paint_span("  #1. ← buy (0200)", 8, 11, "magenta"), "  #1. ← \x1b[35mbuy\x1b[0m (0200)")
        self.assertEqual(paint_span("  #1. ← bu", 8, 11, "magenta"), "  #1. ← \x1b[35mbu\x1b[0m")
        self.assertEqual(paint_arrow("  #3.   missing (not found)"), "  #3.   missing (not found)")

    def test_footer_commands(self, _):
        key = lambda k: f"\x1b[1;4;33m{k}\x1b[0m"
        yellow = lambda t: f"\x1b[33m{t}\x1b[0m"
        line = "[R]un Sequence | < Page 1/2 > | [B]ack (Cancel)     Preparation"
        self.assertEqual(paint_footer(line),
                         f"{key('R')}{yellow('un Sequence')} | {key('<')} Page 1/2 {key('>')} | {key('B')}{yellow('ack (Cancel)')}"
                         "         Preparation")
        self.assertEqual(visible_len(paint_footer(line)), len(line))  # the brackets' room goes to the gap
        self.assertEqual(paint_footer("[P]rev Field  [N]ext Field     Card"), f"{key('P')}{yellow('rev Field')}  {key('N')}{yellow('ext Field')}         Card")
        self.assertEqual(paint_footer("Run [1-3]     Execution"), "Run [1-3]     Execution")

    def test_footer_keeps_brackets_without_colors(self, enabled):
        enabled.return_value = False
        self.assertEqual(paint_footer("[D]one | [B]ack     Configure"), "[D]one | [B]ack     Configure")

    def test_messages_errors_red_notices_green(self, _):
        self.assertEqual(paint_message("Invalid choice.", 80), "\x1b[31mError: Invalid choice.\x1b[0m")
        self.assertEqual(paint_message("Error: DE-9 does not exist.", 80), "\x1b[31mError: DE-9 does not exist.\x1b[0m")  # one prefix
        for notice in ["DE-7 added.", "Added step: buy", "Max rows set to 20", "STAN updated.", "Deletion cancelled.", "Bank saved.", "Changes discarded."]:
            self.assertEqual(paint_message(notice, 80), f"\x1b[32m{notice}\x1b[0m")
        self.assertEqual(visible_len(paint_message("x" * 100, 80)), 80)

    def test_notice_shows_once_on_the_next_screen(self, _):
        import io, types
        from contextlib import redirect_stdout
        from cli.State import draw_screen
        context = types.SimpleNamespace(notice="Bank saved.", get_connection_status=lambda: "Disconnected",
                                        get_breadcrumbs_menu=lambda: "Main")
        for expected in (True, False):
            out = io.StringIO()
            with redirect_stdout(out):
                draw_screen(context, ["body"])
            self.assertEqual("\x1b[32mBank saved.\x1b[0m" in out.getvalue(), expected)

    def test_title(self, _):
        self.assertEqual(paint_title("Main Menu:"), "\x1b[1;36mMain Menu:\x1b[0m")

    def test_option_numbers_and_actions(self, _):
        lines = paint_body(["  1. Banks", "    12. any [EMV]", "  #1. → buy (0200)", "  Steps of a.b.c:", "Actions: /new /modify;  Run: R"])
        self.assertEqual(lines[0], "  \x1b[33m1.\x1b[0m Banks")
        self.assertEqual(lines[1], "    \x1b[33m12.\x1b[0m any [EMV]")
        self.assertEqual(lines[2:4], ["  #1. → buy (0200)", "  Steps of a.b.c:"])
        self.assertEqual(lines[4], "Actions: \x1b[33m/new\x1b[0m \x1b[33m/modify\x1b[0m;  Run: R")


class TestNoColor(unittest.TestCase):
    def test_no_codes_when_output_is_not_a_terminal(self):
        with mock.patch.object(colors.sys.stdout, "isatty", return_value=False):
            self.assertEqual(paint_status("Received - Fail"), "Received - Fail")

    def test_no_codes_with_no_color(self):
        with mock.patch.object(colors.sys.stdout, "isatty", return_value=True), mock.patch.dict(colors.os.environ, {"NO_COLOR": "1"}):
            self.assertEqual(paint_status("Received - Fail"), "Received - Fail")
