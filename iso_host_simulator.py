# file: iso_host_simulator.py

import socket
import sys
import struct
import logging
import time
import random
import select
from typing import Tuple

from lib.iso_message import ISOMessage
from lib.iso_elements import ISOElementFactory
from lib.definitions import ISO

# --- Basic Logger Setup ---
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# The messages are PySim's ISO format, read and written with PySim's own definitions (lib/iso_definitions.py).
FACTORY = ISOElementFactory(ISO)

# --- Pre-defined Message Templates for Client Mode ---
MESSAGE_TEMPLATES = {
    "1": {
        "name": "0200 Purchase Request",
        "mti": "0200",
        "elements": {
            2: "4000123456789010", 3: "000000", 4: "000000010000",
            7: None, 11: None, 12: "123000", 13: "0729", 14: "2812", 
            22: "051", 37: "123456789012", 41: "TERMID01", 
            42: "ACCEPTORID00001", 49: "840"
        }
    },
    "2": {
        "name": "0100 Auth Request",
        "mti": "0100",
        "elements": {
            2: "5010203040506070", 3: "000000", 4: "000000500000",
            7: None, 11: None, 12: "154500", 13: "0801", 14: "2901",
            22: "021", 37: "987654321098", 41: "TERMID02",
            42: "ACCEPTORID00002", 49: "978"
        }
    }
}

# --- Helper Functions ---

def pretty_print_message(msg: ISOMessage, direction: str = "INCOMING"):
    print("\n" + "="*20 + f" {direction} ISO 8583 MESSAGE " + "="*20)
    print(f" MTI: {msg.mti}")
    print("-"*62)
    for de_num in sorted(msg.elements):
        print(f"  {msg.elements[de_num]}")
    print("="*62 + "\n")

def build_iso_message(mti: str, elements: dict) -> ISOMessage:
    msg = ISOMessage(mti, ISO)
    for de_num, value in elements.items():
        msg.add_data_element(FACTORY.get_element(de_num, value))
    return msg

def create_iso_response(request_data: bytes) -> bytes:
    """The request answered with itself: the response MTI and DE-39 '00' (an 0810 with DE-39 '91' if it cannot be read)."""
    try:
        request = ISOMessage.from_bytes(request_data)
        pretty_print_message(request, "INCOMING")
        response = ISOMessage(request.mti[:2] + str(int(request.mti[2]) + 1) + request.mti[3], ISO)
        response.elements = dict(request.elements)
        response.add_data_element(FACTORY.get_element(39, "00"))
        pretty_print_message(response, "OUTGOING")
        return response.get_message_bytes()
    except Exception as e:
        logging.error(f"Failed to create response: {e}", exc_info=True)
        return build_iso_message("0810", {39: "91"}).get_message_bytes()

# --- NEW: Configuration Helper Functions ---
def get_delay_config():
    while True:
        delay_choice = input("Select delay: [I]mmediate, [C]ustom, [R]andom: ").lower()
        if delay_choice == 'i': return (0, 0)
        if delay_choice == 'c':
            try:
                delay = int(input("Enter delay in seconds: "))
                return (delay, delay)
            except ValueError: print("Invalid number.")
        if delay_choice == 'r':
            try:
                max_delay = int(input("Enter max random delay in seconds: "))
                return (0, max_delay)
            except ValueError: print("Invalid number.")

def get_message_count_config():
    while True:
        count_choice = input("Number of messages to process: [A]ll, [C]ustom: ").lower()
        if count_choice == 'a': return None # None means infinite/all
        if count_choice == 'c':
            try: return int(input("Enter total number of messages: "))
            except ValueError: print("Invalid number.")

# --- REFACTORED Core Logic ---

def handle_client(connection, client_address, delay_config, message_count):
    messages_processed = 0
    try:
        logging.info(f'Connection from {client_address}')
        while message_count is None or messages_processed < message_count:
            # Check for user input to stop the server
            r, _, _ = select.select([sys.stdin], [], [], 0.1)
            if r:
                print("Server stop requested by user.")
                break

            # Check for incoming data
            r, _, _ = select.select([connection], [], [], 0.1)
            if not r:
                continue

            len_header = connection.recv(2)
            if not len_header:
                logging.info("Client closed the connection.")
                break

            msg_len = struct.unpack('!H', len_header)[0]
            request_data = b''
            while len(request_data) < msg_len:
                chunk = connection.recv(msg_len - len(request_data))
                if not chunk: raise ConnectionError("Connection lost while reading message body.")
                request_data += chunk
            
            response_bytes = create_iso_response(request_data)
            
            # Apply delay
            min_d, max_d = delay_config
            delay = random.randint(min_d, max_d) if min_d != max_d else min_d
            if delay > 0:
                logging.info(f"Delaying response for {delay} seconds...")
                time.sleep(delay)

            response_len_header = struct.pack('!H', len(response_bytes))
            logging.info('Sending response...')
            connection.sendall(response_len_header + response_bytes)
            messages_processed += 1
            logging.info(f"Message {messages_processed} processed.")
            print("(Press Enter to stop server...)")

    except (ConnectionResetError, ConnectionAbortedError):
        logging.warning(f"Connection lost with peer {client_address}")
    except Exception as e:
        logging.error(f"An error occurred with client {client_address}: {e}")
    finally:
        logging.info(f"Closing connection with {client_address}")
        connection.close()

