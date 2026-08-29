import asyncio
import logging
import re
from datetime import datetime, timezone
from typing import Optional

import aiohttp
import feedparser

from src.crawlers.base import BaseCrawler


logger = logging.getLogger(__name__)


class PapersCrawler(BaseCrawler):
    ARXIV_API = "https://export.arxiv.org/api/query"

    def __init__(self, concurrency: int = 5):
        super().__init__(
            timeout=30,
            concurrency=concurrency,
        )

    async def fetch_papers(
        self,
        query: str = "cat:cs.AI OR cat:cs.LG",
        max_results: int = 1000,
    ) -> list[dict]:

        url = (
            f"{self.ARXIV_API}"
            f"?search_query={query}"
            f"&start=0"
            f"&max_results={max_results}"
            f"&sortBy=submittedDate"
            f"&sortOrder=descending"
        )

        connector = aiohttp.TCPConnector(limit=10)

        async with aiohttp.ClientSession(
            connector=connector
        ) as session:

            xml_content = await self.fetch(
                session,
                url,
            )

        if not xml_content:
            return []

        feed = feedparser.parse(xml_content)

        papers = []

        for entry in feed.entries:

            paper = {
                "title": self.clean_text(
                    entry.get("title", "")
                ),
                "authors": [
                    author.name
                    for author in entry.get(
                        "authors",
                        []
                    )
                ],
                "paper_url": entry.get(
                    "link",
                    ""
                ),
                "published_date": entry.get(
                    "published",
                    ""
                ),
                "summary": self.clean_text(
                    entry.get(
                        "summary",
                        ""
                    )
                ),
                "source_name": "arXiv",
            }

            papers.append(paper)

        logger.info(
            "Fetched %s papers from arXiv",
            len(papers),
        )

        return papers

    @staticmethod
    def clean_text(text: str) -> str:
        return re.sub(
            r"\s+",
            " ",
            text,
        ).strip()


async def main():
    crawler = PapersCrawler()

    papers = await crawler.fetch_papers(
        max_results=1000
    )

    print(
        f"Fetched {len(papers)} papers"
    )


if __name__ == "__main__":
    asyncio.run(main())