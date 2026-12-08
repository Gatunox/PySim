"""Packs an ISOMessage into the bytes a network expects and parses them back.

The message and its elements stay network-neutral (values as text, binary fields as hex); a MessageFormat
says how each part travels: ASCII or EBCDIC characters, BCD digits or raw bytes, and how lengths are prefixed.
"""
import logging
from dataclasses import dataclass

from ..definitions import get_definitions
from ..iso_elements import ISOElementFactory
from ..iso_message import ISOMessage

logger = logging.getLogger(__name__)

EBCDIC = "cp037"
CHARSETS = {"ascii": "ascii", "ebcdic": EBCDIC}


@dataclass(frozen=True)
class MessageFormat:
    name: str
    mti: str = "ascii"           # ascii | ebcdic | bcd
    bitmap: str = "hex"          # hex (16 ASCII hex digits) | binary (8 bytes)
    numeric: str = "ascii"       # n and z fields: ascii | ebcdic | bcd
    text: str = "ascii"          # every other character field: ascii | ebcdic
    binary: str = "hex"          # b fields: hex (ASCII hex digits) | binary (raw bytes)
    length_prefix: str = "ascii" # LL/LLL prefixes: ascii | ebcdic digits, or binary (one byte)
    header: object = None        # a Header that goes before the MTI, or None

    @property
    def definitions(self):
        """This network's definitions (lib/<network>_definitions.py), falling back to ISO's."""
        return get_definitions(self.name)

    def definition(self, de_num: int):
        return self.definitions.element(de_num)

    # ── packing
    def pack(self, message: ISOMessage) -> bytes:
        primary, secondary = message._generate_bitmap()
        body = self._pack_mti(message.mti) + self._pack_bitmap(primary)
        if secondary: body += self._pack_bitmap(secondary)
        for de_num in sorted(message.elements):
            body += self._pack_field(de_num, message.elements[de_num].value)
        return self.header.pack(body) if self.header else body

    def _pack_mti(self, mti: str) -> bytes:
        return bytes.fromhex(mti) if self.mti == "bcd" else mti.encode(CHARSETS[self.mti])

    def _pack_bitmap(self, bitmap_hex: str) -> bytes:
        return bytes.fromhex(bitmap_hex) if self.bitmap == "binary" else bitmap_hex.encode("ascii")

    def _pack_field(self, de_num: int, value: str) -> bytes:
        _, data_type, length_type, length = self.definition(de_num)
        if length_type == "fixed":
            value = value.zfill(length) if data_type == "n" else value if data_type == "b" else value.ljust(length)
        encoding = self._encoding(data_type)
        if encoding == "binary": data, count = bytes.fromhex(value), len(value) // 2
        elif encoding == "bcd": data, count = _bcd(value), len(value)
        else: data, count = value.encode(CHARSETS[encoding]), len(value)
        if length_type == "fixed": return data
        digits = _prefix_digits(length_type)
        if self.length_prefix == "binary": return bytes([count]) + data
        return str(count).zfill(digits).encode(CHARSETS[self.length_prefix]) + data

    def _encoding(self, data_type: str) -> str:
        if data_type == "b": return "binary" if self.binary == "binary" else "ascii"
        if data_type in ("n", "z"): return self.numeric
        return self.text

    # ── parsing
    def unpack(self, raw: bytes) -> ISOMessage:
        if self.header: raw = self.header.strip(raw)
        reader = _Reader(raw)
        mti = reader.take(2).hex() if self.mti == "bcd" else reader.take(4).decode(CHARSETS[self.mti])
        message = ISOMessage(mti=mti, definitions=self.definitions)
        bits = self._read_bitmap(reader)
        if bits[0] == "1": bits += self._read_bitmap(reader)
        factory = ISOElementFactory(self.definitions)
        for i, bit in enumerate(bits):
            de_num = i + 1
            if bit != "1" or de_num == 1: continue
            definition = self.definition(de_num)
            if not definition:
                logger.warning(f"Response parser: No definition for DE-{de_num}, cannot parse further.")
                break
            try:
                message.add_data_element(factory.get_element(de_num, self._read_field(reader, definition)))
            except (IndexError, ValueError) as e:
                logger.error(f"Error parsing DE-{de_num} in response: {e}. Message may be malformed.")
                break
        return message

    def _read_bitmap(self, reader) -> str:
        bitmap = reader.take(8) if self.bitmap == "binary" else bytes.fromhex(reader.take(16).decode("ascii"))
        return bin(int.from_bytes(bitmap, "big"))[2:].zfill(64)

    def _read_field(self, reader, definition) -> str:
        _, data_type, length_type, length = definition
        encoding = self._encoding(data_type)
        if length_type == "fixed":
            count = length // 8 if encoding == "binary" else length // 4 if data_type == "b" else length  # 'b' lengths are bits
        elif self.length_prefix == "binary":
            count = reader.take(1)[0]
        else:
            count = int(reader.take(_prefix_digits(length_type)).decode(CHARSETS[self.length_prefix]))
        if encoding == "binary": return reader.take(count).hex().upper()
        if encoding == "bcd": return _unbcd(reader.take((count + 1) // 2), count)
        return reader.take(count).decode(CHARSETS[encoding])


def _prefix_digits(length_type: str) -> int:
    if length_type in ("llvar", ".."): return 2
    if length_type in ("lllvar", "..."): return 3
    raise ValueError(f"Unsupported length type: {length_type}")


def _bcd(digits: str) -> bytes:
    """Packed BCD, right-justified (a leading 0 nibble for an odd count); track 2's '=' travels as nibble D."""
    digits = digits.replace("=", "D")
    return bytes.fromhex(digits.rjust(len(digits) + len(digits) % 2, "0"))


def _unbcd(data: bytes, count: int) -> str:
    return data.hex().upper()[-count:].replace("D", "=") if count else ""


class _Reader:
    def __init__(self, raw: bytes): self.raw, self.pos = raw, 0
    def take(self, n: int) -> bytes:
        if self.pos + n > len(self.raw): raise IndexError(f"needs {n} byte(s) at offset {self.pos}, message has {len(self.raw)}")
        chunk = self.raw[self.pos:self.pos + n]; self.pos += n
        return chunk
