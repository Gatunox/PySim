import unittest

from lib.formats import get_format, FORMATS
from lib.iso_elements import ISOElementFactory
from lib.iso_message import ISOMessage

VALUES = {2: "4566123478940001", 3: "000000", 4: "000000001000", 11: "000001", 22: "051",
          35: "4566123478940001=2912101", 41: "TERM0001", 49: "840", 55: "9F2608AABBCCDDEEFF0011", 126: "& 0000300046"}


def message(values=VALUES, mti="0200"):
    m = ISOMessage(mti)
    for de, v in values.items():
        m.add_data_element(ISOElementFactory().get_element(de, v))
    return m


class TestFormats(unittest.TestCase):
    def test_every_format_parses_what_it_packs(self):
        for name, fmt in FORMATS.items():
            with self.subTest(format=name):
                parsed = fmt.unpack(fmt.pack(message()))
                self.assertEqual(parsed.mti, "0200")
                self.assertEqual({k: e.value for k, e in parsed.elements.items()}, VALUES)

    def test_iso_is_pysims_ascii_format(self):
        raw = get_format("ISO").pack(message({3: "000000", 32: "123456"}))
        self.assertEqual(raw, b"0200" + b"2000000100000000" + b"000000" + b"06123456")

    def test_mastercard_uses_ebcdic_and_binary_bitmap(self):
        raw = get_format("BNET").pack(message({3: "000000", 32: "123456", 55: "9F2701"}))
        self.assertEqual(raw[:4], "0200".encode("cp037"))
        self.assertEqual(raw[4:12].hex().upper(), "2000000100000200")
        self.assertEqual(raw[12:18], "000000".encode("cp037"))
        self.assertEqual(raw[18:26], "06123456".encode("cp037"))
        self.assertEqual(raw[26:], "003".encode("cp037") + bytes.fromhex("9F2701"))

    def test_visa_header_bcd_and_binary_lengths(self):
        raw = get_format("VISA").pack(message({2: "4566123478940001", 22: "051", 35: "4566123478940001=2912101", 41: "TERM0001"}))
        header, body = raw[:22], raw[22:]
        self.assertEqual(header[0], 22)
        self.assertEqual(int.from_bytes(header[3:5], "big"), len(raw))
        self.assertEqual(body[:2].hex(), "0200")
        fields = body[10:]
        self.assertEqual(fields[:9].hex().upper(), "10" + "4566123478940001")  # length byte, then BCD
        self.assertEqual(fields[9:11].hex(), "0051")                           # odd count: a leading 0 nibble
        self.assertEqual(fields[11:24].hex().upper(), "18" + "4566123478940001D2912101")  # track 2: '=' travels as D
        self.assertEqual(fields[24:], "TERM0001".encode("cp037"))

    def test_unknown_format(self):
        with self.assertRaises(ValueError):
            get_format("BIC")


if __name__ == "__main__":
    unittest.main()
