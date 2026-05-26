"""Clear Redis eval session keys.

Usage:
  python scripts/clear_eval_sessions.py

Only active when USE_REDIS_SESSION=true. Deletes all keys matching
known eval session prefixes via SCAN + DELETE. Never uses FLUSHDB.
"""

import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


async def run():
    from app.eval.session_cleanup import clear_eval_sessions
    deleted = await clear_eval_sessions()
    print(f"Cleared Redis eval session keys: {deleted}")


if __name__ == "__main__":
    asyncio.run(run())
