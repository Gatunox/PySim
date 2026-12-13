import copy
import importlib
import unittest
from types import SimpleNamespace
from unittest import mock

from cli.configure_template_message_menu_state import ConfigureTemplateMessageMenuState
from cli.create_message_template_state import CreateMessageTemplateState
from core.models import MessageTemplate, TestMessage

ISO_TEMPLATE = MessageTemplate("purchase", "0200", "ISO", [3, 4])
VISA_TEMPLATE = MessageTemplate("visa purchase", "0200", "VISA", [3, 4])


def fake_context(templates, test_messages=()):
    ctx = SimpleNamespace(message_template_manager=SimpleNamespace(data=list(templates)), test_message_manager=SimpleNamespace(data=list(test_messages)),
                          editing_manager=None, editing_item_index=None, active_work_in_progress=None, notice="", path=[], saved=[])
    ctx.add_breadcrumbs_menu = ctx.path.append
    ctx.add_previous_state = lambda state: None
    ctx.back_to_previous_state = lambda: "previous"
    ctx.discard_active_work = lambda: None
    ctx.get_state = lambda name: name

    def save():
        ctx.saved.append(ctx.active_work_in_progress); return ""
    ctx.save_active_template = save
    return ctx


@mock.patch.object(importlib.import_module("cli.create_message_template_state"), "draw_screen")
class TestTemplateEditor(unittest.TestCase):
    def run_editor(self, ctx, *answers):
        with mock.patch("builtins.input", side_effect=list(answers)):
            return CreateMessageTemplateState().handle_input(ctx)

    def test_modify_asks_the_format_too(self, screen):
        ctx = fake_context([ISO_TEMPLATE], [TestMessage("m", "purchase")])
        ctx.editing_manager, ctx.editing_item_index, ctx.active_work_in_progress = ctx.message_template_manager, 0, copy.deepcopy(ISO_TEMPLATE)
        self.run_editor(ctx, "4", "p", "n", "n", "n", "d", "y")  # VISA; Prev goes back from the name; then on to the end
        self.assertEqual(ctx.saved[0].message_format, "VISA")
        self.assertIn("Step 1 of 4: Select Message Format", str(screen.call_args_list[0]))
        self.assertIn("Its 1 test message now uses VISA's DEs and subfield layouts.", ctx.notice)

    def test_next_keeps_the_format_of_a_copy(self, _):
        ctx = fake_context([VISA_TEMPLATE])
        ctx.active_work_in_progress = MessageTemplate("visa purchase copy", "0200", "VISA", [3, 4])
        self.run_editor(ctx, "n", "n", "n", "d", "y")
        self.assertEqual((ctx.saved[0].name, ctx.saved[0].message_format), ("visa purchase copy", "VISA"))


@mock.patch.object(importlib.import_module("cli.configure_template_message_menu_state"), "draw_screen")
class TestTemplateList(unittest.TestCase):
    def test_format_filter_and_path(self, screen):
        ctx = fake_context([ISO_TEMPLATE, VISA_TEMPLATE])
        state = ConfigureTemplateMessageMenuState()
        with mock.patch("builtins.input", side_effect=["/format", "4", "1", "/modify"]):  # VISA; view its 1st template; modify it
            self.assertEqual(state.handle_input(ctx), "CreateMessageTemplateState")
        self.assertEqual(ctx.path, ["Message Templates"])
        self.assertEqual(ctx.editing_item_index, 1)  # the VISA template, in the whole list
        list_screen = str(screen.call_args_list[2])
        self.assertIn("Manage Message Templates - VISA", list_screen)
        self.assertNotIn("0200 - purchase'", list_screen)
        self.assertIn("/Format", list_screen)


if __name__ == "__main__":
    unittest.main()
