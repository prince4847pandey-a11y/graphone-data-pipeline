import asyncio
import logging
import os
import re
from typing import Optional

import aiohttp


logger = logging.getLogger(__name__)


class GitHubExtractor:
    API_URL = "https://api.github.com/repos"

    def __init__(self):
        self.token = os.getenv("GITHUB_TOKEN")

    def extract_repo_path(
        self,
        github_url: str,
    ) -> Optional[str]:

        if not github_url:
            return None

        match = re.search(
            r"github\.com/([^/]+)/([^/#?]+)",
            github_url,
        )

        if not match:
            return None

        owner = match.group(1)
        repo = match.group(2).replace(".git", "")

        return f"{owner}/{repo}"

    async def get_repo_metrics(
        self,
        session: aiohttp.ClientSession,
        github_url: str,
    ) -> dict:

        repo_path = self.extract_repo_path(
            github_url
        )

        if not repo_path:
            return {
                "github_url": github_url,
                "github_stars": None,
            }

        headers = {
            "Accept": "application/vnd.github+json"
        }

        if self.token:
            headers["Authorization"] = (
                f"Bearer {self.token}"
            )

        try:
            async with session.get(
                f"{self.API_URL}/{repo_path}",
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=20),
            ) as response:

                if response.status == 200:
                    data = await response.json()

                    return {
                        "github_url": github_url,
                        "github_stars": data.get(
                            "stargazers_count"
                        ),
                        "github_updated_at": data.get(
                            "updated_at"
                        ),
                    }

                logger.warning(
                    "GitHub API returned %s for %s",
                    response.status,
                    repo_path,
                )

        except Exception as error:
            logger.error(
                "GitHub fetch failed: %s",
                error,
            )

        return {
            "github_url": github_url,
            "github_stars": None,
        }

    async def enrich_many(
        self,
        github_urls: list[str],
        concurrency: int = 10,
    ) -> list[dict]:

        semaphore = asyncio.Semaphore(concurrency)

        async with aiohttp.ClientSession() as session:

            async def worker(url: str):
                async with semaphore:
                    return await self.get_repo_metrics(
                        session,
                        url,
                    )

            tasks = [
                worker(url)
                for url in github_urls
            ]

            return await asyncio.gather(*tasks)