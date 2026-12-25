"""Story Spotlight: the week's most-loved story (votes + clicks), which an admin can
feature as a "Readers' pick" at the top of the next week's morning emails."""

from datetime import timedelta

from lib.dates import now_utc
from lib.db import db
from lib.topics import TOPIC_SLUGS

FEATURE_DAYS = 7


async def candidates(days: int = 7, limit: int = 3) -> list[dict]:
    """Rank stories by love = clicks + 3·(more − less) over the window; ties by more votes."""
    since = now_utc() - timedelta(days=days)
    rows = await db.events.aggregate([
        {"$match": {"type": {"$in": ["click", "feedback"]}, "created_at": {"$gte": since}, "article_id": {"$ne": None}}},
        {"$group": {
            "_id": "$article_id",
            "clicks": {"$sum": {"$cond": [{"$eq": ["$type", "click"]}, 1, 0]}},
            "real_clicks": {"$sum": {"$cond": [{"$and": [{"$eq": ["$type", "click"]}, {"$ne": ["$synthetic", True]}]}, 1, 0]}},
            "more": {"$sum": {"$cond": [{"$and": [{"$eq": ["$type", "feedback"]}, {"$eq": ["$value", "more"]}]}, 1, 0]}},
            "less": {"$sum": {"$cond": [{"$and": [{"$eq": ["$type", "feedback"]}, {"$eq": ["$value", "less"]}]}, 1, 0]}},
        }},
    ]).to_list(5000)
    for r in rows:
        r["love"] = r["clicks"] + 3 * (r["more"] - r["less"])
    rows = [r for r in rows if r["love"] > 0]
    rows.sort(key=lambda r: (-r["love"], -r["more"]))
    out = []
    for r in rows:
        a = await db.articles.find_one({"id": r["_id"], "is_canonical": True}, {"_id": 0})
        if not a or not a.get("summary"):
            continue  # only feature stories that passed scoring and have an AI summary
        out.append(_card(a, r))
        if len(out) >= limit:
            break
    return out


def _card(a: dict, r: dict | None = None) -> dict:
    r = r or {}
    return {
        "article_id": a["id"], "title": a["title"], "source": a["source"], "url": a["url"],
        "summary": a.get("summary") or "", "topic_label": TOPIC_SLUGS.get(a.get("topic") or "", ""),
        "clicks": r.get("clicks", 0), "real_clicks": r.get("real_clicks", 0),
        "more": r.get("more", 0), "less": r.get("less", 0), "love": r.get("love", 0),
    }


async def active() -> dict | None:
    """The currently featured spotlight (still inside its 7-day window), with its article."""
    doc = await db.spotlights.find_one({"active": True, "until": {"$gt": now_utc()}}, {"_id": 0}, sort=[("featured_at", -1)])
    if not doc:
        return None
    a = await db.articles.find_one({"id": doc["article_id"]}, {"_id": 0})
    if not a:
        return None
    return {**doc, "article": _card(a)}


async def feature(article_id: str, by: str) -> dict:
    now = now_utc()
    await db.spotlights.update_many({"active": True}, {"$set": {"active": False, "ended_at": now, "ended_by": by}})
    doc = {"article_id": article_id, "active": True, "featured_by": by, "featured_at": now,
           "until": now + timedelta(days=FEATURE_DAYS)}
    await db.spotlights.insert_one(doc.copy())
    return doc


async def unfeature(by: str) -> int:
    res = await db.spotlights.update_many({"active": True}, {"$set": {"active": False, "ended_at": now_utc(), "ended_by": by}})
    return res.modified_count
