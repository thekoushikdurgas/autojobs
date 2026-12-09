"""AutoJobs v1 backend package."""

import asyncio
import sys

# asyncpg can hang during SSL upgrade / connect on Windows ProactorEventLoop.
if sys.platform == "win32":
    policy = asyncio.get_event_loop_policy()
    if not isinstance(policy, asyncio.WindowsSelectorEventLoopPolicy):
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
