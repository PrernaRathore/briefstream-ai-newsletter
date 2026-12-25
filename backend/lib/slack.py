"""Slack weekly digest through the builder's Slack connection (Emergent bot, bot token).
SLACK_CONNECTION_ID in backend/.env names the connection; the channel is chosen in /admin."""

import logging
import os

import httpx

from lib.dates import now_utc
from lib.db import db

logger = logging.getLogger(__name__)
SLACK_API = "https://slack.com/api"


class SlackError(Exception):
    pass


def configured() -> bool:
    return bool(os.environ.get("SLACK_CONNECTION_ID"))


async def _token() -> str:
    cid = os.environ.get("SLACK_CONNECTION_ID")
    if not cid:
        raise SlackError("Slack is not connected")
    base = (os.environ.get("INTEGRATION_PROXY_URL") or "").strip() or "https://integrations.emergentagent.com"
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.post(f"{base.rstrip('/')}/connectors/v2/access-token",
                         headers={"Authorization": f"Bearer {os.environ.get('EMERGENT_LLM_KEY', '')}"},
                         json={"connection_id": cid})
    if r.status_code != 200:
        raise SlackError(f"Slack connection unavailable ({r.status_code})")
    return r.json()["access_token"]


async def _call(method: str, path: str, **kwargs) -> dict:
    tok = await _token()
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.request(method, f"{SLACK_API}/{path}", headers={"Authorization": f"Bearer {tok}"}, **kwargs)
    data = r.json()
    if not data.get("ok"):  # Slack answers 200 with ok:false
        raise SlackError(data.get("error", "slack_error"))
    return data


async def workspace() -> dict:
    d = await _call("GET", "auth.test")
    return {"team": d.get("team"), "bot": d.get("user")}


async def channels() -> list[dict]:
    out, cursor = [], None
    for _ in range(5):
        params = {"types": "public_channel,private_channel", "limit": 200, "exclude_archived": "true"}
        if cursor:
            params["cursor"] = cursor
        d = await _call("GET", "conversations.list", params=params)
        out += [{"id": c["id"], "name": c["name"], "private": c.get("is_private", False)} for c in d.get("channels", [])]
        cursor = (d.get("response_metadata") or {}).get("next_cursor")
        if not cursor:
            break
    return sorted(out, key=lambda c: c["name"])


async def settings() -> dict:
    return await db.app_settings.find_one({"key": "slack"}, {"_id": 0}) or {"key": "slack"}


def _pct(x) -> str:
    return f"{(x or 0) * 100:.1f}%"


def digest_blocks(insight: dict, origin: str | None) -> tuple[str, list]:
    st = insight.get("stats") or {}
    tuning = st.get("weight_tuning") or {}
    adj = tuning.get("top_adjustments") or []
    proj = (tuning.get("top_projections") or [None])[0]
    lines = [
        f"• *{a['segment']}* — {a['topic_group']}: {a['from']:.2f}× → *{a['to']:.2f}×* "
        f"({_pct(a.get('ctr'))} click rate"
        + (f", ▲{a.get('votes_more', 0)} ▼{a.get('votes_less', 0)} votes" if a.get("votes_more") or a.get("votes_less") else "")
        + ")"
        for a in adj[:5]
    ] or ["• No weights moved this week."]
    text = f"BriefStream weekly review · week of {insight.get('week_of')}"
    blocks = [
        {"type": "header", "text": {"type": "plain_text", "text": f"📰 BriefStream weekly review · {insight.get('week_of')}"}},
        {"type": "section", "text": {"type": "mrkdwn", "text": insight.get("narrative") or ""}},
        {"type": "section", "fields": [
            {"type": "mrkdwn", "text": f"*Overall CTR*\n{_pct(st.get('overall_ctr'))}"},
            {"type": "mrkdwn", "text": f"*Segments tuned*\n{tuning.get('segments_tuned', 0)} ({tuning.get('segments_locked', 0)} locked)"},
        ]},
        {"type": "section", "text": {"type": "mrkdwn", "text": "*Top weight changes*\n" + "\n".join(lines)}},
    ]
    if proj:
        blocks.append({"type": "context", "elements": [{"type": "mrkdwn",
            "text": f"Biggest projected lift: *{proj['label']}* {_pct(proj['ctr'])} → {_pct(proj['projected_ctr'])}"}]})
    if origin:
        blocks.append({"type": "actions", "elements": [{"type": "button", "text": {"type": "plain_text", "text": "Open ops console"},
                                                        "url": f"{origin}/admin"}]})
    return text, blocks


