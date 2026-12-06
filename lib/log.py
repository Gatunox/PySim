# file: lib/log.py

import logging
import functools
import inspect
import os
import json

# --- Define custom TRACE log level (lower than DEBUG) ---
TRACE_LEVEL_NUM = 5
logging.addLevelName(TRACE_LEVEL_NUM, "TRACE")

# --- Configure the root logging settings ---
log_file = 'pysim.log'

# Clear the log file on startup
with open(log_file, 'w'):
    pass

# Load saved log level from config file, if available
try:
    with open("data/config.json", "r") as f:
        config = json.load(f)
    saved_level = config.get("log_level", TRACE_LEVEL_NUM)
except (FileNotFoundError, json.JSONDecodeError, KeyError):
    saved_level = TRACE_LEVEL_NUM

# --- Configure logging with saved or default level ---
logging.basicConfig(
    filename=log_file,
    level=saved_level,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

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
        try:
            # Inspect the call stack to find the caller's location
            caller_frame = inspect.stack()[1]
            caller_filename = os.path.basename(caller_frame.filename)
            caller_lineno = caller_frame.lineno
            location_info = f"{caller_filename}:{caller_lineno}"
        except IndexError:
            location_info = "Unknown"
        
        logger = get_logger(self.__class__.__module__)
        
        # Construct the full message and use logger.log()
        log_message = f"{func.__name__} - Called from - {location_info}"
        logger.log(TRACE_LEVEL_NUM, log_message)
        
        # Execute the original function
        result = func(self, *args, **kwargs)
        
        return result
    return wrapper_trace_calls