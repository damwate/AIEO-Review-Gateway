"""Start the real S0 entry point and verify the mock round trip over loopback."""

import hashlib
from http.client import HTTPConnection
import json
import os
from pathlib import Path
from queue import Queue
import secrets
import subprocess
import sys
from threading import Thread
from time import monotonic, sleep
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[1]


def smoke():
    token = secrets.token_urlsafe(32)
    with subprocess.Popen(
        [sys.executable, "-m", "arg", "--port", "0"], cwd=ROOT,
        env={**os.environ, "ARG_TOKEN": token}, stdout=subprocess.PIPE, text=True,
    ) as process:
        try:
            startup = Queue()
            Thread(target=lambda: startup.put(process.stdout.readline()), daemon=True).start()
            line = startup.get(timeout=5)
            port = int(line.rsplit(":", 1)[-1])

            def request(method, path, *, payload=None, run_id=None):
                connection = HTTPConnection("127.0.0.1", port, timeout=2)
                headers = {"Authorization": "Bearer " + token}
                if run_id is not None:
                    headers["X-ARG-Run-ID"] = run_id
                if payload is not None:
                    headers["Content-Type"] = "application/json"
                    payload = json.dumps(payload).encode("utf-8")
                try:
                    connection.request(method, path, body=payload, headers=headers)
                    response = connection.getresponse()
                    return response.status, json.loads(response.read())
                finally:
                    connection.close()

            status, health = request("GET", "/health")
            assert status == 200 and health["channel"] == "mock"
            run_id = health["run_id"]
            fixture = ROOT / "tests/fixtures/short-request.json"
            payload = json.loads(fixture.read_text(encoding="utf-8"))
            base = "/v1/reviews"
            status, rejected = request("POST", base, payload=payload, run_id=str(uuid4()))
            assert status == 409 and rejected["error"]["code"] == "RUN_MISMATCH"
            status, job = request("POST", base, payload=payload, run_id=run_id)
            assert status == 202 and job["state"] == "QUEUED"
            lookup = base + "/by-request/" + payload["request_id"]
            status, found = request("GET", lookup, run_id=run_id)
            assert status == 200 and found["job_id"] == job["job_id"]
            path = base + "/" + job["job_id"]
            deadline = monotonic() + 3
            while monotonic() < deadline:
                status, view = request("GET", path, run_id=run_id)
                assert status == 200
                if view["state"] == "COMPLETED":
                    break
                sleep(0.02)
            else:
                raise AssertionError("mock did not complete")
            status, result = request("GET", path + "/result", run_id=run_id)
            data = ("[mock] " + payload["message"]).encode("utf-8")
            assert status == 200 and result["run_id"] == run_id
            assert result["dispatch_id"] == job["dispatch_id"] and result["acceptance"] is None
            assert result["raw_reply"].encode("utf-8") == data
            assert result["reply_sha256"] == hashlib.sha256(data).hexdigest()
            assert result["reply_size_bytes"] == len(data)
            print(f"PASS HTTP health → old run rejected → submit → lookup → status → result ({len(data)} UTF-8 bytes)")
        finally:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)


if __name__ == "__main__":
    smoke()
