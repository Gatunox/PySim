import unittest
from types import SimpleNamespace

from core.models import MessageTemplate, TestCaseValue, TestMessage
from core.types import TestCaseValueType
from lib.iso_message import ISOMessage
from lib.iso_elements import ISOElementFactory
from lib.message_generator import MessageGenerator
from lib.sequence_runner import (delay_seconds, delay_step, step_label, is_response_mti, plan_steps, validate_message, step_arrow, step_mti,
                                 ANY_RESPONSE, APPROVE, DECLINE)


def msg(mti, **elements):
    m = ISOMessage(mti)
    for de, value in elements.items():
        m.add_data_element(ISOElementFactory().get_element(int(de[2:]), value))
    return m


class TestPlanSteps(unittest.TestCase):
    def test_response_mtis(self):
        self.assertTrue(is_response_mti("0210"))
        self.assertTrue(is_response_mti("0430"))
        self.assertFalse(is_response_mti("0200"))
        self.assertFalse(is_response_mti("0420"))

    def test_request_followed_by_response_is_a_pair(self):
        self.assertEqual(plan_steps(["0200", "0210", "0800", "0810"]),
                         [("pair", 0, 1), ("pair", 2, 3)])

    def test_request_without_response_and_orphan_response(self):
        self.assertEqual(plan_steps(["0200", "0200", "0210", "0210"]),
                         [("single", 0, None), ("pair", 1, 2), ("orphan", 3, None)])

    def test_unknown_mti_is_run_alone(self):
        self.assertEqual(plan_steps([None, "0210", "0200"]),
                         [("single", 0, None), ("orphan", 1, None), ("single", 2, None)])


class TestWildcardsAndDirection(unittest.TestCase):
    def test_wildcard_stands_for_the_response(self):
        self.assertEqual(plan_steps(["0200", ANY_RESPONSE, "0200", APPROVE, ANY_RESPONSE]),
                         [("pair", 0, 1), ("pair", 2, 3), ("orphan", 4, None)])

    def test_consecutive_requests_run_alone(self):
        self.assertEqual(plan_steps(["0200", "0200", "0200"]),
                         [("single", 0, None), ("single", 1, None), ("single", 2, None)])

    def test_arrow_follows_role_and_mti(self):
        self.assertEqual([step_arrow("acquirer", m) for m in ("0200", "0210", ANY_RESPONSE)], ["←", "→", "→"])
        self.assertEqual([step_arrow("issuer", m) for m in ("0200", "0210", APPROVE, DECLINE)], ["→", "←", "←", "←"])
        self.assertEqual(step_arrow("acquirer", None), " ")

    def test_step_mti(self):
        tms = [TestMessage(name="buy", template_name="t")]
        templates = [MessageTemplate(name="t", mti="0200", message_format="ISO", required_elements=[])]
        self.assertEqual(step_mti("buy", tms, templates), "0200")
        self.assertEqual(step_mti(APPROVE, tms, templates), APPROVE)
        self.assertIsNone(step_mti("missing", tms, templates))


class TestDelay(unittest.TestCase):
    def test_delay_steps(self):
        self.assertEqual(delay_step(5), "* Delay 5s")
        self.assertEqual(delay_seconds("* Delay 5s"), 5)
        self.assertIsNone(delay_seconds("* Delay 5"))
        self.assertIsNone(delay_seconds("buy"))
        self.assertEqual(step_label("* Delay 5s", "acquirer", [], []), "  * Delay 5s")  # no arrow, not 'not found'
        self.assertEqual([kind for kind, _, _ in plan_steps(["0200", None, "0200", "0210"])], ["single", "single", "pair"])


class TestEchoResponse(unittest.TestCase):
    def test_approve(self):
        response = ISOMessage.create_echo_response(msg("0200", de7="0101000000", de11="000123", de38="ABCDEF"))
        self.assertEqual(response.mti, "0210")
        self.assertEqual(response.elements[39].value, "00")
        self.assertEqual(len(response.elements[38].value), 6)
        self.assertNotEqual(response.elements[38].value, "ABCDEF")
        self.assertNotEqual(response.elements[7].value, "0101000000")
        self.assertEqual(response.elements[11].value, "000123")

    def test_decline_has_no_authorization_code(self):
        response = ISOMessage.create_echo_response(msg("0420", de11="000123", de38="ABCDEF"), "05")
        self.assertEqual(response.mti, "0430")
        self.assertEqual(response.elements[39].value, "05")
        self.assertNotIn(38, response.elements)
        self.assertNotIn(7, response.elements)


RESPONSE_TM = TestMessage(name="resp", template_name="resp", element_values={
    3: TestCaseValue(TestCaseValueType.COPY),
    7: TestCaseValue(TestCaseValueType.CALCULATED),
    11: TestCaseValue(TestCaseValueType.CALCULATED),
    39: TestCaseValue(TestCaseValueType.FIXED, "00"),
})


