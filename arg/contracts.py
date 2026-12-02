"""ARG v1 wire vocabulary and canonical request digest."""

from enum import StrEnum
import hashlib
import json
import re
from uuid import UUID


class State(StrEnum):
    QUEUED = "QUEUED"
    CHECKING = "CHECKING"
    WAITING_REVIEW = "WAITING_REVIEW"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    BLOCKED = "BLOCKED"
    FAILED = "FAILED"
    UNCERTAIN = "UNCERTAIN"
    CANCELLED = "CANCELLED"


class SendPhase(StrEnum):
    NOT_SENT = "NOT_SENT"
    SENT = "SENT"
    UNKNOWN = "UNKNOWN"


class Error(Exception):
    def __init__(self, status: int, code: str):
        super().__init__(code)
        self.status = status
        self.code = code


REQUIRED = {"request_id", "source_task_id", "source", "project", "message"}
OPTIONAL = {
    "step_id", "round", "correlation_id", "reviewed_repository", "base_sha",
    "reviewed_commit", "material_pointers", "material_verification",
    "conversation_ref", "previous_review_ref",
}
SHA_FIELDS = {"base_sha", "reviewed_commit"}
FORMAL_FIELDS = {"reviewed_repository", *SHA_FIELDS, "material_pointers", "material_verification"}


def request_id(value: object) -> str:
    if not isinstance(value, str):
        raise Error(400, "INVALID_REQUEST")
    try:
        parsed = UUID(value)
    except ValueError:
        raise Error(400, "INVALID_REQUEST") from None
    if value != str(parsed) or parsed.int == 0:
        raise Error(400, "INVALID_REQUEST")
    return value


def normalize(payload: object) -> dict:
    if not isinstance(payload, dict) or not REQUIRED <= payload.keys():
        raise Error(400, "INVALID_REQUEST")
    if payload.keys() - REQUIRED - OPTIONAL:
        raise Error(400, "INVALID_REQUEST")
    normalized = {key: value for key, value in payload.items() if value is not None or key in REQUIRED}
    request_id(normalized["request_id"])
    for key, value in normalized.items():
        if key == "round":
            valid = type(value) is int and 1 <= value <= 2_147_483_647
        elif key == "material_pointers":
            valid = isinstance(value, list) and bool(value) and all(isinstance(p, dict) for p in value)
        elif key == "material_verification":
            valid = isinstance(value, dict)
        elif key in SHA_FIELDS:
            valid = isinstance(value, str) and re.fullmatch(r"[0-9a-f]{40}", value) is not None
        else:
            valid = isinstance(value, str) and bool(value.strip())
        if not valid:
            raise Error(400, "INVALID_REQUEST")
    return normalized


def _validate_json(value: object) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            key.encode("utf-8")
            _validate_json(item)
    elif isinstance(value, list):
        for item in value:
            _validate_json(item)
    elif isinstance(value, str):
        value.encode("utf-8")
    elif type(value) is int and abs(value) > 9_007_199_254_740_991:
        raise ValueError("integer outside safe range")
    elif isinstance(value, float):
        raise ValueError("non-integer JSON number")


def canonical_request(payload: dict) -> bytes:
    try:
        _validate_json(payload)
        return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                          allow_nan=False).encode("utf-8")
    except (ValueError, RecursionError):
        raise Error(400, "INVALID_REQUEST") from None


def digest(payload: dict) -> str:
    return hashlib.sha256(canonical_request(payload)).hexdigest()
