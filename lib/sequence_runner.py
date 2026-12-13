"""Pairs the steps of a test sequence into request/response exchanges and validates received messages."""

import re
from core.models import TestMessage, TestCaseValueType
from .iso_message import ISOMessage
from .exceptions import MessageGenerationError
from . import subfields

# Value types whose expected value is known in advance; other types (CALCULATED, RANDOM) are only checked for presence.
COMPARED_VALUE_TYPES = {TestCaseValueType.FIXED, TestCaseValueType.FROM_CARD, TestCaseValueType.COPY,
                        TestCaseValueType.INCREMENT, TestCaseValueType.SUBFIELDS, TestCaseValueType.ZEROS,
                        TestCaseValueType.BLANKS, TestCaseValueType.SEQUENCE}


# Wildcard steps: they go after a request step and stand for its response.
ANY_RESPONSE = "* Any response"  # acquirer: waits for the response and accepts it without checking its fields
APPROVE = "* Approve"            # issuer: answers with the request itself, approved (DE-39 00)
DECLINE = "* Decline"            # issuer: answers with the request itself, declined (DE-39 05)
WILDCARD_ROLES = {ANY_RESPONSE: "acquirer", APPROVE: "issuer", DECLINE: "issuer"}

# Delay steps: a pause in the run, for either role ('* Delay 5s').
MAX_DELAY = 3600


def delay_step(seconds: int) -> str:
    return f"* Delay {seconds}s"


def delay_seconds(step: str) -> int | None:
    """The seconds of a delay step; None for any other step."""
    match = re.fullmatch(r"\* Delay (\d+)s", step)
    return int(match.group(1)) if match else None


def is_response_mti(mti: str) -> bool:
    """Third MTI digit (message function) is odd for responses: 1 response, 3 advice response, 5/7 acknowledgements."""
    return len(mti) == 4 and mti[2] in "1357"


def is_reply(request: ISOMessage, received: ISOMessage) -> bool:
    """Whether a received message answers the request: a response MTI with the request's STAN (DE-11)."""
    stan = request.elements.get(11)
    received_stan = received.elements.get(11)
    return is_response_mti(received.mti) and (stan is None or (received_stan is not None and received_stan.value == stan.value))


def is_awaited_request(step_mti: str | None, received: ISOMessage) -> bool:
    """Whether a received message is the request an issuer step waits for: not a response, and not network
    management (08xx, such as an echo test) unless the step itself is one."""
    if is_response_mti(received.mti):
        return False
    return not received.mti.startswith("08") or (step_mti or "").startswith("08")


def is_response_step(mti: str | None) -> bool:
    """A response test message or a wildcard (which stands for a response)."""
    return bool(mti) and (mti in WILDCARD_ROLES or is_response_mti(mti))


def step_mti(step: str, test_messages, templates) -> str | None:
    """The MTI of a step's test message (from its template); a wildcard step is its own name; None when unknown."""
    if step in WILDCARD_ROLES:
        return step
    tm = next((t for t in test_messages if t.name == step), None)
    template = next((t for t in templates if tm and t.name == tm.template_name), None)
    return template.mti if template else None


def step_arrow(role: str, mti: str | None) -> str:
    """'←' for a step PySim sends (leaving the message), '→' for one it receives (pointing at the message), ' ' when
    unknown: the acquirer sends requests, the issuer responses."""
    if not mti:
        return " "
    return "→" if is_response_step(mti) == (role == "acquirer") else "←"


def step_label(step: str, role: str, test_messages, templates) -> str:
    """A step as lists show it: '← purchase (0200)', '→ * Any response'."""
    mti = step_mti(step, test_messages, templates)
    if step in WILDCARD_ROLES or delay_seconds(step) is not None:
        return f"{step_arrow(role, mti)} {step}"
    return f"{step_arrow(role, mti)} {step} ({mti or 'not found'})"


def plan_steps(mtis: list) -> list[tuple[str, int, int | None]]:
    """Groups step indexes by their template MTI (None when unknown).

    Returns ("pair", request, response) when a request step is followed by a response step,
    ("single", request, None) for a request with no response step, and ("orphan", index, None)
    for a response step with no request before it.
    """
    plan, i = [], 0
    while i < len(mtis):
        mti = mtis[i]
        if is_response_step(mti):
            plan.append(("orphan", i, None)); i += 1
        elif mti and i + 1 < len(mtis) and is_response_step(mtis[i + 1]):
            plan.append(("pair", i, i + 1)); i += 2
        else:
            plan.append(("single", i, None)); i += 1
    return plan


def is_compared(de_num: int, test_message: TestMessage) -> bool:
    """Whether a data element's value is checked: DE-11 always, others when their expected value is known in advance."""
    tcv = test_message.element_values.get(de_num)
    return de_num == 11 or (tcv is not None and tcv.value_type in COMPARED_VALUE_TYPES)


def mismatched_elements(expected: ISOMessage, received: ISOMessage, test_message: TestMessage, layouts: dict = None) -> list[int]:
    """The compared data elements present in both messages whose values differ. With the subfield layouts,
    a RANDOM subfield only has to be there."""
    return [de_num for de_num in sorted((set(expected.elements) & set(received.elements)) - {1})
            if is_compared(de_num, test_message) and _differs(received.elements[de_num].value, expected.elements[de_num].value,
                                                              test_message.element_values.get(de_num), (layouts or {}).get(de_num))]


def _differs(received: str, expected: str, tcv, layout) -> bool:
    random_ids = {i for i, kind in tcv.subfield_types.items() if kind == "RANDOM"} if tcv and layout else set()
    if not random_ids:
        return received != expected
    try:
        got, want = subfields.decode(layout, received), subfields.decode(layout, expected)
    except MessageGenerationError:
        return True
    return not random_ids <= got.keys() or {k: v for k, v in got.items() if k not in random_ids} != {k: v for k, v in want.items() if k not in random_ids}


def validate_message(expected: ISOMessage, received: ISOMessage, test_message: TestMessage, layouts: dict = None) -> tuple[str, str]:
    """Compares a received message with the one its test message describes.

    Returns (status, detail): "Fail" for a different MTI or value, "Warning" for missing or extra
    elements only, "Pass" otherwise. DE-11 is always compared, so a response must carry its request's STAN.
    """
    mismatched = []
    if received.mti != expected.mti:
        mismatched.append(f"MTI {received.mti}, expected {expected.mti}")
    expected_keys = set(expected.elements) - {1}
    received_keys = set(received.elements) - {1}
    mismatched += [f"DE-{de_num}" for de_num in mismatched_elements(expected, received, test_message, layouts)]
    missing = sorted(expected_keys - received_keys)
    extra = sorted(received_keys - expected_keys)

    parts = []
    if mismatched: parts.append(f"Mismatched: {', '.join(mismatched)}")
    if missing: parts.append(f"Missing: {', '.join(f'DE-{d}' for d in missing)}")
    if extra: parts.append(f"Extra: {', '.join(f'DE-{d}' for d in extra)}")
    status = "Fail" if mismatched else "Warning" if parts else "Pass"
    return status, "; ".join(parts)


def sequence_result(statuses: list[str]) -> str:
    """A run's result from its step statuses: the first step that failed or was cancelled ('Failed: Timeout'),
    else the worst result received (Fail, then Warning), else Pass."""
    for status in statuses:
        if status.startswith(("Failed", "Cancelled")):
            return status
    for result in ("Fail", "Warning"):
        if f"Received - {result}" in statuses:
            return result
    return "Pass"
