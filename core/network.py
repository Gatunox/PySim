# file: core/network.py (Corrected for Client and Server modes)

import socket
import select
import collections
import threading
import queue
import logging
import struct
import time
from .models import ConnectionValue
from lib import log
from lib.log import trace_calls
from lib.iso_message import ISOMessage

logger = logging.getLogger(__name__)


def raw_hex(data: bytes) -> str:
    """`data` in hex for the log; hidden while card data is masked, since it holds the PAN and tracks."""
    return f"hidden, {len(data)} bytes (card data is masked)" if log.mask_card_data else data.hex().upper()

class IsoSimulator(threading.Thread):
    @trace_calls
    def __init__(self, connection: ConnectionValue, event_queue: queue.Queue):
        super().__init__()
        self.connection = connection
        self.event_queue = event_queue
        self.send_queue = collections.deque()
        self.recv_queue = collections.deque()  # whole messages received, oldest first; none is dropped
        self.sock = None
        self.client_sock = None  # Will hold the connection from an accepted client in server mode
        self.running = False
        self.peer_name = ""
        self.run_active = False  # while Execute runs a sequence, it reads every message itself
        self.echo_format = None  # the wire format of the last run: echo requests (0800) that come between runs get it

        self.header_prefix = '<' if self.connection.header_endianness == 'little' else '>'
        self.header_type = 'H' if self.connection.header_format == '2H' else 'I'
        self.struct_format = f"{self.header_prefix}{self.header_type}"
        self.header_size = struct.calcsize(self.struct_format)

    @trace_calls
    def requeue(self, messages: list[bytes]):
        """Puts messages taken from the receive queue back at its front, in their order."""
        self.recv_queue.extendleft(reversed(messages))

    def get_received_message(self) -> bytes | None:
        """Pops and returns the oldest message from the receive queue if available."""
        if self.recv_queue:
            return self.recv_queue.popleft()
        return None

    @trace_calls
    def run(self):
        """Main thread entry point. Dispatches to client or server mode."""
        self.running = True
        if self.connection.connection_type == 'client':
            self._run_client_mode()
        elif self.connection.connection_type == 'server':
            self._run_server_mode()
        else:
            logger.error(f"Invalid connection type: {self.connection.connection_type}")
            self.event_queue.put(('connection_error', 'Invalid connection type'))
        
        self._cleanup()
        logger.info("Network thread finished.")

    def _run_client_mode(self):
        """Handles the logic for connecting out as a client."""
        try:
            logger.info(f"CLIENT MODE: Connecting to {self.connection.ip}:{self.connection.port}...")
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.sock.settimeout(10.0)
            self.sock.connect((self.connection.ip, self.connection.port))
            self.sock.setblocking(False)
            self.peer_name = f"{self.connection.ip}:{self.connection.port}"
            self.event_queue.put(('connected', self.peer_name))
            logger.info(f"CLIENT MODE: Connection successful to {self.peer_name}")
        except socket.error as e:
            logger.error(f"CLIENT MODE: Failed to connect: {e}")
            self.event_queue.put(('connection_error', str(e)))
            self.running = False
            return
        
        self._message_loop(self.sock)

    def _run_server_mode(self):
        """Handles the logic for listening as a server."""
        try:
            logger.info(f"SERVER MODE: Setting up listener on {self.connection.ip}:{self.connection.port}...")
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.sock.bind((self.connection.ip, self.connection.port))
            self.sock.listen(1)
            self.sock.setblocking(False)
            self.event_queue.put(('listening', f"{self.connection.ip}:{self.connection.port}"))
        except socket.error as e:
            logger.error(f"SERVER MODE: Failed to start listener: {e}")
            self.event_queue.put(('connection_error', str(e)))
            self.running = False
            return
        
        while self.running:
            readable, _, _ = select.select([self.sock], [], [], 1.0)
            if readable:
                try:
                    self.client_sock, client_address = self.sock.accept()
                    self.client_sock.setblocking(False)
                    self.peer_name = f"{client_address[0]}:{client_address[1]}"
                    self.event_queue.put(('connected', self.peer_name))
                    logger.info(f"SERVER MODE: Accepted connection from {self.peer_name}")
                    
                    self._message_loop(self.client_sock)

                    self.client_sock.close()
                    self.client_sock = None
                    self.peer_name = ""
                    logger.info("SERVER MODE: Client disconnected. Awaiting new connection...")
                    self.event_queue.put(('listening', f"{self.connection.ip}:{self.connection.port}"))

                except Exception as e:
                    logger.error(f"SERVER MODE: Error accepting connection: {e}")
                    time.sleep(1)

    def take_messages(self, buffer: bytearray) -> list[bytes]:
        """Removes from `buffer` the messages it holds whole (length header and body) and returns them;
        a message still arriving stays in the buffer."""
        messages = []
        while len(buffer) >= self.header_size:
            msg_len = struct.unpack(self.struct_format, buffer[:self.header_size])[0]
            if len(buffer) < self.header_size + msg_len:
                break
            messages.append(bytes(buffer[self.header_size:self.header_size + msg_len]))
            del buffer[:self.header_size + msg_len]
        return messages

    def _message_loop(self, active_socket: socket.socket):
        """Handles the active send/receive loop for a connected socket. Bytes are gathered until a message is whole,
        however the network splits it. In server mode a lost client is a disconnection: the server keeps listening."""
        lost_event = 'disconnected' if self.connection.connection_type == 'server' else 'connection_error'
        buffer = bytearray()
        while self.running:
            try:
                write_sockets = [active_socket] if self.send_queue else []
                readable, writable, exceptional = select.select([active_socket], write_sockets, [active_socket], 1.0)

                if readable:
                    try:
                        chunk = active_socket.recv(65536)
                    except (BlockingIOError, InterruptedError):
                        chunk = None  # nothing to read after all
                    if chunk == b'':
                        if buffer: logger.warning(f"Connection closed with {len(buffer)} bytes of an unfinished message.")
                        logger.warning(f"Connection closed by peer: {self.peer_name}")
                        self.event_queue.put(('disconnected', 'Connection closed by peer'))
                        break
                    if chunk:
                        buffer.extend(chunk)
                        self.recv_queue.extend(m for m in self.take_messages(buffer) if not self._took_echo(m))

                if writable:
                    message_to_send = self.send_queue.popleft()
                    logger.info(f"Sending {len(message_to_send)} bytes to {self.peer_name}")
                    active_socket.sendall(message_to_send)
                    logger.debug(f"Sent message body (hex): {raw_hex(message_to_send[self.header_size:])}")

                if exceptional:
                    logger.error(f"Exceptional condition on socket with {self.peer_name}.")
                    self.event_queue.put((lost_event, 'Socket error'))
                    break

            except Exception as e:
                logger.error(f"Error in message loop with {self.peer_name}: {e}", exc_info=False)
                self.event_queue.put((lost_event, str(e)))
                break

    def answer_echo(self, request: ISOMessage, message_format) -> None:
        """Answers an 0800 with an 0810: the request's fields, DE-39 '00'; `message_format` becomes the one for later echoes."""
        response = ISOMessage.create_echo_response(request, "00")
        response.elements.pop(38, None)  # no authorization code in a network management response
        self.queue_message_for_sending(message_format.pack(response))
        self.echo_format = message_format
        fields = ", ".join(f"DE-{n} {request.elements[n].value}" for n in (11, 70) if n in request.elements)
        logger.info(f"Answered an 0800 ({fields or 'no DE-11'}) with an 0810, in {message_format.name}.")

    def _took_echo(self, data: bytes) -> bool:
        """Between runs, answers an 0800 in the last run's format; during a run, or before the first, Execute gets it."""
        if self.run_active or self.echo_format is None:
            return False
        try:
            message = self.echo_format.unpack(data)
        except Exception:
            return False
        if message.mti != "0800":
            return False
        self.answer_echo(message, self.echo_format)
        return True

    @trace_calls
    def _cleanup(self):
        if self.client_sock:
            self.client_sock.close()
            self.client_sock = None
        if self.sock:
            self.sock.close()
            self.sock = None

    @trace_calls
    def stop(self):
        logger.info("Stop signal received by network thread.")
        self.running = False

    @trace_calls
    def queue_message_for_sending(self, message: bytes):
        msg_len = len(message)
        header = struct.pack(self.struct_format, msg_len)
        full_message = header + message
        
        logger.info("--- Preparing Raw Message for Sending ---")
        logger.info(f"Header Format Used: '{self.struct_format}' (Endian: {self.connection.header_endianness}, Type: {self.connection.header_format})")
        logger.info(f"Calculated Message Length: {msg_len} bytes")
        logger.info(f"Packed Header (Hex): {header.hex().upper()}")
        logger.info(f"Full Raw Message (Hex): {raw_hex(full_message)}")
        logger.info("-----------------------------------------")
        
        self.send_queue.append(full_message)