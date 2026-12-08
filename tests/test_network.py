import queue
import socket
import struct
import threading
import time
import unittest

from core.models import ConnectionValue
from core.network import IsoSimulator


def simulator(connection_type="client"):
    connection = ConnectionValue(name="t", connection_type=connection_type, ip="127.0.0.1", port=2999)
    return IsoSimulator(connection, queue.Queue())


class TestTakeMessages(unittest.TestCase):
    def test_whole_messages_are_taken_and_a_partial_one_stays(self):
        sim = simulator()
        buffer = bytearray(struct.pack(">H", 3) + b"abc" + struct.pack(">H", 2) + b"de" + struct.pack(">H", 5) + b"fg")
        self.assertEqual(sim.take_messages(buffer), [b"abc", b"de"])
        self.assertEqual(bytes(buffer), struct.pack(">H", 5) + b"fg")
        buffer.extend(b"hij")
        self.assertEqual(sim.take_messages(buffer), [b"fghij"])
        self.assertEqual(buffer, bytearray())

    def test_half_a_header_waits(self):
        buffer = bytearray(b"\x00")
        self.assertEqual(simulator().take_messages(buffer), [])
        self.assertEqual(buffer, bytearray(b"\x00"))


class TestMessageLoop(unittest.TestCase):
    def run_loop(self, sim, pieces):
        ours, theirs = socket.socketpair()
        ours.setblocking(False)
        sim.running = True
        thread = threading.Thread(target=sim._message_loop, args=(ours,))
        thread.start()
        for piece in pieces:
            theirs.sendall(piece); time.sleep(0.05)
        time.sleep(0.1)
        return ours, theirs, thread

    def test_a_message_split_by_the_network_arrives_whole_and_the_connection_stays_up(self):
        sim = simulator()
        message = struct.pack(">H", 20) + b"0200" + b"X" * 16
        ours, theirs, thread = self.run_loop(sim, [message[:1], message[1:7], message[7:], message * 12])
        sim.running = False; thread.join(2); ours.close(); theirs.close()
        self.assertEqual(list(sim.recv_queue), [message[2:]] * 13)  # none dropped either
        self.assertTrue(sim.event_queue.empty())  # no error

    def test_a_lost_client_is_a_disconnection_in_server_mode(self):
        sim = simulator("server")
        ours, theirs, thread = self.run_loop(sim, [])
        theirs.close(); thread.join(3); ours.close()
        self.assertEqual(sim.event_queue.get_nowait()[0], "disconnected")


if __name__ == "__main__":
    unittest.main()


class TestEcho(unittest.TestCase):
    def echo_request(self):
        from lib.formats import ISO
        from lib.iso_elements import ISOElementFactory
        from lib.iso_message import ISOMessage
        message = ISOMessage("0800")
        for de, value in ((7, "1208153000"), (11, "000123"), (70, "301")):
            message.add_data_element(ISOElementFactory().get_element(de, value))
        return ISO, ISO.pack(message)

    def test_between_runs_an_0800_is_answered_in_the_last_runs_format(self):
        sim = simulator()
        iso, data = self.echo_request()
        self.assertFalse(sim._took_echo(data))  # before the first run, Execute gets it
        sim.echo_format = iso
        sim.run_active = True
        self.assertFalse(sim._took_echo(data))  # during a run too
        sim.run_active = False
        self.assertTrue(sim._took_echo(data))
        reply = iso.unpack(sim.send_queue.popleft()[sim.header_size:])
        self.assertEqual(reply.mti, "0810")
        self.assertEqual({n: reply.elements[n].value for n in (11, 39, 70)}, {11: "000123", 39: "00", 70: "301"})
        self.assertNotIn(38, reply.elements)

    def test_other_messages_are_not_taken(self):
        sim = simulator()
        iso, _ = self.echo_request()
        sim.echo_format = iso
        self.assertFalse(sim._took_echo(b"garbage"))
