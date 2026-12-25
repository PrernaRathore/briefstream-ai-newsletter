"""Admin operations: pipeline runs, article feed, audits, insights, analytics."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request

from lib import pipeline
from lib.auth import require_role
from lib.db import db
from lib.origin import public_origin
from lib.demo import ensure_demo_cohort
from lib.dates import now_utc
from lib.topics import INDUSTRIES, JOB_ROLES, SENIORITY, TOPIC_GROUPS, TOPIC_SLUGS, TOPICS
from models.schemas import TaskOutcomesOut
from models.schemas import CompaniesOut, CompanyOwnerRow, DigestPreview, OwnerIn, OwnerOption, SourceSuggestion, SourceTrial
from models.schemas import CompanyNewsItem, HubSpotStatusOut, LeaderRow, SourceQuality
from models.schemas import PickItem, PicksOut, SheetsSettingsIn, SheetsStatusOut
from models.schemas import (FeaturedSpotlight, HistoryPoint, SlackAlertsIn, SlackChannel, SlackSettingsIn, SlackStatusOut, SpotlightCard,
    SpotlightFeature, SpotlightOut, WeightEvent, WeightHistoryOut)
from models.schemas import LockUpdate, SegmentVotes, StoryVotes, TopicDrillOut, ArticleOut, AuditOut, FeedbackInsightsOut, GroupWeight, InsightOut, RunCreate, RunOut, SegmentWeights, TopicFeedback, WeightsOut

router = APIRouter()
admin_only = Depends(require_role("admin"))
admin_member = require_role("admin")

STAGE_SETS = {
    "all": pipeline.ALL_STAGES,
    "ingest": ["ingest", "classify", "dedupe", "score"],
    **{s: [s] for s in pipeline.STAGES},
}


@router.get("/meta/taxonomy")
async def taxonomy():
    """Public catalogue for onboarding: 40 topics, industries, roles, seniority."""
    return {"topics": TOPICS, "industries": INDUSTRIES, "job_roles": JOB_ROLES, "seniority": SENIORITY}


@router.get("/admin/overview", dependencies=[admin_only])
async def overview():
    snap = await pipeline.analytics_snapshot()
    runs = await db.pipeline_runs.find({}, {"_id": 0}).sort("started_at", -1).limit(8).to_list(8)
    audit = await db.audits.find_one({}, {"_id": 0}, sort=[("created_at", -1)])
    insight = await db.insights.find_one({}, {"_id": 0}, sort=[("created_at", -1)])
    return {
        **snap,
        "runs": [RunOut(**r).model_dump(mode="json") for r in runs],
        "audit": AuditOut(**audit).model_dump(mode="json") if audit else None,
        "insight": InsightOut(**insight).model_dump(mode="json") if insight else None,
    }


@router.post("/admin/runs", response_model=RunOut, dependencies=[admin_only])
async def start_run(body: RunCreate, request: Request):
    stages = STAGE_SETS.get(body.stage)
    if not stages:
        raise HTTPException(422, f"unknown stage '{body.stage}'")
    return RunOut(**await pipeline.start_run(stages, trigger="admin", base_url=public_origin(request)))


@router.get("/admin/runs/{run_id}", response_model=RunOut, dependencies=[admin_only])
async def get_run(run_id: str):
    doc = await db.pipeline_runs.find_one({"id": run_id}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "run not found")
    return RunOut(**doc)


@router.get("/admin/articles", response_model=list[ArticleOut], dependencies=[admin_only])
async def articles(filter: str = "all", limit: int = 60):
    q: dict = {}
    if filter == "passed":
        q = {"passed": True}
    elif filter == "duplicates":
        q = {"is_canonical": False}
    elif filter == "rejected":
        q = {"passed": False}
    docs = await db.articles.find(q, {"_id": 0}).sort("ingested_at", -1).limit(min(limit, 200)).to_list(200)
    return [ArticleOut(**d) for d in docs]


@router.get("/admin/audits", response_model=list[AuditOut], dependencies=[admin_only])
async def audits():
    return [AuditOut(**d) for d in await db.audits.find({}, {"_id": 0}).sort("created_at", -1).limit(14).to_list(14)]


@router.get("/admin/insights", response_model=list[InsightOut], dependencies=[admin_only])
async def insights():
    return [InsightOut(**d) for d in await db.insights.find({}, {"_id": 0}).sort("created_at", -1).limit(10).to_list(10)]


@router.post("/admin/demo-cohort", dependencies=[admin_only])
async def demo_cohort():
    return await ensure_demo_cohort()


@router.get("/admin/weights", response_model=WeightsOut, dependencies=[admin_only])
async def segment_weights():
    """Auto-tuned topic-group weights per reader segment (written by the weekly review)."""
    stats = await db.segment_stats.find({}, {"_id": 0}).sort("slots", -1).to_list(60)
    weights = await db.segment_weights.find({}, {"_id": 0}).to_list(2000)
    by_seg: dict[str, list[GroupWeight]] = {}
    for w in weights:
        by_seg.setdefault(w["segment"], []).append(GroupWeight(
            topic_group=w["topic_group"], weight=w["weight"], prev_weight=w.get("prev_weight", 1.0),
            ctr=w.get("ctr", 0.0), slots=w.get("slots", 0),
            votes_more=w.get("votes_more", 0), votes_less=w.get("votes_less", 0)))
    segments = [
        SegmentWeights(
            segment=s["segment"], label=s["label"],
            level="seniority" if s["segment"].endswith("|*") else "segment",
            slots=s["slots"], ctr=s["ctr"], projected_ctr=s["projected_ctr"],
            weights=sorted(by_seg.get(s["segment"], []), key=lambda g: -g.weight),
            locked=bool(s.get("locked")), locked_by=s.get("locked_by"), locked_at=s.get("locked_at"),
            reset_by=s.get("reset_by"), reset_at=s.get("reset_at"),
        )
        for s in stats if by_seg.get(s["segment"])
    ]
    updated = max((s.get("updated_at") for s in stats if s.get("updated_at")), default=None)
    return WeightsOut(updated_at=updated, segments=segments)


@router.get("/admin/feedback", response_model=FeedbackInsightsOut, dependencies=[admin_only])
async def feedback_insights(days: int = 30):
    """Real readers' "more / less of this" votes per topic (in-app thumbs + email links)."""
    from datetime import timedelta

    days = days if days in (7, 30, 90) else 30
    match = {"type": "feedback", "created_at": {"$gte": now_utc() - timedelta(days=days)},
             "user_id": {"$not": {"$regex": "^demo_"}}}  # exclude the simulated cohort
    rows = await db.events.aggregate([
        {"$match": match},
        {"$group": {"_id": {"topic": "$topic", "value": "$value"}, "n": {"$sum": 1}}},
    ]).to_list(500)
    per: dict[str, dict[str, int]] = {}
    for r in rows:
        t = r["_id"].get("topic") or "unknown"
        per.setdefault(t, {"more": 0, "less": 0})[r["_id"].get("value") or "more"] += r["n"]
    voters = len(await db.events.distinct("user_id", match))
    by_source = {r["_id"]: r["n"] for r in await db.events.aggregate([
        {"$match": match}, {"$group": {"_id": "$source", "n": {"$sum": 1}}}]).to_list(10)}
    topics = sorted(
        (TopicFeedback(topic=t, topic_label=TOPIC_SLUGS.get(t, t), topic_group=TOPIC_GROUPS.get(t, ""),
                       more=v["more"], less=v["less"], net=v["more"] - v["less"]) for t, v in per.items()),
        key=lambda x: (-(x.more + x.less), -x.net),
    )
    return FeedbackInsightsOut(
        days=days, total_votes=sum(x.more + x.less for x in topics), voters=voters,
        from_email=by_source.get("email", 0),
        from_app=sum(n for src, n in by_source.items() if src != "email"),  # older votes have no source = app
        topics=topics[:15],
    )


