# file: lib/iso_message.py (CORRECTED)

import logging
import random
from datetime import datetime, timezone
from .iso_elements import ISODataElement, ISOElementFactory
from .definitions import ISO
from .log import trace_calls

logger = logging.getLogger(__name__)

class ISOMessage:
    @trace_calls
    def __init__(self, mti: str, definitions=None):
        if not mti or len(mti) != 4 or not mti.isdigit():
            raise ValueError(f"Invalid MTI: '{mti}'")
        self.mti = mti
        self.definitions = definitions or ISO  # the network's definitions (lib/definitions.py)
        self.elements: dict[int, ISODataElement] = {}

    @trace_calls
    def add_data_element(self, element: ISODataElement):
        if not isinstance(element, ISODataElement):
            raise TypeError("Can only add ISODataElement objects to an ISOMessage.")
        if element.number == 1:
            raise ValueError("DE-1 (Bitmap) is a structural field and should not be added as a data element.")
        self.elements[element.number] = element

    @trace_calls
    def _generate_bitmap(self) -> tuple[str, str | None]:
        has_secondary = any(de_num > 64 for de_num in self.elements.keys())
        primary_bitmap_bits = [0] * 64
        secondary_bitmap_bits = [0] * 64 if has_secondary else []
        
        if has_secondary:
            primary_bitmap_bits[0] = 1

        for de_num in self.elements.keys():
            if 2 <= de_num <= 64:
                primary_bitmap_bits[de_num - 1] = 1
            elif 65 <= de_num <= 128:
                secondary_bitmap_bits[de_num - 65] = 1

        primary_int = int("".join(map(str, primary_bitmap_bits)), 2)
        primary_hex = f"{primary_int:016X}"

        secondary_hex = None
        if has_secondary:
            secondary_int = int("".join(map(str, secondary_bitmap_bits)), 2)
            secondary_hex = f"{secondary_int:016X}"

        return primary_hex, secondary_hex

    @trace_calls
    def get_message(self) -> str:
        return self.get_message_bytes().decode('ascii')

    @trace_calls
    def get_message_bytes(self) -> bytes:
        """The message in PySim's ASCII ISO format; other networks pack it with lib.formats."""
        from .formats import ISO
        return ISO.pack(self)

    @trace_calls
    def show(self):
        primary_hex, secondary_hex = self._generate_bitmap()
        print(f"--- ISOMessage (MTI: {self.mti}) ---")
        print(f"  DE-1 (Primary Bitmap): '{primary_hex}'")
        if secondary_hex:
            print(f"  Secondary Bitmap:    '{secondary_hex}'")

        for de_num in sorted(self.elements.keys()):
            print(f"  {self.elements[de_num]}")
        print("--------------------------")

    @classmethod
    @trace_calls
    def from_bytes(cls, raw_bytes: bytes) -> 'ISOMessage':
        """Parses a message in PySim's ASCII ISO format; other networks parse with lib.formats."""
        from .formats import ISO
        return ISO.unpack(raw_bytes)
    
    @classmethod
    @trace_calls
    def create_echo_response(cls, request_msg, response_code: str = "00"):
        """The request answered with itself: the response MTI, DE-39 `response_code`, DE-38 an authorization code
        when approved (none when declined), and DE-7 the current time when the request carries it."""
        mti = request_msg.mti
        response_mti = mti[:2] + str(int(mti[2]) + 1) + mti[3]  # 0200 -> 0210, 0420 -> 0430
        response_msg = cls(response_mti, request_msg.definitions)
        factory = ISOElementFactory(request_msg.definitions)
        for de_num, element in request_msg.elements.items():
            if de_num not in (1, 38):  # not the bitmap, nor an authorization code the request may carry
                response_msg.add_data_element(factory.get_element(de_num, element.value))
        if 7 in request_msg.elements:
            response_msg.add_data_element(factory.get_element(7, datetime.now(timezone.utc).strftime("%m%d%H%M%S")))
        if response_code == "00":
            response_msg.add_data_element(factory.get_element(38, f"{random.randint(0, 999999):06d}"))
        response_msg.add_data_element(factory.get_element(39, response_code))
        return response_msg