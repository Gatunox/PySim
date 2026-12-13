import importlib
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from cli.create_subfield_layout_state import CreateSubfieldLayoutState
from cli.create_test_message_state import CreateTestMessageState
from core.data_manager import SubfieldLayoutManager, TestMessageManager
from core.models import MessageTemplate, SubfieldDef, SubfieldLayout, TestCaseValue, TestMessage
from core.types import TestCaseValueType as T
from lib import subfields
from lib.iso_elements import ISOElementFactory
from lib.iso_message import ISOMessage
from lib.message_generator import MessageGenerator
from lib.references import layout_users, rename_layout_references
from lib.sequence_runner import mismatched_elements

POSITIONAL = SubfieldLayout("pos", "positional", [SubfieldDef("01", "Type", "n", "fixed", 2), SubfieldDef("02", "Ref", "ans", "..", 20),
                                                  SubfieldDef("03", "Channel", "an", "fixed", 1)], network="ISO", de=48)


def message_with_48(raw):
    msg = ISOMessage("0210")
    msg.add_data_element(ISOElementFactory().get_element(48, raw))
    return msg


def subfields_value(values, kinds=None):
    return TestCaseValue(T.SUBFIELDS, subfields=values, layout="pos", subfield_types=kinds or {})


class TestSubfieldContents(unittest.TestCase):
    def generate(self, tcv, request=None):
        step = TestMessage("m", "t", element_values={48: tcv})
        return MessageGenerator(previous_request=request, subfield_layouts={48: POSITIONAL}).generate(step, "000001", "0210").elements[48].value

    def test_random_copy_and_fills_are_resolved_when_sent(self):
        request = message_with_48(subfields.encode(POSITIONAL, {"01": "77", "02": "FROMREQUEST"}))
        raw = self.generate(subfields_value({"01": "", "02": "", "03": "0"}, {"01": "RANDOM", "02": "COPY", "03": "ZEROS"}), request)
        values = subfields.decode(POSITIONAL, raw)
        self.assertTrue(values["01"].isdigit() and len(values["01"]) == 2)
        self.assertEqual(values["02"], "FROMREQUEST")
        self.assertEqual(values["03"], "0")

    def test_copy_of_a_subfield_the_request_lacks_fails(self):
        request = message_with_48(subfields.encode(POSITIONAL, {"01": "77"}))
        with self.assertRaises(Exception) as err:
            self.generate(subfields_value({"02": ""}, {"02": "COPY"}), request)
        self.assertIn("subfield 02", str(err.exception.short_message))

    def test_a_random_subfield_is_only_checked_to_be_there(self):
        tm = TestMessage("m", "t", element_values={48: subfields_value({"01": "", "02": "AB"}, {"01": "RANDOM"})})
        expected = message_with_48(subfields.encode(POSITIONAL, {"01": "11", "02": "AB"}))
        layouts = {48: POSITIONAL}
        self.assertEqual(mismatched_elements(expected, message_with_48(subfields.encode(POSITIONAL, {"01": "99", "02": "AB"})), tm, layouts), [])
        self.assertEqual(mismatched_elements(expected, message_with_48(subfields.encode(POSITIONAL, {"01": "99", "02": "XY"})), tm, layouts), [48])
        self.assertEqual(mismatched_elements(expected, message_with_48(subfields.encode(POSITIONAL, {"02": "AB"})), tm, layouts), [48])

    def test_the_contents_are_saved(self):
        tcv = subfields_value({"01": "", "02": "AB"}, {"01": "RANDOM"})
        self.assertEqual(TestCaseValue.from_dict(tcv.to_dict()), tcv)
        self.assertNotIn("subfield_types", subfields_value({"02": "AB"}).to_dict())


@mock.patch.object(importlib.import_module("cli.create_test_message_state"), "draw_screen")
class TestSubfieldScreens(unittest.TestCase):
    def test_each_subfield_is_set_like_a_de(self, screen):
        editor = CreateTestMessageState()
        context = SimpleNamespace(message_template_manager=SimpleNamespace(data=[]))
        answers = ["1", "/content", "3",     # 01: RANDOM (FIXED, COPY, RANDOM... in a response)
                   "2", "/content", "2",     # 02: COPY
                   "3", "X",                 # 03: typed, so FIXED
                   "/clear 2", "d"]
        with mock.patch("builtins.input", side_effect=answers):
            editor._configure_subfields(context, 48, POSITIONAL, TestCaseValue(T.FIXED, ""), mti_response=True)
        tcv = editor.temp_data["element_values"][48]
        self.assertEqual(tcv, subfields_value({"01": "", "03": "X"}, {"01": "RANDOM"}))
        self.assertIn("1. FIXED", str(screen.call_args_list[2]))  # the content list of 01
        self.assertIn("3. RANDOM", str(screen.call_args_list[2]))


