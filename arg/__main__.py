import argparse
import os
import re
import sys

from arg.server.api import local_server
from arg.server.core import Gateway
from arg.server.provider import MockProvider


def main() -> int:
    parser = argparse.ArgumentParser(description="ARG S0 local offline mock")
    parser.add_argument("--port", type=int, default=8765)
    options = parser.parse_args()
    if not 0 <= options.port <= 65535:
        parser.error("port must be between 0 and 65535")
    token = os.environ.get("ARG_TOKEN", "")
    if not re.fullmatch(r"[A-Za-z0-9._~-]{24,256}", token):
        parser.error("set ARG_TOKEN to a random 24–256 character token")

    gateway = Gateway(MockProvider())
    try:
        with local_server(options.port, gateway, {token: "local"}) as server:
            print(f"ARG mock listening on http://127.0.0.1:{server.server_port}", flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    except OSError as error:
        print(f"ARG could not bind localhost:{options.port} ({error.__class__.__name__})", file=sys.stderr)
        return 1
    finally:
        counts = gateway.close()
        print("ARG stopped. Unfinished={unfinished}, unacked={unacked}".format(**counts), file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
