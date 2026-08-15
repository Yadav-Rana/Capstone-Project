"""Windows selector-loop factory for uvicorn.

psycopg async cannot run on Windows' default ProactorEventLoop, and uvicorn
builds its loop through its own factory (ignoring any policy set at import
time, since uvicorn 0.36). Passing this factory forces a selector loop:

    uvicorn app.main:app --loop app.winloop:loop_factory

`python -m app` wires it automatically on Windows. Linux (Docker) never
needs it - the default loop works there.
"""

import asyncio
import selectors


def loop_factory() -> asyncio.AbstractEventLoop:
    return asyncio.SelectorEventLoop(selectors.SelectSelector())
