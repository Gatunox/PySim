# file: lib/validators.py (CORRECTED)

import re
import string
from datetime import datetime
from . import iso_definitions

"""
A collection of generic, reusable data validation functions.
"""

def is_binary(value: str) -> bool:
    """Checks if a string contains only '0' and '1'."""
    if not isinstance(value, str) or not value:
        return False
    return all(c in '01' for c in value)

def is_hexadecimal(value: str) -> bool:
    """Checks if a string contains only valid hexadecimal characters."""
    if not isinstance(value, str) or not value:
        return False
    return all(c in string.hexdigits for c in value)

def is_numeric(value: str) -> bool:
    """Checks if a string contains only numeric digits."""
    if not isinstance(value, str):
        return False
    return value.isdigit()

def is_valid_bin_length(value: str) -> bool:
    """Checks if a string has a length typical for a BIN (6-8 digits)."""
    if not isinstance(value, str):
        return False
    # Standard BIN length is between 6 and 8.
    return 6 <= len(value) <= 8

def is_valid_pan_length(value: str) -> bool:
    """Checks if a string has a length typical for a PAN (16-19 digits)."""
    if not isinstance(value, str):
        return False
    # Standard PAN length is between 16 and 19.
    return 16 <= len(value) <= 19

def is_valid_fiid_length(value: str) -> bool:
    """Checks if a string has a length typical for a FIID (4 digits)."""
    if not isinstance(value, str):
        return False
    # Standard FIID length is 4.
    return len(value) == 4

def is_valid_zpk_length(value: str) -> bool:
    """Checks if a string has a length typical for a ZPK (32 digits)."""
    if not isinstance(value, str):
        return False
    # Standard ZPK length is 32.
    return len(value) == 32

def is_alpha_numeric(value: str) -> bool:
    """Checks if a string contains only alphanumeric characters (letters and numbers)."""
    if not isinstance(value, str):
        return False
    return all(c.isalnum() or c.isspace() for c in value)

# --- Card Specific Validators ---
def is_valid_pan(value: str) -> bool:
    """Validates PAN is numeric and between 13 and 19 digits."""
    if not is_numeric(value) or not (13 <= len(value) <= 19):
        raise ValueError("PAN must be 13-19 digits long.")
    return True

def is_valid_expiry(value: str) -> bool:
    """
    Validates that an expiry date string (YYMM) is in the correct format,
    represents a valid month, and is not in the past.
    """
    # 1. First, validate the basic format.
    if not (len(value) == 4 and value.isdigit()):
        raise ValueError("Expiry date must be in YYMM format.")

    try:
        # 2. Parse the year and month from the input string.
        card_year = int(value[0:2])
        card_month = int(value[2:4])
    except ValueError:
        # This case is redundant if isdigit() passes, but good for safety.
        raise ValueError("Expiry date contains non-numeric characters.")

    if not (1 <= card_month <= 12):
        raise ValueError(f"Invalid month: '{card_month}'. Must be between 01 and 12.")

    now = datetime.now()
    current_year = now.year % 100
    current_month = now.month

    if card_year < current_year:
        raise ValueError("Card is expired (past year).")
    
    if card_year == current_year and card_month < current_month:
        raise ValueError("Card is expired (past month).")
    
    return True

def is_valid_cvv(value: str) -> bool:
    """Validates CVV is 3 or 4 digits."""
    if not (is_numeric(value) and len(value) in [3, 4]):
        raise ValueError("CVV must be 3 or 4 digits long.")
    return True

def is_valid_aid(value: str) -> bool:
    """Validates AID is hexadecimal and has an even length."""
    if not (is_hexadecimal(value) and len(value) > 0 and len(value) % 2 == 0):
       raise ValueError("AID must be a valid, non-empty hex string.")
    return True

def is_valid_atc(value: str) -> bool:
    """Validates ATC is a 4-char hex string."""
    if not (len(value) == 4 and is_hexadecimal(value)):
        raise ValueError("ATC must be a 4-character hex string.")
    return True

