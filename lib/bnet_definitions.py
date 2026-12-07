"""Mastercard Banknet definitions: only what differs from lib/iso_definitions.py.

Declare any name of iso_definitions here with just the entries that change for BNET; the rest
comes from ISO (see lib/definitions.py). Examples:

    from core.types import TestCaseValueType

    # A DE whose name, data type or length differs
    iso_data_element_definitions = {
        48: [ "Additional data (BNET)", "ans", "...", 999 ],
    }

    # Content types a DE allows in test messages
    iso_element_value_type_permissions = {
        62: [TestCaseValueType.FIXED, TestCaseValueType.COPY, TestCaseValueType.SUBFIELDS],
    }

    # Subfield layouts: added to ISO's for that DE, or replacing one with the same name.
    # DE-48 shape: a leading transaction category code, then subelements as id(2) + length(2) + data.
    subfield_layouts = {
        48: {
            "BNET DE48": {"type": "token",
                        "token_format": {"prefix": "", "id_length": 2, "length_digits": 2, "separator": ""},
                        "leading": [
                [ "TCC", "Transaction category code", "an", "fixed", 1 ],
            ], "subfields": [
                [ "42",  "<subelement name from the spec>", "ans", "..", 99 ],
            ]},
        },
        62: {
            "BNET DE62 example": {"type": "bitmap", "bitmap_bits": 64, "subfields": [
                [ "1",  "<subfield name from the spec>", "an", "fixed", 1 ],
            ]},
        },
    }
"""
