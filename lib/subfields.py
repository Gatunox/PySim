# file: lib/subfields.py
"""Build and parse data elements made of subfields (positional, bitmap or token layouts).

A layout's leading subfields always travel first, by position, before the rest of the layout."""

from core.models import SubfieldDef, SubfieldLayout, TestCaseValueType
from .exceptions import MessageGenerationError
from .iso_elements import CONTENT_VALIDATOR_MAP

LENGTH_DIGITS = {".": 1, "..": 2, "...": 3}

# BASE24 token data: header "& " + token count(5, header included) + total length(5, header included),
# then each token "! " + id(2) + data length(5) + " " + data.
BASE24_TOKEN_FORMAT = {"header": "base24", "prefix": "! ", "id_length": 2, "length_digits": 5, "separator": " "}
DEFAULT_TOKEN_FORMAT = {"header": None, "prefix": "", "id_length": 2, "length_digits": 3, "separator": ""}
BASE24_HEADER_EYECATCHER = "& "
BASE24_HEADER_LENGTH = 12


def _error(layout: SubfieldLayout, de_num, message: str) -> MessageGenerationError:
    where = f"DE-{de_num} " if de_num else ""
    return MessageGenerationError(message, f"{where}layout '{layout.name}': {message}", de_num)


def resolve_token_format(token_format) -> dict:
    if token_format == "base24":
        return dict(BASE24_TOKEN_FORMAT)
    if isinstance(token_format, dict):
        fmt = {**DEFAULT_TOKEN_FORMAT, **token_format}
        if fmt["header"] not in (None, "base24"):
            raise ValueError(f"Unknown token header '{fmt['header']}'.")
        if fmt["id_length"] < 1 or fmt["length_digits"] < 1:
            raise ValueError("Token id_length and length_digits must be at least 1.")
        return fmt
    raise ValueError(f"Unknown token_format '{token_format}'. Use 'base24' or a dict.")


def validate_subfield_value(sf: SubfieldDef, value: str) -> str | None:
    """Returns an error message if the value is not valid for the subfield, else None."""
    if sf.length_type == "fixed" and len(value) != sf.length:
        return f"Subfield {sf.id} requires exactly {sf.length} characters (got {len(value)})."
    if len(value) > sf.length:
        return f"Subfield {sf.id} allows at most {sf.length} characters (got {len(value)})."
    validator = CONTENT_VALIDATOR_MAP.get(sf.data_type)
    if validator and value and not validator[0](value):
        return f"Subfield {sf.id} requires {validator[1]} content."
    return None


def _encode_item(sf: SubfieldDef, value: str) -> str:
    if sf.length_type == "fixed":
        return value
    return str(len(value)).zfill(LENGTH_DIGITS[sf.length_type]) + value


def _decode_item(sf: SubfieldDef, raw: str, pos: int) -> tuple[str, int]:
    if sf.length_type == "fixed":
        size = sf.length
    else:
        digits = LENGTH_DIGITS[sf.length_type]
        size_str = raw[pos:pos + digits]
        if len(size_str) != digits or not size_str.isdigit():
            raise ValueError(f"invalid length indicator '{size_str}' for subfield {sf.id}")
        size, pos = int(size_str), pos + digits
    value = raw[pos:pos + size]
    if len(value) != size:
        raise ValueError(f"data ends inside subfield {sf.id}")
    return value, pos + size


def encode(layout: SubfieldLayout, values: dict[str, str], de_num: int = None) -> str:
    """Builds the data element value from subfield values."""
    unknown = [sf_id for sf_id in values if layout.get_subfield(sf_id) is None]
    if unknown:
        raise _error(layout, de_num, f"Unknown subfield(s): {', '.join(unknown)}.")
    for sf_id, value in values.items():
        if (err := validate_subfield_value(layout.get_subfield(sf_id), value)):
            raise _error(layout, de_num, err)

    missing = [sf.id for sf in layout.leading if sf.id not in values]
    if missing:
        raise _error(layout, de_num, f"Leading subfield(s) {', '.join(missing)} must have a value.")
    return "".join(_encode_item(sf, values[sf.id]) for sf in layout.leading) + _encode_body(layout, values, de_num)


def _encode_body(layout: SubfieldLayout, values: dict[str, str], de_num) -> str:
    if layout.layout_type == "positional":
        # Only subfields with a value travel, in layout order; removed subfields are left out.
        parts = [_encode_item(sf, values[sf.id]) for sf in layout.subfields if sf.id in values]
        return "".join(parts)

    if layout.layout_type == "bitmap":
        bits = 0
        parts = []
        for sf in sorted(layout.subfields, key=lambda s: int(s.id)):
            if sf.id in values:
                bits |= 1 << (layout.bitmap_bits - int(sf.id))
                parts.append(_encode_item(sf, values[sf.id]))
        return f"{bits:0{layout.bitmap_bits // 4}X}" + "".join(parts)

    # token
    fmt = resolve_token_format(layout.token_format)
    max_len = 10 ** fmt["length_digits"] - 1
    tokens = []
    for sf in layout.subfields:
        if sf.id not in values:
            continue
        value = values[sf.id]
        if len(sf.id) != fmt["id_length"]:
            raise _error(layout, de_num, f"Token id '{sf.id}' must be {fmt['id_length']} characters long.")
        if len(value) > max_len:
            raise _error(layout, de_num, f"Token {sf.id} is longer than {max_len} characters.")
        tokens.append(f"{fmt['prefix']}{sf.id}{str(len(value)).zfill(fmt['length_digits'])}{fmt['separator']}{value}")
    body = "".join(tokens)
    if fmt["header"] == "base24":
        count = len(tokens) + 1
        total = BASE24_HEADER_LENGTH + len(body)
        return f"{BASE24_HEADER_EYECATCHER}{count:05d}{total:05d}" + body
    return body


