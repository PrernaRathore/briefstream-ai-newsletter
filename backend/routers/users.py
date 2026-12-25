"""Profile (/me), engagement stats, and the admin Users page."""

from fastapi import APIRouter, Depends, HTTPException, Request
from pymongo import ReturnDocument

from lib.auth import ENV, IN_ENV, current_member, effective_role, require_role
from lib.dates import now_utc
from lib.db import db
from lib.origin import public_origin
from lib.topics import INDUSTRIES, JOB_ROLES, SENIORITY, TOPIC_SLUGS
from lib.tuning import leaning_for
from models.schemas import CrmSuggestionOut, LeaningOut, ReaderSlackIn, ReaderSlackOut, MeStatsOut, ProfileOut, ProfileUpdate, RoleUpdate, TopicStat, UserAdminOut

router = APIRouter()

VALID_INDUSTRIES = {i["slug"] for i in INDUSTRIES}
VALID_JOB_ROLES = {r["slug"] for r in JOB_ROLES}
VALID_SENIORITY = {s["slug"] for s in SENIORITY}


def _profile_dict(member: dict) -> dict:
    return {k: member.get(k) for k in ProfileOut.model_fields}


@router.get("/me", response_model=ProfileOut)
async def get_me(member: dict = Depends(current_member)):
    return ProfileOut(**_profile_dict(member))


@router.patch("/me", response_model=ProfileOut)
async def update_me(body: ProfileUpdate, member: dict = Depends(current_member)):
    updates: dict = {}
    if body.name is not None:
        updates["name"] = body.name.strip()[:80]
    if body.industry is not None:
        if body.industry not in VALID_INDUSTRIES:
            raise HTTPException(422, "unknown industry")
        updates["industry"] = body.industry
    if body.job_role is not None:
        if body.job_role not in VALID_JOB_ROLES:
            raise HTTPException(422, "unknown job role")
        updates["job_role"] = body.job_role
    if body.seniority is not None:
        if body.seniority not in VALID_SENIORITY:
            raise HTTPException(422, "unknown seniority")
        updates["seniority"] = body.seniority
    if body.topics is not None:
        topics = [t for t in body.topics if t in TOPIC_SLUGS]
        if len(topics) < 3:
            raise HTTPException(422, "pick at least 3 topics")
        updates["topics"] = topics[:20]
    if body.keywords is not None:
        updates["keywords"] = [k.strip().lower()[:40] for k in body.keywords if k.strip()][:20]
    if body.onboarding_complete is not None:
        updates["onboarding_complete"] = body.onboarding_complete
    if not updates:
        raise HTTPException(422, "nothing to update")
    fresh = await db.users.find_one_and_update(
        {"user_id": member["user_id"]}, {"$set": updates},
        projection={"_id": 0}, return_document=ReturnDocument.AFTER,
    )
    return ProfileOut(**_profile_dict(fresh))


@router.get("/me/stats", response_model=MeStatsOut)
async def my_stats(member: dict = Depends(current_member)):
    uid = member["user_id"]
    briefings = await db.briefings.count_documents({"user_id": uid})
    opens = await db.events.count_documents({"user_id": uid, "type": "open"})
    clicks = await db.events.count_documents({"user_id": uid, "type": "click"})
    rows = await db.events.aggregate([
        {"$match": {"user_id": uid, "type": "click"}},
        {"$group": {"_id": "$topic", "clicks": {"$sum": 1}}},
        {"$sort": {"clicks": -1}},
        {"$limit": 5},
    ]).to_list(5)
    return MeStatsOut(
        briefings_received=briefings,
        opens=opens,
        clicks=clicks,
        open_rate=round(opens / max(briefings, 1), 4),
        ctr=round(clicks / max(briefings, 1), 4),
        top_topics=[TopicStat(topic=(r["_id"] or "unknown"), clicks=r["clicks"]) for r in rows],
    )


@router.get("/me/leaning", response_model=LeaningOut)
async def my_leaning(member: dict = Depends(current_member)):
    """Which topic groups this reader's tuned segment weights currently favour or damp."""
    return LeaningOut(**await leaning_for(member))


@router.get("/me/crm-suggestion", response_model=CrmSuggestionOut)
async def my_crm_suggestion(member: dict = Depends(current_member)):
    """Industry / role / seniority (and starter topics) from the reader's HubSpot contact, to pre-fill onboarding."""
    from lib import hubspot

    if not hubspot.configured():
        return CrmSuggestionOut(available=False)
    try:
        s = await hubspot.suggestion_for(member)
    except hubspot.HubSpotError:
        return CrmSuggestionOut(available=False)
    return CrmSuggestionOut(available=True, **{k: s.get(k) for k in ("company", "jobtitle", "industry", "job_role", "seniority")},
                            found=bool(s.get("found")), topics=s.get("topics") or [])