async def _segment_or_404(segment: str) -> dict:
    doc = await db.segment_stats.find_one({"segment": segment}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "segment not found")
    return doc


def _who(member: dict) -> str:
    return member.get("email") or member.get("name") or member["user_id"]


@router.patch("/admin/weights/{segment}/lock")
async def lock_segment(segment: str, body: LockUpdate, member: dict = Depends(admin_member)):
    """Freeze (or unfreeze) a segment: weekly tuning skips locked segments, the ranker keeps their weights."""
    await _segment_or_404(segment)
    now = now_utc()
    update = {"locked": body.locked, "locked_by": _who(member) if body.locked else None,
              "locked_at": now if body.locked else None}
    await db.segment_stats.update_one({"segment": segment}, {"$set": update})
    await db.weight_events.insert_one({"segment": segment, "action": "lock" if body.locked else "unlock", "by": _who(member), "at": now})
    return {"segment": segment, "locked": body.locked}


@router.post("/admin/weights/{segment}/reset")
async def reset_segment(segment: str, member: dict = Depends(admin_member)):
    """Put every topic-group weight in this segment back to neutral 1.0 (old value kept as prev_weight)."""
    await _segment_or_404(segment)
    now = now_utc()
    docs = await db.segment_weights.find({"segment": segment}, {"_id": 0, "topic_group": 1, "weight": 1}).to_list(50)
    for d in docs:
        await db.segment_weights.update_one(
            {"segment": segment, "topic_group": d["topic_group"]},
            {"$set": {"prev_weight": d["weight"], "weight": 1.0, "updated_at": now}},
        )
    stats = await db.segment_stats.find_one({"segment": segment}, {"_id": 0, "ctr": 1})
    await db.segment_stats.update_one(
        {"segment": segment},
        {"$set": {"projected_ctr": stats["ctr"], "reset_by": _who(member), "reset_at": now}},  # neutral weights: no projected change
    )
    await db.weight_events.insert_one({"segment": segment, "action": "reset", "by": _who(member), "at": now})
    return {"segment": segment, "reset_groups": len(docs)}


