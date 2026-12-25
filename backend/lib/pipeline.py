"""Pipeline orchestration: stage runs (admin-triggered or cron), run documents,
the daily AI audit, weekly personalisation review, and briefing delivery."""

import asyncio
import logging
import uuid
from datetime import timedelta

from lib import dedupe, ingest, scoring
from lib.ai import audit_narrative, weekly_review_narrative
from lib.dates import now_utc
from lib.db import db
from lib.personalize import generate_today_briefing, serialize_briefing
from lib.render_email import render_briefing_email
from lib.topics import TOPIC_SLUGS
from emailer import send_email

logger = logging.getLogger(__name__)

STAGES = ["ingest", "classify", "dedupe", "score", "briefings", "send", "review", "picks", "shoutout"]
ALL_STAGES = ["ingest", "classify", "dedupe", "score", "briefings"]


def _new_run_doc(stage: str, trigger: str) -> dict:
    return {
        "id": str(uuid.uuid4()),
        "stage": stage,
        "trigger": trigger,
        "status": "running",
        "stats": {},
        "log": [f"{now_utc().isoformat()} run started: {stage} ({trigger})"],
        "started_at": now_utc(),
        "finished_at": None,
        "error": None,
    }


async def _set_run(run_id: str, **fields) -> None:
    await db.pipeline_runs.update_one({"id": run_id}, {"$set": fields})


async def _log(run_id: str, line: str) -> None:
    await db.pipeline_runs.update_one(
        {"id": run_id}, {"$push": {"log": f"{now_utc().isoformat()} {line}"}}
    )


_run_lock = asyncio.Lock()  # one pipeline run at a time (AI calls are serialized anyway)


async def _execute_stages(run_id: str, stages: list[str], base_url: str | None = None) -> None:
    async with _run_lock:
        await _execute_stages_locked(run_id, stages, base_url)


async def _execute_stages_locked(run_id: str, stages: list[str], base_url: str | None = None) -> None:
    try:
        for stage in stages:
            await _log(run_id, f"stage start: {stage}")
            if stage == "ingest":
                stats = await ingest.run_ingest()
            elif stage == "classify":
                stats = await scoring.run_classify()
            elif stage == "dedupe":
                stats = await dedupe.run_dedupe()
            elif stage == "score":
                stats = await scoring.run_score()
                await maybe_generate_audit(base_url)
                from lib.demo import ensure_demo_cohort
                stats["demo_cohort"] = await ensure_demo_cohort()
            elif stage == "briefings":
                stats = await run_briefings_stage()
            elif stage == "send":
                stats = await run_send_stage(base_url)
            elif stage == "review":
                stats = await run_weekly_review(base_url)
            elif stage == "picks":
                from lib import slack
                stats = await slack.post_picks(base_url)
            elif stage == "shoutout":
                from lib import slack
                stats = await slack.post_month_shoutout(base_url)
            else:
                stats = {"error": f"unknown stage {stage}"}
            await _log(run_id, f"stage done: {stage} -> {stats}")
            if stage == "send" and (stats.get("failed") or stats.get("slack_failed")):
                await _alert("Some briefings didn't go out", [
                    f"{stats.get('failed', 0)} of {stats.get('candidates', 0)} emails failed to send",
                    f"{stats.get('slack_failed', 0)} Slack DMs failed",
                    "Failed emails stay queued and are retried on the next send run",
                ], base_url)
            await _set_run(run_id, **{f"stats.{stage}": stats})
        await _set_run(run_id, status="complete", finished_at=now_utc())
        await _log(run_id, "run complete")
    except Exception as exc:
        logger.exception("pipeline run failed")
        await _set_run(run_id, status="failed", error=str(exc), finished_at=now_utc())
        await _log(run_id, f"run FAILED: {exc}")
        run = await db.pipeline_runs.find_one({"id": run_id}, {"_id": 0, "stage": 1, "trigger": 1})
        await _alert("Pipeline run failed", [
            f"Stages: `{(run or {}).get('stage')}` · trigger: {(run or {}).get('trigger')}",
            f"Error: `{str(exc)[:400]}`",
        ], base_url)


async def _alert(title: str, lines: list[str], base_url: str | None) -> None:
    from lib import slack
    try:
        await slack.post_alert(title, lines, base_url)
    except Exception:  # alerts must never break a run
        logger.exception("slack alert crashed")


