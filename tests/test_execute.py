"""Execute's pairing, end to end: requests sent and replies taken, issuer requests answered, echoes and strays set apart;
and Context's network events. A fake host stands in for the socket."""
import itertools
import queue
import unittest
from types import SimpleNamespace
from unittest import mock

from cli.execute_menu_state import ExecuteMenuState
from core.Context import Context
from core.models import MessageTemplate, TestCaseValue, TestMessage, TestSequence
from core.types import TestCaseValueType as V
from lib.formats import ISO
from lib.iso_elements import ISOElementFactory
from lib.iso_message import ISOMessage
from lib.sequence_runner import ANY_RESPONSE, APPROVE, delay_step

TEMPLATES = [MessageTemplate(name="req", mti="0200", message_format="ISO", required_elements=[3, 4, 11, 41]),
             MessageTemplate(name="resp", mti="0210", message_format="ISO", required_elements=[3, 4, 11, 39, 41])]
REQUEST = TestMessage(name="buy", template_name="req", element_values={
    3: TestCaseValue(V.FIXED, "000000"), 4: TestCaseValue(V.FIXED, "000000001000"),
    11: TestCaseValue(V.CALCULATED), 41: TestCaseValue(V.FIXED, "TERM0001")})
RESPONSE = TestMessage(name="buy ok", template_name="resp", element_values={
    3: TestCaseValue(V.COPY), 4: TestCaseValue(V.COPY), 11: TestCaseValue(V.CALCULATED),
    39: TestCaseValue(V.FIXED, "00"), 41: TestCaseValue(V.COPY)})


def message(mti, **elements):
    m = ISOMessage(mti)
    for de, value in elements.items():
        m.add_data_element(ISOElementFactory().get_element(int(de[2:]), value))
    return m


def reply_to(request, de39="00", stan=None):
    e = {n: request.elements[n].value for n in (3, 4, 11, 41)}
    return message("0210", de3=e[3], de4=e[4], de11=stan or e[11], de39=de39, de41=e[41])


ECHO = message("0800", de7="1208153000", de11="900001", de70="301")


class FakeHost:
    """The simulator and the host behind it: `on_request` returns what the host sends back for each message."""
    def __init__(self, on_request=lambda request: []):
        self.received, self.sent, self.echoes, self.on_request = [], [], [], on_request
        self.run_active, self.echo_format = False, None

    def get_received_message(self):
        return self.received.pop(0) if self.received else None

    def send(self, data):
        request = ISO.unpack(data); self.sent.append(request)
        self.received += [ISO.pack(m) for m in self.on_request(request)]

    def requeue(self, messages):
        self.received[:0] = messages

    def answer_echo(self, request, message_format):
        self.echoes.append(request.elements[11].value)


def context(host):
    stans = iter(range(1, 1000))
    return SimpleNamespace(
        test_message_manager=SimpleNamespace(data=[REQUEST, RESPONSE]), message_template_manager=SimpleNamespace(data=TEMPLATES),
        card_manager=SimpleNamespace(data=[]), get_next_stan=lambda: f"{next(stans):06d}", simulator=host,
        is_connected=lambda: True, process_network_events=lambda: None, send_message=host.send)