@router.get("/admin/feedback/{topic}", response_model=TopicDrillOut, dependencies=[admin_only])
async def feedback_drilldown(topic: str, days: int = 30):
    """Which stories in one topic got "more / less" votes, and from which reader segments (real readers only)."""
    from datetime import timedelta

    from lib.tuning import segment_keys, segment_label

    days = days if days in (7, 30, 90) else 30
    votes = await db.events.find(
        {"type": "feedback", "topic": topic, "created_at": {"$gte": now_utc() - timedelta(days=days)},
         "user_id": {"$not": {"$regex": "^demo_"}}},
        {"_id": 0, "user_id": 1, "article_id": 1, "value": 1},
    ).to_list(5000)
    if not votes and topic not in TOPIC_SLUGS:
        raise HTTPException(404, "unknown topic")
    aids = list({v["article_id"] for v in votes})
    arts = {a["id"]: a for a in await db.articles.find(
        {"id": {"$in": aids}}, {"_id": 0, "id": 1, "title": 1, "source": 1, "url": 1}).to_list(len(aids) or 1)}
    uids = list({v["user_id"] for v in votes})
    seg_of = {u["user_id"]: segment_keys(u)[0] for u in await db.users.find(
        {"user_id": {"$in": uids}}, {"_id": 0, "user_id": 1, "seniority": 1, "industry": 1}).to_list(len(uids) or 1)}
    per_story: dict[str, dict[str, int]] = {}
    per_seg: dict[str, dict[str, int]] = {}
    for v in votes:
        side = "less" if v.get("value") == "less" else "more"
        per_story.setdefault(v["article_id"], {"more": 0, "less": 0})[side] += 1
        key = seg_of.get(v["user_id"], "unknown|unknown")
        per_seg.setdefault(key, {"more": 0, "less": 0})[side] += 1
    stories = sorted(
        (StoryVotes(article_id=aid, title=arts[aid]["title"], source=arts[aid]["source"], url=arts[aid]["url"], **c)
         for aid, c in per_story.items() if aid in arts),
        key=lambda x: (-(x.more + x.less), x.title),
    )
    segments = sorted(
        (SegmentVotes(segment=k, label=segment_label(k), **c) for k, c in per_seg.items()),
        key=lambda x: (-(x.more + x.less), x.label),
    )
    return TopicDrillOut(topic=topic, topic_label=TOPIC_SLUGS.get(topic, topic), days=days,
                         more=sum(c["more"] for c in per_story.values()), less=sum(c["less"] for c in per_story.values()),
                         stories=stories[:20], segments=segments[:12])


@router.get("/admin/weights/{segment}/history", response_model=WeightHistoryOut, dependencies=[admin_only])
async def weight_history(segment: str):
    """Every tuning run's weights + click rate for one segment, with lock/unlock/reset events."""
    from lib.tuning import segment_label

    await _segment_or_404(segment)
    points = await db.weight_history.find({"segment": segment}, {"_id": 0}).sort("at", 1).to_list(200)
    events = await db.weight_events.find({"segment": segment}, {"_id": 0}).sort("at", 1).to_list(200)
    return WeightHistoryOut(segment=segment, label=segment_label(segment),
                            points=[HistoryPoint(**p) for p in points], events=[WeightEvent(**e) for e in events])


@router.get("/admin/spotlight", response_model=SpotlightOut, dependencies=[admin_only])
async def get_spotlight():
    from lib import spotlight

    feat = await spotlight.active()
    return SpotlightOut(
        candidates=[SpotlightCard(**c) for c in await spotlight.candidates()],
        featured=FeaturedSpotlight(article=SpotlightCard(**feat["article"]), featured_by=feat.get("featured_by"),
                                   featured_at=feat["featured_at"], until=feat["until"]) if feat else None,
    )


@router.post("/admin/spotlight", dependencies=[admin_only])
async def feature_spotlight(body: SpotlightFeature, member: dict = Depends(admin_member)):
    """Feature a story as "Readers' pick of the week" in the next 7 days of morning emails."""
    from lib import spotlight

    a = await db.articles.find_one({"id": body.article_id}, {"_id": 0, "id": 1, "summary": 1})
    if not a or not a.get("summary"):
        raise HTTPException(404, "story not found or not summarised")
    doc = await spotlight.feature(body.article_id, _who(member))
    return {"article_id": doc["article_id"], "until": doc["until"]}


@router.post("/admin/spotlight/clear", dependencies=[admin_only])
async def clear_spotlight(member: dict = Depends(admin_member)):
    from lib import spotlight

    return {"ended": await spotlight.unfeature(_who(member))}


