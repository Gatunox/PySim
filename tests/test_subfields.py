from types import SimpleNamespace
import unittest

from core.models import MessageTemplate, SubfieldDef, SubfieldLayout, TestCaseValue, TestMessage
from core.types import TestCaseValueType
from lib import subfields
from lib.exceptions import MessageGenerationError
from lib.message_generator import MessageGenerator
from lib.iso_message import ISOMessage


def sf(id, length, length_type="fixed", data_type="ans"):
    return SubfieldDef(id=id, length=length, length_type=length_type, data_type=data_type)


POSITIONAL = SubfieldLayout("pos", "positional", [sf("01", 2, data_type="n"), sf("02", 10, ".."), sf("03", 3)])
BITMAP = SubfieldLayout("bmp", "bitmap", [sf("1", 4), sf("3", 20, "..."), sf("8", 2, data_type="n")], bitmap_bits=8)
BASE24 = SubfieldLayout("b24", "token", [sf("B2", 30, "..."), sf("C0", 10, "...")], token_format="base24")
CUSTOM = SubfieldLayout("custom", "token", [sf("NX", 20, "...")],
                        token_format={"prefix": "", "id_length": 2, "length_digits": 3, "separator": ""})


class TestPositional(unittest.TestCase):
    def test_roundtrip(self):
        values = {"01": "12", "02": "ABC", "03": "XYZ"}
        raw = subfields.encode(POSITIONAL, values)
        self.assertEqual(raw, "1203ABCXYZ")
        self.assertEqual(subfields.decode(POSITIONAL, raw), values)

    def test_missing_subfields_are_left_out(self):
        self.assertEqual(subfields.encode(POSITIONAL, {"02": "A"}), "01A")
        self.assertEqual(subfields.encode(POSITIONAL, {"03": "XYZ"}), "XYZ")
        self.assertEqual(subfields.encode(POSITIONAL, {"01": "12", "03": "XYZ"}), "12XYZ")

    def test_decode_truncated_message(self):
        self.assertEqual(subfields.decode(POSITIONAL, "12"), {"01": "12"})

    def test_decode_extra_data_fails(self):
        with self.assertRaises(MessageGenerationError):
            subfields.decode(POSITIONAL, "1203ABCXYZ!!")


class TestBitmap(unittest.TestCase):
    def test_roundtrip(self):
        values = {"1": "ABCD", "3": "hello", "8": "42"}
        raw = subfields.encode(BITMAP, values)
        self.assertEqual(raw, "A1" + "ABCD" + "005hello" + "42")  # bits 1, 3 and 8 -> 1010 0001
        self.assertEqual(subfields.decode(BITMAP, raw), values)

    def test_bit_without_definition_fails(self):
        with self.assertRaises(MessageGenerationError):
            subfields.decode(BITMAP, "40XX")  # bit 2 is not in the layout

    def test_invalid_bitmap_ids(self):
        with self.assertRaises(ValueError):
            SubfieldLayout("bad", "bitmap", [sf("9", 1)], bitmap_bits=8)


class TestTokens(unittest.TestCase):
    def test_base24_roundtrip(self):
        values = {"B2": "0123456789", "C0": "ABC"}
        raw = subfields.encode(BASE24, values)
        self.assertEqual(raw, "& 0000300045" + "! B200010 0123456789" + "! C000003 ABC")
        self.assertEqual(subfields.decode(BASE24, raw), values)

    def test_base24_decode_keeps_unknown_tokens(self):
        raw = "& 0000200022" + "! Q100000 "
        self.assertEqual(subfields.decode(BASE24, raw), {"Q1": ""})

    def test_base24_bad_total_length(self):
        with self.assertRaises(MessageGenerationError):
            subfields.decode(BASE24, "& 0000200099! B200001 X")

    def test_custom_roundtrip(self):
        raw = subfields.encode(CUSTOM, {"NX": "123ABCDEF"})
        self.assertEqual(raw, "NX009123ABCDEF")
        self.assertEqual(subfields.decode(CUSTOM, raw), {"NX": "123ABCDEF"})

    def test_token_id_length_checked(self):
        layout = SubfieldLayout("x", "token", [sf("ABC", 5, "...")], token_format="base24")
        with self.assertRaises(MessageGenerationError):
            subfields.encode(layout, {"ABC": "1"})


