import asyncio
import logging
from typing import Optional

import aiohttp

from src.utils.retry import retry_async


logger = logging.getLogger(__name__)


class BaseCrawler:
    def __init__(
        self,
        timeout: int = 30,
        concurrency: int = 10,
    ):
        self.timeout = aiohttp.ClientTimeout(
            total=timeout
        )

        self.semaphore = asyncio.Semaphore(
            concurrency
        )

        self.headers = {
            "User-Agent": (
                "GraphOneResearchBot/1.0 "
                "(data research pipeline)"
            )
        }

    @retry_async(
        max_attempts=5,
        base_delay=1,
        max_delay=30,
    )
    async def fetch(
        self,
        session: aiohttp.ClientSession,
        url: str,
    ) -> Optional[str]:

        async with self.semaphore:
            try:
                async with session.get(
                    url,
                    headers=self.headers,
                    timeout=self.timeout,
                ) as response:

                    if response.status == 429:
                        retry_after = response.headers.get(
                            "Retry-After"
                        )

                        if retry_after:
                            await asyncio.sleep(
                                float(retry_after)
                            )

                        raise Exception(
                            "Rate limited: HTTP 429"
                        )

                    if response.status >= 400:
                        logger.warning(
                            "HTTP %s for %s",
                            response.status,
                            url,
                        )
                        return None

                    return await response.text()

            except asyncio.TimeoutError:
                logger.warning(
                    "Timeout while fetching %s",
                    url,
                )
                raise

    async def fetch_many(
        self,
        urls: list[str],
    ) -> list[Optional[str]]:

        connector = aiohttp.TCPConnector(
            limit=50,
            ttl_dns_cache=300,
        )

        async with aiohttp.ClientSession(
            connector=connector
        ) as session:

            tasks = [
                self.fetch(session, url)
                for url in urls
            ]

            return await asyncio.gather(
                *tasks,
                return_exceptions=True,
            )