@router.get("/admin/slack", response_model=SlackStatusOut, dependencies=[admin_only])
async def slack_status():
    from lib import slack

    cfg = await slack.settings()
    team, connected = None, False
    if slack.configured():
        try:
            team, connected = (await slack.workspace())["team"], True
        except Exception:
            connected = False
    return SlackStatusOut(connected=connected, team=team, channel_id=cfg.get("channel_id"), channel_name=cfg.get("channel_name"),
                          last_post_at=cfg.get("last_post_at"), last_error=cfg.get("last_error"),
                          alerts_enabled=cfg.get("alerts_enabled") is not False, last_alert_at=cfg.get("last_alert_at"),
                          last_alert=cfg.get("last_alert"),
                          slack_readers=await db.users.count_documents({"slack_dm.enabled": True, "synthetic": {"$ne": True}}))


@router.get("/admin/slack/channels", response_model=list[SlackChannel], dependencies=[admin_only])
async def slack_channels():
    from lib import slack

    try:
        return [SlackChannel(**c) for c in await slack.channels()]
    except slack.SlackError as exc:
        raise HTTPException(503, f"Slack unavailable: {exc}")


@router.put("/admin/slack", response_model=SlackStatusOut, dependencies=[admin_only])
async def set_slack_channel(body: SlackSettingsIn, member: dict = Depends(admin_member)):
    from lib import slack

    if not slack.configured():
        raise HTTPException(409, "Slack is not connected")
    await db.app_settings.update_one(
        {"key": "slack"},
        {"$set": {"channel_id": body.channel_id, "channel_name": body.channel_name, "updated_by": _who(member), "updated_at": now_utc()}},
        upsert=True,
    )
    return await slack_status()


@router.post("/admin/slack/test", dependencies=[admin_only])
async def slack_post_latest(request: Request):
    """Post the latest weekly review to the chosen channel right now."""
    from lib import slack

    insight = await db.insights.find_one({}, {"_id": 0}, sort=[("created_at", -1)])
    if not insight:
        raise HTTPException(404, "no weekly review yet")
    res = await slack.post_digest(insight, public_origin(request))
    if not res.get("posted"):
        raise HTTPException(502, res.get("reason", "post failed"))
    return res


@router.put("/admin/slack/alerts", response_model=SlackStatusOut, dependencies=[admin_only])
async def set_slack_alerts(body: SlackAlertsIn, member: dict = Depends(admin_member)):
    """Turn pipeline-failure and audit-flag alerts on or off (they post to the digest channel)."""
    await db.app_settings.update_one({"key": "slack"}, {"$set": {"alerts_enabled": body.enabled, "updated_by": _who(member),
                                                                 "updated_at": now_utc()}}, upsert=True)
    return await slack_status()


@router.post("/admin/slack/alert-test", dependencies=[admin_only])
async def slack_alert_test(request: Request, member: dict = Depends(admin_member)):
    """Post a sample alert so the team knows what a real one looks like."""
    from lib import slack

    cfg = await slack.settings()
    if not slack.configured() or not cfg.get("channel_id"):
        raise HTTPException(409, "choose a Slack channel first")
    if cfg.get("alerts_enabled") is False:
        raise HTTPException(409, "alerts are turned off")
    res = await slack.post_alert("Test alert from BriefStream", [
        f"Sent by {_who(member)} from the ops console",
        "Real alerts post here when a pipeline run fails, briefings fail to send, or the daily AI audit flags issues",
    ], public_origin(request))
    if not res.get("posted"):
        raise HTTPException(502, res.get("reason", "post failed"))
    return {"posted": True, "channel": cfg.get("channel_name")}


# ------------------------------------------------------------------ Google Sheets analytics export

@router.get("/admin/sheets", response_model=SheetsStatusOut, dependencies=[admin_only])
async def sheets_status():
    from lib import sheets

    cfg = await sheets.settings()
    done = len(cfg.get("exported_ids") or [])
    total = await db.insights.count_documents({})
    return SheetsStatusOut(connected=sheets.configured() and await sheets.check(), spreadsheet_id=cfg.get("spreadsheet_id"),
                           url=cfg.get("url"), auto_export=bool(cfg.get("auto_export")), exported_count=done,
                           pending_count=max(total - done, 0) if cfg.get("spreadsheet_id") else total,
                           last_export_at=cfg.get("last_export_at"), last_week=cfg.get("last_week"), last_error=cfg.get("last_error"),
                           last_monthly_at=cfg.get("last_monthly_at"),
                           team_sources=await db.custom_sources.find({"active": True}, {"_id": 0, "name": 1, "url": 1, "checked_at": 1}).to_list(50),
                           auto_trials=cfg.get("auto_trials") is not False,
                           paused_sources=await db.custom_sources.find({"active": False, "paused_at": {"$ne": None}},
                                                                       {"_id": 0, "name": 1, "url": 1, "paused_at": 1, "pause_score": 1}).to_list(50))


