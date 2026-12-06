# file: iso_host_simulator.py

import socket
import sys
import struct
import logging
import time
import random
import select
from typing import Tuple

# --- Basic Logger Setup ---
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# --- Simplified ISO 8583 Definitions for this server ---
ISO_DEFS = {
    1: ['Bitmap', 'fixed', 16], 2: ['Primary Account Number', 'llvar', 19],
    3: ['Processing Code', 'fixed', 6], 4: ['Amount, Transaction', 'fixed', 12],
    5: ['Amount, Settlement', 'fixed', 12], 6: ['Amount, Cardholder Billing', 'fixed', 12],
    7: ['Transmission Date & Time', 'fixed', 10], 8: ['Amount, Cardholder Fee', 'fixed', 8],
    9: ['Conversion Rate, Settlement', 'fixed', 8], 10: ['Conversion Rate, Cardholder Billing', 'fixed', 8],
    11: ['System Trace Audit Number (STAN)', 'fixed', 6], 12: ['Time, Local Transaction', 'fixed', 6],
    13: ['Date, Local Transaction', 'fixed', 4], 14: ['Date, Expiration', 'fixed', 4],
    15: ['Date, Settlement', 'fixed', 4], 16: ['Date, Conversion', 'fixed', 4],
    17: ['Date, Capture', 'fixed', 4], 18: ['Merchant Type', 'fixed', 4],
    19: ['Acquiring Institution Country Code', 'fixed', 3], 22: ['Point of Service Entry Mode', 'fixed', 3],
    32: ['Acquiring Institution Identification Code', 'llvar', 11], 33: ['Forwarding Institution Identification Code', 'llvar', 11],
    35: ['Track 2 Data', 'llvar', 37], 37: ['Retrieval Reference Number', 'fixed', 12],
    38: ['Authorization Identification Response', 'fixed', 6], 39: ['Response Code', 'fixed', 2],
    41: ['Card Acceptor Terminal ID', 'fixed', 8], 42: ['Card Acceptor Identification Code', 'fixed', 15],
    43: ['Card Acceptor Name/Location', 'fixed', 40], 48: ['Additional Data (private)', 'lllvar', 999],
    49: ['Currency Code, Transaction', 'fixed', 3], 50: ['Currency Code, Settlement', 'fixed', 3],
    51: ['Currency Code, Cardholder Billing', 'fixed', 3], 55: ['IC Card System Related Data', 'lllvar', 999],
    61: ['Reserved for private use', 'lllvar', 999],
    63: ['Reserved for private use', 'lllvar', 999],
    126: ['Reserved for Private Use', 'lllvar', 999],
}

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
            2: "5010203040506070", 3: "101010", 4: "000000500000",
            7: None, 11: None, 12: "154500", 13: "0801", 14: "2901",
            22: "021", 37: "987654321098", 41: "TERMID02",
            42: "ACCEPTORID00002", 49: "978"
        }
    }
}

# --- Helper Functions (pretty_print, parse, build) remain the same ---

def pretty_print_message(mti: str, elements: dict, direction: str = "INCOMING"):
    print("\n" + "="*20 + f" {direction} ISO 8583 MESSAGE " + "="*20)
    print(f" MTI: {mti}")
    print("-"*62)
    for de_num, value in sorted(elements.items()):
        name = ISO_DEFS.get(de_num, ['Unknown Field'])[0]
        print(f"  DE-{de_num:<3} ({name:<35}): {value}")
    print("="*62 + "\n")

