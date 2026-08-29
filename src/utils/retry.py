import asyncio
import random
import logging
from functools import wraps


logger = logging.getLogger(__name__)


def retry_async(
    max_attempts=5,
    base_delay=1,
    max_delay=30,
):
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            last_error = None

            for attempt in range(max_attempts):
                try:
                    return await func(*args, **kwargs)

                except Exception as error:
                    last_error = error

                    if attempt == max_attempts - 1:
                        break

                    delay = min(
                        base_delay * (2 ** attempt),
                        max_delay
                    )

                    jitter = random.uniform(0, 1)
                    wait_time = delay + jitter

                    logger.warning(
                        "Attempt %s failed: %s. Retrying in %.2f seconds",
                        attempt + 1,
                        error,
                        wait_time
                    )

                    await asyncio.sleep(wait_time)

            raise last_error

        return wrapper

    return decorator