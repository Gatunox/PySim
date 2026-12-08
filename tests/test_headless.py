import io
import unittest
from contextlib import redirect_stderr

from cli.headless import exit_code, main, select_sequences
from core.models import TestMessage, TestSequence

SEQUENCES = [TestSequence(name="g.s.b", steps=["buy"]), TestSequence(name="g.s.a", steps=["echo"]),
             TestSequence(name="g.t.c", steps=["buy"]), TestSequence(name="gx.s.d", steps=["buy"])]
MESSAGES = [TestMessage(name="buy", template_name="t", tags=["EMV"]), TestMessage(name="echo", template_name="t")]


class TestHeadless(unittest.TestCase):
    def names(self, **kwargs):
        return [s.name for s in select_sequences(SEQUENCES, MESSAGES, **kwargs)]

    def test_select_by_name_group_subgroup_or_tags(self):
        self.assertEqual(self.names(name="g.s.b"), ["g.s.b"])
        self.assertEqual(self.names(name="g.s"), ["g.s.a", "g.s.b"])
        self.assertEqual(self.names(name="g"), ["g.s.a", "g.s.b", "g.t.c"])  # not gx
        self.assertEqual(self.names(tags=["EMV"]), ["g.s.b", "g.t.c", "gx.s.d"])
        self.assertEqual(self.names(name="none"), [])

    def test_exit_codes(self):
        self.assertEqual(exit_code(["Pass", "Warning"]), 0)
        self.assertEqual(exit_code(["Pass", "Fail"]), 1)
        self.assertEqual(exit_code(["Pass", "Failed: Timeout"]), 1)
        self.assertEqual(exit_code(["Pass", "Not run"]), 1)

    def test_wrong_arguments_exit_2(self):
        with redirect_stderr(io.StringIO()):
            self.assertEqual(main([]), 2)  # no --connection
            self.assertEqual(main(["--connection", "x"]), 2)  # no name nor tags
            self.assertEqual(main(["a", "--tags", "EMV", "--connection", "x"]), 2)  # both
            self.assertEqual(main(["a", "--connection", "x", "--timeout", "0"]), 2)