@mock.patch("cli.execute_menu_state.log_transaction")  # no files under logs/
@mock.patch("cli.execute_menu_state.time.sleep")  # the wait loops poll without pausing
class TestExecutePairing(unittest.TestCase):
    def run_sequence(self, host, steps, role="acquirer", timeout=1):
        state = ExecuteMenuState(); state.headless = True
        state.active_sequence = TestSequence(name="g.s.seq", steps=steps, role=role); state.execution_role = role
        state.timeout_option, state.custom_timeout = "custom", timeout
        state._run_repetitions(context(host))
        return state

    def test_the_reply_with_the_request_stan_is_taken(self, *_):
        host = FakeHost(lambda r: [reply_to(r, stan="999999"), ECHO, reply_to(r)])  # a stray reply, an echo, the reply
        state = self.run_sequence(host, ["buy", "buy ok"])
        self.assertEqual(state.step_statuses, {0: "Sent", 1: "Received - Pass"})
        self.assertEqual((state.ignored, state.echoes, host.echoes), (1, 1, ["900001"]))
        self.assertFalse(host.run_active)  # set back when the run ends
        self.assertIs(host.echo_format, ISO)  # echoes between runs take the last run's format

    def test_a_different_value_fails_and_any_response_passes(self, *_):
        self.assertEqual(self.run_sequence(FakeHost(lambda r: [reply_to(r, de39="05")]), ["buy", "buy ok"]).step_statuses[1],
                         "Received - Fail")
        self.assertEqual(self.run_sequence(FakeHost(lambda r: [reply_to(r, de39="05")]), ["buy", ANY_RESPONSE]).step_statuses[1],
                         "Received - Pass")

    def test_no_reply_times_out_and_the_rest_stays_pending(self, *_):
        with mock.patch("cli.execute_menu_state.time.time", side_effect=range(0, 10000, 1)):
            state = self.run_sequence(FakeHost(), ["buy", "buy ok", "buy", "buy ok"])
        self.assertEqual(state.step_statuses, {0: "Failed: Timeout", 1: "Pending", 2: "Pending", 3: "Pending"})
        self.assertIn("Timeout waiting for response", state.error)

    def test_echoes_waiting_before_a_request_are_answered_not_paired(self, *_):
        host = FakeHost(lambda r: [reply_to(r)])
        host.received.append(ISO.pack(ECHO))
        state = self.run_sequence(host, ["buy", "buy ok"])
        self.assertEqual((state.step_statuses[1], host.echoes), ("Received - Pass", ["900001"]))

    def test_issuer_answers_the_request_it_waits_for(self, *_):
        host = FakeHost()
        request = message("0200", de3="000000", de4="000000001000", de11="000555", de41="TERM0001")
        host.received += [ISO.pack(ECHO), ISO.pack(reply_to(request)), ISO.pack(request)]  # an echo, a response, the request
        state = self.run_sequence(host, ["buy", APPROVE], role="issuer")
        self.assertEqual(state.step_statuses, {0: "Received - Pass", 1: "Sent"})
        answer = host.sent[0]
        self.assertEqual((answer.mti, answer.elements[11].value, answer.elements[39].value), ("0210", "000555", "00"))
        self.assertEqual((state.ignored, host.echoes), (1, ["900001"]))

    def test_a_delay_pauses_answers_echoes_and_keeps_the_request(self, *_):
        host = FakeHost()
        request = message("0200", de3="000000", de4="000000001000", de11="000555", de41="TERM0001")
        host.received += [ISO.pack(ECHO), ISO.pack(request)]
        clock = itertools.count(0, 0.5)
        with mock.patch("cli.execute_menu_state.time.time", lambda: next(clock)):
            state = ExecuteMenuState(); state.last_format = ISO
            state.headless = True; state.active_sequence = TestSequence(name="g.s.seq", steps=[delay_step(3), "buy", APPROVE], role="issuer")
            state.execution_role = "issuer"; state.timeout_option, state.custom_timeout = "custom", 60
            state._run_repetitions(context(host))
        self.assertEqual(state.step_statuses, {0: "Done", 1: "Received - Pass", 2: "Sent"})  # the request waited out the delay
        self.assertEqual(host.echoes, ["900001"])  # answered during the delay

    def test_stopping_during_a_delay_cancels_the_run(self, *_):
        state = ExecuteMenuState(); state.headless = True
        state.active_sequence = TestSequence(name="g.s.seq", steps=[delay_step(60), "buy"]); state.execution_role = "acquirer"
        with mock.patch.object(state, "_poll_for_stop_command", return_value=True):
            state._run_repetitions(context(FakeHost()))
        self.assertEqual(state.step_statuses, {0: "Cancelled", 1: "Pending"})


class TestNetworkEvents(unittest.TestCase):
    def context(self, connection_type):
        simulator = mock.Mock(); simulator.connection = SimpleNamespace(connection_type=connection_type, ip="0.0.0.0", port=2235)
        ctx = SimpleNamespace(event_queue=queue.Queue(), simulator=simulator, is_connected_flag=False, connection_info="",
                              error_message="", disconnect=mock.Mock())
        ctx.clear_error = lambda: setattr(ctx, "error_message", "")
        return ctx

    def events(self, ctx, *events):
        for event in events: ctx.event_queue.put(event)
        Context.process_network_events(ctx)

    def test_a_server_keeps_listening_after_its_client_leaves(self):
        ctx = self.context("server")
        self.events(ctx, ("listening", "0.0.0.0:2235"), ("connected", "127.0.0.1:5000"))
        self.assertEqual((ctx.is_connected_flag, ctx.connection_info), (True, "Accepted client 127.0.0.1:5000"))
        self.events(ctx, ("disconnected", "Connection closed by peer"))
        self.assertEqual((ctx.is_connected_flag, ctx.connection_info), (False, "Listening on 0.0.0.0:2235"))
        ctx.disconnect.assert_not_called()

    def test_a_client_disconnects_and_an_error_stops_the_thread(self):
        ctx = self.context("client")
        self.events(ctx, ("connected", "127.0.0.1:2235"))
        self.assertEqual(ctx.connection_info, "Connected to 127.0.0.1:2235")
        self.events(ctx, ("disconnected", ""))
        ctx.disconnect.assert_called_once()
        simulator = ctx.simulator
        self.events(ctx, ("connection_error", "[Errno 61] Connection refused"))
        simulator.stop.assert_called_once()
        self.assertEqual((ctx.simulator, ctx.is_connected_flag, ctx.error_message), (None, False, "[Errno 61] Connection refused"))
