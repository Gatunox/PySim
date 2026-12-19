import os
import tempfile
import unittest
from datetime import datetime

from core.data_manager import BaseManager
from core.models import Bank, TestCaseValue, TestMessage
from core.types import TestCaseValueType as T
from lib.exceptions import MessageGenerationError
from lib.iso_message import ISOMessage
from lib.iso_elements import ISOElementFactory
from lib.definitions import ISO
from lib.message_generator import MessageGenerator
from lib import validators as v


def request(**elements):
    msg, factory = ISOMessage("0200", ISO), ISOElementFactory(ISO)
    for de, value in elements.items():
        msg.add_data_element(factory.get_element(int(de[2:]), value))
    return msg


def generate(values, previous=None, stan="000042"):
    step = TestMessage("t", "tpl", element_values={de: TestCaseValue(t, val) for de, (t, val) in values.items()})
    return MessageGenerator(previous_request=previous).generate(step, stan, "0210").elements


class TestMessageGenerator(unittest.TestCase):
    def test_fixed_and_calculated(self):
        e = generate({3: (T.FIXED, "000000"), 7: (T.CALCULATED, ""), 11: (T.CALCULATED, ""), 12: (T.CALCULATED, ""), 13: (T.CALCULATED, "")})
        self.assertEqual(e[3].value, "000000")
        self.assertEqual(e[11].value, "000042")  # the STAN it is given
        self.assertEqual(len(e[7].value), 10)
        self.assertEqual(e[13].value, datetime.now().strftime("%m%d"))
        self.assertEqual(len(e[12].value), 6)

    def test_copy_and_increment_from_the_request(self):
        e = generate({37: (T.COPY, ""), 11: (T.INCREMENT, "")}, request(de37="123456789012", de11="000099"))
        self.assertEqual(e[37].value, "123456789012")
        self.assertEqual(e[11].value, "000100")  # keeps the width

    def test_copy_of_a_missing_element_fails(self):
        with self.assertRaises(MessageGenerationError) as err:
            generate({37: (T.COPY, "")}, request(de11="000099"))
        self.assertEqual(err.exception.short_message, "COPY failed for DE-37")

    def test_increment_of_a_missing_element_fails(self):
        with self.assertRaises(MessageGenerationError):
            generate({11: (T.INCREMENT, "")}, request(de37="123456789012"))

    def test_random_has_the_fixed_length(self):
        value = generate({37: (T.RANDOM, "")})[37].value
        self.assertEqual(len(value), 12)
        self.assertTrue(value.isdigit())


class TestManagers(unittest.TestCase):
    def test_add_update_delete_and_reload(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "banks.json")
            m = BaseManager(path, Bank)
            m.add_or_update(Bank("A", "0001"), "name")
            m.add_or_update(Bank("B", "0002"), "name")
            m.add_or_update(Bank("A", "0009"), "name")  # same name: replaced, not added
            m.save()
            again = BaseManager(path, Bank); again.load()
            self.assertEqual(again.data, [Bank("A", "0009"), Bank("B", "0002")])
            again.delete_item("A", "name")  # saves
            last = BaseManager(path, Bank); last.load()
            self.assertEqual(last.data, [Bank("B", "0002")])


class TestValidators(unittest.TestCase):
    def assertRejects(self, func, value, message=None):
        with self.assertRaises(ValueError) as err:
            func(value)
        if message: self.assertIn(message, str(err.exception))

    def test_processing_code(self):
        self.assertTrue(v.is_iso_processing_code("000000"))
        self.assertRejects(v.is_iso_processing_code, "00000", "6 digits")
        self.assertRejects(v.is_iso_processing_code, "101010", "Transaction code '10' is not a defined code.")

    def test_pan_and_expiry(self):
        self.assertTrue(v.is_valid_pan("4000123456789010"))
        self.assertRejects(v.is_valid_pan, "4000")
        future = f"{(datetime.now().year + 2) % 100:02d}12"
        self.assertTrue(v.is_valid_expiry(future))
        self.assertRejects(v.is_valid_expiry, "2013", "Invalid month")
        self.assertTrue(v.is_valid_expiry(f"{(datetime.now().year - 1) % 100:02d}12"))  # expired cards are tested too
        self.assertTrue(v.is_expired(f"{(datetime.now().year - 1) % 100:02d}12"))
        self.assertFalse(v.is_expired(future))
        from lib.colors import paint_message
        self.assertNotIn("Error", paint_message("Warning: the card expired (2401).", 80))

    def test_codes(self):
        self.assertTrue(v.is_valid_pos_entry_mode("051"))
        self.assertRejects(v.is_valid_pos_entry_mode, "061", "PAN Entry Mode")
        self.assertRejects(v.is_valid_pos_entry_mode, "053", "PIN Entry Capability")
        self.assertTrue(v.is_valid_currency_code_numeric("840"))
        self.assertRejects(v.is_valid_currency_code_numeric, "123")
        self.assertTrue(v.is_valid_mcc("0742"))
        self.assertRejects(v.is_valid_mcc, "742")

    def test_date_mmdd(self):
        self.assertTrue(v.is_valid_date_mmdd("0229"))  # every leap year has one
        self.assertRejects(v.is_valid_date_mmdd, "0230", "not a valid calendar date")
        self.assertRejects(v.is_valid_date_mmdd, "1301")


if __name__ == "__main__":
    unittest.main()
