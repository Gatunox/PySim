"""Wire formats: how a message travels on each network. A template's `message_format` names one."""
from .codec import MessageFormat
from .iso import ISO
from .mastercard import BNET, MDS
from .visa import VISA

FORMATS = {f.name: f for f in (ISO, BNET, MDS, VISA)}


def get_format(name: str) -> MessageFormat:
    if name not in FORMATS:
        raise ValueError(f"Message format '{name}' is not implemented.")
    return FORMATS[name]
