import hashlib
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import json
from pathlib import Path
from threading import Event
from time import monotonic, sleep
import unittest
from uuid import uuid4
from wsgiref.util import setup_testing_defaults

from arg.contracts import Error, SendPhase, State, canonical_request, normalize
from arg.server.api import Api
from arg.server.core import Gateway
from arg.server.provider import MockProvider, Outcome


FIXTURE = json.loads((Path(__file__).parent / "fixtures/short-request.json").read_text(encoding="utf-8"))
JOB_BASE = "/v1/reviews"


def wait_for(read, predicate):
    deadline = monotonic() + 3
    while monotonic() < deadline:
        value = read()
        if predicate(value):
            return value
        sleep(0.01)
    raise AssertionError("expected state did not arrive")


def request(app, method, path, token="test-a", run_id=None, payload=None):
    env = {}
    setup_testing_defaults(env)
    env.update(REQUEST_METHOD=method, PATH_INFO=path)
    if token is not None:
        env["HTTP_AUTHORIZATION"] = "Bearer " + token
    if run_id is not None:
        env["HTTP_X_ARG_RUN_ID"] = run_id
    if payload is not None:
        data = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
        env.update(CONTENT_TYPE="application/json", CONTENT_LENGTH=str(len(data)), **{"wsgi.input": BytesIO(data)})
    statuses = []
    output = b"".join(app(env, lambda status, _: statuses.append(int(status.split()[0]))))
    return statuses[0], json.loads(output)