@router.post("/admin/sheets/create", response_model=SheetsStatusOut, dependencies=[admin_only])
async def sheets_create(member: dict = Depends(admin_member)):
    """Create the analytics sheet in the connected Google account and fill it with every past review."""
    from lib import sheets

    if not sheets.configured():
        raise HTTPException(409, "Google Sheets is not connected")
    if (await sheets.settings()).get("spreadsheet_id"):
        raise HTTPException(409, "the analytics sheet already exists")
    try:
        await sheets.create_sheet(_who(member))
        await sheets.sync()
    except sheets.SheetsError as exc:
        raise HTTPException(502, f"Google Sheets: {exc}")
    return await sheets_status()


@router.post("/admin/sheets/sync", dependencies=[admin_only])
async def sheets_sync():
    """Append any weekly reviews not yet in the sheet."""
    from lib import sheets

    try:
        return await sheets.sync()
    except sheets.SheetsError as exc:
        raise HTTPException(409 if "first" in str(exc) else 502, f"Google Sheets: {exc}")


@router.post("/admin/sheets/monthly", dependencies=[admin_only])
async def sheets_monthly():
    """Write the four-week AI segment summary to the Monthly summary tab now."""
    from lib import sheets

    try:
        return await sheets.write_monthly_summary()
    except sheets.SheetsError as exc:
        raise HTTPException(409 if "first" in str(exc) or "no weekly" in str(exc) else 502, f"Google Sheets: {exc}")


@router.post("/admin/sheets/sources", response_model=SheetsStatusOut, dependencies=[admin_only])
async def sheets_sources():
    """Check the Source ideas tab now (new rows get a status written back); the next ingest fetches them."""
    from lib import sheets

    if not (await sheets.settings()).get("spreadsheet_id"):
        raise HTTPException(409, "create the analytics sheet first")
    await sheets.sync_source_ideas()
    return await sheets_status()


@router.put("/admin/sheets", response_model=SheetsStatusOut, dependencies=[admin_only])
async def sheets_settings(body: SheetsSettingsIn):
    from lib import sheets

    if not (await sheets.settings()).get("spreadsheet_id"):
        raise HTTPException(409, "create the analytics sheet first")
    await db.app_settings.update_one({"key": "sheets"}, {"$set": {"auto_export": body.auto_export}})
    return await sheets_status()


# ------------------------------------------------------------------ Slack story picks

def _shout(cfg: dict) -> dict:
    last = cfg.get("last_shoutout") or {}
    return {"last_shoutout_at": cfg.get("last_shoutout_at"), "last_shoutout_label": last.get("label"),
            "last_shoutout_name": last.get("name")}


async def _picks_out() -> PicksOut:
    from lib import slack

    cfg = await slack.settings()
    p = await db.slack_picks.find_one({}, {"_id": 0}, sort=[("posted_at", -1)])
    if not p:
        return PicksOut(enabled=cfg.get("picks_enabled") is not False, **_shout(cfg))
    votes = p.get("votes") or {}
    return PicksOut(enabled=cfg.get("picks_enabled") is not False, date=p["date"], channel_name=p.get("channel_name"),
                    posted_at=p["posted_at"], checked_at=p.get("checked_at"),
                    items=[PickItem(**i, votes=votes.get(i["article_id"], 0)) for i in p["items"]],
                    **_shout(cfg))


@router.get("/admin/slack/picks", response_model=PicksOut, dependencies=[admin_only])
async def slack_picks():
    return await _picks_out()


@router.put("/admin/slack/picks", response_model=PicksOut, dependencies=[admin_only])
async def set_slack_picks(body: SlackAlertsIn):
    await db.app_settings.update_one({"key": "slack"}, {"$set": {"picks_enabled": body.enabled}}, upsert=True)
    return await _picks_out()


@router.post("/admin/slack/picks", response_model=PicksOut, dependencies=[admin_only])
async def post_slack_picks(request: Request):
    """Post today's story picks now (even if already posted today)."""
    from lib import slack

    try:
        res = await slack.post_picks(public_origin(request), force=True)
    except slack.SlackError as exc:
        raise HTTPException(502, f"Slack: {exc}")
    if not res.get("posted"):
        raise HTTPException(409, res.get("reason", "not posted"))
    return await _picks_out()


@router.post("/admin/slack/picks/collect", response_model=PicksOut, dependencies=[admin_only])
async def collect_slack_picks():
    """Re-read the team's reactions and refresh story boosts now."""
    from lib import slack

    try:
        await slack.collect_boosts()
    except slack.SlackError as exc:
        raise HTTPException(502, f"Slack: {exc}")
    return await _picks_out()


# ------------------------------------------------------------------ HubSpot CRM profiles

_MISSING = {"synthetic": {"$ne": True}, "$or": [{f: {"$in": [None, ""]}} for f in ("industry", "job_role", "seniority")]}


