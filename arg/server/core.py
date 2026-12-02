"""Single-process in-memory queue. Only the worker calls the provider."""

from collections import deque
from copy import deepcopy
from dataclasses import dataclass
from functools import partial
import hashlib
from threading import Condition, Thread
from uuid import uuid4

from arg.contracts import Error, FORMAL_FIELDS, SendPhase, State, digest, normalize
from arg.server.provider import Execution, Outcome, Provider

PROVIDER_CODES = {"PROVIDER_ERROR", "PROVIDER_UNAVAILABLE", "REPLY_INVALID", "SEND_UNCONFIRMED"}


@dataclass
class Job:
    job_id: str
    dispatch_id: str
    accepted_seq: int
    owner: str
    payload: dict
    digest: str
    state: State = State.QUEUED
    send_phase: SendPhase = SendPhase.NOT_SENT
    error_code: str | None = None
    raw_reply: bytes | None = None

    def view(self) -> dict:
        fields = ("request_id", "source_task_id", "project", "step_id", "round", "correlation_id",
                  "reviewed_repository", "base_sha", "reviewed_commit")
        return {
            **{key: self.payload.get(key) for key in fields},
            "job_id": self.job_id, "dispatch_id": self.dispatch_id,
            "accepted_seq": self.accepted_seq, "request_sha256": self.digest,
            "state": self.state, "send_phase": self.send_phase, "error_code": self.error_code,
            "result_available": self.raw_reply is not None, "acked": False,
            "acceptance": None,
        }


class Gateway:
    def __init__(self, provider: Provider, max_jobs: int = 64):
        if max_jobs < 1:
            raise ValueError("max_jobs must be positive")
        self.run_id = str(uuid4())
        self.provider = provider
        self.max_jobs = max_jobs
        self._condition = Condition()
        self._pending: deque[Job] = deque()
        self._jobs: dict[str, Job] = {}
        self._by_request: dict[tuple[str, str], Job] = {}
        self._active: Job | None = None
        self._closing = False
        self._worker = Thread(target=self._run, name="arg-executor", daemon=True)
        self._worker.start()

    def close(self) -> dict:
        with self._condition:
            self._closing = True
            self._condition.notify_all()
        self._worker.join(timeout=1)
        with self._condition:
            return {
                "unfinished": len(self._pending) + (self._active is not None),
                "unacked": sum(job.raw_reply is not None for job in self._jobs.values()),
            }

    def health(self) -> dict:
        with self._condition:
            return {
                "channel": self.provider.name, "channel_available": not self._closing and (
                    self._active is None or self._active.state != State.UNCERTAIN),
                "capacity": {"jobs": self.max_jobs, "used": len(self._jobs)},
                "queued": len(self._pending),
            }

    def submit(self, owner: str, run_id: str, payload: object) -> tuple[dict, bool]:
        request = deepcopy(normalize(payload))
        fingerprint = digest(request)
        if len(request["message"].encode("utf-8")) > 1200:
            raise Error(413, "BRIEF_TOO_LARGE")
        with self._condition:
            if run_id != self.run_id:
                raise Error(409, "RUN_MISMATCH")
            key = (owner, request["request_id"])
            previous = self._by_request.get(key)
            if previous:
                if previous.digest != fingerprint:
                    raise Error(409, "IDEMPOTENCY_CONFLICT")
                return previous.view(), False
            if self._closing:
                raise Error(503, "UNAVAILABLE")
            if len(self._jobs) >= self.max_jobs:
                raise Error(429, "CAPACITY_FULL")
            job = Job(str(uuid4()), str(uuid4()), len(self._jobs) + 1, owner, request, fingerprint)
            self._jobs[job.job_id] = self._by_request[key] = job
            self._pending.append(job)
            self._condition.notify()
            return job.view(), True

    def lookup(self, owner: str, request_id: str) -> dict:
        with self._condition:
            job = self._by_request.get((owner, request_id))
            if job is None:
                raise Error(404, "NOT_FOUND")
            return job.view()

    def get(self, owner: str, job_id: str, *, result: bool = False) -> dict:
        with self._condition:
            job = self._jobs.get(job_id)
            if job is None or job.owner != owner:
                raise Error(404, "NOT_FOUND")
            view = job.view()
            if result:
                if job.raw_reply is None:
                    raise Error(409, "RESULT_NOT_AVAILABLE")
                view.update(
                    raw_reply=job.raw_reply.decode("utf-8"),
                    reply_sha256=hashlib.sha256(job.raw_reply).hexdigest(),
                    reply_size_bytes=len(job.raw_reply), provenance=self.provider.name,
                )
            return view

    def _mark_send(self, job: Job, phase: SendPhase) -> None:
        with self._condition:
            if self._active is not job or job.state != State.RUNNING:
                raise RuntimeError("execution is no longer active")
            if (not isinstance(phase, SendPhase) or phase == SendPhase.NOT_SENT
                    or job.send_phase == SendPhase.SENT):
                raise ValueError("invalid send transition")
            job.send_phase = phase

    def _run(self) -> None:
        while True:
            with self._condition:
                self._condition.wait_for(lambda: self._closing or (self._pending and self._active is None))
                if self._closing:
                    return
                job = self._active = self._pending.popleft()
                job.state = State.CHECKING
                if FORMAL_FIELDS & job.payload.keys():
                    job.state = State.BLOCKED
                    job.error_code = "MATERIAL_CHECK_UNAVAILABLE"
                    self._active = None
                    continue
                job.state = State.RUNNING

            try:
                outcome = self.provider.execute(
                    Execution(job.job_id, job.dispatch_id, deepcopy(job.payload)),
                    partial(self._mark_send, job))
                if not isinstance(outcome.send_phase, SendPhase):
                    raise ValueError("invalid send phase")
                if outcome.error_code is not None and outcome.error_code not in PROVIDER_CODES:
                    raise ValueError("invalid provider error code")
                if outcome.state == State.COMPLETED:
                    if not isinstance(outcome.raw_reply, bytes) or len(outcome.raw_reply) > 256 * 1024:
                        raise ValueError("invalid reply")
                    outcome.raw_reply.decode("utf-8")
                    if outcome.error_code is not None:
                        raise ValueError("completed with provider error")
                elif (outcome.state not in (State.BLOCKED, State.FAILED, State.UNCERTAIN)
                      or outcome.raw_reply is not None or outcome.error_code is None):
                    raise ValueError("invalid provider outcome")
            except Exception:
                outcome = Outcome(State.UNCERTAIN, SendPhase.UNKNOWN, error_code="PROVIDER_ERROR")
            with self._condition:
                job.state = outcome.state
                if job.send_phase != SendPhase.SENT and outcome.send_phase != SendPhase.NOT_SENT:
                    job.send_phase = outcome.send_phase
                job.error_code = outcome.error_code
                if outcome.state == State.COMPLETED and job.send_phase != SendPhase.UNKNOWN:
                    job.raw_reply = outcome.raw_reply
                elif job.send_phase != SendPhase.NOT_SENT or outcome.state == State.UNCERTAIN:
                    job.state = State.UNCERTAIN
                    job.error_code = job.error_code or "SEND_UNCONFIRMED"
                if job.state != State.UNCERTAIN:
                    self._active = None
