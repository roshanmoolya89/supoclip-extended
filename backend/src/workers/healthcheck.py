"""Read the ARQ heartbeat without importing the worker's job handlers."""

import asyncio
import sys

from arq.worker import async_check_health

from .redis_settings import arq_redis_settings


if __name__ == "__main__":
    raise SystemExit(asyncio.run(async_check_health(
        arq_redis_settings(serving_requests=True),
        queue_name=sys.argv[1],
    )))
