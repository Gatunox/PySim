# file: lib/emv_definitions.py

# This file stores static definitions for EMV and card data,
# making it easy to update or expand card scheme information.

# Represents a choice for Card Type selection. (Display Name, Enum Value)
# file: lib/emv_definitions.py (CORRECTED)

# This file contains EMV-related constants and definitions.
# Format: (Display Name, CardType Char, AID, App Name)
# Every entry MUST have 4 elements.

CARD_BRANDS = [
    ("Visa Credit/Debit", "V", "A0000000031010", "Visa"),
    ("Visa Electron", "V", "A0000000032010", "Visa Electron"),
    ("Mastercard Credit/Debit", "M", "A0000000041010", "Mastercard"),
    ("American Express", "A", "A00000002501", "AMEX"),
    ("Discover", "D", "A0000001523010", "Discover"),
    ("Generic/Other", "O", "", "Generic") 
]