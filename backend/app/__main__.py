"""Dev entrypoint: `uv run python -m app`.

Exists because on Windows psycopg async needs a selector event loop and
uvicorn builds its loop from its own factory (a policy set at import time is
ignored since uvicorn 0.36) - so the factory is passed explicitly here. In
Docker (Linux) use the plain uvicorn CLI - see the Dockerfile.

Listens on BOTH loopback addresses (127.0.0.1 and ::1): browsers resolve
"localhost" to ::1 first, and on Windows a refused IPv6 connect costs ~2 s
before the IPv4 retry - measured 2026-09-25 as 3 s per API call from the
frontend against a server bound to 127.0.0.1 alone. Two pre-bound sockets
handed to uvicorn avoid it (one "::" bind is IPv6-only on Windows).
"""

import os
import socket
import sys

import uvicorn


def _listen(family: int, host: str, port: int) -> socket.socket | None:
    try:
        s = socket.socket(family, socket.SOCK_STREAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind((host, port))
        s.listen(128)
        s.set_inheritable(True)
        return s
    except OSError as e:
        print(f"cannot listen on [{host}]:{port}: {e}", file=sys.stderr)
        return None


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))  # tests run on side ports
    config = uvicorn.Config(
        "app.main:app", host="127.0.0.1", port=port,
        loop="app.winloop:loop_factory" if sys.platform == "win32" else "auto",
    )
    sockets = [s for s in (_listen(socket.AF_INET, "127.0.0.1", port),
                           _listen(socket.AF_INET6, "::1", port)) if s]
    if not sockets:
        sys.exit(f"port {port} is taken on both loopback addresses")
    uvicorn.Server(config).run(sockets=sockets)
