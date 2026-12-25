"""Classify + score stages: AI topic tags, Jev urgency/importance, composite
significance score, threshold gate, and three-sentence AI summaries."""

import logging
import math
from datetime import timedelta

from lib.ai import decide_urgency_importance, summarize_articles, tag_topics
from lib.dates import now_utc
from lib.db import db
from lib.topics import source_meta

logger = logging.getLogger(__name__)

SIGNIFICANCE_THRESHOLD = 72
REJECT_URGENCY = "background"


async def run_classify() -> dict:
    """Tag pending articles with a topic, then decide urgency + importance per article."""
    pending = await db.articles.find(
        {"topic": None}, {"_id": 0, "id": 1, "title": 1, "body": 1, "source": 1, "published_at": 1}
    ).sort("ingested_at", 1).to_list(500)
    if not pending:
        return {"tagged": 0, "decided": 0}

    topics_by_index = await tag_topics(pending)
    now = now_utc()
    tagged = 0
    for i, doc in enumerate(pending):
        topic = topics_by_index.get(i)
        if topic:
            await db.articles.update_one({"id": doc["id"]}, {"$set": {"topic": topic, "tagged_at": now}})
            pending[i]["topic"] = topic
            tagged += 1

    decided = 0
    for doc in pending:
        if not doc.get("topic"):
            continue
        dt = doc["published_at"].replace(tzinfo=now.tzinfo) if doc["published_at"].tzinfo is None else doc["published_at"]
        age_hours = max((now - dt).total_seconds() / 3600, 0)
        decision = await decide_urgency_importance({**doc, "age_hours": round(age_hours, 1)})
        await db.articles.update_one(
            {"id": doc["id"]},
            {"$set": {"urgency": decision["urgency"], "importance": decision["importance"],
                      "ai_decided": decision.get("ai_decided", True)}},
        )
        decided += 1
    return {"tagged": tagged, "decided": decided}


def _recency_score(published_at, now) -> float:
    dt = published_at if published_at.tzinfo else published_at.replace(tzinfo=now.tzinfo)
    hours = max((now - dt).total_seconds() / 3600, 0)
    if hours <= 6:
        return 1.0
    if hours <= 24:
        return 0.85
    if hours <= 48:
        return 0.6
    if hours <= 72:
        return 0.4
    return 0.25


async def run_score() -> dict:
    """Composite significance score -> threshold gate -> AI summaries for passing stories."""
    now = now_utc()
    candidates = await db.articles.find(
        {"importance": {"$ne": None}, "significance_score": None, "is_canonical": True},
        {"_id": 0},
    ).to_list(1000)
    scored = 0
    passed_docs: list[dict] = []
    for doc in candidates:
        importance_norm = min(max(doc["importance"], 0), 4) / 4.0
        recency = _recency_score(doc["published_at"], now)
        quality = source_meta(doc["source"]).get("quality", 0.5)
        score = round(100 * (0.45 * importance_norm + 0.25 * recency + 0.30 * quality))
        passed = score >= SIGNIFICANCE_THRESHOLD
        await db.articles.update_one(
            {"id": doc["id"]},
            {"$set": {"recency_score": recency, "source_quality": quality,
                      "significance_score": score, "passed": passed, "scored_at": now}},
        )
        scored += 1
        if passed:
            doc["significance_score"] = score
            passed_docs.append(doc)

    need_summary = [d for d in passed_docs if not d.get("summary")]
    summaries = await summarize_articles(need_summary) if need_summary else {}
    summarized = 0
    for i, doc in enumerate(need_summary):
        summary = summaries.get(i)
        if not summary:
            continue
        words = len((doc.get("body") or "").split()) + len(summary.split())
        await db.articles.update_one(
            {"id": doc["id"]},
            {"$set": {"summary": summary, "read_time_min": max(2, math.ceil(words / 220))}},
        )
        summarized += 1
    return {
        "scored": scored,
        "passed": len(passed_docs),
        "rejected": scored - len(passed_docs),
        "threshold": SIGNIFICANCE_THRESHOLD,
        "summarized": summarized,
    }