@mock.patch.object(importlib.import_module("cli.create_subfield_layout_state"), "draw_screen")
class TestLayoutEditor(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup)
        self.layouts = SubfieldLayoutManager(str(Path(folder.name) / "layouts.json"))
        self.layouts.data = [POSITIONAL]
        saved = []
        self.context = SimpleNamespace(subfield_layout_manager=self.layouts, editing_manager=None, editing_item_index=None,
                                       active_work_in_progress=None, notice="", path=[], saved=saved)
        self.context.add_breadcrumbs_menu = self.context.path.append
        self.context.add_previous_state = lambda state: None
        self.context.back_to_previous_state = lambda: "previous"
        self.context.discard_active_work = lambda: None

        def save():
            saved.append(self.context.active_work_in_progress); return ""
        self.context.save_active_subfield_layout = save

    def run_editor(self, *answers):
        with mock.patch("builtins.input", side_effect=list(answers)):
            return CreateSubfieldLayoutState().handle_input(self.context)

    def test_new_token_layout(self, _):
        self.run_editor("2", "48", "MDS DE48", "4", "", "2", "2", "",  # MDS, DE-48, custom tokens: id 2, length 2
                        "/add", "1", "TCC", "2", "Category", "d",      # a 3-character id is refused for a token...
                        "6", "d",                                      # ...not for a leading subfield
                        "/add", "1", "42", "3", "ans", "4", "..", "5", "99", "d",
                        "d", "y")
        layout = self.context.saved[0]
        self.assertEqual((layout.network, layout.de, layout.name, layout.layout_type), ("MDS", 48, "MDS DE48", "token"))
        self.assertEqual(layout.token_format, {"prefix": "", "id_length": 2, "length_digits": 2, "separator": ""})
        self.assertEqual(layout.leading, [SubfieldDef("TCC", "Category", "ans", "fixed", 1)])
        self.assertEqual(layout.subfields, [SubfieldDef("42", "", "ans", "..", 99)])

    def test_copy_for_another_network(self, _):
        self.context.active_work_in_progress = POSITIONAL
        self.run_editor("4", "n", "n", "n", "d", "y")  # VISA; DE, name and type kept
        copy = self.context.saved[0]
        self.assertEqual(copy.key, ("VISA", 48, "pos copy"))
        self.assertEqual(copy.subfields, POSITIONAL.subfields)

    def test_a_name_in_use_is_refused(self, screen):
        self.run_editor("1", "48", "pos", "b")
        self.assertIn("already has a layout named 'pos'", str(screen.call_args_list[-1]))
        self.assertEqual(self.context.saved, [])


@mock.patch.object(importlib.import_module("cli.configure_test_message_menu_state"), "draw_screen")
class TestViewShowsSubfields(unittest.TestCase):
    def test_the_view_lists_each_subfield(self, screen):
        from cli.configure_test_message_menu_state import ConfigureTestMessageMenuState
        message = TestMessage("m", "t", element_values={48: subfields_value({"01": "", "02": "", "03": "X"}, {"01": "RANDOM", "02": "COPY"})})
        context = SimpleNamespace(message_template_manager=SimpleNamespace(data=[]))
        with mock.patch("builtins.input", side_effect=["b"]):
            ConfigureTestMessageMenuState()._page_view_test_message(context, message)
        self.assertIn("SUBFIELDS [01=RANDOM 02=COPY 03=X]", str(screen.call_args))


class TestLayoutReferences(unittest.TestCase):
    def test_users_and_renames_follow_network_and_de(self):
        templates = [MessageTemplate("iso", "0200", "ISO", [48]), MessageTemplate("visa", "0200", "VISA", [48])]
        messages = [TestMessage("a", "iso", element_values={48: subfields_value({"02": "A"})}),
                    TestMessage("b", "visa", element_values={48: subfields_value({"02": "A"})})]  # VISA's own 'pos'
        self.assertEqual(layout_users(POSITIONAL, messages, templates), ["a"])
        self.assertEqual(rename_layout_references(POSITIONAL, "new", messages, templates), 1)
        self.assertEqual([m.element_values[48].layout for m in messages], ["new", "pos"])

    def test_saved_with_network_and_de(self):
        with tempfile.TemporaryDirectory() as folder:
            manager = SubfieldLayoutManager(str(Path(folder) / "layouts.json"))
            manager.data = [POSITIONAL]; manager.save()
            manager.load()
            self.assertEqual(manager.data, [POSITIONAL])


if __name__ == "__main__":
    unittest.main()
