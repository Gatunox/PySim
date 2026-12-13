"""Message definitions per network.

ISO (lib/iso_definitions.py) is the default. VISA, MDS and BNET have their own modules
(visa_definitions.py, mds_definitions.py, bnet_definitions.py) that declare only what differs,
using the same names as iso_definitions:

- a table (dict) is merged key by key: a DE, code or entry the network declares replaces ISO's,
  everything else comes from ISO;
- a table of tables is merged one level deeper (iso_data_procesing_codes per code);
- anything else (a list, a string) replaces ISO's value whole.
"""

from functools import cache

from core.models import SubfieldLayout, TestCaseValueType
from .fill import fill_types
from . import iso_definitions, visa_definitions, mds_definitions, bnet_definitions

NETWORK_MODULES = {"MDS": mds_definitions, "BNET": bnet_definitions, "VISA": visa_definitions}
NETWORKS = ["ISO", *NETWORK_MODULES]  # in the order the screens list them, as the template format step does

_layouts = lambda: []  # the subfield layouts there are; the app sets it to those of data/subfield_layouts.json


def use_layouts(source):
    """Where the subfield layouts come from: a function that returns them all (core/Context.py)."""
    global _layouts
    _layouts = source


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
        allowed = self.iso_element_value_type_permissions.get(de_num, self.DEFAULT_VALUE_TYPE_PERMISSIONS)
        if self.layouts(de_num) and TestCaseValueType.SUBFIELDS not in allowed:  # a DE with layouts can be built from them
            allowed = allowed + [TestCaseValueType.SUBFIELDS]
        return allowed + fills

    def layouts(self, de_num: int) -> list[SubfieldLayout]:
        """This network's subfield layouts for a DE, by name."""
        return sorted((l for l in _layouts() if l.network == self.name and l.de == de_num), key=lambda l: l.name)

    def layout(self, de_num: int, name: str) -> SubfieldLayout | None:
        return next((l for l in self.layouts(de_num) if l.name == name), None)


def get_definitions(format_name: str = "ISO") -> Definitions:
    """The definitions of a message format (ISO, VISA, MDS or BNET); unknown names get ISO's."""
    return _definitions((format_name or "ISO").upper())


@cache
def _definitions(name: str) -> Definitions:
    return Definitions(name, NETWORK_MODULES.get(name))


ISO = get_definitions("ISO")
