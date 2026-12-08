import unittest

from core.models import TestMessage, TestSequence
from lib.tags import parse_tags, sequence_tags, sequences_with_tags, all_tags, edit_tags, wrap_with_tags, tag_lines, fit_tag_lines
from cli.ui import paginate_blocks


def _tm(name, *tags):
    return TestMessage(name=name, template_name="t", tags=list(tags))


class TestTags(unittest.TestCase):
    def setUp(self):
        self.messages = [_tm("purchase emv", "COMPRA", "EMV"), _tm("purchase ecomm", "COMPRA", "NO PRESENCIAL"),
                         _tm("reversal", "REVERSO"), _tm("untagged")]
        self.sequences = [TestSequence("a.b.emv", ["purchase emv"]),
                          TestSequence("a.b.ecomm_reversal", ["purchase ecomm", "reversal"]),
                          TestSequence("a.c.plain", ["untagged", "missing message"])]

    def test_parse(self):
        self.assertEqual(parse_tags(" compra,  no   presencial ,emv,COMPRA,, "), ["COMPRA", "NO PRESENCIAL", "EMV"])
        self.assertEqual(parse_tags(""), [])

    def test_sequence_tags_join_its_messages(self):
        self.assertEqual(sequence_tags(self.sequences[1], self.messages), {"COMPRA", "NO PRESENCIAL", "REVERSO"})
        self.assertEqual(sequence_tags(self.sequences[2], self.messages), set())

    def test_search_needs_every_tag(self):
        names = lambda tags: [s.name for s in sequences_with_tags(self.sequences, self.messages, tags)]
        self.assertEqual(names(["COMPRA"]), ["a.b.ecomm_reversal", "a.b.emv"])
        self.assertEqual(names(["COMPRA", "EMV"]), ["a.b.emv"])
        self.assertEqual(names(["COMPRA", "REVERSO"]), ["a.b.ecomm_reversal"])  # tags from different steps
        self.assertEqual(names(["EMV", "REVERSO"]), [])

    def test_all_tags(self):
        self.assertEqual(all_tags(self.messages), ["COMPRA", "EMV", "NO PRESENCIAL", "REVERSO"])

    def test_edit_adds_and_removes(self):
        self.assertEqual(edit_tags(["DEMO", "TEST"], "emv, compra"), ["DEMO", "TEST", "EMV", "COMPRA"])
        self.assertEqual(edit_tags(["DEMO", "TEST"], "-demo"), ["TEST"])
        self.assertEqual(edit_tags(["DEMO", "TEST"], "EMV, - test, -missing, demo"), ["DEMO", "EMV"])
        self.assertEqual(edit_tags(["DEMO", "TEST"], "-"), [])
        self.assertEqual(edit_tags(["NO PRESENCIAL"], "-no  presencial"), [])
        self.assertEqual(edit_tags(["DEMO", "TEST", "EMV"], "-1"), ["DEMO", "TEST"])  # the last one added
        self.assertEqual(edit_tags(["DEMO", "TEST"], "x, -1"), ["DEMO", "TEST"])  # X was the last one added
        self.assertEqual(edit_tags([], "-1"), [])

    def test_wrap_keeps_tags_whole_and_within_width(self):
        tags = ["NO PRESENCIAL", "TARJETA DE DEBITO", "EMV", "AUTORIZACION PARCIAL", "CUOTAS SIN INTERES"]
        lines = wrap_with_tags(" 12. ISO - 0200 - purchase request", tags, 40, 5)
        self.assertTrue(all(len(line) <= 40 for line in lines))
        self.assertTrue(all(line.startswith("     ") for line in lines[1:]))
        joined = " ".join(line.strip() for line in lines)
        for tag in tags:
            self.assertIn(tag, joined)
        self.assertEqual(wrap_with_tags(" 1. short", [], 40, 4), [" 1. short"])
        self.assertEqual(tag_lines(" Tags: ", [], 40), [" Tags: None"])
        self.assertEqual(tag_lines(" Tags: ", ["A B", "C D"], 12), [" Tags: A B,", "       C D"])

    def test_fit_sums_up_what_does_not_fit(self):
        tags = [f"TAG {n:02d}" for n in range(1, 21)]
        lines = fit_tag_lines(" Other: ", tags, 40, 2)
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[-1].endswith(" tags"))
        shown = sum(line.count("TAG ") for line in lines)
        self.assertIn(f"+{20 - shown} tags", lines[-1])
        self.assertEqual(fit_tag_lines(" Other: ", ["A", "B"], 40, 2), [" Other: A, B"])
        self.assertTrue(fit_tag_lines(" Other: ", ["AAAAAAAAAA", "BBBBBBBBBB"], 28, 1)[0].endswith("+1 tag"))

    def test_paginate_blocks_never_splits_an_item(self):
        self.assertEqual(paginate_blocks([["a"], ["b1", "b2"], ["c"]], 2), [["a"], ["b1", "b2"], ["c"]])
        self.assertEqual(paginate_blocks([["a"], ["b"], ["c"]], 2), [["a", "b"], ["c"]])
        self.assertEqual(paginate_blocks([], 5), [[]])

    def test_round_trip(self):
        tm = _tm("x", "EMV")
        self.assertEqual(TestMessage.from_dict(tm.to_dict()).tags, ["EMV"])
        self.assertNotIn("tags", _tm("y").to_dict())  # untagged messages keep their JSON as before
        self.assertEqual(TestMessage.from_dict({"name": "old", "template_name": "t"}).tags, [])


if __name__ == "__main__":
    unittest.main()