async def start_run(stages: list[str], trigger: str = "admin", base_url: str | None = None) -> dict:
    """Create a run document and execute it in the background. Returns the run doc.
    `base_url` is the public origin of the request that started the run; email links use it."""
    doc = _new_run_doc("+".join(stages), trigger)
    await db.pipeline_runs.insert_one(doc.copy())
    asyncio.create_task(_execute_stages(doc["id"], stages, base_url))
    return {k: v for k, v in doc.items() if k != "_id"}


# ------------------------------------------------------------------ briefings

async def run_briefings_stage() -> dict:
    """Generate today's briefing for every onboarded, real (non-synthetic) user."""
    from lib import slack
    try:
        boosts = await slack.collect_boosts()  # team reactions on Slack story picks
    except Exception as exc:
        logger.warning("slack boosts failed: %s", exc)
        boosts = {"boosted": 0, "error": str(exc)}
    from lib import hubspot
    company_news = await hubspot.tag_company_news()  # never raises
    users = await db.users.find(
        {"synthetic": {"$ne": True}, "onboarding_complete": True}, {"_id": 0}
    ).to_list(500)
    generated, skipped = 0, 0
    for user in users:
        doc = await generate_today_briefing(user)
        if doc:
            generated += 1
        else:
            skipped += 1
    return {"generated": generated, "skipped": skipped, "eligible_users": len(users), "team_boosts": boosts.get("boosted", 0),
            "company_news": company_news.get("flagged", 0)}


async def stories_for(brief: dict) -> list[dict]:
    """The briefing's stories in order, each with its article (and a readable topic label)."""
    article_ids = [s["article_id"] for s in brief.get("stories", [])]
    docs = await db.articles.find({"id": {"$in": article_ids}}, {"_id": 0}).to_list(len(article_ids))
    by_id = {d["id"]: d for d in docs}
    stories = []
    for s in sorted(brief.get("stories", []), key=lambda x: x.get("position") or 0):
        a = by_id.get(s["article_id"])
        if not a:
            continue
        a["topic_label"] = TOPIC_SLUGS.get(a.get("topic") or "", a.get("topic") or "")
        stories.append({**s, "article": a})
    return stories


async def leaning_line(user: dict) -> str | None:
    from lib.tuning import leaning_for
    try:
        return (await leaning_for(user))["sentence"]
    except Exception as exc:  # the explainer must never block delivery
        logger.warning("leaning line failed for %s: %s", user["user_id"], exc)
        return None


async def slack_deliver(user: dict, brief: dict, stories: list[dict], lean_line: str | None, base_url: str | None) -> bool:
    """DM the briefing to a reader who opted in. Records the outcome on the briefing + user; never raises."""
    from lib import slack
    from lib.render_email import _app_url
    try:
        await slack.dm_briefing(user, brief, stories, lean_line, base_url or _app_url())
        await db.briefings.update_one({"id": brief["id"]}, {"$set": {"slack_sent_at": now_utc()}})
        await db.users.update_one({"user_id": user["user_id"]}, {"$set": {"slack_dm.last_sent_at": now_utc(), "slack_dm.last_error": None}})
        return True
    except Exception as exc:
        logger.warning("slack DM failed for %s: %s", user["user_id"], exc)
        await db.users.update_one({"user_id": user["user_id"]}, {"$set": {"slack_dm.last_error": str(exc)}})
        return False


async def run_send_stage(base_url: str | None = None) -> dict:
    """Render and send every generated-but-unsent briefing for today."""
    date_iso = now_utc().strftime("%Y-%m-%d")
    briefs = await db.briefings.find(
        {"date": date_iso, "status": "generated", "synthetic": {"$ne": True}}, {"_id": 0}
    ).to_list(200)
    sent, failed, slack_sent, slack_failed = 0, 0, 0, 0
    from lib.spotlight import active as active_spotlight
    spot = await active_spotlight()
    for brief in briefs:
        user = await db.users.find_one({"user_id": brief["user_id"]}, {"_id": 0})
        if not user or not user.get("email") or user.get("synthetic"):
            continue
        stories = await stories_for(brief)
        lean_line = await leaning_line(user)
        in_brief = spot and spot["article_id"] in {s["article_id"] for s in brief.get("stories", [])}
        html = render_briefing_email(brief, stories, leaning=lean_line, app_url=base_url,
                                     spotlight=None if (not spot or in_brief) else spot["article"])
        try:
            await send_email(
                to=[user["email"]],
                subject=brief["subject"],
                html=html,
                idempotency_key=f"briefing-{brief['id']}",
            )
            await db.briefings.update_one(
                {"id": brief["id"]}, {"$set": {"status": "sent", "sent_at": now_utc()}}
            )
            sent += 1
        except Exception as exc:
            failed += 1
            logger.warning("send failed for %s: %s", user["email"], exc)
        if (user.get("slack_dm") or {}).get("enabled") and not brief.get("slack_sent_at"):
            if await slack_deliver(user, brief, stories, lean_line, base_url):
                slack_sent += 1
            else:
                slack_failed += 1
        await asyncio.sleep(1.5)  # stay well inside the per-app send rate limit
    return {"sent": sent, "failed": failed, "slack_sent": slack_sent, "slack_failed": slack_failed, "candidates": len(briefs)}


