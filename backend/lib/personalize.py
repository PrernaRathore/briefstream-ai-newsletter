"""Personalisation: score every significant story against each reader profile,
pick the best 8 (hybrid strategy for brand-new readers), write the why-notes."""

import hashlib
import logging
import uuid
from collections import Counter
from datetime import timedelta, timezone

from lib.ai import why_lines
from lib.tuning import topic_weight, weights_for
from lib.dates import now_utc
from lib.db import db
from lib.topics import TOPIC_SLUGS, role_weight, TOPIC_INDUSTRIES

logger = logging.getLogger(__name__)

BRIEFING_SIZE = 8
HISTORY_DAYS = 7


def _briefing_variant(user_id: str) -> str:
    """Deterministic A/B assignment: subject line variant per reader."""
    return "a" if int(hashlib.md5(user_id.encode()).hexdigest(), 16) % 2 == 0 else "b"


def _subject(variant: str, stories: list[dict], user: dict, date_iso: str) -> str:
    top = stories[0]["title"] if stories else "your briefing"
    top_short = top if len(top) <= 58 else top[:55].rstrip() + "…"
    role_label = (user.get("job_role") or "").replace("-", " ")
    if variant == "a":
        return f"{top_short}"
    return f"{len(stories)} stories that matter for {role_label or 'your role'} today"


def score_article(article: dict, user: dict, topic_clicks: Counter, seen_ids: set[str],
                  weights: dict[str, float] | None = None, feedback: dict[str, int] | None = None) -> float:
    """Blend explicit interests, role fit, industry fit, engagement history and significance,
    then apply the auto-tuned segment weight for the story's topic group."""
    score = (article.get("significance_score") or 0) / 100
    topic = article.get("topic") or ""
    if topic in (user.get("topics") or []):
        score += 0.35
    if article.get("urgency") == "breaking":
        score += 0.08
    title_lower = article.get("title", "").lower()
    kw_hits = sum(1 for kw in (user.get("keywords") or []) if kw and kw.lower() in title_lower)
    score += min(kw_hits * 0.05, 0.15)
    score += 0.25 * role_weight(user.get("job_role"), topic)
    if user.get("industry") and user.get("industry") in TOPIC_INDUSTRIES.get(topic, []):
        score += 0.20
    total_clicks = sum(topic_clicks.values()) or 1
    score += 0.15 * min(topic_clicks.get(topic, 0) / total_clicks, 1.0)
    score += 0.3 * (topic_weight(weights, topic) - 1.0)  # auto-tuned, bounded to ±0.3
    net = (feedback or {}).get(topic, 0)  # reader's own "more/less of this" votes on this topic
    score += max(min(0.12 * net, 0.24), -0.3)
    my_co = (user.get("crm_profile") or {}).get("company_id")
    if my_co and any(c.get("id") == my_co for c in article.get("crm_companies") or []):
        score += 0.3  # story mentions the reader's own company (HubSpot company news watch)
    boost = article.get("team_boost") or {}
    if boost.get("until") and boost["until"] > now_utc().replace(tzinfo=None):
        score += min(0.1 * boost.get("count", 0), 0.3)  # team reacted to it in Slack story picks
    if article["id"] in seen_ids:
        score -= 0.5  # avoid repeating stories the reader already saw this week
    return score


def _rule_based_why(article: dict, user: dict) -> str:
    role_label = (user.get("job_role") or "your role").replace("-", " ")
    topic_label = TOPIC_SLUGS.get(article.get("topic") or "", "this story")
    return f"Selected for your {role_label} focus on {topic_label.lower()}."


async def _topic_clicks(user_id: str) -> Counter:
    since = now_utc() - timedelta(days=30)
    clicks = await db.events.find(
        {"user_id": user_id, "type": "click", "created_at": {"$gte": since}}, {"topic": 1}
    ).to_list(500)
    return Counter(c["topic"] for c in clicks if c.get("topic"))


async def topic_feedback(user_id: str) -> dict[str, int]:
    """Net "more" minus "less" votes per topic over the last 30 days."""
    since = now_utc() - timedelta(days=30)
    votes = await db.events.find(
        {"user_id": user_id, "type": "feedback", "created_at": {"$gte": since}}, {"_id": 0, "topic": 1, "value": 1}
    ).to_list(1000)
    net: dict[str, int] = {}
    for v in votes:
        if v.get("topic"):
            net[v["topic"]] = net.get(v["topic"], 0) + (1 if v.get("value") == "more" else -1)
    return net


