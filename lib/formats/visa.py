"""VisaNet (V.I.P./BASE I): 22-byte header, MTI and numeric fields in packed BCD, text in EBCDIC,
binary bitmaps and fields, and every variable length as one binary byte."""
from .codec import MessageFormat

HEADER_LENGTH = 22


class VisaHeader:
    """Field 1 header length, 2 format, 3 text format, 4 total length, 5 destination and 6 source
    station IDs, 7 round-trip info, 8 BASE I flags, 9 message status flags, 10 batch number,
    11 reserved, 12 user information."""

    def __init__(self, destination: str = "000000", source: str = "000000"):
        self.destination, self.source = bytes.fromhex(destination), bytes.fromhex(source)

    def pack(self, body: bytes) -> bytes:
        total = HEADER_LENGTH + len(body)
        header = (bytes([HEADER_LENGTH, 0x01, 0x02]) + total.to_bytes(2, "big") + self.destination + self.source
                  + bytes(1 + 2 + 3 + 1 + 3 + 1))
        return header + body

    def strip(self, raw: bytes) -> bytes:
        return raw[raw[0]:]  # the first byte says how long the header is


VISA = MessageFormat(name="VISA", mti="bcd", bitmap="binary", numeric="bcd", text="ebcdic", binary="binary",
                     length_prefix="binary", header=VisaHeader())
