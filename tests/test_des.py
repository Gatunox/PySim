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

    def test_pin_block_length_is_one_hex_digit(self):
        key = bytes.fromhex("0123456789ABCDEFFEDCBA9876543210")
        block = bytes.fromhex(crypto.calculate_pin_block_format_0("123456789012", "4712345256789012", key.hex()))
        # undo 3DES (EDE with K1, K2, K1) and the PAN field: the PIN field starts 0C for 12 digits
        k1, k2 = key[:8], key[8:]
        clear = des.decrypt(k1, des.encrypt(k2, des.decrypt(k1, block)))
        pin_field = bytes(a ^ b for a, b in zip(clear, bytes.fromhex("0000234525678901")))
        self.assertEqual(pin_field.hex().upper(), "0C123456789012FF")


if __name__ == "__main__":
    unittest.main()
