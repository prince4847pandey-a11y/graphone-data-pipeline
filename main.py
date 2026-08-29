import asyncio
import aiohttp
import feedparser
import hashlib
import json
import logging
import os
import random
import re
from datetime import datetime, timedelta, timezone

import pandas as pd
import dateparser
from bs4 import BeautifulSoup
from rapidfuzz import fuzz, process


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger(__name__)


# ============================================================
# CONFIG
# ============================================================

MAX_CONCURRENCY = 10
MAX_RETRIES = 5
MAX_CHARS = 12000

CANONICAL_COMPANIES = [
    "OpenAI", "Anthropic", "Google DeepMind", "Microsoft",
    "Meta AI", "Hugging Face", "Mistral AI", "Cohere",
    "Perplexity", "xAI", "Stability AI", "Midjourney",
    "Scale AI", "Databricks", "NVIDIA", "Groq",
    "DeepSeek", "ElevenLabs", "Runway", "Character.AI",
    "Replit", "Cursor", "Together AI", "Replicate",
    "LangChain", "LlamaIndex", "Ollama", "Cerebras",
    "Sakana AI", "Synthesia", "HeyGen", "Suno",
    "Adept", "Inflection AI", "Figure AI", "Covariant",
    "Physical Intelligence", "Palantir", "Figma", "Notion"
]


# ============================================================
# UTILS
# ============================================================

def now_utc():
    return datetime.now(timezone.utc)


def normalize_name(name):
    if not name:
        return ""

    name = name.lower()

    name = re.sub(
        r"\b(inc|incorporated|llc|ltd|limited|corp|corporation|company)\b",
        "",
        name
    )

    name = re.sub(r"[^a-z0-9]", "", name)

    return name.strip()


def resolve_entity(raw_name):
    if not raw_name:
        return {
            "raw_name": raw_name,
            "canonical_name": None,
            "confidence": 0,
            "method": "empty"
        }

    normalized = normalize_name(raw_name)

    for entity in CANONICAL_COMPANIES:
        if normalized == normalize_name(entity):
            return {
                "raw_name": raw_name,
                "canonical_name": entity,
                "confidence": 100,
                "method": "exact"
            }

    match = process.extractOne(
        normalized,
        CANONICAL_COMPANIES,
        scorer=lambda q, c, **kwargs: fuzz.ratio(
            q,
            normalize_name(c)
        )
    )

    if match:
        entity, score, _ = match

        if score >= 90:
            return {
                "raw_name": raw_name,
                "canonical_name": entity,
                "confidence": round(score, 2),
                "method": "fuzzy"
            }

    return {
        "raw_name": raw_name,
        "canonical_name": raw_name,
        "confidence": 0,
        "method": "unresolved"
    }


def parse_date(value):
    if not value:
        return None

    try:
        parsed = dateparser.parse(
            value,
            settings={
                "RETURN_AS_TIMEZONE_AWARE": True,
                "TIMEZONE": "UTC",
                "TO_TIMEZONE": "UTC",
                "PREFER_DATES_FROM": "past"
            }
        )

        return parsed

    except Exception:
        return None


def is_fresh_24h(date_value):
    if not date_value:
        return False

    if date_value.tzinfo is None:
        date_value = date_value.replace(
            tzinfo=timezone.utc
        )

    age = now_utc() - date_value

    return timedelta(seconds=0) <= age <= timedelta(hours=24)


def content_hash(value):
    return hashlib.sha256(
        value.encode("utf-8")
    ).hexdigest()


def clean_text(text):
    if not text:
        return ""

    return re.sub(
        r"\s+",
        " ",
        text
    ).strip()


def chunk_text(text):
    if len(text) <= MAX_CHARS:
        return [text]

    chunks = []
    current = ""

    for paragraph in text.split("\n"):
        if len(current) + len(paragraph) > MAX_CHARS:
            if current:
                chunks.append(current.strip())

            current = paragraph

        else:
            current += "\n" + paragraph

    if current:
        chunks.append(current.strip())

    return chunks


# ============================================================
# ASYNC HTTP CLIENT
# ============================================================

class AsyncClient:

    def __init__(self, concurrency=MAX_CONCURRENCY):
        self.semaphore = asyncio.Semaphore(
            concurrency
        )

        self.headers = {
            "User-Agent":
                "GraphOneResearchBot/1.0 "
                "(research data ingestion)"
        }

    async def fetch(self, session, url):
        last_error = None

        for attempt in range(MAX_RETRIES):

            try:
                async with self.semaphore:

                    async with session.get(
                        url,
                        headers=self.headers,
                        timeout=aiohttp.ClientTimeout(total=30)
                    ) as response:

                        if response.status == 429:

                            retry_after = response.headers.get(
                                "Retry-After"
                            )

                            delay = (
                                float(retry_after)
                                if retry_after
                                else min(2 ** attempt, 30)
                            )

                            delay += random.uniform(0, 1)

                            logger.warning(
                                "429 Rate limit | waiting %.2fs",
                                delay
                            )

                            await asyncio.sleep(delay)

                            continue

                        if response.status >= 400:
                            logger.warning(
                                "HTTP %s | %s",
                                response.status,
                                url
                            )
                            return None

                        return await response.text()

            except Exception as error:

                last_error = error

                delay = min(2 ** attempt, 30)
                delay += random.uniform(0, 1)

                logger.warning(
                    "Attempt %s failed: %s",
                    attempt + 1,
                    error
                )

                await asyncio.sleep(delay)

        logger.error(
            "Failed after retries: %s",
            last_error
        )

        return None