class TestValidateMessage(unittest.TestCase):
    def expected(self):
        return msg("0210", de3="000000", de7="1205101010", de11="000123", de39="00")

    def test_pass_ignores_calculated_values(self):
        received = msg("0210", de3="000000", de7="0101000000", de11="000123", de39="00")
        self.assertEqual(validate_message(self.expected(), received, RESPONSE_TM), ("Pass", ""))

    def test_fixed_value_mismatch_fails(self):
        received = msg("0210", de3="000000", de7="1205101010", de11="000123", de39="05")
        self.assertEqual(validate_message(self.expected(), received, RESPONSE_TM), ("Fail", "Mismatched: DE-39"))

    def test_stan_and_mti_are_always_compared(self):
        received = msg("0230", de3="000000", de7="1205101010", de11="000999", de39="00")
        status, detail = validate_message(self.expected(), received, RESPONSE_TM)
        self.assertEqual(status, "Fail")
        self.assertEqual(detail, "Mismatched: MTI 0230, expected 0210, DE-11")

    def test_missing_and_extra_elements_warn(self):
        received = msg("0210", de3="000000", de11="000123", de39="00", de41="TERM0001")
        self.assertEqual(validate_message(self.expected(), received, RESPONSE_TM),
                         ("Warning", "Missing: DE-7; Extra: DE-41"))


class TestGenerateExpected(unittest.TestCase):
    def setUp(self):
        self.stans = []
        self.context = SimpleNamespace(
            message_template_manager=SimpleNamespace(data=[MessageTemplate(name="resp", mti="0210", message_format="ISO",
                                                                           required_elements=[3, 7, 11, 39])]),
            get_next_stan=lambda: self.stans.append(1) or "999999")

    def test_response_uses_request_stan_and_copies(self):
        request = msg("0200", de3="000000", de11="000123")
        response = MessageGenerator.generate_response(self.context, RESPONSE_TM, request)
        self.assertEqual(response.mti, "0210")
        self.assertEqual(response.elements[11].value, "000123")
        self.assertEqual(response.elements[3].value, "000000")
        self.assertEqual(self.stans, [])

    def test_expected_message_does_not_use_up_a_stan(self):
        tm = TestMessage(name="resp", template_name="resp", element_values={11: TestCaseValue(TestCaseValueType.CALCULATED)})
        expected = MessageGenerator.generate_expected(self.context, tm, "000777")
        self.assertEqual(expected.elements[11].value, "000777")
        self.assertEqual(self.stans, [])


if __name__ == "__main__":
    unittest.main()


class TestSequenceResult(unittest.TestCase):
    def test_the_worst_step_decides(self):
        from lib.sequence_runner import sequence_result
        self.assertEqual(sequence_result(["Sent", "Received - Pass"]), "Pass")
        self.assertEqual(sequence_result(["Sent", "Received - Warning", "Sent", "Received - Pass"]), "Warning")
        self.assertEqual(sequence_result(["Sent", "Received - Warning", "Sent", "Received - Fail"]), "Fail")
        self.assertEqual(sequence_result(["Sent", "Received - Fail", "Failed: Timeout", "Pending"]), "Failed: Timeout")
        self.assertEqual(sequence_result(["Sent", "Cancelled", "Pending"]), "Cancelled")
        self.assertEqual(sequence_result(["Sent", "Sent", "Skipped: issuer only"]), "Pass")


class TestMatching(unittest.TestCase):
    def test_a_reply_is_a_response_with_the_request_stan(self):
        from lib.sequence_runner import is_reply
        request = msg("0200", de11="000123")
        self.assertTrue(is_reply(request, msg("0210", de11="000123")))
        self.assertTrue(is_reply(request, msg("0110", de11="000123")))  # taken, then validated as Fail
        self.assertFalse(is_reply(request, msg("0210", de11="000999")))
        self.assertFalse(is_reply(request, msg("0800", de11="000123")))  # an echo test is not the reply
        self.assertFalse(is_reply(request, msg("0210")))
        self.assertTrue(is_reply(msg("0200"), msg("0210", de11="000001")))

    def test_an_issuer_waits_for_requests_only(self):
        from lib.sequence_runner import is_awaited_request
        self.assertTrue(is_awaited_request("0200", msg("0200", de11="000001")))
        self.assertTrue(is_awaited_request("0200", msg("0100", de11="000001")))  # taken, then validated as Fail
        self.assertFalse(is_awaited_request("0200", msg("0210", de11="000001")))
        self.assertFalse(is_awaited_request("0200", msg("0800", de11="000001")))
        self.assertTrue(is_awaited_request("0800", msg("0800", de11="000001")))