class ReferenceTests(unittest.TestCase):
    def gateway(self, provider=None, max_jobs=64):
        gateway = Gateway(provider or MockProvider(), max_jobs=max_jobs)
        self.addCleanup(gateway.close)
        return gateway

    def test_t01_concurrent_acceptance_order_and_single_slot(self):
        first_running, release = Event(), Event()
        calls = []

        class RecordingMock(MockProvider):
            def execute(self, execution, mark_send):
                calls.append(execution.job_id)
                first_running.set()
                if not release.wait(3):
                    raise AssertionError("test timed out")
                return super().execute(execution, mark_send)

        gateway = self.gateway(RecordingMock())
        self.addCleanup(release.set)
        requests = [dict(FIXTURE, request_id=str(uuid4()), source=source)
                    for source in ("zcode",) * 4 + ("codebuddy",) * 2]
        with ThreadPoolExecutor(max_workers=6) as pool:
            jobs = list(pool.map(lambda payload: gateway.submit(
                payload["source"], gateway.run_id, payload)[0], requests))
        self.assertTrue(first_running.wait(3))
        ids = [job["job_id"] for job in sorted(jobs, key=lambda job: job["accepted_seq"])]
        self.assertEqual(calls, ids[:1])
        self.assertEqual(gateway.health()["queued"], 5)
        release.set()
        for payload, job in zip(requests, jobs, strict=True):
            wait_for(lambda: gateway.get(payload["source"], job["job_id"]),
                     lambda view: view["state"] == State.COMPLETED)
        self.assertEqual(calls, ids)
        self.assertEqual(len(set(calls)), 6)

    def test_t02_retry_conflict_and_reconciliation(self):
        gateway = self.gateway(max_jobs=1)
        app = Api(gateway, {"test-a": "A"})
        run = gateway.run_id
        submit = lambda payload: request(app, "POST", JOB_BASE, run_id=run, payload=payload)
        status, job = submit(FIXTURE)
        self.assertEqual(status, 202)
        self.assertEqual(job["state"], "QUEUED")
        lookup = f"{JOB_BASE}/by-request/{FIXTURE['request_id']}"
        self.assertEqual(request(app, "GET", lookup, run_id=run)[1]["job_id"], job["job_id"])
        reordered = dict(reversed(list(FIXTURE.items())), previous_review_ref=None)
        status, original = submit(reordered)
        self.assertEqual((status, original["job_id"]), (200, job["job_id"]))
        self.assertEqual(submit(dict(FIXTURE, message="changed"))[1]["error"]["code"], "IDEMPOTENCY_CONFLICT")
        self.assertEqual(submit(dict(FIXTURE, request_id=str(uuid4())))[0], 429)
        self.assertEqual(gateway.health()["capacity"]["used"], 1)

    def test_t02_t06_restart_rejects_old_run_before_acceptance(self):
        old, fresh = self.gateway(), self.gateway()
        app = Api(fresh, {"test-a": "A"})
        status, body = request(app, "POST", JOB_BASE, run_id=old.run_id, payload=FIXTURE)
        self.assertEqual((status, body["error"]["code"], body["run_id"]),
                         (409, "RUN_MISMATCH", fresh.run_id))
        self.assertEqual(fresh.health()["capacity"]["used"], 0)
        self.assertEqual(request(app, "POST", JOB_BASE, payload=FIXTURE)[1]["error"]["code"], "RUN_ID_REQUIRED")
        self.assertEqual(request(app, "GET", f"{JOB_BASE}/by-request/{FIXTURE['request_id']}",
                                 run_id=old.run_id)[0], 409)

    def test_t03_mock_round_trip_preserves_utf8(self):
        gateway = self.gateway()
        app = Api(gateway, {"test-a": "A"})
        run = request(app, "GET", "/health", token=None)[1]["run_id"]
        _, job = request(app, "POST", JOB_BASE, run_id=run, payload=FIXTURE)
        path = f"{JOB_BASE}/{job['job_id']}"
        wait_for(lambda: request(app, "GET", path, run_id=run)[1],
                 lambda view: view["state"] == "COMPLETED")
        status, body = request(app, "GET", path + "/result", run_id=run)
        expected = ("[mock] " + FIXTURE["message"]).encode("utf-8")
        self.assertEqual(status, 200)
        self.assertEqual(body["raw_reply"].encode("utf-8"), expected)
        self.assertEqual(body["reply_sha256"], hashlib.sha256(expected).hexdigest())
        self.assertEqual(body["reply_size_bytes"], len(expected))
        self.assertEqual((body["request_id"], body["dispatch_id"], body["source_task_id"]),
                         (FIXTURE["request_id"], job["dispatch_id"], FIXTURE["source_task_id"]))
        self.assertEqual(body["provenance"], "mock")
        self.assertIsNone(body["acceptance"])

    def test_t06_uncertain_send_holds_slot_even_when_provider_reports_not_sent(self):
        class SendThenFail(MockProvider):
            def execute(self, execution, mark_send):
                mark_send(SendPhase.UNKNOWN)
                return Outcome(State.FAILED, SendPhase.NOT_SENT, error_code="PROVIDER_ERROR")

        gateway = self.gateway(SendThenFail())
        first, _ = gateway.submit("A", gateway.run_id, FIXTURE)
        second, _ = gateway.submit("A", gateway.run_id, dict(FIXTURE, request_id=str(uuid4())))
        view = wait_for(lambda: gateway.get("A", first["job_id"]),
                        lambda view: view["state"] == State.UNCERTAIN)
        self.assertEqual(view["send_phase"], SendPhase.UNKNOWN)
        self.assertFalse(gateway.health()["channel_available"])
        self.assertEqual(gateway.get("A", second["job_id"])["state"], State.QUEUED)

    def test_t08_formal_review_is_blocked_until_material_check_exists(self):
        gateway = self.gateway()
        job, _ = gateway.submit("A", gateway.run_id, dict(FIXTURE, reviewed_commit="a" * 40))
        status = wait_for(lambda: gateway.get("A", job["job_id"]),
                          lambda view: view["state"] == State.BLOCKED)
        self.assertEqual(status["error_code"], "MATERIAL_CHECK_UNAVAILABLE")
        self.assertIsNone(status["acceptance"])
        self.assertEqual(status["send_phase"], SendPhase.NOT_SENT)

    def test_t09_short_mock_brief_byte_boundary_and_canonical_digest(self):
        gateway = self.gateway()
        for suffix in ("a", "ab"):
            message = "审" * 398 + "ABCDE" + suffix
            size = len(message.encode("utf-8"))
            payload = dict(FIXTURE, message=message, request_id=str(uuid4()))
            if size == 1201:
                with self.assertRaisesRegex(Error, "BRIEF_TOO_LARGE"):
                    gateway.submit("A", gateway.run_id, payload)
            else:
                self.assertEqual(size, 1200)
                self.assertTrue(gateway.submit("A", gateway.run_id, payload)[1])
        self.assertTrue(gateway.submit("A", gateway.run_id, dict(FIXTURE, message="审" * 399 + "ab"))[1])
        expected = (
            '{"correlation_id":"demo-session","message":"请核对本轮修改。\\r\\n保留末尾空格  ",'
            '"project":"ARG","request_id":"78121002-4a69-42ba-9f37-c4ebf6b8c608",'
            '"round":1,"source":"zcode","source_task_id":"ARG-DEMO","step_id":"S0"}'
        ).encode("utf-8")
        self.assertEqual(canonical_request(normalize(FIXTURE)), expected)

    def test_t10_identity_and_wire_validation(self):
        gateway = self.gateway()
        app = Api(gateway, {"test-a": "A", "test-b": "B"})
        run = gateway.run_id
        status, a = request(app, "POST", JOB_BASE, run_id=run, payload=FIXTURE)
        self.assertEqual(status, 202)
        path = f"{JOB_BASE}/{a['job_id']}"
        for suffix in ("", "/result"):
            self.assertEqual(request(app, "GET", path + suffix, token="test-b")[0], 404)
        self.assertEqual(request(app, "GET", f"{JOB_BASE}/by-request/{FIXTURE['request_id']}",
                                 token="test-b")[0], 404)
        self.assertEqual(request(app, "GET", path, token=None)[0], 401)
        self.assertEqual(request(app, "POST", "/v1/manual/claim", token="test-a")[0], 403)
        self.assertEqual(request(app, "GET", "/v1/queue", token="test-a")[0], 403)
        status, b = request(app, "POST", JOB_BASE, token="test-b", run_id=run, payload=FIXTURE)
        self.assertEqual(status, 202)
        self.assertNotEqual(a["job_id"], b["job_id"])
        invalid_bodies = (b'{"key":1,"key":2}', b'\xff', b' ' * 16385)
        for body, expected in zip(invalid_bodies, (400, 400, 413), strict=True):
            self.assertEqual(request(app, "POST", JOB_BASE, run_id=run, payload=body)[0], expected)
