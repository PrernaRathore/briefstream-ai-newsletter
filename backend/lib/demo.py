"""SIMULATED demo cohort: synthetic readers with 14 days of sent briefings and
modelled opens/clicks, so the analytics, A/B and weekly-review layers have data
before real subscribers accumulate history. Every doc is tagged synthetic=True;
synthetic users never receive real email."""

import random
import uuid
from datetime import timedelta

from lib.dates import now_utc
from lib.db import db
from lib.personalize import _briefing_variant, score_article
from lib.topics import INDUSTRIES, JOB_ROLES, ROLE_TOPICS, SENIORITY, TOPIC_SLUGS
from collections import Counter

COHORT_SIZE = 40
DAYS = 14


async def ensure_demo_cohort(force: bool = False) -> dict:
    existing = await db.users.count_documents({"synthetic": True})
    if existing and not force:
        return {"created": 0, "existing": existing}
    pool = await db.articles.find(
        {"topic": {"$ne": None}, "is_canonical": True}, {"_id": 0}
    ).to_list(500)
    if len(pool) < 8:
        return {"created": 0, "reason": "not enough classified articles yet"}
    for a in pool:
        a.setdefault("significance_score", 50)
        if a["significance_score"] is None:
            a["significance_score"] = 50

    rng = random.Random(42)
    now = now_utc()
    users, briefs, events = [], [], []
    for n in range(COHORT_SIZE):
        job = rng.choice(JOB_ROLES)["slug"]
        topics = list(dict.fromkeys(ROLE_TOPICS.get(job, [])[:4] + rng.sample(list(TOPIC_SLUGS), 2)))
        topics = [t for t in topics if t in TOPIC_SLUGS]
        tenure_days = rng.choice([3, 5, 12, 20, 45, 60, 90])
        group = "control" if n % 4 == 0 else "personalized"
        user = {
            "user_id": f"demo_{n:03d}",
            "email": None,
            "name": f"Demo reader {n + 1}",
            "role": "member",
            "env": None,
            "industry": rng.choice(INDUSTRIES)["slug"],
            "job_role": job,
            "seniority": rng.choice(SENIORITY)["slug"],
            "topics": topics,
            "keywords": [],
            "onboarding_complete": True,
            "synthetic": True,
            "cohort_group": group,
            "created_at": now - timedelta(days=tenure_days),
        }
        users.append(user)
        loyalty = 1.6 if tenure_days >= 30 else (1.0 if tenure_days >= 7 else 0.55)
        for d in range(min(DAYS, tenure_days)):
            day = now - timedelta(days=d + 1)
            if group == "control":
                picked = sorted(pool, key=lambda a: -(a["significance_score"] or 0))[:8]
            else:
                picked = sorted(pool, key=lambda a: -score_article(a, user, Counter(), set()) + rng.random() * 0.3)[:8]
            bid = str(uuid.uuid4())
            briefs.append({
                "id": bid, "user_id": user["user_id"], "user_email": None, "user_name": user["name"],
                "date": day.strftime("%Y-%m-%d"),
                "subject": "Demo briefing", "variant": _briefing_variant(user["user_id"]),
                "stories": [{"article_id": a["id"], "position": i + 1, "why": "", "ai_note": False} for i, a in enumerate(picked)],
                "status": "sent", "synthetic": True, "generated_at": day, "sent_at": day,
            })
            open_p = 0.42 if briefs[-1]["variant"] == "b" else 0.34
            if rng.random() < open_p:
                events.append({"id": str(uuid.uuid4()), "user_id": user["user_id"], "briefing_id": bid,
                               "article_id": None, "topic": None, "type": "open", "created_at": day})
                for a in picked:
                    match = a["topic"] in topics
                    p = (0.05 if match else 0.012) * loyalty
                    if rng.random() < p * 2.2:
                        events.append({"id": str(uuid.uuid4()), "user_id": user["user_id"], "briefing_id": bid,
                                       "article_id": a["id"], "topic": a["topic"], "type": "click", "created_at": day,
                                       "synthetic": True})
    await db.users.insert_many(users)
    if briefs:
        await db.briefings.insert_many(briefs)
    if events:
        await db.events.insert_many(events)
    return {"created": len(users), "briefings": len(briefs), "events": len(events)}
