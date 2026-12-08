# file: lib/transaction_logger.py (CORRECTED)

import logging
import os
import sys
from .iso_message import ISOMessage
from .exceptions import MessageGenerationError
from . import subfields
from .paths import LOGS_DIR
from . import log

# This dictionary will cache logger instances to avoid re-creating handlers.
_loggers = {}

# --- Layout Constants ---
TOTAL_WIDTH = 194
SEPARATOR_COLUMN = 115
INDENTATION = " " * 7
DE_NAME_MAX_LEN = 30
VALUE_WRAP_WIDTH = 60

# --- Component Widths for Precise Alignment ---
DE_NUM_WIDTH = 7      # "DE-XXX "
DE_NAME_WIDTH = DE_NAME_MAX_LEN
DE_LEN_WIDTH = 9      # "(len=XXX)"
# Total width of the label part on the left for padding alignment
LEFT_LABEL_WIDTH = DE_NUM_WIDTH + DE_NAME_WIDTH + 1 + DE_LEN_WIDTH

def _wrap_value(value: str) -> list[str]:
    """Wraps a value string. 'Not Present' is not bracketed."""
    if value == "Not Present":
        return [value]
    if not value:
        return [f"[{'':<{VALUE_WRAP_WIDTH}}]"]
    
    chunks = [value[i:i + VALUE_WRAP_WIDTH] for i in range(0, len(value), VALUE_WRAP_WIDTH)]
    return [f"[{chunk:<{VALUE_WRAP_WIDTH}}]" for chunk in chunks]

def _decode_subfields(layout, element) -> dict[str, str]:
    if layout is None or element is None: return {}
    try:
        return subfields.decode(layout, element.value)
    except MessageGenerationError:
        return {}

def _format_transaction_body(request: ISOMessage, response: ISOMessage | None, subfield_layouts: dict | None = None) -> str:
    """Formats only the body of the transaction (Bitmaps and DEs)."""
    lines = []

    # --- Row Formatting Helper ---
    def add_row(left_label, left_value, separator, right_label, right_value, is_indented=False):
        left_values = _wrap_value(left_value)
        right_values = _wrap_value(right_value)
        num_lines = max(len(left_values), len(right_values))

        for i in range(num_lines):
            prefix = INDENTATION if is_indented else ""
            current_label_text = left_label if i == 0 else ""
            current_label = (prefix + current_label_text).ljust(LEFT_LABEL_WIDTH)
            colon = ":" if i == 0 else " "
            val = left_values[i] if i < len(left_values) else ""
            left_side = f"{current_label} {colon} {val}"
            
            current_r_label = right_label if i == 0 else " " * len(right_label)
            r_colon = ":" if i == 0 and (right_value or current_r_label.strip()) else " "
            r_val = right_values[i] if i < len(right_values) else ""
            right_side = f"{current_r_label} {r_colon} {r_val}" if right_value or (i==0 and current_r_label.strip()) else ""

            lines.append(f"{left_side.ljust(SEPARATOR_COLUMN - 1)} {separator if i == 0 else ' '} {right_side}")

    # --- Bitmaps ---
    req_primary, _ = request._generate_bitmap()
    res_primary, _ = (response._generate_bitmap() if response else (None, None))
    
    bitmap_label_width = LEFT_LABEL_WIDTH - len(INDENTATION)
    left_bitmap_label = "Primary Bitmap".ljust(bitmap_label_width)
    right_bitmap_label = "".ljust(DE_LEN_WIDTH)
    
    add_row(
        left_bitmap_label, req_primary,
        "=" if req_primary == res_primary else "|",
        right_bitmap_label, res_primary or "",
        is_indented=True
    )
    
    # --- Data Elements ---
    req_keys = set(request.elements.keys())
    res_keys = set(response.elements.keys()) if response else set()
    all_keys = sorted(list(req_keys | res_keys))

    for key in all_keys:
        req_elem = request.elements.get(key)
        res_elem = response.elements.get(key) if response else None

        name = ""
        if req_elem: name = req_elem.name or ""
        elif res_elem: name = res_elem.name or ""

        if len(name) > DE_NAME_WIDTH:
            formatted_name = name[:DE_NAME_WIDTH - 3] + "..."
        else:
            formatted_name = name
        
        l_num = f"DE-{key:<3} ".ljust(DE_NUM_WIDTH)
        l_name = formatted_name.ljust(DE_NAME_WIDTH)
        l_len = f"(len={len(req_elem.value):03})" if req_elem else ""
        left_label = f"{l_num}{l_name} {l_len.ljust(DE_LEN_WIDTH)}"
        
        r_len = f"(len={len(res_elem.value):03})" if response and res_elem else ""
        right_label = r_len.ljust(DE_LEN_WIDTH)
        
        # This logic correctly determines the value for the right side
        right_value = ""
        if response:
            right_value = log.loggable(key, res_elem.value) if res_elem else "Not Present"

        add_row(
            left_label, log.loggable(key, req_elem.value) if req_elem else "Not Present",
            "=" if req_elem and res_elem and req_elem.value == res_elem.value else "|",
            right_label, right_value
        )

        # --- Subfields (only for DEs with a subfield layout in the template) ---
        layout = (subfield_layouts or {}).get(key)
        if log.loggable(key, "x") != "x":  # a masked DE shows no subfields
            layout = None
        req_sub = _decode_subfields(layout, req_elem)
        res_sub = _decode_subfields(layout, res_elem)
        for sf_id in list(req_sub) + [k for k in res_sub if k not in req_sub]:
            sf_def = layout.get_subfield(sf_id)
            sf_name = (sf_def.name if sf_def else "")[:DE_NAME_WIDTH - 2]
            left_sub = req_sub.get(sf_id, "Not Present")
            right_sub = res_sub.get(sf_id, "Not Present") if response else ""
            add_row(f"  .{sf_id} {sf_name}", left_sub,
                    "=" if sf_id in req_sub and sf_id in res_sub and req_sub[sf_id] == res_sub[sf_id] else "|",
                    "".ljust(DE_LEN_WIDTH), right_sub, is_indented=True)
            
    return "\n".join(lines)


