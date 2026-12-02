"""Provider boundary shared by offline mock and future explicitly authorized executors."""

from dataclasses import dataclass
from typing import Callable, Protocol

from arg.contracts import SendPhase, State


@dataclass(frozen=True)
class Execution:
    job_id: str
    dispatch_id: str
    request: dict


@dataclass(frozen=True)
class Outcome:
    state: State
    send_phase: SendPhase
    raw_reply: bytes | None = None
    error_code: str | None = None


class Provider(Protocol):
    name: str

    def execute(self, execution: Execution, mark_send: Callable[[SendPhase], None]) -> Outcome:
        """Report external send milestones synchronously. Return one outcome per call."""
        ...


class MockProvider:
    name = "mock"

    def execute(self, execution: Execution, mark_send: Callable[[SendPhase], None]) -> Outcome:
        return Outcome(State.COMPLETED, SendPhase.NOT_SENT,
                       ("[mock] " + execution.request["message"]).encode("utf-8"))
