import unittest
from types import SimpleNamespace

from core.types import TestCaseValueType
from lib import iso_definitions
from lib.definitions import ISO, Definitions, get_definitions
from lib.exceptions import MessageGenerationError
from lib.formats import get_format
from lib.iso_elements import ISODataElement

# A network that changes DE-48's length, adds DE-62 subfields, a layout on DE-48 and a processing code.
NETWORK = SimpleNamespace(
    iso_data_element_definitions={48: ["Additional data (network)", "ans", "...", 10]},
    iso_element_value_type_permissions={62: [TestCaseValueType.FIXED, TestCaseValueType.SUBFIELDS]},
    iso_data_procesing_codes={"tran_codes": {"99": "Network purchase"}},
    subfield_layouts={48: {"Network layout": {"type": "positional", "subfields": [["01", "Flag", "an", "fixed", 1]]}}},
)


class TestDefinitions(unittest.TestCase):
    def setUp(self):
        self.defs = Definitions("NET", NETWORK)

    def test_override_and_fallback(self):
        self.assertEqual(self.defs.element(48), ["Additional data (network)", "ans", "...", 10])
        self.assertEqual(self.defs.element(2), iso_definitions.iso_data_element_definitions[2])
        self.assertEqual(self.defs.iso_message_types, iso_definitions.iso_message_types)
        self.assertEqual(self.defs.value_type_permissions(62), [TestCaseValueType.FIXED, TestCaseValueType.SUBFIELDS,  # then the fills of ans
                                                                TestCaseValueType.ZEROS, TestCaseValueType.BLANKS, TestCaseValueType.SEQUENCE])
        self.assertEqual(self.defs.value_type_permissions(48), ISO.value_type_permissions(48))

    def test_nested_tables_merge_per_entry(self):
        self.assertIn("99", self.defs.iso_data_procesing_codes["tran_codes"])
        self.assertIn("00", self.defs.iso_data_procesing_codes["tran_codes"])
        self.assertEqual(self.defs.iso_data_procesing_codes["acct_codes"], iso_definitions.iso_data_procesing_codes["acct_codes"])
        names = [layout.name for layout in self.defs.layouts(48)]
        self.assertIn("Network layout", names)
        self.assertIn("DE48 positional example", names)  # ISO's layouts stay available
        self.assertEqual(self.defs.layouts(126), ISO.layouts(126))

    def test_elements_use_their_definitions(self):
        ISODataElement(48, "A" * 20)  # ISO allows 999
        with self.assertRaises(MessageGenerationError):
            ISODataElement(48, "A" * 20, definitions=self.defs)
        ISODataElement(3, "990000", definitions=self.defs)  # tran code 99 exists only in this network
        with self.assertRaises(MessageGenerationError):
            ISODataElement(3, "990000")

    def test_networks_fall_back_to_iso(self):
        for name in ("VISA", "MDS", "BNET"):
            self.assertEqual(get_format(name).definitions.element(2), ISO.element(2))
        self.assertIs(get_definitions("iso"), ISO)
        self.assertEqual([layout.name for layout in ISO.layouts(48)], ["DE48 positional example", "DE48 bitmap example"])


if __name__ == "__main__":
    unittest.main()