# ============================================================
# ARXIV RESEARCH PAPERS
# ============================================================

async def fetch_arxiv_papers(client, limit=1000):

    url = (
        "https://export.arxiv.org/api/query"
        "?search_query=cat:cs.AI"
        "&start=0"
        f"&max_results={limit}"
        "&sortBy=submittedDate"
        "&sortOrder=descending"
    )

    async with aiohttp.ClientSession() as session:

        xml = await client.fetch(
            session,
            url
        )

    if not xml:
        return []

    feed = feedparser.parse(xml)

    papers = []

    for entry in feed.entries:

        paper = {
            "schemaVersion": "1.0",
            "recordType": "RESEARCH_PAPER",

            "title": clean_text(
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

            "github_url": None,

            "github_stars": None,

            "published_date": entry.get(
                "published",
                ""
            ),

            "source_url": entry.get(
                "link",
                ""
            )
        }

        papers.append(paper)

    logger.info(
        "Fetched %s arXiv papers",
        len(papers)
    )

    return papers


# ============================================================
# GITHUB METRICS
# ============================================================

def extract_github_repo(url):

    if not url:
        return None

    match = re.search(
        r"github\.com/([^/]+)/([^/#?]+)",
        url
    )

    if not match:
        return None

    owner = match.group(1)

    repo = match.group(2).replace(
        ".git",
        ""
    )

    return f"{owner}/{repo}"


async def get_github_metrics(
    session,
    github_url,
    token=None
):

    repo = extract_github_repo(
        github_url
    )

    if not repo:
        return None

    headers = {
        "Accept":
        "application/vnd.github+json"
    }

    if token:
        headers["Authorization"] = (
            f"Bearer {token}"
        )

    try:

        async with session.get(
            f"https://api.github.com/repos/{repo}",
            headers=headers
        ) as response:

            if response.status != 200:
                return None

            data = await response.json()

            return data.get(
                "stargazers_count"
            )

    except Exception as error:

        logger.error(
            "GitHub error: %s",
            error
        )

        return None


# ============================================================
# FULL TEXT EXTRACTION
# ============================================================

def extract_full_text(html):

    if not html:
        return ""

    soup = BeautifulSoup(
        html,
        "html.parser"
    )

    for tag in soup(
        [
            "script",
            "style",
            "nav",
            "footer",
            "header",
            "aside"
        ]
    ):
        tag.decompose()

    return clean_text(
        soup.get_text(" ")
    )


# ============================================================
# NEWS RSS INGESTION
# ============================================================

NEWS_SOURCES = {
    # Add legitimate RSS/API URLs after verifying source terms.
}


async def fetch_news(client):

    records = []

    async with aiohttp.ClientSession() as session:

        for source_name, feed_url in NEWS_SOURCES.items():

            xml = await client.fetch(
                session,
                feed_url
            )

            if not xml:
                continue

            feed = feedparser.parse(xml)

            for entry in feed.entries:

                published = parse_date(
                    entry.get("published", "")
                )

                if not is_fresh_24h(
                    published
                ):
                    continue

                url = entry.get("link", "")

                html = await client.fetch(
                    session,
                    url
                )

                full_text = extract_full_text(
                    html
                )

                records.append({
                    "schemaVersion": "1.0",
                    "recordType": "NEWS",
                    "source_name": source_name,
                    "source_url": url,
                    "title": clean_text(
                        entry.get("title", "")
                    ),
                    "content": full_text,
                    "published_date":
                        published.isoformat()
                        if published else None,
                    "collectedAt":
                        now_utc().isoformat()
                })

    return records


# ============================================================
# STARTUP / PRODUCT RECORD NORMALIZATION
# ============================================================

def create_startup_record(
    name,
    source_name,
    source_url,
    employee_count=None
):

    resolution = resolve_entity(name)

    return {
        "schemaVersion": "1.0",
        "recordType": "STARTUP",

        "source": {
            "name": source_name,
            "url": source_url
        },

        "content": {
            "entityName":
                resolution["canonical_name"],
            "data": {
                "employeeCount":
                    employee_count
            }
        },

        "collectedAt":
            now_utc().isoformat()
    }


def create_product_record(
    startup_name,
    source_name,
    source_url,
    pricing_model=None
):

    resolution = resolve_entity(
        startup_name
    )

    return {
        "schemaVersion": "1.0",
        "recordType": "PRODUCT",

        "source": {
            "name": source_name,
            "url": source_url
        },

        "content": {
            "startupName":
                resolution["canonical_name"],
            "pricingModel":
                pricing_model
        },

        "collectedAt":
            now_utc().isoformat()
    }


# ============================================================
# DEDUPLICATION
# ============================================================

def deduplicate(records, key):

    seen = set()
    unique = []

    for record in records:

        value = record.get(
            key,
            ""
        )

        if not value:
            value = json.dumps(
                record,
                sort_keys=True,
                default=str
            )

        fingerprint = content_hash(
            str(value)
        )

        if fingerprint in seen:
            continue

        seen.add(fingerprint)
        unique.append(record)

    return unique


# ============================================================
# EXPORT
# ============================================================

def export_csv(records, filename):

    if not records:
        logger.warning(
            "No records for %s",
            filename
        )
        return

    df = pd.json_normalize(records)

    df.to_csv(
        filename,
        index=False
    )

    logger.info(
        "Exported %s records → %s",
        len(records),
        filename
    )


# ============================================================
# MAIN PIPELINE
# ============================================================

async def main():

    logger.info(
        "Starting GraphOne pipeline"
   