async def _reader_slack(member: dict) -> ReaderSlackOut:
    from lib import slack

    sd = member.get("slack_dm") or {}
    team, available = None, False
    if slack.configured():
        try:
            team, available = (await slack.workspace())["team"], True
        except Exception:
            available = False
    return ReaderSlackOut(available=available, team=team, enabled=bool(sd.get("enabled")),
                          last_sent_at=sd.get("last_sent_at"), last_error=sd.get("last_error"))


@router.get("/me/slack", response_model=ReaderSlackOut)
async def my_slack(member: dict = Depends(current_member)):
    return await _reader_slack(member)


@router.put("/me/slack", response_model=ReaderSlackOut)
async def set_my_slack(body: ReaderSlackIn, member: dict = Depends(current_member)):
    """Opt in/out of getting the 6:30 briefing as a Slack DM. Opting in matches the sign-in email to a Slack member."""
    from lib import slack

    if body.enabled:
        if not slack.configured():
            raise HTTPException(409, "Slack delivery isn't available yet")
        if not member.get("email"):
            raise HTTPException(422, "your account has no email to match in Slack")
        try:
            uid = await slack.lookup_user(member["email"])
        except slack.SlackError as exc:
            if str(exc) == "users_not_found":
                raise HTTPException(404, f"No Slack member uses {member['email']} in this workspace")
            raise HTTPException(503, f"Slack unavailable: {exc}")
        sd = {"enabled": True, "slack_user_id": uid, "enabled_at": now_utc(), "last_error": None}
    else:
        sd = {**(member.get("slack_dm") or {}), "enabled": False}
    fresh = await db.users.find_one_and_update({"user_id": member["user_id"]}, {"$set": {"slack_dm": sd}},
                                               projection={"_id": 0}, return_document=ReturnDocument.AFTER)
    return await _reader_slack(fresh)


@router.post("/me/slack/send")
async def send_me_slack(request: Request, member: dict = Depends(current_member)):
    """DM the reader their latest briefing right now."""
    from lib.pipeline import leaning_line, slack_deliver, stories_for

    if not (member.get("slack_dm") or {}).get("enabled"):
        raise HTTPException(409, "turn on Slack delivery first")
    brief = await db.briefings.find_one({"user_id": member["user_id"]}, {"_id": 0}, sort=[("date", -1)])
    if not brief:
        raise HTTPException(404, "no briefing yet")
    ok = await slack_deliver(member, brief, await stories_for(brief), await leaning_line(member), public_origin(request))
    if not ok:
        fresh = await db.users.find_one({"user_id": member["user_id"]}, {"_id": 0, "slack_dm": 1})
        raise HTTPException(502, f"Slack DM failed: {((fresh or {}).get('slack_dm') or {}).get('last_error')}")
    return {"sent": True, "date": brief["date"]}


@router.get("/users", response_model=list[UserAdminOut])
async def list_users(_: dict = Depends(require_role("admin"))):
    docs = await db.users.find(IN_ENV, {"_id": 0}).sort("created_at", -1).to_list(300)
    return [UserAdminOut(role=effective_role(d.get("role")), **{k: d.get(k) for k in UserAdminOut.model_fields if k != "role"}) for d in docs]


@router.patch("/users/{user_id}/role", response_model=UserAdminOut)
async def set_user_role(user_id: str, body: RoleUpdate, _: dict = Depends(require_role("admin"))):
    target = await db.users.find_one({"user_id": user_id, **IN_ENV}, {"_id": 0})
    if not target:
        raise HTTPException(404, "user not found")
    if target.get("role") == "admin" and body.role != "admin":
        admins = await db.users.count_documents({"role": "admin", **IN_ENV, "synthetic": {"$ne": True}})
        if admins <= 1:
            raise HTTPException(409, "each environment keeps at least one admin")
    fresh = await db.users.find_one_and_update(
        {"user_id": user_id}, {"$set": {"role": body.role}},
        projection={"_id": 0}, return_document=ReturnDocument.AFTER,
    )
    return UserAdminOut(role=effective_role(fresh.get("role")), **{k: fresh.get(k) for k in UserAdminOut.model_fields if k != "role"})
