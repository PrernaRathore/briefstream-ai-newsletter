"""Reader briefings: today, archive, single view, feedback; plus the public
click/open tracking redirects used by the emails."""

import uuid

from html import escape
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from lib import pipeline
from lib.auth import current_member
from lib.dates import now_utc
from lib.db import db
from lib.origin import public_origin
from lib.topics import TOPIC_SLUGS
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
    if not await record_feedback(brief, body.article_id, body.value, source="app"):
        raise HTTPException(404, "story not in this briefing")
    return {"status": "recorded"}


async def record_feedback(brief: dict, article_id: str, value: str, source: str) -> dict | None:
    """One vote per reader per story: a later vote replaces the earlier one. Returns the article."""
    if article_id not in {s.get("article_id") for s in brief.get("stories", [])}:
        return None
    article = await db.articles.find_one({"id": article_id}, {"_id": 0, "topic": 1, "title": 1})
    if not article:
        return None
    await db.events.update_one(
        {"type": "feedback", "briefing_id": brief["id"], "article_id": article_id},
        {"$set": {"value": value, "source": source, "topic": article.get("topic"),
                  "user_id": brief["user_id"], "created_at": now_utc()},
         "$setOnInsert": {"id": str(uuid.uuid4())}},
        upsert=True,
    )
    return article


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


def _feedback_page(title: str, body_html: str) -> str:
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(title)} · BriefStream</title>
<style>body{{margin:0;background:#FAFAF7;color:#141618;font-family:-apple-system,'Segoe UI',Arial,sans-serif}}
.c{{max-width:520px;margin:12vh auto 0;padding:32px;background:#fff;border:1px solid #E5E2D8;border-radius:6px}}
.k{{font:600 11px/1 ui-monospace,monospace;letter-spacing:.12em;text-transform:uppercase;color:#C84B31}}
h1{{font-family:Georgia,serif;font-size:26px;line-height:1.25;margin:12px 0 10px}}p{{line-height:1.6;color:#2E3338}}
q{{font-family:Georgia,serif;font-style:italic}}.r{{display:flex;gap:10px;flex-wrap:wrap;margin-top:22px}}
a.b{{display:inline-block;padding:9px 14px;border-radius:4px;text-decoration:none;font-size:14px}}
a.p{{background:#141618;color:#FAFAF7}}a.s{{border:1px solid #E5E2D8;color:#575E66}}a.b:hover{{opacity:.85}}</style></head>
<body><div class="c" data-testid="email-feedback-page"><p class="k">BriefStream</p>{body_html}</div></body></html>"""


@router.get("/track/feedback/{briefing_id}/{article_id}/{value}", response_class=HTMLResponse)
async def email_feedback(briefing_id: str, article_id: str, value: Literal["more", "less"], request: Request):
    """One-tap "more/less of this" from the morning email; the unguessable briefing id is the credential."""
    brief = await db.briefings.find_one({"id": briefing_id}, {"_id": 0})
    article = await record_feedback(brief, article_id, value, source="email") if brief else None
    origin = public_origin(request) or ""
    if not article:
        return HTMLResponse(_feedback_page("Link expired", """<h1>That link didn't work</h1>
<p>This story is no longer in your briefing. You can still tune your topics in the app.</p>"""
            f'<div class="r"><a class="b p" href="{origin}/settings">Manage interests</a></div>'), status_code=404)
    topic = TOPIC_SLUGS.get(article.get("topic") or "", "this topic")
    other = "less" if value == "more" else "more"
    head = "More stories like this" if value == "more" else "Fewer stories like this"
    effect = (f"Your next briefings will give <strong>{escape(topic)}</strong> a little more room."
              if value == "more" else f"Your next briefings will show less <strong>{escape(topic)}</strong>.")
    return HTMLResponse(_feedback_page("Thanks", f"""<h1 data-testid="email-feedback-heading">{head}. Got it.</h1>
<p>You rated <q>{escape(article.get('title') or '')}</q>.</p><p>{effect}</p>
<div class="r"><a class="b p" href="{origin}/today" data-testid="email-feedback-open-app">Open today's briefing</a>
<a class="b s" href="{origin}/api/track/feedback/{briefing_id}/{article_id}/{other}" data-testid="email-feedback-switch">Actually, {other} of this</a></div>"""))
