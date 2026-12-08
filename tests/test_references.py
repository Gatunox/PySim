import types
import unittest
from unittest import mock

from core.Context import Context
from core.models import TestMessage, TestSequence
from lib.references import card_users, rename_references, template_users, test_message_users, used_by_lines


def messages():
    return [TestMessage(name="buy", template_name="0200 tpl", card_name="Visa 1"),
            TestMessage(name="old buy", template_name="0200 tpl", card_name="4566123478940001"),
            TestMessage(name="echo", template_name="0800 tpl")]


class TestUsers(unittest.TestCase):
    def test_who_uses_what(self):
        self.assertEqual(template_users("0200 tpl", messages()), ["buy", "old buy"])
        card = types.SimpleNamespace(name="Visa 1", pan="4566123478940001")
        self.assertEqual(card_users(card, messages()), ["buy", "old buy"])  # by name, or by PAN in older ones
        sequences = [TestSequence(name="g.s.a", steps=["buy", "* Any response"]), TestSequence(name="g.s.b", steps=["echo"])]
        self.assertEqual(test_message_users("buy", sequences), ["g.s.a"])
        self.assertEqual(test_message_users("none", sequences), [])

    def test_used_by_lines(self):
        self.assertEqual(used_by_lines([], "sequence", 4), [])
        self.assertEqual(used_by_lines(["a"], "sequence", 4), ["  Used by 1 sequence:", "    a"])
        lines = used_by_lines(list("abcdef"), "test message", 4)
        self.assertEqual(lines, ["  Used by 6 test messages:", "    a", "    b", "    ... and 4 more"])


class TestRename(unittest.TestCase):
    def test_rename_names_and_steps(self):
        tms = messages()
        self.assertEqual(rename_references("template_name", "0200 tpl", "purchase", tms), 2)
        self.assertEqual([t.template_name for t in tms], ["purchase", "purchase", "0800 tpl"])
        seqs = [TestSequence(name="a", steps=["buy", "x", "buy"]), TestSequence(name="b", steps=["x"])]
        self.assertEqual(rename_references("steps", "buy", "purchase", seqs), 1)
        self.assertEqual(seqs[0].steps, ["purchase", "x", "purchase"])

    def test_context_saves_who_follows_the_new_name(self):
        manager = lambda data: types.SimpleNamespace(data=data, save=mock.Mock())
        ctx = types.SimpleNamespace(message_template_manager=manager([]), card_manager=manager([]),
                                    test_message_manager=manager(messages()), test_sequence_manager=manager([TestSequence(name="a", steps=["buy"])]))
        self.assertEqual(Context._rename_references(ctx, ctx.card_manager, "Visa 1", "Visa One"), " 1 test message updated.")
        self.assertEqual(ctx.test_message_manager.data[0].card_name, "Visa One")
        ctx.test_message_manager.save.assert_called_once()
        self.assertEqual(Context._rename_references(ctx, ctx.test_message_manager, "buy", "purchase"), " 1 sequence updated.")
        self.assertEqual(ctx.test_sequence_manager.data[0].steps, ["purchase"])
        self.assertEqual(Context._rename_references(ctx, ctx.message_template_manager, "nope", "x"), "")