def parse_iso_message(msg_str: str) -> tuple[str, dict]:
    mti = msg_str[:4]
    msg_len = len(msg_str)
    primary_bitmap_hex = msg_str[4:20]
    primary_bitmap_bin = bin(int(primary_bitmap_hex, 16))[2:].zfill(64)
    has_secondary = primary_bitmap_bin[0] == '1'
    current_pos = 20
    if has_secondary:
        secondary_bitmap_hex = msg_str[20:36]
        secondary_bitmap_bin = bin(int(secondary_bitmap_hex, 16))[2:].zfill(64)
        bitmap_bin = primary_bitmap_bin + secondary_bitmap_bin
        current_pos = 36
    else:
        bitmap_bin = primary_bitmap_bin
    elements = {}
    for i in range(len(bitmap_bin)):
        if bitmap_bin[i] == '1':
            de_num = i + 1
            if de_num == 1: continue
            if de_num not in ISO_DEFS:
                logging.warning(f"No definition for DE-{de_num}, cannot parse further.")
                break
            _, field_type, max_length = ISO_DEFS[de_num]
            if field_type == 'fixed':
                if current_pos + max_length > msg_len: logging.warning(f"Message truncated. Cannot read fixed field DE-{de_num} of length {max_length}."); break
                value = msg_str[current_pos : current_pos + max_length]
                elements[de_num] = value
                current_pos += max_length
            else:
                if field_type == 'llvar': indicator_size = 2
                elif field_type == 'lllvar': indicator_size = 3
                else: logging.warning(f"Unsupported var type '{field_type}' for DE-{de_num}. Cannot parse."); break
                if current_pos + indicator_size > msg_len: logging.warning(f"Message truncated. Cannot read length indicator for DE-{de_num}."); break
                len_of_data = int(msg_str[current_pos : current_pos + indicator_size])
                current_pos += indicator_size
                if len_of_data > max_length: logging.warning(f"Data length {len_of_data} for DE-{de_num} exceeds max defined length {max_length}.")
                if current_pos + len_of_data > msg_len: logging.warning(f"Message truncated. DE-{de_num} indicates length {len_of_data}, but not enough data remains."); break
                value = msg_str[current_pos : current_pos + len_of_data]
                elements[de_num] = value
                current_pos += len_of_data
    return mti, elements

def build_iso_message(mti: str, elements: dict) -> str:
    present_elements = sorted(elements.keys())
    has_secondary = any(de_num > 64 for de_num in present_elements)
    primary_bitmap_val = 1 << 63 if has_secondary else 0
    secondary_bitmap_val = 0
    for de_num in present_elements:
        if de_num > 1:
            if de_num <= 64: primary_bitmap_val |= (1 << (64 - de_num))
            else: secondary_bitmap_val |= (1 << (128 - de_num))
    primary_bitmap_hex = f'{primary_bitmap_val:016X}'
    msg_parts = [mti, primary_bitmap_hex]
    if has_secondary:
        secondary_bitmap_hex = f'{secondary_bitmap_val:016X}'
        msg_parts.append(secondary_bitmap_hex)
    for de_num in present_elements:
        if de_num == 1: continue
        _, field_type, max_length = ISO_DEFS[de_num]
        value = elements[de_num]
        if field_type == 'fixed':
            msg_parts.append(value)
        else:
            if field_type == 'llvar': indicator_size = 2
            elif field_type == 'lllvar': indicator_size = 3
            else: indicator_size = 2
            if len(value) > max_length: logging.warning(f"Data for DE-{de_num} has length {len(value)}, exceeding max of {max_length}.")
            len_indicator = str(len(value)).zfill(indicator_size)
            msg_parts.append(len_indicator + value)
    return "".join(msg_parts)

def create_iso_response(request_msg: str) -> str:
    try:
        req_mti, req_elements = parse_iso_message(request_msg)
        pretty_print_message(req_mti, req_elements, "INCOMING")
        res_mti_3rd_digit = int(req_mti[2]) + 1
        res_mti = req_mti[:2] + str(res_mti_3rd_digit) + req_mti[3:]
        res_elements = req_elements.copy()
        res_elements[39] = "00"
        pretty_print_message(res_mti, res_elements, "OUTGOING")
        return build_iso_message(res_mti, res_elements)
    except Exception as e:
        logging.error(f"Failed to create response: {e}", exc_info=True)
        return build_iso_message("0810", {39: "91"})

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
            
            response_str = create_iso_response(request_data.decode())
            response_bytes = response_str.encode()
            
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
            pretty_print_message(template['mti'], elements, "OUTGOING")
            
            # Apply delay
            min_d, max_d = delay_config
            delay = random.randint(min_d, max_d) if min_d != max_d else min_d
            if delay > 0:
                logging.info(f"Delaying send for {delay} seconds...")
                time.sleep(delay)
            
            msg_bytes = message_to_send.encode()
            len_header = struct.pack('!H', len(msg_bytes))
            sock.sendall(len_header + msg_bytes)
            logging.info("Message sent. Waiting for response...")

            resp_len_header = sock.recv(2)
            if not resp_len_header: raise ConnectionError("Server closed connection.")
            resp_len = struct.unpack('!H', resp_len_header)[0]
            response_data = sock.recv(resp_len)
            
            resp_mti, resp_elements = parse_iso_message(response_data.decode())
            pretty_print_message(resp_mti, resp_elements, "INCOMING")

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