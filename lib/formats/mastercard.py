"""Mastercard networks: MTI, fields and LL/LLL prefixes in EBCDIC, binary bitmaps, binary fields as raw bytes.

Banknet (authorization) and MDS (debit) share this encoding; their private fields (DE-48 PDS, DE-112, ...)
are defined with subfield layouts like any other DE, and go in `definitions` only where their size differs.
"""
from .codec import MessageFormat

_EBCDIC = dict(mti="ebcdic", bitmap="binary", numeric="ebcdic", text="ebcdic", binary="binary", length_prefix="ebcdic")

BNET = MessageFormat(name="BNET", **_EBCDIC)
MDS = MessageFormat(name="MDS", **_EBCDIC)