def decode(layout: SubfieldLayout, raw: str, de_num: int = None) -> dict[str, str]:
    """Splits a data element value into its subfields. Token ids not in the layout are kept as they are."""
    try:
        return _decode(layout, raw)
    except ValueError as e:
        raise _error(layout, de_num, f"Cannot parse subfields: {e}.")


def _decode(layout: SubfieldLayout, raw: str) -> dict[str, str]:
    values, pos = {}, 0
    for sf in layout.leading:
        values[sf.id], pos = _decode_item(sf, raw, pos)
    values.update(_decode_body(layout, raw[pos:]))
    return values


def _decode_body(layout: SubfieldLayout, raw: str) -> dict[str, str]:
    values = {}
    if layout.layout_type == "positional":
        pos = 0
        for sf in layout.subfields:
            if pos >= len(raw):
                break
            values[sf.id], pos = _decode_item(sf, raw, pos)
        if pos != len(raw):
            raise ValueError(f"{len(raw) - pos} unexpected characters after the last subfield")
        return values

    if layout.layout_type == "bitmap":
        hex_len = layout.bitmap_bits // 4
        bitmap_hex = raw[:hex_len]
        try:
            bits = int(bitmap_hex, 16)
        except ValueError:
            raise ValueError(f"invalid bitmap '{bitmap_hex}'")
        if len(bitmap_hex) != hex_len:
            raise ValueError(f"invalid bitmap '{bitmap_hex}'")
        pos = hex_len
        for bit in range(1, layout.bitmap_bits + 1):
            if bits & (1 << (layout.bitmap_bits - bit)):
                sf = layout.get_subfield(str(bit))
                if sf is None:
                    raise ValueError(f"bit {bit} is set but the layout does not define it")
                values[sf.id], pos = _decode_item(sf, raw, pos)
        if pos != len(raw):
            raise ValueError(f"{len(raw) - pos} unexpected characters after the last subfield")
        return values

    # token
    fmt = resolve_token_format(layout.token_format)
    pos = 0
    if fmt["header"] == "base24":
        header = raw[:BASE24_HEADER_LENGTH]
        if not header.startswith(BASE24_HEADER_EYECATCHER) or not header[2:].isdigit() or len(header) != BASE24_HEADER_LENGTH:
            raise ValueError(f"invalid BASE24 token header '{header}'")
        if int(header[7:12]) != len(raw):
            raise ValueError(f"BASE24 header total length {int(header[7:12])} does not match data length {len(raw)}")
        pos = BASE24_HEADER_LENGTH
    prefix, id_len, len_digits, sep = fmt["prefix"], fmt["id_length"], fmt["length_digits"], fmt["separator"]
    while pos < len(raw):
        if raw[pos:pos + len(prefix)] != prefix:
            raise ValueError(f"expected token prefix '{prefix}' at position {pos}")
        pos += len(prefix)
        token_id = raw[pos:pos + id_len]
        pos += id_len
        size_str = raw[pos:pos + len_digits]
        if len(size_str) != len_digits or not size_str.isdigit():
            raise ValueError(f"invalid length '{size_str}' for token '{token_id}'")
        pos += len_digits
        if raw[pos:pos + len(sep)] != sep:
            raise ValueError(f"expected separator after token '{token_id}' length")
        pos += len(sep)
        value = raw[pos:pos + int(size_str)]
        if len(value) != int(size_str):
            raise ValueError(f"data ends inside token '{token_id}'")
        values[token_id] = value
        pos += int(size_str)
    return values


def layouts_for_test_message(test_message, definitions) -> dict[int, SubfieldLayout]:
    """Returns {DE number: layout} for the SUBFIELDS values of a test message, failing if a layout is unset or
    is not one of that DE's layouts for the network (Configure > Subfield Layouts)."""
    result = {}
    for de_num, tcv in test_message.element_values.items():
        if tcv.value_type != TestCaseValueType.SUBFIELDS:
            continue
        if not tcv.layout:
            raise MessageGenerationError(
                f"No subfield layout for DE-{de_num}",
                f"DE-{de_num} of test message '{test_message.name}' is SUBFIELDS, but no subfield layout was chosen for it.", de_num)
        layout = definitions.layout(de_num, tcv.layout)
        if not layout:
            raise MessageGenerationError(
                f"Subfield layout '{tcv.layout}' not found",
                f"Test message '{test_message.name}' uses subfield layout '{tcv.layout}' for DE-{de_num}, "
                f"but {definitions.name} has no such layout for DE-{de_num} (Configure > Subfield Layouts).", de_num)
        result[de_num] = layout
    return result
