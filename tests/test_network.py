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