# --------------------------------------------------------------------- audit

async def maybe_generate_audit(base_url: str | None = None) -> dict | None:
    """Generate today's AI audit once: pipeline stats + flagged quality risks."""
    date_iso = now_utc().strftime("%Y-%m-%d")
    existing = await db.audits.find_one({"date": date_iso}, {"_id": 0})
    if existing:
        return existing
    day_start = now_utc().replace(hour=0, minute=0, second=0, microsecond=0)
    ingested_today = await db.articles.count_documents({"ingested_at": {"$gte": day_start}})
    passed_today = await db.articles.count_documents({"ingested_at": {"$gte": day_start}, "passed": True})
    # Flag 1: paywalled-source stories that scored below threshold but carried high AI importance.
    paywalled_misses = await db.articles.count_documents(
        {"paywalled": True, "passed": False, "importance": {"$gte": 3}}
    )
    # Flag 2: opinion/commentary pieces that passed the threshold.
    opinion_over = await db.articles.count_documents({"kind": "opinion", "passed": True})
    dupes = await db.articles.count_documents({"is_canonical": False})
    stats = {
        "ingested_today": ingested_today,
        "passed_today": passed_today,
        "paywalled_misses": paywalled_misses,
        "opinion_over": opinion_over,
        "duplicates_merged_total": dupes,
    }
    narrative = await audit_narrative(stats)
    doc = {"id": str(uuid.uuid4()), "date": date_iso, "stats": stats,
           "narrative": narrative, "created_at": now_utc()}
    await db.audits.insert_one(doc.copy())
    flags = []
    if paywalled_misses:
        flags.append(f"{paywalled_misses} high-importance paywalled stories fell below the threshold")
    if opinion_over:
        flags.append(f"{opinion_over} opinion pieces passed the threshold")
    if flags:
        await _alert(f"Daily AI audit flagged {len(flags)} issue{'s' if len(flags) > 1 else ''}",
                     flags + [f"Audit: {narrative[:600]}"], base_url)
    return doc


# --------------------------------------------------------------- weekly review

