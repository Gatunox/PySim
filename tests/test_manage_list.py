import importlib
import unittest
from types import SimpleNamespace
from unittest import mock

from cli import manage_list_state
from cli.bank_settings_menu_state import BankSettingsMenuState
from core.models import Bank

state_module = importlib.import_module("cli.State")


def bank(name, fiid):
    return Bank(name=name, fiid=fiid)


class FakeBanks:
    def __init__(self, banks): self.data = banks
    def delete_item(self, value, key): self.data = [b for b in self.data if getattr(b, key) != value]


def fake_context(banks):
    states = {}
    ctx = SimpleNamespace(bank_manager=FakeBanks(banks), notice="", editing_manager="left over", editing_item_index=None,
                          active_work_in_progress=None, path=[])
    ctx.add_breadcrumbs_menu = ctx.path.append
    ctx.pop_breadcrumbs_menu = ctx.path.pop
    ctx.add_previous_state = lambda state: None
    ctx.back_to_previous_state = lambda: "previous"
    ctx.get_state = lambda name, **kwargs: states.setdefault(name, f"state {name}")
    return ctx


@mock.patch.object(state_module, "draw_screen")
@mock.patch.object(manage_list_state, "draw_screen")
class TestManageList(unittest.TestCase):
    def run_screen(self, ctx, *answers):
        with mock.patch("builtins.input", side_effect=list(answers)):
            return BankSettingsMenuState().handle_input(ctx)

    def test_a_number_modifies_the_bank_listed_there(self, list_screen, _):
        ctx = fake_context([bank("Zeta", "0002"), bank("Alpha", "0001")])  # listed sorted: 1. Alpha, 2. Zeta
        self.assertEqual(self.run_screen(ctx, "2"), "state CreateBankMenuState")
        self.assertEqual(ctx.editing_item_index, 0)  # Zeta, in the whole list
        self.assertEqual(ctx.active_work_in_progress.name, "Zeta")
        self.assertIn("Actions: /New /Modify /Delete", str(list_screen.call_args))

    def test_modify_asks_for_the_number_when_not_given(self, *_):
        ctx = fake_context([bank("Alpha", "0001")])
        self.assertEqual(self.run_screen(ctx, "/modify", "1"), "state CreateBankMenuState")
        self.assertEqual(ctx.active_work_in_progress.name, "Alpha")

    def test_new_starts_an_empty_editor(self, *_):
        ctx = fake_context([])
        self.assertEqual(self.run_screen(ctx, "/New"), "state CreateBankMenuState")
        self.assertIsNone(ctx.editing_manager)

    def test_delete_asks_yes_or_no(self, _, confirm_screen):
        ctx = fake_context([bank("Alpha", "0001"), bank("Beta", "0002")])
        self.assertEqual(self.run_screen(ctx, "/d 2", "maybe", "y", "/delete 1", "n", "b"), "previous")
        self.assertEqual([b.name for b in ctx.bank_manager.data], ["Alpha"])
        self.assertIn("Enter Y to delete or N to cancel.", str(confirm_screen.call_args_list[1]))
        self.assertIn("[Y]es (Delete)", str(confirm_screen.call_args))
        self.assertEqual(ctx.path, ["Banks"])  # the item's name left the path

    def test_a_wrong_number_is_an_error(self, list_screen, _):
        ctx = fake_context([bank("Alpha", "0001")])
        self.assertEqual(self.run_screen(ctx, "/modify 5", "b"), "previous")
        self.assertIn("Enter a number from 1 to 1.", str(list_screen.call_args))


class TestBankFiid(unittest.TestCase):
    def test_the_fiid_must_be_four_digits(self):
        from cli.create_bank_menu_state import CreateBankMenuState
        ctx = fake_context([bank("Alpha", "0001")])
        state = CreateBankMenuState()
        state.temp_data, state.page = {"name": "Beta", "fiid": ""}, 1
        for value, error in [("n", "FIID 'n' must be 4 digits."), ("12a4", "FIID '12a4' must be 4 digits."),
                             ("0001", "The FIID '0001' is already in use.")]:
            with mock.patch.object(state, "_render_screen", return_value=value):
                state._page_get_fiid(ctx)
            self.assertEqual((state.error, state.page, state.temp_data["fiid"]), (error, 1, ""))
        with mock.patch.object(state, "_render_screen", return_value="0002"):
            state._page_get_fiid(ctx)
        self.assertEqual((state.error, state.page, state.temp_data["fiid"]), ("", 2, "0002"))
