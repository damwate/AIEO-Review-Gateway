"""ARG v1 HTTP adapter. The WSGI launcher is for local S0 testing."""

import hmac
from http import HTTPStatus
import json
import re
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

from arg.contracts import Error, request_id

MAX_BODY = 16 * 1024
JOB_ROUTE = re.compile(r"/v1/reviews/([^/]+)(?:/(result|ack|cancel))?")


def unique_object(pairs: list) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON key")
    return result


class Api:
    def __init__(self, gateway, clients: dict[str, str]):
        self.gateway = gateway
        self.clients = {token.encode("ascii"): owner for token, owner in clients.items()}

    def __call__(self, env, start_response):
        try:
            status, response = self.route(env)
        except Error as error:
            status, response = error.status, {"error": {"code": error.code}}
        except Exception:
            status, response = 500, {"error": {"code": "INTERNAL_ERROR"}}

        body = json.dumps({"run_id": self.gateway.run_id, **response},
                          ensure_ascii=False).encode("utf-8")
        start_response(f"{status} {HTTPStatus(status).phrase}", [
            ("Content-Type", "application/json; charset=utf-8"),
            ("Content-Length", str(len(body))),
            ("Cache-Control", "no-store"),
        ])
        return [body]

    def _owner(self, env) -> str:
        scheme, _, token = env.get("HTTP_AUTHORIZATION", "").partition(" ")
        owner = None
        if scheme.lower() == "bearer" and token.isascii() and len(token) <= 256:
            candidate = token.encode("ascii")
            for registered, identity in self.clients.items():
                if hmac.compare_digest(registered, candidate):
                    owner = identity
        if owner is None:
            raise Error(401, "UNAUTHENTICATED")
        return owner

    @staticmethod
    def _read_request(env):
        if env.get("CONTENT_TYPE", "").split(";", 1)[0].strip().lower() != "application/json":
            raise Error(415, "UNSUPPORTED_MEDIA_TYPE")
        length = env.get("CONTENT_LENGTH", "")
        if not re.fullmatch(r"[0-9]{1,10}", length):
            raise Error(400, "INVALID_REQUEST")
        size = int(length)
        if size > MAX_BODY:
            raise Error(413, "BODY_TOO_LARGE")
        try:
            raw = env["wsgi.input"].read(size)
            if len(raw) != size:
                raise ValueError("incomplete body")
            return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)
        except (OSError, ValueError, RecursionError):
            raise Error(400, "INVALID_REQUEST") from None

    def route(self, env):
        method, path = env["REQUEST_METHOD"], env["PATH_INFO"]
        if method == "GET" and path == "/health":
            return 200, self.gateway.health()
        owner = self._owner(env)
        run_id = env.get("HTTP_X_ARG_RUN_ID")
        if run_id is not None and run_id != self.gateway.run_id:
            raise Error(409, "RUN_MISMATCH")
        if method == "POST" and path == "/v1/reviews":
            if run_id is None:
                raise Error(400, "RUN_ID_REQUIRED")
            job, created = self.gateway.submit(owner, run_id, self._read_request(env))
            return (202 if created else 200), job
        if method == "GET" and path.startswith("/v1/reviews/by-request/"):
            key = request_id(path.removeprefix("/v1/reviews/by-request/"))
            return 200, self.gateway.lookup(owner, key)
        match = JOB_ROUTE.fullmatch(path)
        if match and method == "GET" and match[2] in (None, "result"):
            return 200, self.gateway.get(owner, request_id(match[1]), result=match[2] == "result")
        if match and method == "POST" and match[2] in ("ack", "cancel"):
            if run_id is None:
                raise Error(400, "RUN_ID_REQUIRED")
            self.gateway.get(owner, request_id(match[1]))
            raise Error(501, "NOT_IMPLEMENTED")
        if (method, path) in {
            ("GET", "/v1/queue"), ("POST", "/v1/manual/claim"),
            ("POST", "/v1/manual/state"), ("POST", "/v1/manual/result"),
        }:
            raise Error(403, "FORBIDDEN")
        raise Error(404, "NOT_FOUND")


class LocalHandler(WSGIRequestHandler):
    def setup(self):
        self.request.settimeout(3)
        super().setup()

    def log_message(self, format, *args):
        # Request targets may contain sensitive data.
        pass


class LocalServer(WSGIServer):
    allow_reuse_address = False


def local_server(port, gateway, clients):
    return make_server("127.0.0.1", port, Api(gateway, clients),
                       server_class=LocalServer, handler_class=LocalHandler)
