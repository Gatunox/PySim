import importlib
import unittest
from types import SimpleNamespace
from unittest import mock

from cli import configure_sequence_menu_state as screen
from core.models import TestSequence

state_module = importlib.import_module("cli.State")


class FakeSequences:
    def __init__(self, names):
        self.data = [TestSequence(name=n) for n in names]
        self.saved = None

    def save(self):
        self.saved = sorted(s.name for s in self.data)


def fake_context():
    ctx = SimpleNamespace(test_sequence_manager=FakeSequences(["G.S.one", "G.S.two", "H.T.three"]), notice="", path=[])
    ctx.add_breadcrumbs_menu = ctx.path.append
    ctx.pop_breadcrumbs_menu = ctx.path.pop
    ctx.add_previous_state = lambda state: None
    ctx.back_to_previous_state = lambda: "previous"
    return ctx


@mock.patch.object(state_module, "draw_screen")
@mock.patch.object(screen, "draw_screen")
class TestGroupChangesAreSaved(unittest.TestCase):
    def run_screen(self, *answers):
        ctx = fake_context()
        with mock.patch("builtins.input", side_effect=list(answers) + ["b", "b"]):
            self.assertEqual(screen.ConfigureSequenceMenuState().handle_input(ctx), "previous")
        return ctx.test_sequence_manager.saved

    def test_group_rename_copy_and_delete_are_saved(self, *_):
        self.assertEqual(self.run_screen("/modify", "1", "K"), ["H.T.three", "K.S.one", "K.S.two"])
        self.assertEqual(self.run_screen("/copy", "1", "K"), ["G.S.one", "G.S.two", "H.T.three", "K.S.one", "K.S.two"])
        self.assertEqual(self.run_screen("/delete", "1", "y"), ["H.T.three"])

    def test_subgroup_rename_copy_and_delete_are_saved(self, *_):
        self.assertEqual(self.run_screen("1", "/modify", "1", "R"), ["G.R.one", "G.R.two", "H.T.three"])
        self.assertEqual(self.run_screen("1", "/copy", "1", "R"), ["G.R.one", "G.R.two", "G.S.one", "G.S.two", "H.T.three"])
        self.assertEqual(self.run_screen("1", "/delete", "1", "y"), ["H.T.three"])


if __name__ == "__main__":
    unittest.main()
