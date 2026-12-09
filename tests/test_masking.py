import logging
import unittest
from unittest import mock

from core import network
from lib import log
from lib.iso_elements import ISODataElement
from lib.iso_message import ISOMessage
from lib.transaction_logger import _format_transaction_body

PAN = "4566123478940001"
TRACK2 = "4566123478940001=29121010000000000000"
TRACK1 = "B4566123478940001^DOE/JOHN^2912101000000000000000"
PIN_BLOCK = "77B1C65BCDD86F57"


class Masked(unittest.TestCase):
    def setUp(self):
        self.was = log.mask_card_data
        log.set_mask_card_data(True)

    def tearDown(self):
        log.set_mask_card_data(self.was)


class TestMaskers(Masked):
    def test_pan_keeps_first_6_and_last_4(self):
        self.assertEqual(log.mask_pan(PAN), "456612******0001")
        self.assertEqual(log.mask_pan("1234567890"), "**********")

    def test_tracks_keep_the_masked_pan_and_the_separator(self):
        self.assertEqual(log.mask_track(TRACK2), "456612******0001=2912101" + "*" * 13)
        self.assertEqual(log.mask_track(TRACK1), "B456612******0001^********^2912101" + "*" * 15)
        self.assertEqual(log.mask_track("4566123478940001D2912"), "456612******0001D2912")

    def test_loggable_masks_only_card_data(self):
        self.assertEqual(log.loggable(52, PIN_BLOCK), "*" * 16)
        self.assertEqual(log.loggable(4, "000000001000"), "000000001000")
        log.set_mask_card_data(False)
        self.assertEqual(log.loggable(2, PAN), PAN)


class TestLogs(Masked):
    def test_transaction_log_masks_both_sides(self):
        request = ISOMessage("0200")
        for number, value in ((2, PAN), (35, TRACK2), (52, PIN_BLOCK), (11, "000123")):
            request.add_data_element(ISODataElement(number, value))
        response = ISOMessage("0210")
        response.add_data_element(ISODataElement(2, PAN))
        body = _format_transaction_body(request, response)
        for secret in (PAN, TRACK2, PIN_BLOCK):
            self.assertNotIn(secret, body)
        self.assertIn("456612******0001", body)
        self.assertIn("000123", body)
        self.assertIn("=", body.splitlines()[1])  # DE-2 still compares the real values

    def test_raw_hex_is_hidden(self):
        self.assertEqual(network.raw_hex(b"\x01\x02"), "hidden, 2 bytes (card data is masked)")
        log.set_mask_card_data(False)
        self.assertEqual(network.raw_hex(b"\x01\x02"), "0102")


class TestTraceCalls(unittest.TestCase):
    def test_no_caller_lookup_unless_trace_is_on(self):
        class Thing:
            @log.trace_calls
            def ping(self):
                return "pong"
        logger = logging.getLogger(Thing.__module__)
        old = logger.level
        logger.setLevel(logging.INFO)
        try:
            with mock.patch.object(log.sys, "_getframe") as getframe:
                self.assertEqual(Thing().ping(), "pong")
            getframe.assert_not_called()
            logger.setLevel(log.TRACE_LEVEL_NUM)
            with self.assertLogs(logger, level=log.TRACE_LEVEL_NUM) as logs:
                Thing().ping()
            self.assertIn("ping - Called from - test_masking.py:", logs.output[0])
        finally:
            logger.setLevel(old)


if __name__ == "__main__":
    unittest.main()
