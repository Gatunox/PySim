"""Visa VTS (Base I) definitions: only what differs from lib/iso_definitions.py.

Declare any name of iso_definitions here with just the entries that change for VISA; the rest
comes from ISO (see lib/definitions.py). Examples:

    from core.types import TestCaseValueType

    # A DE whose name, data type or length differs
    iso_data_element_definitions = {
        48: [ "Additional data (VISA)", "ans", "...", 999 ],
    }

    # Content types a DE allows in test messages
    iso_element_value_type_permissions = {
        62: [TestCaseValueType.FIXED, TestCaseValueType.COPY, TestCaseValueType.SUBFIELDS],
    }

    # Subfield layouts: added to ISO's for that DE, or replacing one with the same name
    subfield_layouts = {
        62: {
            "VISA DE62 example": {"type": "bitmap", "bitmap_bits": 64, "subfields": [
                [ "1",  "Authorization characteristics indicator", "an", "fixed", 1 ],
            ]},
        },
    }
"""
