import unittest

from lib import crypto, des


class TestDes(unittest.TestCase):
    def test_des_known_vector(self):
        key, plain = bytes.fromhex("133457799BBCDFF1"), bytes.fromhex("0123456789ABCDEF")
        self.assertEqual(des.encrypt(key, plain).hex().upper(), "85E813540F0AB405")
        self.assertEqual(des.decrypt(key, bytes.fromhex("85E813540F0AB405")), plain)

    def test_tdes_known_vector(self):
        # Checked against pycryptodome's DES3 before it was dropped.
        key = bytes.fromhex("0123456789ABCDEFFEDCBA9876543210")
        self.assertEqual(des.tdes_encrypt(key, bytes.fromhex("4E6F772069732074")).hex().upper(), "D80A0D8B2BAE5E4E")

    def test_kcv(self):
        self.assertEqual(crypto.calculate_kcv("0123456789ABCDEFFEDCBA9876543210"), ("08D7B4", None))
        self.assertEqual(crypto.calculate_kcv("10101010101010101111111111111111"),
                         ("82E136", "Warning: Key degenerates to single DES."))  # halves equal but for parity

    def test_pin_block(self):
        self.assertEqual(crypto.calculate_pin_block_format_0("1111", "471234525678901234", "0123456789ABCDEFFEDCBA9876543210"),
                         "D0FCA59E3AAA6D7F")


if __name__ == "__main__":
    unittest.main()