async def post_digest(insight: dict, origin: str | None) -> dict:
    """Post the digest to the configured channel. Records the outcome on the settings doc."""
    cfg = await settings()
    if not configured() or not cfg.get("channel_id"):
        return {"posted": False, "reason": "slack not set up"}
    text, blocks = digest_blocks(insight, origin)
    try:
        d = await _call("POST", "chat.postMessage", json={"channel": cfg["channel_id"], "text": text, "blocks": blocks,
                                                          "unfurl_links": False})
        await db.app_settings.update_one({"key": "slack"}, {"$set": {"last_post_at": now_utc(), "last_error": None}})
        return {"posted": True, "channel": cfg.get("channel_name"), "ts": d.get("ts")}
    except Exception as exc:
        logger.warning("slack digest failed: %s", exc)
        await db.app_settings.update_one({"key": "slack"}, {"$set": {"last_error": str(exc), "last_error_at": now_utc()}})
        return {"posted": False, "reason": str(exc)}


# ------------------------------------------------------------------ pipeline alerts

async def post_alert(title: str, lines: list[str], origin: str | None = None) -> dict:
    """Ops alert to the digest channel. Off when alerts are disabled or no channel; never raises."""
    cfg = await settings()
    if not configured() or not cfg.get("channel_id") or cfg.get("alerts_enabled") is False:
        return {"posted": False, "reason": "alerts off or slack not set up"}
    blocks = [
        {"type": "section", "text": {"type": "mrkdwn", "text": f":rotating_light: *{title}*"}},
        {"type": "section", "text": {"type": "mrkdwn", "text": "\n".join(f"• {ln}" for ln in lines)[:2900]}},
    ]
    if origin:
        blocks.append({"type": "actions", "elements": [{"type": "button", "text": {"type": "plain_text", "text": "Open ops console"},
                                                        "url": f"{origin}/admin"}]})
    try:
        d = await _call("POST", "chat.postMessage", json={"channel": cfg["channel_id"], "text": f"BriefStream alert: {title}",
                                                          "blocks": blocks, "unfurl_links": False})
        await db.app_settings.update_one({"key": "slack"}, {"$set": {"last_alert_at": now_utc(), "last_alert": title}})
        return {"posted": True, "ts": d.get("ts")}
    except Exception as exc:
        logger.warning("slack alert failed: %s", exc)
        await db.app_settings.update_one({"key": "slack"}, {"$set": {"last_error": str(exc), "last_error_at": now_utc()}})
        return {"posted": False, "reason": str(exc)}


# ------------------------------------------------------------------ reader briefings by DM

async def lookup_user(email: str) -> str:
    d = await _call("GET", "users.lookupByEmail", params={"email": email})
    return d["user"]["id"]


def briefing_blocks(brief: dict, stories: list[dict], leaning: str | None, origin: str) -> tuple[str, list]:
    app = origin.rstrip("/")
    text = brief.get("subject") or f"Your BriefStream briefing · {brief.get('date')}"
    blocks: list = [{"type": "header", "text": {"type": "plain_text", "text": f"📰 {text}"[:150]}}]
    if leaning:
        blocks.append({"type": "context", "elements": [{"type": "mrkdwn", "text": f"_{leaning}_"}]})
    for i, s in enumerate(stories[:8], 1):
        a = s["article"]
        track = f"{app}/api/track/click/{brief['id']}/{a['id']}"
        fb = f"{app}/api/track/feedback/{brief['id']}/{a['id']}"
        summary = (a.get("summary") or "")[:400]
        blocks += [
            {"type": "divider"},
            {"type": "section", "text": {"type": "mrkdwn", "text": f"*{i}. <{track}|{a['title']}>*\n{summary}"[:2900]}},
            {"type": "context", "elements": [{"type": "mrkdwn",
                "text": f"{(a.get('urgency') or 'background').upper()} · {a.get('topic_label') or ''} · {a.get('source', '')}"}]},
            {"type": "actions", "elements": [
                {"type": "button", "text": {"type": "plain_text", "text": "▲ More of this"}, "url": f"{fb}/more"},
                {"type": "button", "text": {"type": "plain_text", "text": "▼ Less of this"}, "url": f"{fb}/less"},
            ]},
        ]
    blocks += [{"type": "divider"}, {"type": "context", "elements": [{"type": "mrkdwn",
               "text": f"<{app}/briefings/{brief['id']}|Open in BriefStream> · <{app}/settings|Manage Slack delivery>"}]}]
    return text, blocks[:50]  # Slack caps a message at 50 blocks