@router.get("/admin/hubspot", response_model=HubSpotStatusOut, dependencies=[admin_only])
async def hubspot_status():
    from lib import hubspot

    connected, acct = False, {}
    if hubspot.configured():
        try:
            acct = await hubspot.account()
            connected = True
        except Exception:
            connected = False
    cfg = await db.app_settings.find_one({"key": "hubspot"}, {"_id": 0}) or {}
    slack_cfg = await db.app_settings.find_one({"key": "slack"}, {"_id": 0, "company_alerts_enabled": 1, "rising_alerts_enabled": 1,
                                                                  "last_rising_alert_at": 1}) or {}
    def _list_url(key: str) -> str | None:
        return (f"https://{acct['ui_domain']}/contacts/{acct['portal_id']}/objectLists/{cfg[key]}"
                if cfg.get(key) and acct.get("ui_domain") else None)
    list_url = _list_url("engaged_list_id")
    dig = cfg.get("last_digest") or {}
    last = cfg.get("last_enrich") or {}
    eng = cfg.get("last_engagement") or {}
    return HubSpotStatusOut(connected=connected, readers_missing=await db.users.count_documents(_MISSING),
                            engagement_enabled=cfg.get("engagement_enabled") is not False,
                            last_engagement_at=cfg.get("last_engagement_at"), last_engagement_matched=eng.get("matched", 0),
                            last_engagement_logged=eng.get("logged", 0), last_engagement_error=eng.get("error"),
                            companies_watched=cfg.get("companies_watched", 0), last_scan_at=cfg.get("last_scan_at"),
                            last_scan_flagged=cfg.get("last_scan_flagged", 0),
                            company_alerts_enabled=slack_cfg.get("company_alerts_enabled") is not False,
                            engaged_list_url=list_url, engaged_list_at=cfg.get("engaged_list_at"),
                            engaged_top=cfg.get("engaged_top") or [],
                            rising=cfg.get("rising") or [], rising_list_url=_list_url("rising_list_id"),
                            digest_enabled=cfg.get("digest_enabled") is not False, last_digest_at=cfg.get("last_digest_at"),
                            last_digest_owners=dig.get("owners", 0), last_digest_with_news=dig.get("owners_with_news", 0),
                            last_digest_sent=dig.get("sent", 0),
                            rising_alerts_enabled=slack_cfg.get("rising_alerts_enabled") is not False,
                            last_rising_alert_at=slack_cfg.get("last_rising_alert_at"),
                            tasks_enabled=cfg.get("tasks_enabled") is not False, last_tasks_at=cfg.get("last_tasks_at"),
                            last_tasks_created=cfg.get("last_tasks_created", 0),
                            readers_enriched=await db.users.count_documents({"crm_enriched_at": {"$ne": None}, "synthetic": {"$ne": True}}),
                            last_enrich_at=cfg.get("last_enrich_at"), last_checked=last.get("checked", 0),
                            last_matched=last.get("matched", 0), last_filled=last.get("filled", 0))


@router.post("/admin/hubspot/enrich", response_model=HubSpotStatusOut, dependencies=[admin_only])
async def hubspot_enrich():
    """Fill missing industry / role / seniority for existing readers from their HubSpot contact (empty fields only)."""
    from lib import hubspot

    if not hubspot.configured():
        raise HTTPException(409, "HubSpot is not connected")
    try:
        await hubspot.enrich_missing()
    except hubspot.HubSpotError as exc:
        raise HTTPException(502, str(exc))
    return await hubspot_status()



@router.get("/admin/hubspot/company-news", response_model=list[CompanyNewsItem], dependencies=[admin_only])
async def hubspot_company_news():
    """Recent stories that mention a HubSpot company, with how many readers work there (they get a boost)."""
    arts = await db.articles.find({"crm_companies.0": {"$exists": True}}, {"_id": 0, "id": 1, "title": 1, "source": 1, "url": 1,
                                  "published_at": 1, "crm_companies": 1, "crm_risk": 1}).sort("published_at", -1).to_list(15)
    out = []
    for a in arts:
        ids = [c["id"] for c in a["crm_companies"]]
        readers = await db.users.count_documents({"crm_profile.company_id": {"$in": ids}, "synthetic": {"$ne": True}})
        r = a.get("crm_risk") or {}
        out.append(CompanyNewsItem(article_id=a["id"], title=a["title"], source=a.get("source", ""), url=a.get("url"),
                                   published_at=a.get("published_at"), companies=a["crm_companies"], readers_at_company=readers,
                                   risk_level=r.get("level"), risk_kind=r.get("kind"), risk_reason=r.get("reason"),
                                   at_risk=bool(r.get("at_risk")),
                                   risk_deals=[f"{d['deal']} ({d['stage']})" for d in r.get("deals", [])]))
    return out


@router.post("/admin/hubspot/scan", response_model=HubSpotStatusOut, dependencies=[admin_only])
async def hubspot_scan():
    from lib import hubspot

    if not hubspot.configured():
        raise HTTPException(409, "HubSpot is not connected")
    try:
        await hubspot.companies(force=True)
    except hubspot.HubSpotError as exc:
        raise HTTPException(502, str(exc))
    await hubspot.tag_company_news()
    return await hubspot_status()


