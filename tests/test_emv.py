import unittest
from datetime import date
from types import SimpleNamespace

from core.models import Card, CardEMVData, MessageTemplate, TestCaseValue, TestMessage
from core.types import CardType, TestCaseValueType
from lib import emv
from lib.exceptions import MessageGenerationError
from lib.message_generator import MessageGenerator

IMK = "0123456789ABCDEFFEDCBA9876543210"
PAN = "4566123478940001"
TAGS = {"9F02": "000000001000", "9F03": "000000000000", "9F1A": "0840", "95": "0000000000", "5F2A": "0840",
        "9A": "261206", "9C": "00", "9F37": "1A2B3C4D", "82": "1800", "9F36": "0001"}


class TestArqc(unittest.TestCase):
    def test_matches_ddl_parser_for_every_scheme(self):
        # Values calculated with ddl-parser's Verify ARQC for the same inputs.
        expected = {
            "visa10": ("06010A03A00000", "5E1CAFE97F5D5382"),
            "visa18": ("06011203A00000", "995434868C6D5E39"),
            "mc10": ("0110A0000000000000000000000000000000", "D99A63D8BA60F12E"),
            "mc11": ("0111A0000000000000001122334455667700", "A3481280B1855583"),
            "mc14": ("0114A0000000000000000000000000000000", "984F0F1026992C39"),
            "mc15": ("0115A0000000000000001122334455667700", "F617EDF34FBCD8CF"),
        }
        for scheme, (iad, arqc) in expected.items():
            with self.subTest(scheme=scheme):
                self.assertEqual(emv.arqc(IMK, PAN, "00", scheme, {**TAGS, "9F10": iad}), arqc)

    def test_scheme_from_card_type_and_version(self):
        self.assertEqual(emv.scheme_for("VISA", ""), "visa10")
        self.assertEqual(emv.scheme_for("VISA", "12"), "visa18")
        self.assertEqual(emv.scheme_for("MASTERCARD", "14"), "mc14")
        with self.assertRaises(ValueError): emv.scheme_for("AMEX", "")
        with self.assertRaises(ValueError): emv.scheme_for("VISA", "99")

    def test_chip_entry_modes(self):
        self.assertTrue(emv.is_chip_entry("051"))
        self.assertTrue(emv.is_chip_entry("071"))
        self.assertFalse(emv.is_chip_entry("901"))
        self.assertFalse(emv.is_chip_entry(""))

    def test_atc_wraps(self):
        self.assertEqual(emv.next_atc("0001"), "0002")
        self.assertEqual(emv.next_atc("00FF"), "0100")
        self.assertEqual(emv.next_atc("FFFF"), "0000")


def visa_card(ac_key=IMK):
    return Card(name="chip", pan=PAN, expiry_date="2912", card_type=CardType.VISA,
                emv_data=CardEMVData(aid="A0000000031010", atc="0001", ac_key=ac_key))


class TestBuildDe55(unittest.TestCase):
    def test_tags_and_cryptogram(self):
        de55 = emv.build_de55(visa_card(), "000000001000", "840", "840", "000000", un="1A2B3C4D", today=date(2026, 12, 6))
        self.assertTrue(de55.startswith("9F0206000000001000" "9F0306000000000000" "9F1A020840"))
        self.assertIn("9F10070601" "0A03A00000", de55)
        self.assertIn("9F2608" "5E1CAFE97F5D5382", de55)  # the visa10 vector above
        self.assertTrue(de55.endswith("9F270180" "8407A0000000031010" "5F340100"))

    def test_card_without_ac_key_fails(self):
        with self.assertRaises(ValueError):
            emv.build_de55(visa_card(ac_key=""), "1000", "840", "840", "00")


class TestGeneratorDe55(unittest.TestCase):
    def setUp(self):
        self.card = visa_card(); self.saved = []
        self.context = SimpleNamespace(
            message_template_manager=SimpleNamespace(data=[MessageTemplate(name="req", mti="0200", message_format="ISO",
                                                                           required_elements=[3, 4, 22, 49, 55])]),
            subfield_layout_manager=SimpleNamespace(data=[]),
            card_manager=SimpleNamespace(data=[self.card], save=lambda: self.saved.append(1)),
            get_next_stan=lambda: "000001")

    def request(self, entry_mode, card_name="chip"):
        tm = TestMessage(name="req", template_name="req", card_name=card_name, element_values={
            3: TestCaseValue(TestCaseValueType.FIXED, "000000"), 4: TestCaseValue(TestCaseValueType.FIXED, "000000001000"),
            22: TestCaseValue(TestCaseValueType.FIXED, entry_mode), 49: TestCaseValue(TestCaseValueType.FIXED, "840"),
            55: TestCaseValue(TestCaseValueType.CALCULATED)})
        return MessageGenerator.generate_request(self.context, tm)

    def test_chip_request_carries_de55_and_counts_the_atc(self):
        message = self.request("051")
        de55 = message.elements[55].value
        self.assertIn("9F36020001", de55)  # the ATC the cryptogram was made with
        self.assertRegex(de55, "9F2608[0-9A-F]{16}9F270180")
        self.assertEqual(self.card.emv_data.atc, "0002")
        self.assertEqual(self.saved, [1])

    def test_non_chip_request_leaves_de55_out(self):
        message = self.request("901")
        self.assertNotIn(55, message.elements)
        self.assertEqual(self.card.emv_data.atc, "0001")

    def test_chip_request_without_card_fails(self):
        with self.assertRaises(MessageGenerationError):
            self.request("071", card_name="")


if __name__ == "__main__":
    unittest.main()
