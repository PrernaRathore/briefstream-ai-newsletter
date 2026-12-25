"""Shared Mongo handle — import `client`/`db` from here (server.py, routers, seed.py)."""

import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import ASCENDING, DESCENDING, IndexModel

load_dotenv(Path(__file__).parent.parent / ".env")

mongo_url = os.environ["MONGO_URL"]
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ["DB_NAME"]]

logger = logging.getLogger(__name__)

# One entry per collection: every field a route filters, sorts, or dedupes on. Applied by ensure_indexes() at startup.
INDEXES: dict[str, list[IndexModel]] = {
    "status_checks": [IndexModel([("timestamp", DESCENDING)], name="timestamp_desc")],
    "users": [IndexModel([("user_id", ASCENDING)], name="user_id", unique=True),
              IndexModel([("synthetic", ASCENDING), ("onboarding_complete", ASCENDING)], name="synthetic_onb")],
    "articles": [IndexModel([("id", ASCENDING)], name="id", unique=True),
                 IndexModel([("url", ASCENDING)], name="url", unique=True),
                 IndexModel([("ingested_at", DESCENDING)], name="ingested_desc"),
                 IndexModel([("passed", ASCENDING), ("is_canonical", ASCENDING), ("published_at", DESCENDING)], name="pool"),
                 IndexModel([("topic", ASCENDING)], name="topic")],
    "briefings": [IndexModel([("id", ASCENDING)], name="id", unique=True),
                  IndexModel([("user_id", ASCENDING), ("date", DESCENDING)], name="user_date", unique=True),
                  IndexModel([("date", ASCENDING), ("status", ASCENDING)], name="date_status")],
    "events": [IndexModel([("user_id", ASCENDING), ("type", ASCENDING), ("created_at", DESCENDING)], name="user_type"),
               IndexModel([("briefing_id", ASCENDING), ("type", ASCENDING)], name="briefing_type"),
               IndexModel([("type", ASCENDING), ("created_at", DESCENDING)], name="type_created")],
    "pipeline_runs": [IndexModel([("id", ASCENDING)], name="id", unique=True),
                      IndexModel([("started_at", DESCENDING)], name="started_desc")],
    "audits": [IndexModel([("date", ASCENDING)], name="date", unique=True)],
    "insights": [IndexModel([("created_at", DESCENDING)], name="created_desc")],
    "segment_weights": [IndexModel([("segment", ASCENDING), ("topic_group", ASCENDING)], name="seg_group", unique=True)],
    "weight_history": [IndexModel([("segment", ASCENDING), ("at", ASCENDING)], name="seg_at")],
    "weight_events": [IndexModel([("segment", ASCENDING), ("at", ASCENDING)], name="seg_at")],
    "spotlights": [IndexModel([("active", ASCENDING), ("featured_at", DESCENDING)], name="active_at")],
    "app_settings": [IndexModel([("key", ASCENDING)], name="key", unique=True)],
    "segment_stats": [IndexModel([("segment", ASCENDING)], name="segment", unique=True)],
    "cron_deliveries": [IndexModel([("run_id", ASCENDING)], name="run_id", unique=True)],
}


async def ensure_indexes() -> None:
    for collection, models in INDEXES.items():
        for model in models:  # one at a time so a bad spec skips only itself
            try:
                await db[collection].create_indexes([model])
            except Exception as exc:  # never block boot on an index; the log line names what to fix
                logger.error("ensure_indexes(%s.%s): %s", collection, model.document["name"], exc)