async def dm_briefing(user: dict, brief: dict, stories: list[dict], leaning: str | None, origin: str) -> dict:
    """DM a reader their briefing. Raises SlackError; caller records the outcome."""
    sd = user.get("slack_dm") or {}
    uid = sd.get("slack_user_id") or await lookup_user(user["email"])
    ch = (await _call("POST", "conversations.open", json={"users": uid}))["channel"]["id"]
    text, blocks = briefing_blocks(brief, stories, leaning, origin)
    d = await _call("POST", "chat.postMessage", json={"channel": ch, "text": text, "blocks": blocks, "unfurl_links": False})
    return {"ts": d.get("ts")}


# ------------------------------------------------------------------ team story picks (react to boost)

NUMS = ["one", "two", "three", "four", "five", "six", "seven", "eight"]
NUM_EMOJI = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣"]
BOOST_HOURS = 36


async def post_picks(origin: str | None = None, force: bool = False) -> dict:
    """Post today's top candidate stories, numbered, so the team can react to boost them. Once a day unless forced."""
    from datetime import timedelta
    import uuid
    from lib.topics import TOPIC_SLUGS

    cfg = await settings()
    if not configured() or not cfg.get("channel_id"):
        return {"posted": False, "reason": "choose a Slack channel first"}
    if cfg.get("picks_enabled") is False and not force:
        return {"posted": False, "reason": "story picks are turned off"}
    date_iso = now_utc().strftime("%Y-%m-%d")
    if not force and await db.slack_picks.find_one({"date": date_iso}):
        return {"posted": False, "reason": "already posted today"}
    since = now_utc() - timedelta(hours=24)
    arts = await db.articles.find(
        {"is_canonical": True, "passed": True, "topic": {"$ne": None}, "summary": {"$nin": [None, ""]},
         "published_at": {"$gte": since}}, {"_id": 0, "id": 1, "title": 1, "url": 1, "source": 1, "topic": 1},
    ).sort("significance_score", -1).to_list(8)
    if len(arts) < 3:
        arts = await db.articles.find(
            {"is_canonical": True, "passed": True, "topic": {"$ne": None}, "summary": {"$nin": [None, ""]}},
            {"_id": 0, "id": 1, "title": 1, "url": 1, "source": 1, "topic": 1},
        ).sort([("published_at", -1), ("significance_score", -1)]).to_list(8)
    if not arts:
        return {"posted": False, "reason": "no stories to pick from yet"}
    lines = [f"{NUM_EMOJI[i]}  <{a['url']}|{a['title']}>  _{a.get('source', '')} · {TOPIC_SLUGS.get(a.get('topic') or '', '')}_"
             for i, a in enumerate(arts)]
    blocks = [
        {"type": "header", "text": {"type": "plain_text", "text": "🗳️ Story picks for tomorrow's briefings"}},
        {"type": "section", "text": {"type": "mrkdwn", "text": "\n".join(lines)[:2900]}},
        {"type": "context", "elements": [{"type": "mrkdwn",
            "text": "React with a story's number to boost it in readers' next briefings. Each teammate's reaction counts once."}]},
    ]
    try:
        await _call("POST", "conversations.join", json={"channel": cfg["channel_id"]})
    except SlackError:
        pass  # private channels: the bot must already be a member
    d = await _call("POST", "chat.postMessage", json={"channel": cfg["channel_id"], "text": "Story picks for tomorrow's briefings",
                                                      "blocks": blocks, "unfurl_links": False, "unfurl_media": False})
    for name in NUMS[: len(arts)]:  # pre-seed the number reactions so teammates just click; the bot's own is not counted
        try:
            await _call("POST", "reactions.add", json={"channel": cfg["channel_id"], "timestamp": d["ts"], "name": name})
        except SlackError:
            break
    doc = {"id": str(uuid.uuid4()), "date": date_iso, "channel_id": cfg["channel_id"], "channel_name": cfg.get("channel_name"),
           "ts": d["ts"], "items": [{"n": i + 1, "article_id": a["id"], "title": a["title"]} for i, a in enumerate(arts)],
           "votes": {}, "posted_at": now_utc()}
    await db.slack_picks.insert_one(doc.copy())
    return {"posted": True, "channel": cfg.get("channel_name"), "stories": len(arts)}


