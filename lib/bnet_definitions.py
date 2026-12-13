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

Subfield layouts are not declared here: they are made per network in Configure > Subfield Layouts.
"""