async def _recent_seen_ids(user_id: str) -> set[str]:
    since = now_utc() - timedelta(days=HISTORY_DAYS)
    briefs = await db.briefings.find(
        {"user_id": user_id, "date": {"$gte": (now_utc() - timedelta(days=HISTORY_DAYS)).strftime("%Y-%m-%d")}},
        {"stories.article_id": 1},
    ).to_list(20)
    seen: set[str] = set()
    for b in briefs:
        for s in b.get("stories") or []:
            seen.add(s.get("article_id"))
    return seen


async def generate_today_briefing(user: dict) -> dict | None:
    """Build (or return) today's briefing for one reader. Returns None if the engine
    cannot fill a briefing yet (warming up / not enough significant stories)."""
    date_iso = now_utc().strftime("%Y-%m-%d")
    existing = await db.briefings.find_one({"user_id": user["user_id"], "date": date_iso}, {"_id": 0})
    if existing:
        return existing

    now = now_utc()
    cutoff = now - timedelta(hours=48)
    pool = await db.articles.find(
        {"is_canonical": True, "passed": True, "published_at": {"$gte": cutoff},
         "topic": {"$ne": None}},
        {"_id": 0},
    ).sort("significance_score", -1).to_list(300)
    if len(pool) < 4:
        return None  # engine warming up

    topic_clicks = await _topic_clicks(user["user_id"])
    seen_ids = await _recent_seen_ids(user["user_id"])
    weights = await weights_for(user)
    feedback = await topic_feedback(user["user_id"])
    ranked = sorted(
        pool,
        key=lambda a: score_article(a, user, topic_clicks, seen_ids, weights, feedback),
        reverse=True,
    )

    is_new_reader = sum(topic_clicks.values()) < 3
    if is_new_reader:
        # Hybrid strategy: half globally-significant, half role-relevant picks.
        global_top = ranked[: BRIEFING_SIZE // 2]
        role_ranked = [
            a for a in ranked
            if a not in global_top and role_weight(user.get("job_role"), a.get("topic") or "") >= 1.0
        ]
        picked = global_top + role_ranked[: BRIEFING_SIZE - len(global_top)]
        rest = [a for a in ranked if a not in picked]
        picked += rest[: BRIEFING_SIZE - len(picked)]
    else:
        picked = ranked[:BRIEFING_SIZE]
    picked = picked[:BRIEFING_SIZE]
    if not picked:
        return None

    notes = await why_lines(user, picked)
    stories = []
    for i, a in enumerate(picked):
        stories.append({
            "article_id": a["id"],
            "position": i + 1,
            "why": notes.get(i) or _rule_based_why(a, user),
            "ai_note": i in notes,
        })

    variant = _briefing_variant(user["user_id"])
    subject = _subject(variant, picked, user, date_iso)
    doc = {
        "id": str(uuid.uuid4()),
        "user_id": user["user_id"],
        "user_email": user.get("email"),
        "user_name": user.get("name"),
        "date": date_iso,
        "subject": subject,
        "variant": variant,
        "stories": stories,
        "status": "generated",
        "synthetic": bool(user.get("synthetic", False)),
        "generated_at": now,
        "sent_at": None,
    }
    try:
        await db.briefings.insert_one(doc.copy())
    except Exception:
        existing = await db.briefings.find_one({"user_id": user["user_id"], "date": date_iso}, {"_id": 0})
        if existing:
            return existing
        raise
    return doc


def serialize_briefing(briefing: dict, articles_by_id: dict[str, dict]) -> dict:
    """Attach article snapshots to the stored story refs for API responses."""
    stories = []
    for s in briefing.get("stories", []):
        a = articles_by_id.get(s.get("article_id"))
        if not a:
            continue
        stories.append({
            "position": s.get("position"),
            "why": s.get("why"),
            "ai_note": s.get("ai_note", False),
            "article": {
                "id": a["id"], "title": a["title"], "summary": a.get("summary") or a.get("body", ""),
                "source": a["source"], "url": a["url"], "author": a.get("author"),
                "topic": a.get("topic"), "topic_label": TOPIC_SLUGS.get(a.get("topic") or "", ""),
                "urgency": a.get("urgency"), "significance_score": a.get("significance_score"),
                "read_time_min": a.get("read_time_min") or 2,
                "published_at": a["published_at"].replace(tzinfo=timezone.utc).isoformat() if a["published_at"].tzinfo is None else a["published_at"].isoformat(),
            },
        })
    return {
        "id": str(briefing["id"]), "date": briefing["date"], "subject": briefing["subject"],
        "variant": briefing.get("variant"), "status": briefing.get("status"),
        "generated_at": briefing["generated_at"].isoformat() if briefing.get("generated_at") else None,
        "sent_at": briefing["sent_at"].isoformat() if briefing.get("sent_at") else None,
        "stories": sorted(stories, key=lambda s: s["position"] or 0),
    }
