# file: core/types.py

from enum import Enum

class TestCaseMessageFormat(Enum):
    """Defines the message specification to be used (e.g., standard ISO)."""
    ISO = 1
    MDS = 2
    BNET = 3
    BIC = 4
    VISA = 5

class TestCaseValueType(Enum):
    """Defines how a data element's value should be generated for a test."""
    FIXED = 0
    CALCULATED = 1
    COPY = 2
    INCREMENT = 3
    RANDOM = 4
    FROM_CARD = 5
    SUBFIELDS = 6

class CardType(Enum):
    VISA = "V"
    MASTERCARD = "M"
    AMEX = "A"
    DISCOVER = "D"
    OTHER = "O"