def run_server_mode(address):
    print("\n--- Configure Server Mode ---")
    delay_config = get_delay_config()
    message_count = get_message_count_config()

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.setblocking(False)
    
    try:
        logging.info('Starting up in SERVER mode on {} port {}'.format(*address))
        sock.bind(address)
        sock.listen(1)
        
        print("\nListening for a connection from PySim...")
        connection, client_address = None, None
        while not connection:
            try:
                connection, client_address = sock.accept()
            except BlockingIOError:
                time.sleep(0.5)

        handle_client(connection, client_address, delay_config, message_count)

    except Exception as e:
        logging.error(f"Server failed to start: {e}")
    finally:
        sock.close()
        print("\nServer stopped.")

def run_client_mode(address, sock):
    print("\n--- Configure Client Mode ---")
    delay_config = get_delay_config()
    message_count = get_message_count_config()
    
    template_keys = list(MESSAGE_TEMPLATES.keys())
    if message_count is None:
        message_count = len(template_keys)
        logging.info(f"'All' selected, will send {message_count} message(s).")
    
    try:
        for i in range(message_count):
            template_key = template_keys[i % len(template_keys)] # Round-robin
            template = MESSAGE_TEMPLATES[template_key]
            
            elements = template['elements'].copy()
            elements[7] = time.strftime("%m%d%H%M%S")
            elements[11] = str(time.time_ns() % 1000000).zfill(6)
            
            message_to_send = build_iso_message(template['mti'], elements)
            
            print(f"\n--- Sending message {i+1}/{message_count} ('{template['name']}') ---")
            pretty_print_message(message_to_send, "OUTGOING")
            
            # Apply delay
            min_d, max_d = delay_config
            delay = random.randint(min_d, max_d) if min_d != max_d else min_d
            if delay > 0:
                logging.info(f"Delaying send for {delay} seconds...")
                time.sleep(delay)
            
            msg_bytes = message_to_send.get_message_bytes()
            len_header = struct.pack('!H', len(msg_bytes))
            sock.sendall(len_header + msg_bytes)
            logging.info("Message sent. Waiting for response...")

            resp_len_header = sock.recv(2)
            if not resp_len_header: raise ConnectionError("Server closed connection.")
            resp_len = struct.unpack('!H', resp_len_header)[0]
            response_data = sock.recv(resp_len)
            
            pretty_print_message(ISOMessage.from_bytes(response_data), "INCOMING")

    except Exception as e:
        logging.error(f"An error occurred in client mode: {e}")
    finally:
        print("\nClient mode finished.")
        return None # Signal to disconnect

def main():
    server_address = ('localhost', 2234)
    sock = None

    while True:
        print("\n--- ISO 8583 Host Simulator ---")
        print("1. Run in Server Mode (Listen for PySim)")
        print("2. Run in Client Mode (Connect to PySim)")
        if sock:
            print("D. Disconnect Client")
        print("E. Exit")
        
        choice = input("Enter your choice: ").strip().lower()

        if choice == '1':
            if sock: print("Already connected as client. Please disconnect first.")
            else: run_server_mode(server_address)
        
        elif choice == '2':
            if not sock:
                try:
                    print("Connecting to PySim...")
                    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    sock.connect(server_address)
                    print("Connected successfully.")
                except ConnectionRefusedError:
                    logging.error(f"Connection refused. Is PySim listening on {server_address}?")
                    sock = None
                except Exception as e:
                    logging.error(f"Failed to connect: {e}")
                    sock = None
            
            if sock:
                sock = run_client_mode(server_address, sock)

        elif choice == 'd' and sock:
            sock.close()
            sock = None
            print("Disconnected.")

        elif choice == 'e':
            if sock: sock.close()
            print("Exiting.")
            break
        else:
            print("Invalid choice, please try again.")

if __name__ == "__main__":
    main()