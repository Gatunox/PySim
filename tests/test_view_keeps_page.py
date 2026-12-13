import importlib
import unittest
from types import SimpleNamespace
from unittest import mock

from cli.configure_sequence_menu_state import ConfigureSequenceMenuState
from cli.configure_test_message_menu_state import ConfigureTestMessageMenuState
from core.models import TestCaseValue, TestMessage, TestSequence
from core.types import TestCaseValueType as T


def fake_context(**managers):
    editors = {}
    ctx = SimpleNamespace(test_message_manager=SimpleNamespace(data=[]), message_template_manager=SimpleNamespace(data=[]), **managers)
    ctx.get_state = lambda name: editors.setdefault(name, SimpleNamespace(start_at="left over"))
    return ctx


@mock.patch.object(importlib.import_module("cli.configure_sequence_menu_state"), "draw_screen")
@mock.patch.object(importlib.import_module("cli.configure_test_message_menu_state"), "draw_screen")
class TestModifyKeepsThePage(unittest.TestCase):
    """/Modify in a view opens the editor on the page the view was showing."""

    def test_sequence(self, *_):
        sequence = TestSequence("g.s.long", [f"* Delay {i}s" for i in range(1, 80)])
        ctx, view = fake_context(test_sequence_manager=SimpleNamespace(data=[sequence])), ConfigureSequenceMenuState()
        with mock.patch("builtins.input", side_effect=[">", "/modify"]):
            self.assertEqual(view._page_view_sequence(ctx, sequence), "modify")
        self.assertEqual(view._start_modify(ctx, sequence, 0).start_at, 1)
        self.assertIsNone(view._start_modify(ctx, sequence, 0).start_at)  # /Modify from the list: the first page

    def test_test_message(self, *_):
        message = TestMessage("m", "tpl", element_values={de: TestCaseValue(T.FIXED, "1") for de in range(2, 120)})
        ctx, view = fake_context(), ConfigureTestMessageMenuState()
        ctx.test_message_manager.data = [message]
        with mock.patch("builtins.input", side_effect=[">", ">", "/modify"]):
            self.assertEqual(view._page_view_test_message(ctx, message), "modify")
        self.assertEqual(view._start_modify(ctx, message, 0).start_at, 2)
        self.assertIsNone(view._start_modify(ctx, message, 0).start_at)


if __name__ == "__main__":
    unittest.main()
