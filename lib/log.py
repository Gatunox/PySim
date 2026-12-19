# file: lib/log.py

import logging
import functools
import os
import sys
import json
import re

from lib.paths import CONFIG_FILE, LOG_FILE

# --- Define custom TRACE log level (lower than DEBUG) ---
TRACE_LEVEL_NUM = 5
logging.addLevelName(TRACE_LEVEL_NUM, "TRACE")

# --- Configure the root logging settings ---
log_file = LOG_FILE

# Clear the log file on startup
with open(log_file, 'w'):
    pass

# Load saved log level from config file, if available
try:
    with open(CONFIG_FILE, "r") as f:
        config = json.load(f)
    saved_level = config.get("log_level", logging.INFO)
    mask_card_data = bool(config.get("mask_card_data", True))
except (FileNotFoundError, json.JSONDecodeError, KeyError):
    saved_level = logging.INFO
    mask_card_data = True  # card data stays out of the logs until you choose to see it

# --- Configure logging with saved or default level ---
logging.basicConfig(
    filename=log_file,
    level=saved_level,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

def set_mask_card_data(on: bool):
    """Masks (or shows) the PAN, tracks and PIN block in the logs from now on."""
    global mask_card_data
    mask_card_data = on


def get_logger(name):
    """Gets a logger instance."""
    return logging.getLogger(name)

def trace_calls(func):
    """
    A decorator to log calls to methods, including the caller's file and line number.
    This version manually constructs the entire log message for accuracy.
    """
    @functools.wraps(func)
    def wrapper_trace_calls(self, *args, **kwargs):
        logger = get_logger(self.__class__.__module__)
        if logger.isEnabledFor(TRACE_LEVEL_NUM):  # finding the caller costs time, so only when TRACE is on
            caller = sys._getframe(1)
            location_info = f"{os.path.basename(caller.f_code.co_filename)}:{caller.f_lineno}"
            logger.log(TRACE_LEVEL_NUM, f"{func.__name__} - Called from - {location_info}")
        return func(self, *args, **kwargs)
    return wrapper_trace_calls


def mask_pan(pan: str) -> str:
    """The first 6 and last 4 digits of a PAN, the rest as '*'; a PAN of 10 digits or fewer is all '*'."""
    return pan[:6] + "*" * (len(pan) - 10) + pan[-4:] if len(pan) > 10 else "*" * len(pan)


def mask_track(track: str) -> str:
    """A track 1 or 2 with its PAN masked and its expiry and service code shown; the name and discretionary data as '*'."""
    match = re.match(r"(\D*)(\d+)(.*)", track, re.S)
    if not match:
        return "*" * len(track)
    lead, pan, rest = match.groups()
    if rest.startswith("^"):  # track 1: ^NAME^YYMM + service code + discretionary data
        name_end = rest.find("^", 1)
        name_end = name_end if name_end > 0 else len(rest) - 1
        shown = rest[name_end:name_end + 8]
        return lead + mask_pan(pan) + "^" + "*" * (name_end - 1) + shown + "*" * (len(rest) - name_end - len(shown))
    shown = rest[:8]  # track 2: the separator, YYMM and the service code
    return lead + mask_pan(pan) + shown + "*" * (len(rest) - len(shown))


MASKERS = {2: mask_pan, 35: mask_track, 45: mask_track, 52: lambda value: "*" * len(value)}


def loggable(de: int, value: str) -> str:
    """`value` of DE-`de` as the logs show it: masked for the PAN, tracks and PIN block while masking is on."""
    masker = MASKERS.get(de) if mask_card_data else None
    return masker(value) if masker and value else value