def is_valid_crypto_version(value: str) -> bool:
    """Validates Cryptogram Version is a 2-char hex string."""
    if not (len(value) == 2 and is_hexadecimal(value)):
        raise ValueError("Cryptogram Version must be a 2-character hex string.")
    return True

def is_valid_hex_key(value: str) -> bool:
    """Validates a key is a 32-char hex string."""
    if not (len(value) == 32 and is_hexadecimal(value)):
        raise ValueError("Key must be a 32-character hex string.")
    return True

def is_alpha_with_blanks(value: str) -> bool:
    """Checks if a string contains only alphabetic characters and spaces."""
    if not isinstance(value, str):
        return False
    # Check if all characters are either alphabetic or a space.
    return all(c.isalpha() or c.isspace() for c in value)

def is_alphanumeric_with_blanks(value: str) -> bool:
    """Checks if a string contains only alphanumeric characters and spaces."""
    if not isinstance(value, str):
        return False
    return all(c.isalnum() or c.isspace() for c in value)

def is_track2_data(value: str) -> bool:
    """
    Performs a basic structural validation for Track 2 data.
    Format: PAN=YYMM<ServiceCode><DiscretionaryData>
    Note: The separators (';' and '?') are part of the raw track data, not the DE35 value.
    The value for DE35 typically starts with the PAN.
    """
    if not isinstance(value, str):
        return False
    # A simple regex to check for PAN=YYMM... structure.
    # It checks for a series of digits, an equals sign, then 4 more digits.
    return bool(re.match(r'^\d+=\d{4}.*$', value))

def is_credit_debit_amount(value: str) -> bool:
    """Checks for format C/D followed by numeric digits (e.g., C12345, D00100)."""
    if not isinstance(value, str) or len(value) < 2:
        return False
    return value[0] in 'CD' and value[1:].isdigit()

# For 'ans', 'as', 'ns', it's often simplest to check if all characters are printable.
# Specific implementations might have stricter rules for "special" characters.
def is_printable_ans(value: str) -> bool:
    """Checks if a string contains only printable characters (alphanumeric and special)."""
    if not isinstance(value, str):
        return False
    return value.isprintable()

def is_alpha_or_numeric(value: str) -> bool:
    """
    Checks if a string is composed entirely of alphabetic characters
    OR entirely of numeric characters. Does not allow mixed content.
    """
    if not isinstance(value, str) or not value:
        return False
    # The string must satisfy one of these two conditions.
    return value.isalpha() or value.isdigit()

# --- Custom DE Validators ---
def is_iso_tran_code(value: str, definitions=iso_definitions) -> bool:
    """Validates the transaction code portion (first 2 digits) of a processing code."""
    if not value.isdigit() or len(value) != 2:
        raise ValueError(f"Transaction code '{value}' must be 2 digits.")
    if value not in definitions.iso_data_procesing_codes['tran_codes']:
        raise ValueError(f"Transaction code '{value}' is not a defined code.")
    return True

def is_iso_from_acct(value: str, definitions=iso_definitions) -> bool:
    """Validates the 'from account' portion (middle 2 digits) of a processing code."""
    if not value.isdigit() or len(value) != 2:
        raise ValueError(f"'From' account code '{value}' must be 2 digits.")
    if value not in definitions.iso_data_procesing_codes['acct_codes']:
        raise ValueError(f"'From' account code '{value}' is not a defined code.")
    return True

def is_iso_to_acct(value: str, definitions=iso_definitions) -> bool:
    """Validates the 'to account' portion (last 2 digits) of a processing code."""
    if not value.isdigit() or len(value) != 2:
        raise ValueError(f"'To' account code '{value}' must be 2 digits.")
    if value not in definitions.iso_data_procesing_codes['acct_codes']:
        raise ValueError(f"'To' account code '{value}' is not a defined code.")
    return True