async def collect_boosts() -> dict:
    """Read reactions on the last 2 days of picks posts; boost each reacted story for the next briefings."""
    from datetime import timedelta

    if not configured():
        return {"boosted": 0}
    posts = await db.slack_picks.find({"posted_at": {"$gte": now_utc() - timedelta(days=2)}}, {"_id": 0}).to_list(10)
    if not posts:
        return {"boosted": 0}
    bot = (await _call("GET", "auth.test")).get("user_id")
    boosted = 0
    for p in posts:
        try:
            msg = (await _call("GET", "reactions.get", params={"channel": p["channel_id"], "timestamp": p["ts"], "full": "true"}))["message"]
        except SlackError as exc:
            logger.info("picks reactions unavailable: %s", exc)
            continue
        votes: dict[str, int] = {}
        voters: dict[str, list[str]] = {}
        for r in msg.get("reactions") or []:
            name = r.get("name", "").split("::")[0]
            if name in NUMS:
                n = NUMS.index(name) + 1
                item = next((i for i in p["items"] if i["n"] == n), None)
                people = [u for u in r.get("users") or [] if u != bot]
                if item and people:
                    votes[item["article_id"]] = len(people)
                    voters[item["article_id"]] = people
        await db.slack_picks.update_one({"id": p["id"]}, {"$set": {"votes": votes, "voters": voters, "checked_at": now_utc()}})
        until = p["posted_at"] + timedelta(hours=BOOST_HOURS)
        for aid, count in votes.items():
            await db.articles.update_one({"id": aid}, {"$set": {"team_boost": {"count": count, "until": until}}})
            boosted += 1
    return {"boosted": boosted}



async def person(uid: str) -> str:
    """A teammate's Slack display name (cached)."""
    cached = await db.slack_people.find_one({"id": uid}, {"_id": 0})
    if cached:
        return cached["name"]
    try:
        u = (await _call("GET", "users.info", params={"user": uid}))["user"]
        prof = u.get("profile") or {}
        name = prof.get("display_name") or prof.get("real_name") or u.get("name") or uid
    except SlackError:
        name = uid
    await db.slack_people.update_one({"id": uid}, {"$set": {"id": uid, "name": name, "at": now_utc()}}, upsert=True)
    return name


async def leaderboard(days: int = 7, since=None, until=None, stories: list | None = None) -> list[dict]:
    """Teammates ranked by the reader clicks their Slack picks earned (stories they reacted to, clicks after the post).
    Pass since/until for a fixed window; `stories` (if given) collects per-story click totals."""
    from datetime import timedelta

    since = since or now_utc() - timedelta(days=days)
    window = {"$gte": since, **({"$lt": until} if until else {})}
    posts = await db.slack_picks.find({"posted_at": window}, {"_id": 0}).to_list(500)
    board: dict[str, dict] = {}
    for p in posts:
        for aid, uids in (p.get("voters") or {}).items():
            bids = [b["id"] for b in await db.briefings.find({"stories.article_id": aid, "date": {"$gte": p["date"]}},
                                                            {"_id": 0, "id": 1}).to_list(20000)]
            slots = len(bids)  # reader clicks on this story inside those briefings, after the picks post
            clicks = await db.events.count_documents({"type": "click", "article_id": aid, "briefing_id": {"$in": bids},
                                                      "created_at": {"$gte": p["posted_at"]}}) if bids else 0
            if stories is not None:
                title = next((i["title"] for i in p["items"] if i["article_id"] == aid), None)
                stories.append({"article_id": aid, "title": title, "clicks": clicks, "pickers": uids})
            for uid in uids:
                row = board.setdefault(uid, {"slack_user_id": uid, "picks": 0, "in_briefings": 0, "clicks": 0, "best_story": None, "_best": -1})
                row["picks"] += 1
                row["in_briefings"] += slots
                row["clicks"] += clicks
                if clicks > row["_best"]:
                    row["_best"] = clicks
                    row["best_story"] = next((i["title"] for i in p["items"] if i["article_id"] == aid), None)
    winners = (await settings()).get("winners") or []
    out = []
    for row in board.values():
        row.pop("_best")
        row["badges"] = [w["label"] for w in winners if w["slack_user_id"] == row["slack_user_id"]]
        row["name"] = await person(row["slack_user_id"])
        row["ctr"] = round(row["clicks"] / row["in_briefings"], 4) if row["in_briefings"] else 0
        out.append(row)
    return sorted(out, key=lambda r: (-r["clicks"], -r["picks"]))