async def run_weekly_review(base_url: str | None = None) -> dict:
    """Segment CTRs over the last 14 days + LLM recommendation, stored as an insight."""
    since = now_utc() - timedelta(days=14)
    briefs = await db.briefings.find({"sent_at": {"$gte": since}}, {"_id": 0}).to_list(2000)
    users = await db.users.find({}, {"_id": 0, "user_id": 1, "seniority": 1}).to_list(2000)
    seg_of = {u["user_id"]: (u.get("seniority") or "unknown") for u in users}

    sends_by_segment: dict[str, int] = {}
    for b in briefs:
        seg = seg_of.get(b["user_id"], "unknown")
        sends_by_segment[seg] = sends_by_segment.get(seg, 0) + 1

    # Topic slots: count stories per topic across sent briefings in the window.
    article_ids = list({s["article_id"] for b in briefs for s in b.get("stories", [])})
    topic_of: dict[str, str] = {}
    if article_ids:
        docs = await db.articles.find({"id": {"$in": article_ids}}, {"_id": 0, "id": 1, "topic": 1}).to_list(len(article_ids))
        topic_of = {d["id"]: d.get("topic") or "unknown" for d in docs}
    topic_slots: dict[str, int] = {}
    for b in briefs:
        for s in b.get("stories", []):
            t = topic_of.get(s["article_id"])
            if t:
                topic_slots[t] = topic_slots.get(t, 0) + 1

    clicks = await db.events.find(
        {"type": "click", "created_at": {"$gte": since}}, {"_id": 0, "user_id": 1, "topic": 1, "briefing_id": 1}
    ).to_list(5000)
    clicks_by_segment: dict[str, int] = {}
    topic_clicks: dict[str, int] = {}
    seen_briefs: set = set()
    for c in clicks:
        if c.get("briefing_id") not in seen_briefs:
            seen_briefs.add(c.get("briefing_id"))
            seg = seg_of.get(c["user_id"], "unknown")
            clicks_by_segment[seg] = clicks_by_segment.get(seg, 0) + 1
        if c.get("topic"):
            topic_clicks[c["topic"]] = topic_clicks.get(c["topic"], 0) + 1

    ctr_by_segment = {seg: round(clicks_by_segment.get(seg, 0) / sends, 4)
                      for seg, sends in sends_by_segment.items() if sends > 0}
    ctr_by_topic = {t: round(topic_clicks.get(t, 0) / slots, 4) for t, slots in topic_slots.items() if slots > 0}
    best = max(ctr_by_segment, key=ctr_by_segment.get) if ctr_by_segment else "n/a"
    worst = min(ctr_by_segment, key=ctr_by_segment.get) if ctr_by_segment else "n/a"
    overall = sum(clicks_by_segment.values()) / max(sum(sends_by_segment.values()), 1)
    stats = {
        "overall_ctr": round(overall, 4),
        "best_segment": best,
        "worst_segment": worst,
        "ctr_by_segment": ctr_by_segment,
        "top_topics": dict(sorted(ctr_by_topic.items(), key=lambda kv: -kv[1])[:8]),
        "bottom_topics": dict(sorted(ctr_by_topic.items(), key=lambda kv: kv[1])[:8]),
    }
    from lib.tuning import tune_weights
    stats["weight_tuning"] = await tune_weights()
    narrative = await weekly_review_narrative(stats)
    doc = {
        "id": str(uuid.uuid4()),
        "week_of": (now_utc() - timedelta(days=now_utc().weekday())).strftime("%Y-%m-%d"),
        "stats": stats,
        "narrative": narrative,
        "created_at": now_utc(),
    }
    await db.insights.insert_one(doc.copy())
    from lib import slack
    slack_result = await slack.post_digest(doc, base_url)  # never raises; outcome recorded
    from lib import sheets
    sheets_result = await sheets.auto_sync()  # never raises
    from lib import hubspot
    crm_result = await hubspot.auto_log_engagement()  # never raises
    return {"insight": narrative[:120], "stats": stats, "slack": slack_result, "sheets": sheets_result, "hubspot": crm_result}


# ------------------------------------------------------------------ analytics

