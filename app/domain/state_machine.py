"""Governed mission lifecycle transitions."""
from __future__ import annotations


class InvalidTransition(ValueError):
    pass


MISSION_TRANSITIONS: dict[str, set[str]] = {
    "DRAFT": {"PROPOSED", "CANCELLED"},
    "PROPOSED": {"VALIDATING", "BLOCKED", "CANCELLED"},
    "VALIDATING": {"WAITING_APPROVAL", "READY", "BLOCKED", "FAILED"},
    "WAITING_APPROVAL": {"READY", "CANCELLED", "BLOCKED", "EXPIRED"},
    "READY": {"RESERVED", "CANCELLED", "BLOCKED", "EXPIRED"},
    "RESERVED": {"DISPATCHED", "READY", "BLOCKED", "UNKNOWN"},
    "DISPATCHED": {"ACCEPTED", "UNKNOWN", "FAILED"},
    "ACCEPTED": {"RUNNING", "UNKNOWN", "FAILED"},
    "RUNNING": {"PAUSED_SAFE", "INTERRUPTED", "VERIFYING", "FAILED", "UNKNOWN"},
    "PAUSED_SAFE": {"RUNNING", "CANCELLED", "INTERRUPTED", "UNKNOWN"},
    "INTERRUPTED": {"RUNNING", "BLOCKED", "CANCELLED", "UNKNOWN"},
    "BLOCKED": {"READY", "CANCELLED", "EXPIRED"},
    "FAILED": {"BLOCKED", "CANCELLED"},
    "UNKNOWN": {"VERIFYING", "BLOCKED", "FAILED", "CANCELLED"},
    "VERIFYING": {"COMPLETED", "BLOCKED", "FAILED", "UNKNOWN"},
    "COMPLETED": set(),
    "CANCELLED": set(),
    "EXPIRED": set(),
}


def assert_transition(current: str, target: str) -> None:
    """Raise when a mission transition is not explicitly allowed."""
    if target not in MISSION_TRANSITIONS.get(current, set()):
        raise InvalidTransition(f"Mission cannot move from {current} to {target}.")
