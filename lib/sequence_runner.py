"""Pairs the steps of a test sequence into request/response exchanges and validates received messages."""

from core.models import TestMessage, TestCaseValueType
from .iso_message import ISOMessage

# Value types whose expected value is known in advance; other types (CALCULATED, RANDOM) are only checked for presence.
COMPARED_VALUE_TYPES = {TestCaseValueType.FIXED, TestCaseValueType.FROM_CARD, TestCaseValueType.COPY,
                        TestCaseValueType.INCREMENT, TestCaseValueType.SUBFIELDS}


def is_response_mti(mti: str) -> bool:
    """Third MTI digit (message function) is odd for responses: 1 response, 3 advice response, 5/7 acknowledgements."""
    return len(mti) == 4 and mti[2] in "1357"


def plan_steps(mtis: list) -> list[tuple[str, int, int | None]]:
    """Groups step indexes by their template MTI (None when unknown).

    Returns ("pair", request, response) when a request step is followed by a response step,
    ("single", request, None) for a request with no response step, and ("orphan", index, None)
    for a response step with no request before it.
    """
    plan, i = [], 0
    while i < len(mtis):
        mti = mtis[i]
        if mti and is_response_mti(mti):
            plan.append(("orphan", i, None)); i += 1
        elif mti and i + 1 < len(mtis) and mtis[i + 1] and is_response_mti(mtis[i + 1]):
            plan.append(("pair", i, i + 1)); i += 2
        else:
            plan.append(("single", i, None)); i += 1
    return plan


def validate_message(expected: ISOMessage, received: ISOMessage, test_message: TestMessage) -> tuple[str, str]:
    """Compares a received message with the one its test message describes.

    Returns (status, detail): "Fail" for a different MTI or value, "Warning" for missing or extra
    elements only, "Pass" otherwise. DE-11 is always compared, so a response must carry its request's STAN.
    """
    mismatched = []
    if received.mti != expected.mti:
        mismatched.append(f"MTI {received.mti}, expected {expected.mti}")
    expected_keys = set(expected.elements) - {1}
    received_keys = set(received.elements) - {1}
    for de_num in sorted(expected_keys & received_keys):
        tcv = test_message.element_values.get(de_num)
        compared = de_num == 11 or (tcv is not None and tcv.value_type in COMPARED_VALUE_TYPES)
        if compared and received.elements[de_num].value != expected.elements[de_num].value:
            mismatched.append(f"DE-{de_num}")
    missing = sorted(expected_keys - received_keys)
    extra = sorted(received_keys - expected_keys)

    parts = []
    if mismatched: parts.append(f"Mismatched: {', '.join(mismatched)}")
    if missing: parts.append(f"Missing: {', '.join(f'DE-{d}' for d in missing)}")
    if extra: parts.append(f"Extra: {', '.join(f'DE-{d}' for d in extra)}")
    status = "Fail" if mismatched else "Warning" if parts else "Pass"
    return status, "; ".join(parts)