async def analytics_snapshot() -> dict:
    """Aggregates for the admin dashboard: overview, CTR by topic, A/B subject test."""
    now = now_utc()
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    since_30 = now - timedelta(days=30)

    overview = {
        "ingested_today": await db.articles.count_documents({"ingested_at": {"$gte": day_start}}),
        "articles_total": await db.articles.count_documents({}),
        "duplicates_merged": await db.articles.count_documents({"is_canonical": False}),
        "passed_threshold": await db.articles.count_documents({"passed": True}),
        "briefings_sent_total": await db.briefings.count_documents({"status": "sent"}),
        "briefings_sent_today": await db.briefings.count_documents({"status": "sent", "date": now.strftime("%Y-%m-%d")}),
        "subscribers": await db.users.count_documents({"synthetic": {"$ne": True}}),
        "demo_cohort": await db.users.count_documents({"synthetic": True}),
    }

    # Per-story engagement across all sent briefings (real + demo cohort).
    sent_briefs = await db.briefings.find({"status": "sent"}, {"_id": 0, "stories": 1, "variant": 1, "user_id": 1}).to_list(5000)
    slots: dict[str, int] = {}
    ab: dict[str, dict] = {}
    article_topics: dict[str, str] = {}
    all_aids = list({s["article_id"] for b in sent_briefs for s in b.get("stories", [])})
    if all_aids:
        for d in await db.articles.find({"id": {"$in": all_aids}}, {"_id": 0, "id": 1, "topic": 1}).to_list(len(all_aids)):
            article_topics[d["id"]] = d.get("topic") or "unknown"
    for b in sent_briefs:
        v = b.get("variant") or "a"
        ab.setdefault(v, {"sends": 0, "opens": 0, "clicks": 0})
        ab[v]["sends"] += 1
        for s in b.get("stories", []):
            t = article_topics.get(s["article_id"], "unknown")
            slots[t] = slots.get(t, 0) + 1
    opens = await db.events.find({"type": "open"}, {"_id": 0, "briefing_id": 1}).to_list(5000)
    opened_briefs = {o["briefing_id"] for o in opens}
    click_events = await db.events.find({"type": "click", "created_at": {"$gte": since_30}}, {"_id": 0, "briefing_id": 1, "article_id": 1, "topic": 1, "user_id": 1}).to_list(20000)
    first_click: dict[str, dict] = {}
    for c in click_events:
        first_click.setdefault(c.get("briefing_id"), c)
    unique_clicks = list(first_click.values())  # CTR = briefings with >=1 click / briefings sent
    brief_variant = {b["id"]: b.get("variant") for b in await db.briefings.find({}, {"_id": 0, "id": 1, "variant": 1}).to_list(5000)}
    for bid in opened_briefs:
        v = brief_variant.get(bid) or "a"
        if v in ab:
            ab[v]["opens"] += 1
    for c in unique_clicks:
        v = brief_variant.get(c.get("briefing_id")) or "a"
        if v in ab:
            ab[v]["clicks"] += 1
    topic_clicks: dict[str, int] = {}
    for c in click_events:
        t = c.get("topic") or "unknown"
        topic_clicks[t] = topic_clicks.get(t, 0) + 1
    for v in ab:
        sends = max(ab[v]["sends"], 1)
        ab[v]["open_rate"] = round(ab[v]["opens"] / sends, 4)
        ab[v]["ctr"] = round(ab[v]["clicks"] / sends, 4)
    ctr_by_topic = [
        {"topic": t, "topic_label": t.replace("-", " "), "slots": n,
         "ctr": round(topic_clicks.get(t, 0) / n, 4)}
        for t, n in sorted(slots.items(), key=lambda kv: -kv[1])[:12]
    ]

    # Tenure buckets: brand-new vs established readers.
    users = await db.users.find({"synthetic": True}, {"_id": 0, "user_id": 1, "created_at": 1}).to_list(2000)
    bucket_of = {}
    for u in users:
        created = u.get("created_at")
        if not created:
            continue
        if created.tzinfo is None:
            created = created.replace(tzinfo=now.tzinfo)
        age_days = (now - created).days
        bucket_of[u["user_id"]] = "new (<7 days)" if age_days < 7 else ("established (7-30 days)" if age_days < 30 else "loyal (30+ days)")
    sends_by_bucket: dict[str, int] = {}
    for b in sent_briefs:
        bucket = bucket_of.get(b["user_id"])
        if bucket:
            sends_by_bucket[bucket] = sends_by_bucket.get(bucket, 0) + 1
    clicks_by_bucket: dict[str, int] = {}
    for c in unique_clicks:
        bucket = bucket_of.get(c["user_id"])
        if bucket:
            clicks_by_bucket[bucket] = clicks_by_bucket.get(bucket, 0) + 1
    tenure = [{"bucket": k, "sends": v, "ctr": round(clicks_by_bucket.get(k, 0) / max(v, 1), 4)}
              for k, v in sends_by_bucket.items()]

    # Personalised vs non-personalised control group (demo cohort).
    group_of = {u["user_id"]: u.get("cohort_group") for u in await db.users.find(
        {"synthetic": True}, {"_id": 0, "user_id": 1, "cohort_group": 1}).to_list(2000)}
    g_sends: dict[str, int] = {}
    g_clicks: dict[str, int] = {}
    for b in sent_briefs:
        g = group_of.get(b["user_id"])
        if g:
            g_sends[g] = g_sends.get(g, 0) + 1
    for c in unique_clicks:
        g = group_of.get(c["user_id"])
        if g:
            g_clicks[g] = g_clicks.get(g, 0) + 1
    groups = [{"group": g, "sends": n, "ctr": round(g_clicks.get(g, 0) / max(n, 1), 4)} for g, n in g_sends.items()]

    return {"overview": overview, "ab_test": ab, "ctr_by_topic": ctr_by_topic, "tenure": tenure, "groups": groups}


def serialize_briefing_ref(briefing: dict) -> dict:
    return {
        "id": str(briefing["id"]),
        "date": briefing["date"],
        "subject": briefing["subject"],
        "variant": briefing.get("variant"),
        "status": briefing.get("status"),
        "story_count": len(briefing.get("stories") or []),
        "sent_at": briefing["sent_at"].isoformat() if briefing.get("sent_at") else None,
    }


async def briefing_with_articles(briefing: dict) -> dict:
    ids = [s["article_id"] for s in briefing.get("stories", [])]
    docs = await db.articles.find({"id": {"$in": ids}}, {"_id": 0}).to_list(len(ids))
    return serialize_briefing(briefing, {d["id"]: d for d in docs})