@router.post("/admin/hubspot/engagement", response_model=HubSpotStatusOut, dependencies=[admin_only])
async def hubspot_engagement_now():
    """Log this week's engagement note on every matched reader's HubSpot contact (skips readers already logged this week)."""
    from lib import hubspot

    if not hubspot.configured():
        raise HTTPException(409, "HubSpot is not connected")
    res = await hubspot.log_engagement()
    if res.get("error") and not res.get("logged"):
        raise HTTPException(502, res["error"])
    return await hubspot_status()


@router.put("/admin/hubspot/engagement", response_model=HubSpotStatusOut, dependencies=[admin_only])
async def hubspot_engagement_toggle(body: SlackAlertsIn):
    await db.app_settings.update_one({"key": "hubspot"}, {"$set": {"engagement_enabled": body.enabled}}, upsert=True)
    return await hubspot_status()


@router.get("/admin/sheets/source-quality", response_model=list[SourceQuality], dependencies=[admin_only])
async def sheets_source_quality():
    from lib import sheets

    return [SourceQuality(**x) for x in await sheets.source_quality()]


@router.get("/admin/slack/leaderboard", response_model=list[LeaderRow], dependencies=[admin_only])
async def slack_leaderboard(days: int = 7):
    from lib import slack

    if not slack.configured():
        return []
    return [LeaderRow(**r) for r in await slack.leaderboard(max(1, min(days, 28)))]



@router.post("/admin/hubspot/engaged-list", response_model=HubSpotStatusOut, dependencies=[admin_only])
async def hubspot_engaged_list():
    """Re-rank matched readers and sync the HubSpot "Most engaged readers" list now."""
    from lib import hubspot

    if not hubspot.configured():
        raise HTTPException(409, "HubSpot is not connected")
    try:
        await hubspot.refresh_engaged_list()
    except hubspot.HubSpotError as exc:
        raise HTTPException(502, str(exc))
    return await hubspot_status()


@router.put("/admin/hubspot/company-alerts", response_model=HubSpotStatusOut, dependencies=[admin_only])
async def hubspot_company_alerts(body: SlackAlertsIn):
    await db.app_settings.update_one({"key": "slack"}, {"$set": {"company_alerts_enabled": body.enabled}}, upsert=True)
    return await hubspot_status()


@router.post("/admin/slack/shoutout", response_model=PicksOut, dependencies=[admin_only])
async def slack_shoutout(request: Request):
    """Post a top-picker shout-out now (month to date, or the last 30 days early in a month)."""
    from lib import slack

    try:
        res = await slack.post_month_shoutout(public_origin(request), force=True)
    except slack.SlackError as exc:
        raise HTTPException(502, f"Slack: {exc}")
    if not res.get("posted"):
        raise HTTPException(409, res.get("reason", "not posted"))
    return await _picks_out()



@router.post("/admin/hubspot/digest", response_model=HubSpotStatusOut, dependencies=[admin_only])
async def hubspot_digest_now():
    """Email each HubSpot company owner this week's stories about their companies now."""
    from lib import hubspot

    if not hubspot.configured():
        raise HTTPException(409, "HubSpot is not connected")
    try:
        await hubspot.tag_company_news()
        await hubspot.account_digest(force=True)
    except hubspot.HubSpotError as exc:
        raise HTTPException(502, str(exc))
    return await hubspot_status()


@router.put("/admin/hubspot/digest", response_model=HubSpotStatusOut, dependencies=[admin_only])
async def hubspot_digest_toggle(body: SlackAlertsIn):
    await db.app_settings.update_one({"key": "hubspot"}, {"$set": {"digest_enabled": body.enabled}}, upsert=True)
    return await hubspot_status()


@router.get("/admin/sheets/suggestions", response_model=list[SourceSuggestion], dependencies=[admin_only])
async def source_suggestions():
    return [SourceSuggestion(**d) for d in await db.source_suggestions.find({}, {"_id": 0}).sort("created_at", -1).to_list(30)]


@router.post("/admin/sheets/suggestions", dependencies=[admin_only])
async def make_source_suggestions():
    """AI suggests feeds like the best-scoring sources; only feeds that parse are kept (also written to the sheet)."""
    from lib import sheets

    try:
        return await sheets.suggest_sources()
    except sheets.SheetsError as exc:
        raise HTTPException(409, str(exc))


@router.post("/admin/sheets/suggestions/{sug_id}/add", response_model=SourceSuggestion, dependencies=[admin_only])
async def add_source_suggestion(sug_id: str, trial: bool = False):
    from lib import sheets

    try:
        return SourceSuggestion(**await sheets.add_suggestion(sug_id, trial))
    except sheets.SheetsError as exc:
        raise HTTPException(404 if "not found" in str(exc) else 409, str(exc))



@router.get("/admin/sheets/trials", response_model=list[SourceTrial], dependencies=[admin_only])
async def source_trials():
    from lib import sheets

    return [SourceTrial(**t) for t in await sheets.trials()]


