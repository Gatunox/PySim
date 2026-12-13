import ipaddress
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Any

from .types import TestCaseValueType, CardType 
from lib.validators import (
    is_numeric, is_hexadecimal, is_valid_bin_length, is_valid_fiid_length,
    is_valid_zpk_length, is_valid_pan, is_valid_expiry, is_valid_cvv,
    is_valid_aid, is_valid_atc, is_valid_crypto_version, is_valid_hex_key
)

@dataclass
class ConnectionValue:
    """Represents the configuration for a network connection, either as a client or a server."""
    name: str = ""
    connection_type: str = "client"  # New field: can be 'client' or 'server'
    ip: str = ""
    port: int = 0
    header_format: str = "2H"        # '2H' = 2-byte, '4I' = 4-byte
    header_endianness: str = "big"   # 'big' or 'little'
    
    def __post_init__(self):
        """Performs validation on all fields after initialization."""
        if not isinstance(self.name, str): raise TypeError("Connection name must be a string.")
        if not self.name.strip(): raise ValueError("Connection name cannot be empty.")
        if len(self.name) > 50: raise ValueError("Connection name cannot exceed 50 characters.")
        
        if self.connection_type not in ["client", "server"]:
            raise ValueError("Connection type must be 'client' or 'server'.")
        
        if not isinstance(self.ip, str): raise TypeError("IP must be a string.")
        if not self.ip.strip(): raise ValueError("IP cannot be empty.")
        try:
            ipaddress.ip_address(self.ip)
        except ValueError:
            raise ValueError(f"'{self.ip}' is not a valid IP address.")

        if not isinstance(self.port, int): raise TypeError("Port must be an integer.")
        if not (0 < self.port <= 65535): raise ValueError("Port must be between 1 and 65535.")

        if self.header_format not in ["2H", "4I"]:
            raise ValueError("Header format must be '2H' (2-byte) or '4I' (4-byte).")
        if self.header_endianness not in ["big", "little"]:
            raise ValueError("Header endianness must be 'big' or 'little'.")

    def __str__(self):
        """Provides a clean, readable string representation for UI lists."""
        return f"{self.name} ({self.ip}:{self.port}) [{self.connection_type.title()}]"
    
    def to_dict(self) -> Dict[str, Any]:
        """Serializes the dataclass to a dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'ConnectionValue':
        """Deserializes a dictionary into a ConnectionValue instance."""
        return cls(**data)

@dataclass
class BINValue:
    digits: str
    def __post_init__(self):
        if not isinstance(self.digits, str): raise TypeError("BIN digits must be a string.")
        if not is_numeric(self.digits): raise ValueError(f"Invalid BIN '{self.digits}'. Must be numeric.")
        if not is_valid_bin_length(self.digits): raise ValueError(f"Invalid BIN '{self.digits}'. Must be 6-8 digits long.")
    def to_dict(self): return asdict(self)
    @classmethod
    def from_dict(cls, data: Dict[str, Any]): return cls(**data)

@dataclass
class ZPKValue:
    digits: str
    def __post_init__(self):
        if not isinstance(self.digits, str): raise TypeError("ZPK digits must be a string.")
        if not is_valid_zpk_length(self.digits) or not is_hexadecimal(self.digits): raise ValueError("ZPK must be a 32-character hexadecimal string.")
        self.digits = self.digits.upper()
    def to_dict(self): return asdict(self)
    @classmethod
    def from_dict(cls, data: Dict[str, Any]): return cls(**data)

@dataclass
class Prefix:
    fiid: str
    bins: List[BINValue] = field(default_factory=list)
    def __post_init__(self):
        if not is_valid_fiid_length(self.fiid): raise ValueError(f"FIID '{self.fiid}' must be a 4-digit string.")
    def to_dict(self) -> Dict[str, Any]: return {"fiid": self.fiid, "bins": [b.to_dict() for b in self.bins]}
    @classmethod
    def from_dict(cls, data: Dict[str, Any]):
        bin_objects = [BINValue.from_dict(d) for d in data.get("bins", [])]
        return cls(fiid=data.get("fiid", ""), bins=bin_objects)

@dataclass
class Keys:
    fiid: str
    zpks: List[ZPKValue] = field(default_factory=list)
    def __post_init__(self):
        if not is_valid_fiid_length(self.fiid): raise ValueError(f"FIID '{self.fiid}' must be a 4-digit string.")
    def to_dict(self) -> Dict[str, Any]: return {"fiid": self.fiid, "zpks": [z.to_dict() for z in self.zpks]}
    @classmethod
    def from_dict(cls, data: Dict[str, Any]):
        zpk_objects = [ZPKValue.from_dict(d) for d in data.get("zpks", [])]
        return cls(fiid=data.get("fiid", ""), zpks=zpk_objects)

@dataclass
class Bank:
    name: str
    fiid: str = ""
    def to_dict(self) -> Dict[str, Any]: return asdict(self)
    @classmethod
    def from_dict(cls, data: Dict[str, Any]): return cls(**data)

SUBFIELD_LENGTH_TYPES = ("fixed", ".", "..", "...")
SUBFIELD_LAYOUT_TYPES = ("positional", "bitmap", "token")

@dataclass
class SubfieldDef:
    """One subfield (subelement / token) inside a data element layout."""
    id: str
    name: str = ""
    data_type: str = "ans"
    length_type: str = "fixed"   # 'fixed', '.', '..' or '...'
    length: int = 1              # exact length if fixed, max length otherwise
    def __post_init__(self):
        self.id = str(self.id)
        if not self.id: raise ValueError("Subfield id cannot be empty.")
        if self.length_type not in SUBFIELD_LENGTH_TYPES:
            raise ValueError(f"Subfield '{self.id}': length_type must be one of {SUBFIELD_LENGTH_TYPES}.")
        if not isinstance(self.length, int) or self.length < 1:
            raise ValueError(f"Subfield '{self.id}': length must be a positive integer.")
    def to_dict(self) -> Dict[str, Any]: return asdict(self)
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'SubfieldDef': return cls(**data)

@dataclass
class SubfieldLayout:
    """Describes how a data element is split into subfields.

    layout_type:
      - 'positional': subfields one after another, in list order.
      - 'bitmap':     a hex bitmap of `bitmap_bits` bits, then the present subfields (ids are bit numbers).
      - 'token':      id + length tagged tokens; `token_format` is 'base24' or a dict with
                      prefix, id_length, length_digits and separator.
    leading: subfields that always travel first, by position, before the bitmap or the tokens
             (e.g. Mastercard DE-48's transaction category code before its subelements).
    """
    name: str
    layout_type: str
    subfields: List[SubfieldDef] = field(default_factory=list)
    bitmap_bits: int = 0
    token_format: Any = None
    leading: List[SubfieldDef] = field(default_factory=list)
    network: str = "ISO"  # the message format whose test messages can use it (Configure > Subfield Layouts)
    de: int = 0           # the data element it splits
    def __post_init__(self):
        if not self.name: raise ValueError("Layout name cannot be empty.")
        if self.layout_type not in SUBFIELD_LAYOUT_TYPES:
            raise ValueError(f"Layout '{self.name}': type must be one of {SUBFIELD_LAYOUT_TYPES}.")
        all_ids = [sf.id for sf in self.all_subfields]
        if len(all_ids) != len(set(all_ids)): raise ValueError(f"Layout '{self.name}': subfield ids must be unique.")
        ids = [sf.id for sf in self.subfields]
        if self.layout_type == "bitmap":
            if self.bitmap_bits % 8 or not (8 <= self.bitmap_bits <= 64):
                raise ValueError(f"Layout '{self.name}': bitmap_bits must be a multiple of 8 from 8 to 64.")
            for sf_id in ids:
                if not sf_id.isdigit() or not (1 <= int(sf_id) <= self.bitmap_bits):
                    raise ValueError(f"Layout '{self.name}': bitmap subfield ids must be numbers from 1 to {self.bitmap_bits}.")
        if self.layout_type == "token" and self.token_format is None:
            raise ValueError(f"Layout '{self.name}': token layouts need a token_format.")
    @property
    def all_subfields(self) -> List[SubfieldDef]:
        """Leading subfields first, then the rest, in the order they travel."""
        return self.leading + self.subfields
    def get_subfield(self, sf_id: str) -> 'SubfieldDef | None':
        return next((sf for sf in self.all_subfields if sf.id == sf_id), None)
    def to_dict(self) -> Dict[str, Any]:
        d = {"name": self.name, "network": self.network, "de": self.de, "type": self.layout_type,
             "subfields": [sf.to_dict() for sf in self.subfields]}
        if self.leading: d["leading"] = [sf.to_dict() for sf in self.leading]
        if self.layout_type == "bitmap": d["bitmap_bits"] = self.bitmap_bits
        if self.layout_type == "token": d["token_format"] = self.token_format
        return d
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'SubfieldLayout':
        return cls(
            name=data.get("name", ""),
            layout_type=data.get("type", ""),
            subfields=[SubfieldDef.from_dict(sf) for sf in data.get("subfields", [])],
            bitmap_bits=data.get("bitmap_bits", 0),
            token_format=data.get("token_format"),
            leading=[SubfieldDef.from_dict(sf) for sf in data.get("leading", [])],
            network=data.get("network", "ISO"),
            de=int(data.get("de", 0)),
        )
    @property
    def key(self) -> tuple:
        """What makes a layout unique: its network, DE and name."""
        return (self.network, self.de, self.name)

@dataclass
class TestCaseValue:
    """Defines the generation rule for a single DE value in a test message."""
    value_type: TestCaseValueType
    value: str = ""
    subfields: Dict[str, str] = field(default_factory=dict)  # only used by SUBFIELDS
    layout: str = ""  # SubfieldLayout name, only used by SUBFIELDS
    subfield_types: Dict[str, str] = field(default_factory=dict)  # SUBFIELDS: id -> content (COPY, RANDOM, ZEROS...); FIXED if absent
    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d['value_type'] = self.value_type.name
        if not self.subfields: del d['subfields']
        if not self.layout: del d['layout']
        if not self.subfield_types: del d['subfield_types']
        return d
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'TestCaseValue':
        value_type_name = data.get('value_type')
        try:
            data['value_type'] = TestCaseValueType[value_type_name]
        except (KeyError, TypeError):
            raise ValueError(f"'{value_type_name}' is not a valid TestCaseValueType.")
        return cls(**data)

@dataclass
class MessageTemplate:
    """The 'Recipe': Defines the structure of a reusable message type."""
    name: str
    mti: str
    message_format: str
    required_elements: List[int] = field(default_factory=list)
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'MessageTemplate':
        data = dict(data)
        data.pop('subfield_layouts', None)  # layouts are chosen per DE in each test message now
        return cls(**data)

@dataclass
class TestMessage:
    """A single reusable step in a Test Sequence, linking a template to values."""
    name: str
    template_name: str
    card_name: str = ""
    element_values: Dict[int, TestCaseValue] = field(default_factory=dict)
    tags: List[str] = field(default_factory=list)  # e.g. PURCHASE, EMV; used to find sequences
    def to_dict(self) -> Dict[str, Any]:
        sorted_elements = {str(k): v.to_dict() for k, v in sorted(self.element_values.items())}
        data = {
            "name": self.name,
            "template_name": self.template_name,
            "card_name": self.card_name,
            "element_values": sorted_elements
        }
        if self.tags: data["tags"] = self.tags
        return data
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'TestMessage':
        vals = {int(k): TestCaseValue.from_dict(v) for k, v in data.get("element_values", {}).items()}
        return cls(
            name=data.get("name", ""),
            template_name=data.get("template_name", ""),
            card_name=data.get("card_name", ""), 
            element_values=vals,
            tags=data.get("tags", [])
        )

@dataclass
class TestSequence:
    """An ordered sequence of test message names to be executed."""
    name: str
    steps: List[str] = field(default_factory=list)  # TestMessage names, and wildcard steps (lib/sequence_runner.py)
    role: str = "acquirer"  # acquirer sends the requests, issuer receives them
    def to_dict(self) -> Dict[str, Any]:
        return {"name": self.name, "role": self.role, "steps": self.steps}
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'TestSequence':
        steps = data.get("steps", [])
        return cls(name=data.get("name", ""), steps=steps, role=data.get("role", "acquirer"))

@dataclass
class CardEMVData:
    aid: str = ""; app_name: str = ""; atc: str = "0001"; crypto_ver: str = ""
    issuer_app_data: str = ""; icvv: str = ""; ac_key: str = ""; smi_key: str = ""; smc_key: str = ""
    def __post_init__(self):
        if self.aid: is_valid_aid(self.aid)
        if self.atc: is_valid_atc(self.atc)
        if self.crypto_ver: is_valid_crypto_version(self.crypto_ver)
        if self.ac_key: is_valid_hex_key(self.ac_key)
        if self.smi_key: is_valid_hex_key(self.smi_key)
        if self.smc_key: is_valid_hex_key(self.smc_key)
    def to_dict(self): return asdict(self)
    @classmethod
    def from_dict(cls, data): return cls(**data)

@dataclass
class Card:
    name: str; pan: str; expiry_date: str; card_type: CardType
    service_code: str = "" 
    discretionary_data: str = ""
    cvv: str = ""
    track1_data: str = ""
    track3_data: str = ""
    pin: str = ""
    emv_data: CardEMVData = field(default_factory=CardEMVData)
    def get_track2_data(self) -> str:
        """Constructs Track 2 data from card details."""
        separator = '='
        track2 = f"{self.pan}{separator}{self.expiry_date}{self.service_code}{self.discretionary_data}"
        return track2
    def __post_init__(self):
        if not self.name.strip(): raise ValueError("Card name cannot be empty.")
        is_valid_pan(self.pan); is_valid_expiry(self.expiry_date)
        if self.cvv: is_valid_cvv(self.cvv)
        if self.service_code and (not self.service_code.isdigit() or len(self.service_code) != 3):
            raise ValueError("Service code must be 3 digits.")
        if not isinstance(self.card_type, CardType): raise TypeError("Invalid CardType.")
    def to_dict(self):
        d = asdict(self); d['card_type'] = self.card_type.name; d['emv_data'] = self.emv_data.to_dict(); return d
    @classmethod
    def from_dict(cls, data):
        c_type_name = data.pop('card_type', None)
        emv_dict = data.pop('emv_data', {})
        try: data['card_type'] = CardType[c_type_name]
        except (KeyError, TypeError): raise ValueError(f"'{c_type_name}' is not a valid CardType.")
        data['emv_data'] = CardEMVData.from_dict(emv_dict)
        return cls(**data)