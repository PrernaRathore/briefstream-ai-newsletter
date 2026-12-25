"""Idempotent seed: loads the curated corpus into `articles` (untouched URLs skip).
Run: cd /app/backend && python seed.py   — then trigger a pipeline run from /admin."""

import asyncio

from lib.db import ensure_indexes
from lib.ingest import insert_articles
from lib.seed_corpus import corpus_docs


async def main() -> None:
    await ensure_indexes()
    n = await insert_articles(corpus_docs())
    print(f"seeded {n} new articles")


if __name__ == "__main__":
    asyncio.run(main())