async def post_month_shoutout(origin: str | None = None, force: bool = False) -> dict:
    """On the 1st: shout out last month's top picker and the picked story readers clicked most. Once per month."""
    cfg = await settings()
    if not configured() or not cfg.get("channel_id"):
        return {"posted": False, "reason": "choose a Slack channel first"}
    now = now_utc()
    if force:  # manual: month to date (or the last 30 days early in a month)
        from datetime import timedelta
        start, end = (now - timedelta(days=30)) if now.day < 8 else now.replace(day=1, hour=0, minute=0, second=0, microsecond=0), None
        label = "the last 30 days" if now.day < 8 else now.strftime("%B so far")
    else:
        end = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        from datetime import timedelta
        start = (end - timedelta(days=1)).replace(day=1)
        label = start.strftime("%B %Y")
        key = start.strftime("%Y-%m")
        if key in (cfg.get("shoutouts_done") or []):
            return {"posted": False, "reason": "already posted for " + label}
    stories: list = []
    board = await leaderboard(since=start, until=end, stories=stories)
    if not board or board[0]["clicks"] == 0:
        return {"posted": False, "reason": f"no picks earned reader clicks in {label}"}
    top = board[0]
    best = max(stories, key=lambda x: x["clicks"]) if stories else None
    lines = [f"🏆 *Top picker for {label}: <@{top['slack_user_id']}>*",
             f"{top['picks']} pick{'s' if top['picks'] != 1 else ''} that earned *{top['clicks']} reader clicks* across {top['in_briefings']} briefing slots."]
    if best:
        art = await db.articles.find_one({"id": best["article_id"]}, {"_id": 0, "url": 1, "title": 1, "source": 1}) or {}
        who = ", ".join(f"<@{u}>" for u in best["pickers"])
        lines.append(f"📈 *Most-clicked pick:* <{art.get('url', '')}|{art.get('title') or best['title']}> _{art.get('source', '')}_ "
                     f"— {best['clicks']} clicks, picked by {who}")
    if len(board) > 1:
        lines.append("Runners-up: " + ", ".join(f"<@{r['slack_user_id']}> ({r['clicks']})" for r in board[1:4]))
    blocks = [{"type": "section", "text": {"type": "mrkdwn", "text": "\n".join(lines)}},
              {"type": "context", "elements": [{"type": "mrkdwn", "text": "Keep reacting to the daily story picks to climb the board."}]}]
    if origin:
        blocks.append({"type": "actions", "elements": [{"type": "button", "text": {"type": "plain_text", "text": "Open ops console"},
                                                        "url": f"{origin}/admin"}]})
    d = await _call("POST", "chat.postMessage", json={"channel": cfg["channel_id"], "text": f"Top picker for {label}",
                                                      "blocks": blocks, "unfurl_links": False})
    upd: dict = {"$set": {"last_shoutout_at": now_utc(), "last_shoutout": {"label": label, "name": top["name"], "clicks": top["clicks"]}}}
    if not force:  # scheduled monthly wins earn the leaderboard badge
        upd["$addToSet"] = {"shoutouts_done": start.strftime("%Y-%m")}
        upd["$push"] = {"winners": {"month": start.strftime("%Y-%m"), "label": start.strftime("%b %Y"),
                                    "slack_user_id": top["slack_user_id"], "name": top["name"]}}
    await db.app_settings.update_one({"key": "slack"}, upd)
    return {"posted": True, "label": label, "top": top["name"], "ts": d.get("ts")}