@router.post("/admin/sheets/trials/{sug_id}/{decision}", dependencies=[admin_only])
async def decide_source_trial(sug_id: str, decision: Literal["keep", "drop"]):
    from lib import sheets

    try:
        return await sheets.decide_trial(sug_id, decision == "keep")
    except sheets.SheetsError as exc:
        raise HTTPException(404 if "not found" in str(exc) else 502, str(exc))


@router.get("/admin/hubspot/companies", response_model=CompaniesOut, dependencies=[admin_only])
async def hubspot_companies():
    from lib import hubspot

    if not hubspot.configured():
        raise HTTPException(409, "HubSpot is not connected")
    try:
        cos, who = await hubspot.companies(force=True), await hubspot.owners()
    except hubspot.HubSpotError as exc:
        raise HTTPException(502, str(exc))
    sug = hubspot.suggest_owners(cos, who)
    return CompaniesOut(
        companies=[CompanyOwnerRow(id=c["id"], name=c["name"], owner_id=str(c["owner_id"]) if c.get("owner_id") else None,
                                   owner_name=(who.get(str(c.get("owner_id"))) or {}).get("name"), target=bool(c.get("target")),
                                   suggested_owner_id=(sug.get(c["id"]) or {}).get("owner_id"),
                                   suggested_owner_name=(sug.get(c["id"]) or {}).get("owner_name"),
                                   suggested_reason=(sug.get(c["id"]) or {}).get("reason"))
                   for c in sorted(cos, key=lambda c: (bool(c.get("owner_id")), c["name"].lower()))],
        owners=[OwnerOption(id=k, **v) for k, v in who.items()])


@router.put("/admin/hubspot/companies/{company_id}/owner", response_model=CompaniesOut, dependencies=[admin_only])
async def hubspot_set_owner(company_id: str, body: OwnerIn):
    """Set a company's owner in HubSpot so that owner starts getting the Monday account digest."""
    from lib import hubspot

    if body.owner_id not in await hubspot.owners():
        raise HTTPException(422, "unknown HubSpot owner")
    try:
        await hubspot.set_company_owner(company_id, body.owner_id)
    except hubspot.HubSpotError as exc:
        raise HTTPException(502, str(exc))
    return await hubspot_companies()


@router.get("/admin/hubspot/digest-preview", response_model=list[DigestPreview], dependencies=[admin_only])
async def hubspot_digest_preview():
    """What each owner would get if the digest went out now (next Monday's uses the 7 days before it)."""
    from lib import hubspot

    if not hubspot.configured():
        raise HTTPException(409, "HubSpot is not connected")
    await hubspot.tag_company_news()
    payloads, _ = await hubspot._digest_payloads()
    return [DigestPreview(owner_name=p["name"], email=p["email"], subject=p["subject"], html=p["html"], highlights=p["highlights"],
                          stories=sum(len(v) for v in p["by_company"].values()), companies=list(p["by_company"]))
            for p in payloads]


@router.put("/admin/hubspot/rising-alerts", response_model=HubSpotStatusOut, dependencies=[admin_only])
async def hubspot_rising_toggle(body: SlackAlertsIn):
    await db.app_settings.update_one({"key": "slack"}, {"$set": {"rising_alerts_enabled": body.enabled}}, upsert=True)
    return await hubspot_status()


@router.post("/admin/hubspot/rising-alert", response_model=HubSpotStatusOut, dependencies=[admin_only])
async def hubspot_rising_now():
    from lib import hubspot, slack

    try:
        res = await hubspot.rising_alert(force=True)
    except (hubspot.HubSpotError, slack.SlackError) as exc:
        raise HTTPException(502, str(exc))
    if not res.get("posted"):
        raise HTTPException(409, res.get("reason", "not posted"))
    return await hubspot_status()



@router.put("/admin/hubspot/tasks", response_model=HubSpotStatusOut, dependencies=[admin_only])
async def hubspot_tasks_toggle(body: SlackAlertsIn):
    await db.app_settings.update_one({"key": "hubspot"}, {"$set": {"tasks_enabled": body.enabled}}, upsert=True)
    return await hubspot_status()


@router.put("/admin/sheets/auto-trials", response_model=SheetsStatusOut, dependencies=[admin_only])
async def sheets_auto_trials(body: SlackAlertsIn):
    await db.app_settings.update_one({"key": "sheets"}, {"$set": {"auto_trials": body.enabled}}, upsert=True)
    return await sheets_status()



@router.get("/admin/hubspot/task-outcomes", response_model=TaskOutcomesOut, dependencies=[admin_only])
async def hubspot_task_outcomes():
    from lib import hubspot

    if not hubspot.configured():
        raise HTTPException(409, "HubSpot is not connected")
    try:
        return TaskOutcomesOut(**await hubspot.task_outcomes())
    except hubspot.HubSpotError as exc:
        raise HTTPException(502, str(exc))