def log_transaction(sequence_name: str, request: ISOMessage, response: ISOMessage | None, status: str, role: str, details: str,
                    subfield_layouts: dict | None = None):
    logger_name = f"SEQ_{sequence_name}"
    if logger_name not in _loggers:
        path_parts = sequence_name.split('.')
        log_directory = os.path.join(LOGS_DIR, *path_parts)
        os.makedirs(log_directory, exist_ok=True)
        log_file_path = os.path.join(log_directory, f"{path_parts[-1]}.log")

        seq_logger = logging.getLogger(logger_name)
        seq_logger.setLevel(logging.INFO)
        seq_logger.propagate = False
        
        if seq_logger.hasHandlers():
            seq_logger.handlers.clear()
            
        handler = logging.FileHandler(log_file_path, mode='a', encoding='utf-8')
        formatter = logging.Formatter('%(asctime)s - %(message)s', datefmt='%Y-%m-%d %H:%M:%S')
        handler.setFormatter(formatter)
        seq_logger.addHandler(handler)
        _loggers[logger_name] = seq_logger
    
    logger_instance = _loggers[logger_name]
    
    try:
        # --- ASSEMBLE HEADER ---
        role_header = f"({role.upper()})"
        
        if role == 'issuer':
            req_mti_part = f"REQUEST ({request.mti})"
            req_title = f"{req_mti_part} - {details}" if details else req_mti_part
            res_title = f"RESPONSE ({response.mti if response else 'N/A'})"
        else:
            req_title = f"REQUEST ({request.mti})"
            res_mti_part = f"RESPONSE ({response.mti if response else 'N/A'})"
            res_title = f"{res_mti_part} - {details}" if details else res_mti_part
        
        status_label = (INDENTATION + f"TRANSACTION STATUS: {status.upper()}").ljust(LEFT_LABEL_WIDTH)
        left_header_part = f"{status_label} : {req_title}"
        
        response_padding = "".ljust(DE_LEN_WIDTH)
        right_header_part = f"{response_padding} : {res_title}"
        
        header_line = f"{left_header_part.ljust(SEPARATOR_COLUMN-1)} | {right_header_part}"
        
        body = _format_transaction_body(request, response, subfield_layouts)
        
        # --- CREATE FINAL LOG MESSAGE ---
        log_message = f"{role_header}\n{header_line}\n" + ("-" * TOTAL_WIDTH) + f"\n{body}\n"
        
        logger_instance.info(log_message)

    except Exception as e:
        error_message = (
            f"\n--- FATAL ERROR IN TRANSACTION LOGGER ---\n"
            f"Failed to format or write transaction log for sequence '{sequence_name}'.\n"
            f"Error: {e}\n"
            f"-----------------------------------------\n"
        )
        print(error_message, file=sys.stderr)
        main_logger = logging.getLogger(__name__)
        main_logger.error(f"Failed to format or write transaction log for sequence '{sequence_name}'", exc_info=True)