class TestLeading(unittest.TestCase):
    # A transaction category code, then subelements with a 2-digit id and a 2-digit length.
    TCC_TOKENS = SubfieldLayout("tcc", "token", [sf("42", 7, ".."), sf("43", 32, "..")], leading=[sf("TCC", 1)],
                                token_format={"prefix": "", "id_length": 2, "length_digits": 2, "separator": ""})
    TCC_BITMAP = SubfieldLayout("tccbmp", "bitmap", [sf("2", 3)], bitmap_bits=24, leading=[sf("TCC", 1)])

    def test_tokens_after_leading(self):
        values = {"TCC": "R", "42": "0100", "43": "ABC"}
        raw = subfields.encode(self.TCC_TOKENS, values)
        self.assertEqual(raw, "R42040100" + "4303ABC")
        self.assertEqual(subfields.decode(self.TCC_TOKENS, raw), values)
        self.assertEqual(list(subfields.decode(self.TCC_TOKENS, raw)), ["TCC", "42", "43"])

    def test_leading_only(self):
        self.assertEqual(subfields.decode(self.TCC_TOKENS, subfields.encode(self.TCC_TOKENS, {"TCC": "T"})), {"TCC": "T"})

    def test_leading_is_required(self):
        with self.assertRaises(MessageGenerationError):
            subfields.encode(self.TCC_TOKENS, {"42": "0100"})

    def test_bitmap_after_leading(self):
        raw = subfields.encode(self.TCC_BITMAP, {"TCC": "R", "2": "XYZ"})
        self.assertEqual(raw, "R400000XYZ")  # 24-bit bitmap: 6 hex digits, bit 2 set
        self.assertEqual(subfields.decode(self.TCC_BITMAP, raw), {"TCC": "R", "2": "XYZ"})

    def test_ids_unique_with_leading(self):
        with self.assertRaises(ValueError):
            SubfieldLayout("dup", "positional", [sf("01", 1)], leading=[sf("01", 1)])

    def test_bitmap_width(self):
        with self.assertRaises(ValueError):
            SubfieldLayout("bad", "bitmap", [sf("1", 1)], bitmap_bits=12)

    def test_dict_roundtrip(self):
        self.assertEqual(SubfieldLayout.from_dict(self.TCC_TOKENS.to_dict()), self.TCC_TOKENS)


class TestValidation(unittest.TestCase):
    def test_unknown_subfield(self):
        with self.assertRaises(MessageGenerationError):
            subfields.encode(POSITIONAL, {"99": "x"})

    def test_fixed_length(self):
        with self.assertRaises(MessageGenerationError):
            subfields.encode(POSITIONAL, {"01": "1"})

    def test_numeric_content(self):
        with self.assertRaises(MessageGenerationError):
            subfields.encode(POSITIONAL, {"01": "AB"})

    def test_layout_dict_roundtrip(self):
        for layout in (POSITIONAL, BITMAP, BASE24, CUSTOM):
            self.assertEqual(SubfieldLayout.from_dict(layout.to_dict()), layout)


def _defs(*layouts):
    """Stands in for a network's definitions that offer these layouts on DE-48 and DE-126."""
    by_name = {layout.name: layout for layout in layouts}
    return SimpleNamespace(name="TEST", layout=lambda de_num, name: by_name.get(name))


class TestTemplateAndGenerator(unittest.TestCase):
    def setUp(self):
        self.step = TestMessage(name="m", template_name="t", element_values={
            3: TestCaseValue(TestCaseValueType.FIXED, "000000"),
            48: TestCaseValue(TestCaseValueType.SUBFIELDS, subfields={"01": "12", "02": "AB"}, layout="pos"),
            126: TestCaseValue(TestCaseValueType.SUBFIELDS, subfields={"C0": "ABC"}, layout="b24"),
        })

    def test_template_drops_old_layouts(self):
        template = MessageTemplate.from_dict({
            "name": "t", "mti": "0200", "message_format": "ISO", "required_elements": [3, 48, 126],
            "subfield_layouts": {"48": "pos"}})
        self.assertNotIn("subfield_layouts", template.to_dict())
        self.assertEqual(MessageTemplate.from_dict(template.to_dict()), template)

    def test_missing_layout(self):
        with self.assertRaises(MessageGenerationError):
            subfields.layouts_for_test_message(self.step, _defs(POSITIONAL))

    def test_layout_not_chosen(self):
        step = TestMessage(name="m", template_name="t", element_values={
            48: TestCaseValue(TestCaseValueType.SUBFIELDS, subfields={"01": "12"})})
        with self.assertRaises(MessageGenerationError):
            subfields.layouts_for_test_message(step, _defs(POSITIONAL))

    def test_generate_and_parse_message(self):
        layouts = subfields.layouts_for_test_message(self.step, _defs(POSITIONAL, BASE24))
        self.assertEqual(set(layouts), {48, 126})
        msg = MessageGenerator(subfield_layouts=layouts).generate(self.step, "000001", "0200")
        parsed = ISOMessage.from_bytes(msg.get_message_bytes())
        self.assertEqual(subfields.decode(POSITIONAL, parsed.elements[48].value), {"01": "12", "02": "AB"})
        self.assertEqual(subfields.decode(BASE24, parsed.elements[126].value), {"C0": "ABC"})

    def test_test_message_dict_roundtrip(self):
        self.assertEqual(TestMessage.from_dict(self.step.to_dict()), self.step)
        self.assertEqual(self.step.to_dict()["element_values"]["48"]["layout"], "pos")
        self.assertNotIn("subfields", self.step.to_dict()["element_values"]["3"])
        self.assertNotIn("layout", self.step.to_dict()["element_values"]["3"])


if __name__ == "__main__":
    unittest.main()
