"""Sehat Sathi backend package.

Windows-only: psycopg async cannot run on the default ProactorEventLoop, so
force the selector policy BEFORE any loop exists (uvicorn and asyncio.run
both create theirs after this import). No-op everywhere else - the Docker
image runs Linux and never touches this branch.
"""

import asyncio
import sys

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
