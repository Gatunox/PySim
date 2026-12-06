import unittest

from core.models import ConnectionValue


def make(**overrides) -> ConnectionValue:
    data = dict(name="Test1", connection_type="client", ip="127.0.0.1", port=5000)
    data.update(overrides)
    return ConnectionValue(**data)


class TestConnectionValue(unittest.TestCase):
    def test_valid_client(self):
        self.assertEqual(make().port, 5000)

    def test_valid_server(self):
        self.assertEqual(make(connection_type="server").connection_type, "server")

    def test_empty_name(self):
        with self.assertRaises(ValueError):
            make(name="")

    def test_invalid_connection_type(self):
        with self.assertRaises(ValueError):
            make(connection_type="other")

    def test_empty_ip(self):
        with self.assertRaises(ValueError):
            make(ip="")

    def test_invalid_ip(self):
        with self.assertRaises(ValueError):
            make(ip="256.0.0.1")

    def test_port_zero(self):
        with self.assertRaises(ValueError):
            make(port=0)

    def test_port_out_of_range(self):
        with self.assertRaises(ValueError):
            make(port=65536)

    def test_invalid_header_format(self):
        with self.assertRaises(ValueError):
            make(header_format="3X")

    def test_roundtrip_dict(self):
        conn = make()
        self.assertEqual(ConnectionValue.from_dict(conn.to_dict()), conn)


if __name__ == "__main__":
    unittest.main()
