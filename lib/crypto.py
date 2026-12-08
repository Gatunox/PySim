# file: lib/crypto.py (CORRECTED)

from . import des
from binascii import hexlify, unhexlify
import logging

logger = logging.getLogger(__name__)

def _xor_bytes(a: bytes, b: bytes) -> bytes:
    """Helper function to XOR two byte strings."""
    return bytes([x ^ y for x, y in zip(a, b)])

def calculate_pin_block_format_0(pin: str, pan: str, zpk_hex: str) -> str:
    """
    Calculates an ISO 9564-1 Format 0 PIN Block.
    """
    if not (4 <= len(pin) <= 12 and pin.isdigit()):
        raise ValueError("PIN must be 4-12 digits long.")
    if not (13 <= len(pan) <= 19 and pan.isdigit()):
        raise ValueError("PAN must be 13-19 digits long.")
    if len(zpk_hex) != 32:
        raise ValueError("ZPK must be a 16-byte (32 hex chars) key.")

    pin_field_str = f"0{len(pin):X}" + pin  # the length is one hex digit: 12 is 'C'
    pin_field_padded = pin_field_str.ljust(16, 'F')
    pin_block_bytes = unhexlify(pin_field_padded)

    pan_without_check_digit = pan[:-1]
    pan_12_rightmost = pan_without_check_digit[-12:]
    pan_field_str = "0000" + pan_12_rightmost
    pan_block_bytes = unhexlify(pan_field_str)

    clear_pin_block_bytes = _xor_bytes(pin_block_bytes, pan_block_bytes)
    
    zpk = unhexlify(zpk_hex)
    if des.is_single_length(zpk):
        raise ValueError("ZPK degenerates to single DES.")
    encrypted_pin_block_bytes = des.tdes_encrypt(zpk, clear_pin_block_bytes)

    return hexlify(encrypted_pin_block_bytes).decode('utf-8').upper()


def calculate_kcv(key_hex: str, length: int = 6) -> tuple[str, str | None]:
    """
    Calculates the Key Check Value (KCV) for a given key.
    
    It attempts a 3DES encryption first. If the key degenerates to single DES,
    it falls back to single DES and returns a warning.

    Args:
        key_hex (str): The cryptographic key as a hex string.
        length (int): The desired length of the KCV.

    Returns:
        A tuple containing:
        - str: The calculated KCV in uppercase hex.
        - str or None: A warning message if the key degenerated, otherwise None.
    """
    key_bytes = unhexlify(key_hex)
    null_block = b'\x00' * 8
    warning = None
    
    try:
        if des.is_single_length(key_bytes):
            logger.warning(f"Key {key_hex[:4]}... degenerates to single DES. Calculating KCV with single DES.")
            warning = "Warning: Key degenerates to single DES."
            encrypted_block = des.encrypt(key_bytes[:8], null_block)
        else:
            encrypted_block = des.tdes_encrypt(key_bytes, null_block)
    except Exception as e:
        logger.error(f"Failed to calculate KCV for key {key_hex[:4]}...: {e}")
        return "ERROR", "An unexpected error occurred."
        
    kcv = encrypted_block.hex().upper()[:length]
    return kcv, warning


# --- Example Usage ---
if __name__ == "__main__":
    # Test Data
    customer_pin = "1111"
    customer_pan = "471234525678901234"
    # A secret key shared between the terminal/acquirer and issuer/processor
    zone_pin_key = "0123456789ABCDEFFEDCBA9876543210"

    print("--- Calculating PIN Block Format 0 ---")
    print(f"PIN: {customer_pin}")
    print(f"PAN: {customer_pan}")
    print(f"ZPK: {zone_pin_key}\n")
    
    try:
        final_pin_block = calculate_pin_block_format_0(
            pin=customer_pin,
            pan=customer_pan,
            zpk_hex=zone_pin_key
        )
        print(f"\nFinal Encrypted PIN Block (DE-52): {final_pin_block}")
        
        # A known test vector for this data might be something like this
        # (This will vary depending on the exact 3DES implementation)
        # expected_result = "12A34B56C78D90E1" 
        # print(f"Expected Test Vector:              {expected_result}")

    except ValueError as e:
        print(f"Error: {e}")