def is_iso_processing_code(value: str, definitions=iso_definitions) -> bool:
    """Validates a full 6-digit ISO 8583 processing code (DE 3)."""
    if not value.isdigit() or len(value) != 6:
        raise ValueError("Processing Code must be 6 digits long.")
    
    tran_code = value[0:2]
    from_acct = value[2:4]
    to_acct = value[4:6]
    
    # Each sub-validator will raise its own specific error if it fails
    is_iso_tran_code(tran_code, definitions)
    is_iso_from_acct(from_acct, definitions)
    is_iso_to_acct(to_acct, definitions)
    
    return True

def is_valid_currency_code_numeric(value: str, definitions=iso_definitions) -> bool:
    """
    Validates that a 3-digit numeric string is a valid ISO 4217 currency code
    by checking if it exists as a key in the iso_currency_codes dictionary.

    Raises:
        ValueError: If the code is not a 3-digit number or is not a defined code.

    Returns:
        True if the code is valid.
    """
    if not (isinstance(value, str) and value.isdigit() and len(value) == 3):
        raise ValueError("Currency code must be a 3-digit numeric string.")
    if value not in definitions.iso_currency_codes:
        raise ValueError(f"Currency code '{value}' is not a valid ISO 4217 numeric code.")
    return True

def is_valid_pos_entry_mode(value: str, definitions=iso_definitions) -> bool:
    """
    Validates a 3-digit POS Entry Mode (DE-22) string.

    The first two digits are validated against 'pan_entry_modes'.
    The third digit is validated against 'pin_entry_capabilities'.

    Raises:
        ValueError: If the format is incorrect or if either part is not a defined code.

    Returns:
        True if the code is valid.
    """
    # 1. First, validate the basic format (must be a 3-digit number).
    if not (isinstance(value, str) and value.isdigit() and len(value) == 3):
        raise ValueError("POS Entry Mode must be a 3-digit numeric string.")

    # 2. Split the value into its two component parts.
    pan_mode = value[0:2]
    pin_capability = value[2]

    if pan_mode not in definitions.iso_data_element_pos_entry_mode['pan_entry_modes']:
        raise ValueError(f"Invalid PAN Entry Mode '{pan_mode}'. It is not a defined code.")
    if pin_capability not in definitions.iso_data_element_pos_entry_mode['pin_entry_capabilities']:
        raise ValueError(f"Invalid PIN Entry Capability '{pin_capability}'. It is not a defined code.")
    return True

def is_valid_mcc(value: str, definitions=iso_definitions) -> bool:
    """
    Validates that a 4-digit numeric string is a valid Merchant Category Code (MCC)
    by checking if it exists as a key in the iso_mcc_codes dictionary.

    Raises:
        ValueError: If the code is not a 4-digit number or is not a defined code.

    Returns:
        True if the code is valid.
    """
    if not (isinstance(value, str) and value.isdigit() and len(value) == 4):
        raise ValueError("MCC must be a 4-digit numeric string.")
    if value not in definitions.iso_mcc_codes:
        raise ValueError(f"MCC '{value}' is not a defined Merchant Category Code.")
    return True

def is_valid_date_mmdd(value: str) -> bool:
    """
    Validates that a date string is in MMDD format and represents a valid
    calendar date (e.g., rejects '0230', '0431', '1301').

    Raises:
        ValueError: If the format is incorrect or the date is not a valid calendar day.

    Returns:
        True if the date is valid.
    """
    if not (isinstance(value, str) and value.isdigit() and len(value) == 4):
        raise ValueError("Date must be in MMDD format.")
    try:
        # A leap year, so 0229 is a date (strptime alone would use 1900, which is not one).
        datetime.strptime("2000" + value, "%Y%m%d")
    except ValueError:
        raise ValueError(f"Date '{value}' is not a valid calendar date (e.g., invalid month or day).")
    return True