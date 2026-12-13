"""Message definitions per network.

ISO (lib/iso_definitions.py) is the default. VISA, MDS and BNET have their own modules
(visa_definitions.py, mds_definitions.py, bnet_definitions.py) that declare only what differs,
using the same names as iso_definitions:

- a table (dict) is merged key by key: a DE, code or entry the network declares replaces ISO's,
  everything else comes from ISO;
- a table of tables is merged one level deeper: subfield_layouts per DE and then per layout name
  (a network adds a layout to a DE or replaces one of ISO's), iso_data_procesing_codes per code;
- anything else (a list, a string) replaces ISO's value whole.
"""

from functools import cache

from core.models import SubfieldDef, SubfieldLayout
from .fill import fill_types
from . import iso_definitions, visa_definitions, mds_definitions, bnet_definitions

NETWORK_MODULES = {"VISA": visa_definitions, "MDS": mds_definitions, "BNET": bnet_definitions}


class Definitions:
    """The definitions of one network: its own values first, ISO's for the rest."""

    def __init__(self, name: str, overrides=None, base=iso_definitions):
        self.name = name
        self._overrides = overrides
        self._base = base
        self._cache = {}

    def __getattr__(self, attr):
        if attr.startswith("_"):
            raise AttributeError(attr)
        if attr not in self._cache:
            self._cache[attr] = self._resolve(attr)
        return self._cache[attr]

    def _resolve(self, attr):
        base = getattr(self._base, attr)
        override = getattr(self._overrides, attr, None)
        if override is None:
            return base
        if isinstance(base, dict):
            merged = {**base, **override}
            for key in base.keys() & override.keys():
                if isinstance(base[key], dict) and isinstance(override[key], dict):
                    merged[key] = {**base[key], **override[key]}
            return merged
        return override

    # ── helpers
    def element(self, de_num: int):
        """[name, data type, length type, length] of a DE, or None."""
        return self.iso_data_element_definitions.get(de_num)

    def value_type_permissions(self, de_num: int) -> list:
        """The contents a DE allows: its own list, plus the fills its data type takes (lib/fill.py)."""
        element = self.element(de_num)
        fills = fill_types(de_num, element[1]) if element else []
        return self.iso_element_value_type_permissions.get(de_num, self.DEFAULT_VALUE_TYPE_PERMISSIONS) + fills

    def layouts(self, de_num: int) -> list[SubfieldLayout]:
        """The subfield layouts a DE can use, in the order they are declared."""
        return [_layout(name, spec) for name, spec in self.subfield_layouts.get(de_num, {}).items()]

    def layout(self, de_num: int, name: str) -> SubfieldLayout | None:
        spec = self.subfield_layouts.get(de_num, {}).get(name)
        return _layout(name, spec) if spec else None


def _layout(name: str, spec: dict) -> SubfieldLayout:
    """Builds a SubfieldLayout from its entry in a definitions module."""
    return SubfieldLayout(
        name=name,
        layout_type=spec["type"],
        subfields=[SubfieldDef(*sf) for sf in spec["subfields"]],
        bitmap_bits=spec.get("bitmap_bits", 0),
        token_format=spec.get("token_format"),
        leading=[SubfieldDef(*sf) for sf in spec.get("leading", [])],
    )


def get_definitions(format_name: str = "ISO") -> Definitions:
    """The definitions of a message format (ISO, VISA, MDS or BNET); unknown names get ISO's."""
    return _definitions((format_name or "ISO").upper())


@cache
def _definitions(name: str) -> Definitions:
    return Definitions(name, NETWORK_MODULES.get(name))


ISO = get_definitions("ISO")
