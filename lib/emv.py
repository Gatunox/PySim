"""EMV chip data for DE-55: the ARQC (EMV Book 2, Annex A) and the tags it signs, as BER-TLV hex.

Ported from ddl-parser's Verify ARQC, with DES from lib/des.py: no EMV or crypto library.
The card's `ac_key` is taken as the issuer master key (IMK-AC): the card key is derived from it with
the PAN and PAN sequence number (option A), so the issuer can verify the ARQC with the same IMK.
"""
import secrets
from datetime import date

from . import des

CHIP_ENTRY_MODES = ("05", "07")  # DE-22 positions 1-2: contact chip, contactless chip
PAN_SEQUENCE_NUMBER = "00"
DEFAULT_COUNTRY = "0840"
DEFAULT_CURRENCY = "0840"
AIP = "1800"
TVR = "0000000000"
CID_ARQC = "80"

# Each scheme: how the session key is derived, the MAC padding, and the part of 9F10 it signs.
SCHEMES = {
    "visa10": ("none", 1, lambda iad: iad[3:7]),
    "visa18": ("csk", 2, lambda iad: iad),
    "mc10": ("mc", 2, lambda iad: iad[2:8]),
    "mc11": ("mc", 2, lambda iad: iad[2:8] + iad[10:18 if len(iad) <= 20 else 26]),
    "mc14": ("csk", 2, lambda iad: iad[2:8]),
    "mc15": ("csk", 2, lambda iad: iad[2:8] + iad[10:18 if len(iad) <= 20 else 26]),
}
# Card type and cryptogram version (hex, as the card stores it) to scheme; an empty version uses the first.
SCHEME_BY_CARD = {
    "VISA": {"0A": "visa10", "12": "visa18", "16": "visa18"},
    "MASTERCARD": {"10": "mc10", "11": "mc11", "14": "mc14", "15": "mc15"},
}
# Signed in this order by every scheme, then what the scheme takes from 9F10.
ARQC_TAGS = ("9F02", "9F03", "9F1A", "95", "5F2A", "9A", "9C", "9F37", "82", "9F36")


def is_chip_entry(entry_mode: str) -> bool:
    return entry_mode[:2] in CHIP_ENTRY_MODES


def scheme_for(card_type: str, crypto_ver: str) -> str:
    versions = SCHEME_BY_CARD.get(card_type)
    if not versions:
        raise ValueError(f"ARQC is not supported for {card_type} cards.")
    if not crypto_ver:
        return next(iter(versions.values()))
    if crypto_ver.upper() not in versions:
        raise ValueError(f"Cryptogram version {crypto_ver} is not supported for {card_type} cards.")
    return versions[crypto_ver.upper()]


def default_iad(scheme: str) -> str:
    """Issuer application data (9F10) for a card that does not set its own."""
    if scheme.startswith("visa"):
        return "0601" + ("0A" if scheme == "visa10" else "12") + "03A00000"
    return "01" + scheme[2:] + "A00000000000" + "0000" + "0000000000000000"


def card_key(imk: bytes, pan: str, psn: str) -> bytes:
    """The card's own key from the issuer master key (option A)."""
    y = bytes.fromhex((pan + psn)[-16:].rjust(16, "0"))
    return des.tdes_encrypt(imk, y) + des.tdes_encrypt(imk, bytes(b ^ 0xFF for b in y))


def session_key(how: str, key: bytes, atc: bytes, un: bytes) -> bytes:
    if how == "none":
        return key
    r = atc + (b"\x00\x00" + un if how == "mc" else bytes(6))
    return b"".join(des.tdes_encrypt(key, r[:2] + bytes([v]) + r[3:]) for v in (0xF0, 0x0F))


def mac(key: bytes, data: bytes, pad: int) -> bytes:
    """ISO 9797-1 MAC algorithm 3 with padding method 1 or 2."""
    data = data + b"\x80" if pad == 2 else data
    data += bytes(-len(data) % 8)
    h = bytes(8)
    for i in range(0, len(data), 8):
        h = des.encrypt(key[:8], bytes(a ^ b for a, b in zip(h, data[i:i + 8])))
    return des.encrypt(key[:8], des.decrypt(key[8:], h))


def arqc(imk_hex: str, pan: str, psn: str, scheme: str, tags: dict[str, str]) -> str:
    how, pad, signed_iad = SCHEMES[scheme]
    atc, un = bytes.fromhex(tags["9F36"]), bytes.fromhex(tags["9F37"])
    key = session_key(how, card_key(bytes.fromhex(imk_hex), pan, psn), atc, un)
    data = b"".join(bytes.fromhex(tags[t]) for t in ARQC_TAGS) + signed_iad(bytes.fromhex(tags["9F10"]))
    return mac(key, data, pad).hex().upper()


def tlv(tags: dict[str, str]) -> str:
    out = ""
    for tag, value in tags.items():
        n = len(value) // 2
        out += tag + (f"{n:02X}" if n < 0x80 else f"81{n:02X}") + value
    return out


def build_de55(card, amount: str, currency: str, country: str, processing_code: str,
               un: str = None, today: date = None) -> str:
    """DE-55 for an ARQC request: the tags the cryptogram signs, then 9F10, 9F26, 9F27, 84 and 5F34."""
    emv = card.emv_data
    if not emv.ac_key:
        raise ValueError(f"Card '{card.name}' has no AC key to calculate the ARQC.")
    scheme = scheme_for(card.card_type.name, emv.crypto_ver)
    tags = {
        "9F02": amount.zfill(12), "9F03": "000000000000", "9F1A": country.zfill(4), "95": TVR,
        "5F2A": currency.zfill(4), "9A": (today or date.today()).strftime("%y%m%d"), "9C": processing_code[:2],
        "9F37": un or secrets.token_hex(4).upper(), "82": AIP, "9F36": emv.atc,
        "9F10": emv.issuer_app_data or default_iad(scheme),
    }
    tags["9F26"] = arqc(emv.ac_key, card.pan, PAN_SEQUENCE_NUMBER, scheme, tags)
    tags["9F27"] = CID_ARQC
    if emv.aid: tags["84"] = emv.aid
    tags["5F34"] = PAN_SEQUENCE_NUMBER
    return tlv(tags)


def next_atc(atc: str) -> str:
    return f"{(int(atc, 16) + 1) % 0x10000:04X}"
