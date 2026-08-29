import re
from typing import Optional

from rapidfuzz import fuzz, process


class EntityResolver:

    def __init__(self):
        # Small seed database of known AI companies
        self.canonical_entities = [
            "OpenAI",
            "Anthropic",
            "Google DeepMind",
            "Microsoft",
            "Meta AI",
            "Hugging Face",
            "Mistral AI",
            "Cohere",
            "Perplexity",
            "xAI",
            "Stability AI",
            "Midjourney",
            "Scale AI",
            "Databricks",
            "Snowflake",
            "NVIDIA",
            "AMD",
            "Groq",
            "DeepSeek",
            "ElevenLabs",
            "Runway",
            "Pika",
            "Character.AI",
            "Replit",
            "Cursor",
            "Windsurf",
            "Together AI",
            "Replicate",
            "Weights & Biases",
            "LangChain",
            "LlamaIndex",
            "Ollama",
            "Cerebras",
            "Sakana AI",
            "Harvey",
            "Glean",
            "Synthesia",
            "HeyGen",
            "Suno",
            "Adept",
            "Inflection AI",
            "Magic",
            "Poolside",
            "Figure AI",
            "Covariant",
            "Physical Intelligence",
            "Anduril",
            "Palantir",
            "Figma",
            "Notion",
        ]

    @staticmethod
    def normalize(name: str) -> str:
        if not name:
            return ""

        name = name.lower()

        name = re.sub(
            r"\b(incorporated|inc|llc|ltd|limited|corp|corporation|company)\b",
            "",
            name,
        )

        name = re.sub(
            r"[^a-z0-9]",
            "",
            name,
        )

        return name.strip()

    def resolve(
        self,
        raw_name: str,
    ) -> dict:

        if not raw_name:
            return {
                "raw_name": raw_name,
                "canonical_name": None,
                "confidence": 0,
                "method": "empty",
            }

        normalized = self.normalize(raw_name)

        # Exact normalized match
        for entity in self.canonical_entities:

            if normalized == self.normalize(entity):
                return {
                    "raw_name": raw_name,
                    "canonical_name": entity,
                    "confidence": 100,
                    "method": "exact",
                }

        # Fuzzy match
        match = process.extractOne(
            normalized,
            self.canonical_entities,
            scorer=lambda query, choice, **kwargs:
                fuzz.ratio(
                    query,
                    self.normalize(choice),
                ),
        )

        if match:
            entity, score, _ = match

            if score >= 90:
                return {
                    "raw_name": raw_name,
                    "canonical_name": entity,
                    "confidence": round(score, 2),
                    "method": "fuzzy",
                }

        # Keep original if confidence is low
        return {
            "raw_name": raw_name,
            "canonical_name": raw_name,
            "confidence": 0,
            "method": "unresolved",
        }