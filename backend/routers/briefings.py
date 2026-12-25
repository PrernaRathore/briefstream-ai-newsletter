"""Reader briefings: today, archive, single view, feedback; plus the public
click/open tracking redirects used by the emails."""

import uuid

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse, Response

from lib import pipeline
from lib.auth import current_member
from lib.dates import now_utc
from lib.db import db
from lib.personalize import generate_today_briefing
from models.schemas import FeedbackIn

router = APIRouter()

_GIF = b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x01\x00\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;"


@router.get("/briefings/today")
async def today(member: dict = Depends(current_member)):
    if not member.get("onboarding_complete"):
        return {"briefing": None, "reason": "onboarding_required"}
    date_iso = now_utc().strftime("%Y-%m-%d")
    existing = await db.briefings.find_one({"user_id": member["user_id"], "date": date_iso}, {"_id": 0})
    if existing:
        return {"briefing": await pipeline.briefing_with_articles(existing), "reason": None}
    doc = await generate_today_briefing(member)
    if not doc:
        return {"briefing": None, "reason": "warming_up"}
    return {"briefing": await pipeline.briefing_with_articles(doc), "reason": None}


@router.get("/briefings")
async def archive(member: dict = Depends(current_member)):
    docs = await db.briefings.find(
        {"user_id": member["user_id"]}, {"_id": 0}
    ).sort("date", -1).limit(30).to_list(30)
    return [pipeline.serialize_briefing_ref(d) for d in docs]


@router.get("/briefings/{briefing_id}")
async def get_briefing(briefing_id: str, member: dict = Depends(current_member)):
    scope = {} if member["role"] == "admin" else {"user_id": member["user_id"]}
    doc = await db.briefings.find_one({"id": briefing_id, **scope}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "briefing not found")
    return await pipeline.briefing_with_articles(doc)


@router.post("/briefings/{briefing_id}/feedback")
async def feedback(briefing_id: str, body: FeedbackIn, member: dict = Depends(current_member)):
    brief = await db.briefings.find_one({"id": briefing_id, "user_id": member["user_id"]}, {"_id": 0})
    if not brief:
        raise HTTPException(404, "briefing not found")
    article = await db.articles.find_one({"id": body.article_id}, {"_id": 0, "topic": 1})
    await db.events.insert_one({
        "id": str(uuid.uuid4()),
        "user_id": member["user_id"],
        "briefing_id": briefing_id,
        "article_id": body.article_id,
        "topic": (article or {}).get("topic"),
        "type": "feedback",
        "value": body.value,
        "created_at": now_utc(),
    })
    return {"status": "recorded"}


# ---------------------------------------------------------------- tracking (public)

async def _record_open(briefing_id: str) -> None:
    brief = await db.briefings.find_one({"id": briefing_id}, {"_id": 0, "user_id": 1})
    if not brief:
        return
    already = await db.events.find_one({"briefing_id": briefing_id, "type": "open"}, {"_id": 1})
    if already:
        return
    await db.events.insert_one({
        "id": str(uuid.uuid4()),
        "user_id": brief["user_id"],
        "briefing_id": briefing_id,
        "article_id": None,
        "topic": None,
        "type": "open",
        "created_at": now_utc(),
    })


@router.get("/track/open/{briefing_id}.gif")
async def track_open(briefing_id: str):
    try:
        await _record_open(briefing_id)
    except Exception:
        pass  # tracking must never break delivery of the pixel
    return Response(content=_GIF, media_type="image/gif", headers={"Cache-Control": "no-store"})


@router.get("/track/click/{briefing_id}/{article_id}")
async def track_click(briefing_id: str, article_id: str):
    brief = await db.briefings.find_one({"id": briefing_id}, {"_id": 0, "user_id": 1, "date": 1})
    article = await db.articles.find_one({"id": article_id}, {"_id": 0, "url": 1, "topic": 1})
    if not brief or not article:
        raise HTTPException(404, "not found")
    await db.events.insert_one({
        "id": str(uuid.uuid4()),
        "user_id": brief["user_id"],
        "briefing_id": briefing_id,
        "article_id": article_id,
        "topic": article.get("topic"),
        "type": "click",
        "created_at": now_utc(),
    })
    return RedirectResponse(article["url"], status_code=302)
