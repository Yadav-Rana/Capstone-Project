"""Dev entrypoint: `uv run python -m app`.

Exists because on Windows psycopg async needs a selector event loop and
uvicorn builds its loop from its own factory (a policy set at import time is
ignored since uvicorn 0.36) - so the factory is passed explicitly here. In
Docker (Linux) use the plain uvicorn CLI - see the Dockerfile.
"""

import os
import sys

import uvicorn

if __name__ == "__main__":
    uvicorn.run(
        "app.main:app", host="127.0.0.1",
        port=int(os.environ.get("PORT", "8000")),  # tests run on side ports
        loop="app.winloop:loop_factory" if sys.platform == "win32" else "auto",
    )
