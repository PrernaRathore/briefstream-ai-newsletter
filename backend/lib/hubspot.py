"""CRM profile enrichment from the builder's HubSpot (read only). HUBSPOT_CONNECTION_ID in backend/.env.
A reader's sign-in email is matched to a HubSpot contact; job title, HubSpot role/seniority and the company's
industry are mapped (rules + AI) onto BriefStream's industry / role / seniority taxonomy."""

import logging
import os
import time
from datetime import datetime, timedelta
from urllib.parse import quote

import httpx

from lib.dates import now_utc
from lib.db import db
from lib.topics import INDUSTRIES, JOB_ROLES, ROLE_TOPICS, SENIORITY, TOPIC_INDUSTRIES

logger = logging.getLogger(__name__)
API = "https://api.hubapi.com"
_tok: tuple[str, float] = ("", 0.0)
CONTACT_PROPS = ["email", "firstname", "lastname", "jobtitle", "hs_role", "hs_seniority", "industry", "company", "job_function"]
SENIORITY_MAP = {"executive": "c-suite", "owner": "c-suite", "partner": "c-suite", "vp": "vp", "director": "director",
                 "manager": "lead", "senior": "lead", "entry": "ic", "employee": "ic"}
CACHE_DAYS = 7


class HubSpotError(Exception):
    pass


def configured() -> bool:
    return bool(os.environ.get("HUBSPOT_CONNECTION_ID"))


async def _token(fresh: bool = False) -> str:
    global _tok
    if _tok[0] and not fresh and time.time() < _tok[1] - 60:
        return _tok[0]
    cid = os.environ.get("HUBSPOT_CONNECTION_ID")
    if not cid:
        raise HubSpotError("HubSpot is not connected")
    base = (os.environ.get("INTEGRATION_PROXY_URL") or "").strip() or "https://integrations.emergentagent.com"
    async with httpx.AsyncClient(timeout=15) as c:
        r = await c.post(f"{base.rstrip('/')}/connectors/v2/access-token",
                         headers={"Authorization": f"Bearer {os.environ.get('EMERGENT_LLM_KEY', '')}"},
                         json={"connection_id": cid})
    body = r.json() if r.content else {}
    if r.status_code != 200:
        raise HubSpotError(body.get("message") or f"HubSpot connection unavailable ({r.status_code})")
    try:
        exp = datetime.fromisoformat(body["expires_at"].replace("Z", "+00:00")).timestamp()
    except (KeyError, AttributeError, ValueError):
        exp = time.time() + 300
    _tok = (body["access_token"], exp)
    return _tok[0]


async def _post(path: str, body: dict) -> dict:
    for fresh in (False, True):
        tok = await _token(fresh)
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.post(f"{API}{path}", headers={"Authorization": f"Bearer {tok}"}, json=body)
        if r.status_code != 401:
            break
    if r.status_code >= 400:
        raise HubSpotError(f"HubSpot {r.status_code}: {r.text[:160]}")
    return r.json()


async def _put(path: str, body) -> dict:
    for fresh in (False, True):
        tok = await _token(fresh)
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.put(f"{API}{path}", headers={"Authorization": f"Bearer {tok}"}, json=body)
        if r.status_code != 401:
            break
    if r.status_code >= 400:
        raise HubSpotError(f"HubSpot {r.status_code}: {r.text[:160]}")
    return r.json() if r.content else {}


async def _get(path: str, params: dict | None = None) -> dict | None:
    """GET a HubSpot path; None on 404."""
    for fresh in (False, True):
        tok = await _token(fresh)
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.get(f"{API}{path}", headers={"Authorization": f"Bearer {tok}"}, params=params)
        if r.status_code != 401:
            break
    if r.status_code == 404:
        return None
    if r.status_code >= 400:
        raise HubSpotError(f"HubSpot {r.status_code}: {r.text[:160]}")
    return r.json()


async def account() -> dict:
    d = await _get("/account-info/v3/details") or {}
    return {"portal_id": d.get("portalId"), "ui_domain": d.get("uiDomain")}


async def lookup(email: str) -> dict | None:
    """The HubSpot contact for an email plus its primary company's name/industry, or None."""
    c = await _get(f"/crm/v3/objects/contacts/{quote(email, safe='')}",
                   {"idProperty": "email", "properties": ",".join(CONTACT_PROPS), "associations": "companies"})
    if not c:
        return None
    props = c.get("properties") or {}
    company = {}
    links = ((c.get("associations") or {}).get("companies") or {}).get("results") or []
    if links:
        co = await _get(f"/crm/v3/objects/companies/{links[0]['id']}", {"properties": "name,industry,domain,description"})
        company = (co or {}).get("properties") or {}
    return {"contact_id": c.get("id"), "jobtitle": props.get("jobtitle"), "hs_role": props.get("hs_role"),
            "hs_seniority": props.get("hs_seniority"), "contact_industry": props.get("industry"),
            "job_function": props.get("job_function"),
            "company_id": links[0]["id"] if links else None,
            "company": company.get("name") or props.get("company"), "company_industry": company.get("industry"),
            "company_domain": company.get("domain"), "company_description": (company.get("description") or "")[:300]}


async def _ai_map(rec: dict) -> dict:
    from lib.ai import _chat_json

    prompt = (
        "Map this CRM contact onto a news-briefing profile. Choose exactly one slug per field from the allowed lists, "
        "or null if the record gives no reasonable signal (do not guess wildly).\n"
        f"industry: {[i['slug'] for i in INDUSTRIES]}\n"
        f"job_role: {[r['slug'] for r in JOB_ROLES]}\n"
        f"seniority: {[s['slug'] for s in SENIORITY]} (ic = individual contributor)\n\n"
        f"CRM record: {rec}\n\n"
        'Reply with ONLY JSON: {"industry": slug|null, "job_role": slug|null, "seniority": slug|null}'
    )
    try:
        out = await _chat_json("crm-map", "You map CRM records to fixed taxonomies. Reply with JSON only.", prompt)
        return out if isinstance(out, dict) else {}
    except Exception as exc:
        logger.warning("crm AI mapping failed: %s", exc)
        return {}


def suggested_topics(industry: str | None, job_role: str | None, limit: int = 6) -> list[str]:
    picks = list(ROLE_TOPICS.get(job_role or "", []))[:4]
    picks += [t for t, inds in TOPIC_INDUSTRIES.items() if industry and industry in inds and t not in picks]
    return picks[:limit]


async def map_profile(rec: dict) -> dict:
    valid = {"industry": {i["slug"] for i in INDUSTRIES}, "job_role": {r["slug"] for r in JOB_ROLES},
             "seniority": {s["slug"] for s in SENIORITY}}
    ai = await _ai_map({k: v for k, v in rec.items() if v and k != "contact_id"})
    out = {k: (ai.get(k) if ai.get(k) in valid[k] else None) for k in valid}
    if rec.get("hs_seniority") in SENIORITY_MAP:  # HubSpot's own seniority field wins over the job-title guess
        out["seniority"] = SENIORITY_MAP[rec["hs_seniority"]]
    out["topics"] = suggested_topics(out["industry"], out["job_role"])
    return out


async def suggestion_for(user: dict, force: bool = False) -> dict:
    """Cached per reader for a week: {found, company, jobtitle, industry, job_role, seniority, topics}."""
    cached = user.get("crm_profile") or {}
    if not force and cached.get("checked_at") and cached["checked_at"] > now_utc() - timedelta(days=CACHE_DAYS):
        return cached
    if not user.get("email"):
        return {"found": False}
    rec = await lookup(user["email"])
    doc: dict = {"found": False, "checked_at": now_utc()}
    if rec:
        doc = {**doc, "found": True, "contact_id": rec["contact_id"], "company": rec.get("company"),
               "company_id": rec.get("company_id"),
               "jobtitle": rec.get("jobtitle"), **(await map_profile(rec))}
    await db.users.update_one({"user_id": user["user_id"]}, {"$set": {"crm_profile": doc}})
    return doc


async def enrich_missing() -> dict:
    """Fill only the empty industry / role / seniority fields of real readers from HubSpot."""
    users = await db.users.find(
        {"synthetic": {"$ne": True}, "email": {"$nin": [None, ""]},
         "$or": [{f: {"$in": [None, ""]}} for f in ("industry", "job_role", "seniority")]}, {"_id": 0},
    ).to_list(500)
    matched = filled = 0
    for u in users:
        s = await suggestion_for(u, force=True)
        if not s.get("found"):
            continue
        matched += 1
        updates = {f: s[f] for f in ("industry", "job_role", "seniority") if not u.get(f) and s.get(f)}
        if updates:
            await db.users.update_one({"user_id": u["user_id"]}, {"$set": {**updates, "crm_enriched_at": now_utc()}})
            filled += 1
    await db.app_settings.update_one({"key": "hubspot"}, {"$set": {"last_enrich_at": now_utc(), "last_enrich": {
        "checked": len(users), "matched": matched, "filled": filled}}}, upsert=True)
    return {"checked": len(users), "matched": matched, "filled": filled}



async def settings() -> dict:
    return await db.app_settings.find_one({"key": "hubspot"}, {"_id": 0}) or {"key": "hubspot"}


# ------------------------------------------------------------------ company news watch

async def companies(force: bool = False) -> list[dict]:
    """All HubSpot companies (id, name, domain), cached for 6 hours."""
    cfg = await settings()
    cache = cfg.get("companies") or {}
    if not force and cache.get("fetched_at") and cache["fetched_at"] > now_utc() - timedelta(hours=6):
        return cache.get("list") or []
    out, after = [], None
    for _ in range(10):  # up to 1,000 companies
        params = {"limit": 100, "properties": "name,domain,hs_is_target_account,hubspot_owner_id,industry,country,numberofemployees"}
        if after:
            params["after"] = after
        d = await _get("/crm/v3/objects/companies", params) or {}
        out += [{"id": x["id"], "name": (x.get("properties") or {}).get("name"), "domain": (x.get("properties") or {}).get("domain"),
                 "target": (x.get("properties") or {}).get("hs_is_target_account") == "true",
                 "owner_id": (x.get("properties") or {}).get("hubspot_owner_id"),
                 "industry": (x.get("properties") or {}).get("industry"), "country": (x.get("properties") or {}).get("country"),
                 "employees": (x.get("properties") or {}).get("numberofemployees")}
                for x in d.get("results", []) if (x.get("properties") or {}).get("name")]
        after = ((d.get("paging") or {}).get("next") or {}).get("after")
        if not after:
            break
    await db.app_settings.update_one({"key": "hubspot"}, {"$set": {"companies": {"fetched_at": now_utc(), "list": out}}}, upsert=True)
    return out


def _pattern(name: str):
    import re

    name = re.sub(r"[,.]?\s+(inc|llc|ltd|corp|corporation|co|plc|gmbh|group)\.?$", "", name.strip(), flags=re.I)
    if len(name) < 3:
        return None
    flags = 0 if len(name) <= 4 else re.I  # short names (e.g. "Box") must match case exactly
    return re.compile(rf"(?<![\w-]){re.escape(name)}(?![\w-])", flags)


async def tag_company_news() -> dict:
    """Flag recent stories that mention a HubSpot company (title or body). Never raises."""
    if not configured():
        return {"flagged": 0}
    try:
        cos = await companies()
    except Exception as exc:
        logger.warning("hubspot companies unavailable: %s", exc)
        return {"flagged": 0, "error": str(exc)}
    pats = [(c, p) for c in cos if (p := _pattern(c["name"]))]
    arts = await db.articles.find({"published_at": {"$gte": now_utc() - timedelta(hours=72)}, "is_canonical": True},
                                  {"_id": 0, "id": 1, "title": 1, "body": 1, "summary": 1}).to_list(2000)
    flagged = 0
    for a in arts:
        text = f"{a.get('title', '')} {a.get('body') or ''} {a.get('summary') or ''}"
        hits = [{"id": c["id"], "name": c["name"]} for c, p in pats if p.search(text)]
        await db.articles.update_one({"id": a["id"]}, {"$set": {"crm_companies": hits}})
        flagged += bool(hits)
    await db.app_settings.update_one({"key": "hubspot"}, {"$set": {"last_scan_at": now_utc(), "last_scan_flagged": flagged,
                                                                   "companies_watched": len(pats)}}, upsert=True)
    alerts = await company_alerts({c["id"] for c in cos if c.get("target")})
    try:
        await deal_risks(cos)
    except Exception as exc:
        logger.warning("deal risk check failed: %s", exc)
    return {"flagged": flagged, "companies": len(pats), "alerted": alerts.get("alerted", 0)}


async def company_alerts(target_ids: set[str]) -> dict:
    """Slack alert for newly flagged stories about key companies (HubSpot target accounts, or any company a reader
    works at), naming the readers there. Each story is alerted once. Never raises."""
    from lib import slack

    cfg_slack = await slack.settings()
    if cfg_slack.get("company_alerts_enabled") is False or not slack.configured() or not cfg_slack.get("channel_id"):
        return {"alerted": 0}
    arts = await db.articles.find({"crm_companies.0": {"$exists": True}, "crm_alerted_at": None,
                                   "published_at": {"$gte": now_utc() - timedelta(hours=48)}},
                                  {"_id": 0, "id": 1, "title": 1, "url": 1, "source": 1, "crm_companies": 1}).to_list(50)
    items = []
    for a in arts:
        for c in a["crm_companies"]:
            readers = await db.users.find({"crm_profile.company_id": c["id"], "synthetic": {"$ne": True}},
                                          {"_id": 0, "name": 1, "email": 1, "crm_profile.jobtitle": 1}).to_list(10)
            if c["id"] in target_ids or readers:
                items.append((a, c, readers, c["id"] in target_ids))
                break
    if not items:
        return {"alerted": 0}
    lines = []
    for a, c, readers, target in items[:6]:
        who = ", ".join(f"{r.get('name') or r['email']}" + (f" ({r['crm_profile']['jobtitle']})" if (r.get("crm_profile") or {}).get("jobtitle") else "")
                        for r in readers) or "no BriefStream readers there yet"
        lines.append(f"*{c['name']}*{' · target account' if target else ''}: <{a['url']}|{a['title']}> _{a.get('source', '')}_\n   Readers there: {who}")
    res = await slack.post_alert(f"{len(items)} new stor{'y mentions' if len(items) == 1 else 'ies mention'} key HubSpot companies", lines)
    if res.get("posted"):
        await db.articles.update_many({"id": {"$in": [a["id"] for a, *_ in items]}}, {"$set": {"crm_alerted_at": now_utc()}})
        return {"alerted": len(items)}
    return {"alerted": 0, "reason": res.get("reason")}


# ------------------------------------------------------------------ engagement sync (notes on contacts)

async def engagement_for(user_id: str, days: int = 7, offset_days: int = 0) -> dict:
    """Engagement in the window [now - offset - days, now - offset)."""
    from collections import Counter

    until = now_utc() - timedelta(days=offset_days)
    since = until - timedelta(days=days)
    briefs = await db.briefings.count_documents({"user_id": user_id, "date": {"$gte": since.strftime("%Y-%m-%d"),
                                                                                 "$lt": until.strftime("%Y-%m-%d") if offset_days else "9999"}})
    evs = await db.events.find({"user_id": user_id, "created_at": {"$gte": since, "$lt": until}},
                               {"_id": 0, "type": 1, "topic": 1, "value": 1}).to_list(5000)
    opens = sum(1 for e in evs if e["type"] == "open")
    clicks = [e for e in evs if e["type"] == "click"]
    from lib.topics import TOPIC_SLUGS
    top = [TOPIC_SLUGS.get(t, t) for t, _ in Counter(e["topic"] for e in clicks if e.get("topic")).most_common(3)]
    more = sum(1 for e in evs if e["type"] == "feedback" and e.get("value") == "more")
    return {"briefings": briefs, "opens": opens, "clicks": len(clicks), "open_rate": round(opens / briefs, 3) if briefs else 0,
            "top_topics": top, "more_votes": more, "days": days}


def note_html(e: dict, week_of: str, rank: int | None = None, rising: dict | None = None) -> str:
    level = "Highly engaged" if e["clicks"] >= 5 or e["open_rate"] >= 0.7 else "Engaged" if e["opens"] else "Not opening"
    topics = ", ".join(e["top_topics"]) or "no clicks yet"
    rank_line = f" · #{rank} most engaged reader this week" if rank else ""
    if rising:
        rank_line += (f" · RISING: {rising['jump']}× their usual week" if rising.get("jump") else " · RISING: newly active")
    return (f"<p><strong>BriefStream engagement · week of {week_of}</strong> ({level}{rank_line})</p>"
            f"<ul><li>Briefings received: {e['briefings']}</li><li>Opened: {e['opens']} ({e['open_rate'] * 100:.0f}%)</li>"
            f"<li>Stories clicked: {e['clicks']}</li><li>Top topics: {topics}</li>"
            f"<li>Asked for more of a topic: {e['more_votes']} times</li></ul>")


LIST_NAME = "BriefStream · Most engaged readers"
RISING_LIST_NAME = "BriefStream · Rising readers"
LIST_SIZE = 10
RISING_MIN = 3        # at least this weekly score to count as rising
RISING_FACTOR = 2     # and at least 2× their weekly average over the previous four weeks


def engagement_score(e: dict) -> int:
    return e["opens"] + 2 * e["clicks"] + e["more_votes"]


async def ranking() -> list[dict]:
    """Matched readers ranked by this week's engagement (opens + 2×clicks + "more" votes)."""
    users = await db.users.find({"synthetic": {"$ne": True}, "email": {"$nin": [None, ""]}, "onboarding_complete": True},
                                {"_id": 0}).to_list(1000)
    rows = []
    for u in users:
        s = await suggestion_for(u)
        if not s.get("found") or not s.get("contact_id"):
            continue
        e = await engagement_for(u["user_id"])
        prior = await engagement_for(u["user_id"], days=28, offset_days=7)  # the four weeks before this one
        score, baseline = engagement_score(e), round(engagement_score(prior) / 4, 2)
        rising = score >= RISING_MIN and score >= RISING_FACTOR * max(baseline, 1)
        rows.append({"user_id": u["user_id"], "name": u.get("name") or u["email"], "email": u["email"],
                     "contact_id": s["contact_id"], "company": s.get("company"), "score": score, "baseline": baseline,
                     "rising": rising, "jump": round(score / baseline, 1) if baseline else None, **e})
    rows.sort(key=lambda r: (-r["score"], -r["clicks"]))
    for i, r in enumerate(rows, 1):
        r["rank"] = i
    return rows


async def refresh_engaged_list(rows: list[dict] | None = None) -> dict:
    """Keep the HubSpot list of the top engaged readers in sync (created on first use, MANUAL list)."""
    rows = await ranking() if rows is None else rows
    top = [r for r in rows if r["score"] > 0][:LIST_SIZE]
    rising = [r for r in rows if r["rising"]]
    a = await _sync_list("engaged_list_id", LIST_NAME, {r["contact_id"] for r in top})
    b = await _sync_list("rising_list_id", RISING_LIST_NAME, {r["contact_id"] for r in rising})
    keys = ("rank", "name", "email", "company", "score", "opens", "clicks", "top_topics", "baseline", "jump")
    await db.app_settings.update_one({"key": "hubspot"}, {"$set": {
        "engaged_list_at": now_utc(), "engaged_top": [{k: r[k] for k in keys} for r in top],
        "rising": [{k: r[k] for k in keys} for r in rising]}}, upsert=True)
    return {"members": len(top), "rising": len(rising), **{f"engaged_{k}": v for k, v in a.items()}, **{f"rising_{k}": v for k, v in b.items()}}


async def _sync_list(key: str, name: str, want: set[str]) -> dict:
    """Make a MANUAL contact list hold exactly `want` (created lazily on the first non-empty sync)."""
    cfg = await settings()
    list_id = cfg.get(key)
    if not list_id and not want:
        return {"added": 0, "removed": 0}
    if not list_id:
        created = await _post("/crm/v3/lists", {"name": name, "objectTypeId": "0-1", "processingType": "MANUAL"})
        list_id = str((created.get("list") or created).get("listId"))
        await db.app_settings.update_one({"key": "hubspot"}, {"$set": {key: list_id}}, upsert=True)
    members = (await _get(f"/crm/v3/lists/{list_id}/memberships", {"limit": 250}) or {}).get("results", [])
    have = {str(x.get("recordId")) for x in members}
    if want - have:
        await _put(f"/crm/v3/lists/{list_id}/memberships/add", sorted(want - have))
    if have - want:
        await _put(f"/crm/v3/lists/{list_id}/memberships/remove", sorted(have - want))
    return {"added": len(want - have), "removed": len(have - want)}


async def log_engagement(force: bool = False) -> dict:
    """Write one weekly engagement note on each matched reader's HubSpot contact. Once per reader per week."""
    week_of = (now_utc() - timedelta(days=now_utc().weekday())).strftime("%Y-%m-%d")
    users = await db.users.find({"synthetic": {"$ne": True}, "email": {"$nin": [None, ""]}, "onboarding_complete": True},
                                {"_id": 0}).to_list(1000)
    matched = logged = 0
    errors: list[str] = []
    rows = await ranking()
    rank_of = {r["user_id"]: r["rank"] for r in rows if r["score"] > 0 and r["rank"] <= LIST_SIZE}
    rising_of = {r["user_id"]: r for r in rows if r["rising"]}
    for u in users:
        if not force and u.get("crm_engagement_week") == week_of:
            continue
        s = await suggestion_for(u)
        if not s.get("found") or not s.get("contact_id"):
            continue
        matched += 1
        e = await engagement_for(u["user_id"])
        try:
            await _post("/crm/v3/objects/notes", {
                "properties": {"hs_timestamp": now_utc().strftime("%Y-%m-%dT%H:%M:%SZ"), "hs_note_body": note_html(e, week_of, rank_of.get(u["user_id"]), rising_of.get(u["user_id"]))},
                "associations": [{"to": {"id": s["contact_id"]},
                                  "types": [{"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": 202}]}]})
            await db.users.update_one({"user_id": u["user_id"]}, {"$set": {"crm_engagement_week": week_of,
                                                                           "crm_engagement": {**e, "logged_at": now_utc()}}})
            logged += 1
        except HubSpotError as exc:
            errors.append(str(exc))
    try:
        lst = await refresh_engaged_list(rows)
    except HubSpotError as exc:
        lst = {"members": 0}
        errors.append(f"list: {exc}")
    try:
        await rising_alert([r for r in rows if r["rising"]])
    except Exception as exc:
        logger.warning("rising alert failed: %s", exc)
    try:
        await rising_tasks([r for r in rows if r["rising"]])
    except Exception as exc:
        logger.warning("rising tasks failed: %s", exc)
    res = {"readers": len(users), "matched": matched, "logged": logged, "week_of": week_of, "list_members": lst.get("members", 0),
           "error": errors[0] if errors else None}
    await db.app_settings.update_one({"key": "hubspot"}, {"$set": {"last_engagement_at": now_utc(), "last_engagement": res}}, upsert=True)
    return res


async def auto_log_engagement() -> dict:
    """After the Monday review, when the admin hasn't turned the sync off. Never raises."""
    if not configured() or (await settings()).get("engagement_enabled") is False:
        return {"logged": 0, "reason": "off"}
    try:
        res = await log_engagement()
    except Exception as exc:
        logger.warning("hubspot engagement sync failed: %s", exc)
        res = {"logged": 0, "reason": str(exc)}
    if (await settings()).get("digest_enabled") is not False:
        try:
            res["account_digest"] = await account_digest()
        except Exception as exc:
            logger.warning("account digest failed: %s", exc)
            res["account_digest"] = {"sent": 0, "reason": str(exc)}
    return res


# ------------------------------------------------------------------ account news digest (email to company owners)

async def owners() -> dict[str, dict]:
    d = await _get("/crm/v3/owners", {"limit": 100}) or {}
    return {str(o["id"]): {"email": o.get("email"), "name": " ".join(x for x in (o.get("firstName"), o.get("lastName")) if x) or o.get("email")}
            for o in d.get("results", []) if o.get("email")}


def digest_html(owner_name: str, by_company: dict[str, list[dict]], app_url: str, highlights: dict | None = None) -> str:
    from html import escape

    blocks = []
    for company, arts in by_company.items():
        items = "".join(
            f'<li style="margin:0 0 10px;"><a href="{escape(a["url"])}" style="color:#141618;font-weight:bold;text-decoration:none;">'
            f'{escape(a["title"])}</a><br><span style="color:#575E66;font-size:13px;">{escape(a.get("source") or "")}'
            f' &middot; {a["published_at"].strftime("%b %d") if a.get("published_at") else ""}</span>'
            + (f'<br><span style="font-size:14px;color:#2E3338;">{escape((a.get("summary") or "")[:260])}</span>' if a.get("summary") else "")
            + "</li>" for a in arts)
        hl = (highlights or {}).get(company)
        hl_html = (f'<p style="margin:0 0 10px;padding:10px 12px;background:#FDF3EF;border-left:3px solid #C84B31;font-size:14px;'
                   f'color:#2E3338;"><strong>Why it matters:</strong> {escape(hl)}</p>') if hl else ""
        blocks.append(f'<h3 style="font-family:Georgia,serif;font-size:18px;margin:22px 0 8px;color:#C84B31;">{escape(company)}</h3>'
                      f'{hl_html}<ul style="padding-left:18px;margin:0;">{items}</ul>')
    total = sum(len(v) for v in by_company.values())
    return f"""<!doctype html><html><body style="margin:0;background:#FAFAF7;">
<table width="100%" cellpadding="0" cellspacing="0"><tr><td align="center" style="padding:28px 12px;">
<table width="600" cellpadding="0" cellspacing="0" style="max-width:600px;background:#ffffff;border:1px solid #E5E2D8;border-radius:6px;">
<tr><td style="padding:28px 32px;font-family:Arial,sans-serif;color:#141618;">
<p style="margin:0;font-size:11px;letter-spacing:.12em;text-transform:uppercase;color:#C84B31;font-weight:bold;">BriefStream · Account news</p>
<h1 style="font-family:Georgia,serif;font-size:24px;margin:10px 0 6px;">Hi {escape(owner_name.split(' ')[0])}, {total} stor{'y' if total == 1 else 'ies'} about your accounts this week</h1>
<p style="margin:0 0 6px;color:#575E66;font-size:14px;">Stories from the last 7 days that mention companies you own in HubSpot.</p>
{''.join(blocks)}
<p style="margin:26px 0 0;font-size:12px;color:#8B95A2;">Sent by BriefStream every Monday. <a href="{app_url}/admin" style="color:#8B95A2;">Ops console</a></p>
</td></tr></table></td></tr></table></body></html>"""


async def _digest_payloads() -> tuple[list[dict], int]:
    """Per owner with news in the last 7 days: {owner_id, email, name, by_company, subject, html}. Also returns owner count."""
    from lib.render_email import _app_url

    cos = await companies(force=True)
    owned: dict[str, list[dict]] = {}
    for c in cos:
        if c.get("owner_id"):
            owned.setdefault(str(c["owner_id"]), []).append(c)
    who = await owners() if owned else {}
    out = []
    for oid, comps in owned.items():
        ids = {c["id"]: c["name"] for c in comps}
        arts = await db.articles.find({"crm_companies.id": {"$in": list(ids)}, "published_at": {"$gte": now_utc() - timedelta(days=7)}},
                                      {"_id": 0, "id": 1, "title": 1, "url": 1, "source": 1, "summary": 1, "published_at": 1,
                                       "crm_companies": 1}).sort("published_at", -1).to_list(100)
        owner = who.get(oid)
        if not arts or not owner:
            continue
        by_company: dict[str, list[dict]] = {}
        for a in arts:
            for c in a["crm_companies"]:
                if c["id"] in ids:
                    by_company.setdefault(ids[c["id"]], []).append(a)
        by_company = {k: v[:6] for k, v in by_company.items()}
        name_to_id = {v: k for k, v in ids.items()}
        highlights = {k: await digest_highlight(k, name_to_id.get(k), v) for k, v in by_company.items()}
        out.append({"highlights": highlights, "owner_id": oid, "email": owner["email"], "name": owner["name"], "by_company": by_company,
                    "subject": f"Account news: {', '.join(list(by_company)[:3])}",
                    "html": digest_html(owner["name"], by_company, _app_url(), highlights)})
    return out, len(owned)


async def account_digest(force: bool = False) -> dict:
    """Email each HubSpot company owner the past week's stories about their companies. Once per owner per week."""
    from emailer import send_email

    week_of = (now_utc() - timedelta(days=now_utc().weekday())).strftime("%Y-%m-%d")
    payloads, n_owners = await _digest_payloads()
    cfg = await settings()
    done = cfg.get("digest_sent") or {}
    sent = skipped = failed = 0
    for p in payloads:
        if not force and done.get(p["owner_id"]) == week_of:
            skipped += 1
            continue
        try:
            await send_email(to=[p["email"]], subject=p["subject"], html=p["html"],
                             idempotency_key=f"acct-digest-{p['owner_id']}-{week_of}{'-' + now_utc().strftime('%H%M') if force else ''}")
            done[p["owner_id"]] = week_of
            sent += 1
        except Exception as exc:
            failed += 1
            logger.warning("account digest to %s failed: %s", p["email"], exc)
    res = {"owners": n_owners, "owners_with_news": len(payloads), "sent": sent, "skipped": skipped, "failed": failed, "week_of": week_of}
    await db.app_settings.update_one({"key": "hubspot"}, {"$set": {"digest_sent": done, "last_digest_at": now_utc(), "last_digest": res}}, upsert=True)
    return res


# ------------------------------------------------------------------ owner assignment

async def set_company_owner(company_id: str, owner_id: str) -> dict:
    r = None
    for fresh in (False, True):
        tok = await _token(fresh)
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.patch(f"{API}/crm/v3/objects/companies/{company_id}", headers={"Authorization": f"Bearer {tok}"},
                              json={"properties": {"hubspot_owner_id": owner_id}})
        if r.status_code != 401:
            break
    if r.status_code >= 400:
        raise HubSpotError(f"HubSpot {r.status_code}: {r.text[:160]}")
    await companies(force=True)
    return r.json()


# ------------------------------------------------------------------ rising reader alerts (Slack)

async def rising_alert(rising: list[dict] | None = None, force: bool = False) -> dict:
    """Post this week's rising readers to Slack, tagging the HubSpot owner of each reader's company. Once a week."""
    from lib import slack

    scfg = await slack.settings()
    if not slack.configured() or not scfg.get("channel_id"):
        return {"posted": False, "reason": "choose a Slack channel first"}
    if scfg.get("rising_alerts_enabled") is False and not force:
        return {"posted": False, "reason": "rising reader alerts are off"}
    week_of = (now_utc() - timedelta(days=now_utc().weekday())).strftime("%Y-%m-%d")
    if not force and scfg.get("rising_alert_week") == week_of:
        return {"posted": False, "reason": "already posted this week"}
    rising = rising if rising is not None else ((await settings()).get("rising") or [])
    if not rising:
        return {"posted": False, "reason": "no rising readers this week"}
    owner_of = {c["id"]: str(c["owner_id"]) for c in await companies() if c.get("owner_id")}
    who = await owners() if owner_of else {}
    lines = []
    for r in rising[:10]:
        u = await db.users.find_one({"email": r["email"]}, {"_id": 0, "crm_profile.company_id": 1}) or {}
        owner = who.get(owner_of.get((u.get("crm_profile") or {}).get("company_id"), ""), None)
        tag = "no company owner in HubSpot"
        if owner:
            try:
                tag = f"<@{await slack.lookup_user(owner['email'])}>"
            except Exception:
                tag = owner["name"]
        jump = f"{r['jump']}× their usual week" if r.get("jump") else "newly active"
        lines.append(f"*{r['name']}*{' · ' + r['company'] if r.get('company') else ''}: {jump} "
                     f"({r['opens']} opens, {r['clicks']} clicks) · owner: {tag}")
    blocks = [{"type": "header", "text": {"type": "plain_text", "text": f"📈 {len(rising)} rising reader{'s' if len(rising) != 1 else ''} this week"}},
              {"type": "section", "text": {"type": "mrkdwn", "text": "\n".join(lines)[:2900]}},
              {"type": "context", "elements": [{"type": "mrkdwn", "text": "Engagement at least double their weekly average over the previous four weeks. They're also in the HubSpot \"Rising readers\" list."}]}]
    d = await slack._call("POST", "chat.postMessage", json={"channel": scfg["channel_id"], "text": "Rising readers this week",
                                                            "blocks": blocks, "unfurl_links": False})
    await db.app_settings.update_one({"key": "slack"}, {"$set": {"rising_alert_week": week_of, "last_rising_alert_at": now_utc()}})
    return {"posted": True, "readers": len(rising), "ts": d.get("ts")}



# ------------------------------------------------------------------ owner suggestions

def _size(n) -> str | None:
    try:
        n = int(float(n))
    except (TypeError, ValueError):
        return None
    return "1-50" if n <= 50 else "51-500" if n <= 500 else "500+"


def suggest_owners(cos: list[dict], who: dict[str, dict]) -> dict[str, dict]:
    """For each unowned company: the owner whose companies look most like it (same industry +3, country +1,
    size band +1, summed over their companies); falls back to whoever owns the most companies, or the only owner."""
    owned = [c for c in cos if c.get("owner_id")]
    load: dict[str, int] = {}
    for c in owned:
        load[str(c["owner_id"])] = load.get(str(c["owner_id"]), 0) + 1
    out = {}
    for c in cos:
        if c.get("owner_id"):
            continue
        scores: dict[str, float] = {}
        why: dict[str, int] = {}
        for o in owned:
            pts = (3 if c.get("industry") and o.get("industry") == c["industry"] else 0) \
                + (1 if c.get("country") and o.get("country") == c["country"] else 0) \
                + (1 if _size(c.get("employees")) and _size(o.get("employees")) == _size(c.get("employees")) else 0)
            if pts:
                oid = str(o["owner_id"])
                scores[oid] = scores.get(oid, 0) + pts
                why[oid] = why.get(oid, 0) + 1
        if scores:
            oid = max(scores, key=lambda k: (scores[k], -load.get(k, 0)))
            ind = (c.get("industry") or "").replace("_", " ").title()
            reason = f"owns {why[oid]} similar compan{'y' if why[oid] == 1 else 'ies'}" + (f" ({ind})" if ind else "")
        elif load:
            oid = max(load, key=load.get)
            reason = f"owns the most companies ({load[oid]})"
        elif len(who) == 1:
            oid = next(iter(who))
            reason = "the only owner in HubSpot"
        else:
            continue
        if oid in who:
            out[c["id"]] = {"owner_id": oid, "owner_name": who[oid]["name"], "reason": reason}
    return out


# ------------------------------------------------------------------ digest highlights (AI, with the account's open deals)

async def company_deals(company_id: str) -> list[dict]:
    links = (await _get(f"/crm/v4/objects/companies/{company_id}/associations/deals", {"limit": 20}) or {}).get("results", [])
    out = []
    for link in links[:5]:
        d = await _get(f"/crm/v3/objects/deals/{link['toObjectId']}", {"properties": "dealname,dealstage,amount,closedate"})
        if d:
            out.append((d.get("properties") or {}))
    return out


async def digest_highlight(company: str, company_id: str | None, arts: list[dict]) -> str | None:
    from lib.ai import new_chat, _ai_lock
    from emergentintegrations.llm.chat import UserMessage

    deals = []
    if company_id:
        try:
            deals = await company_deals(company_id)
        except Exception as exc:
            logger.info("deals unavailable for %s: %s", company, exc)
    prompt = (f"Account: {company}\nOpen deals: {deals or 'none recorded'}\nThis week's stories:\n"
              + "\n".join(f"- {a['title']}: {(a.get('summary') or '')[:200]}" for a in arts[:6])
              + "\n\nIn ONE sentence (max 35 words), tell the account owner why this news matters for the deal or relationship "
                "and what to do about it. If there are no deals, frame it for the relationship. No preamble.")
    try:
        async with _ai_lock:
            chat = new_chat(f"digest-{company_id or company}", "You brief B2B account owners on account news. One sentence.")
            return (await chat.send_message(UserMessage(text=prompt))).strip().strip('"')[:300]
    except Exception as exc:
        logger.warning("digest highlight failed: %s", exc)
        return None


# ------------------------------------------------------------------ rising reader follow-up tasks

async def rising_tasks(rows: list[dict]) -> dict:
    """One HubSpot task per rising reader per week, assigned to their company's owner, linked to contact + company."""
    if (await settings()).get("tasks_enabled") is False:
        return {"created": 0, "reason": "off"}
    week_of = (now_utc() - timedelta(days=now_utc().weekday())).strftime("%Y-%m-%d")
    owner_of = {c["id"]: str(c["owner_id"]) for c in await companies() if c.get("owner_id")}
    created, errors = 0, []
    for r in rows:
        u = await db.users.find_one({"user_id": r["user_id"]}, {"_id": 0, "crm_rising_task_week": 1, "crm_profile": 1}) or {}
        if u.get("crm_rising_task_week") == week_of:
            continue
        co = (u.get("crm_profile") or {}).get("company_id")
        jump = f"{r['jump']}× their usual week" if r.get("jump") else "newly active"
        props = {"hs_timestamp": (now_utc() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                 "hs_task_subject": f"Follow up: {r['name']} is a rising BriefStream reader",
                 "hs_task_body": (f"{r['name']} ({r['email']}) engaged {jump}: {r['opens']} opens, {r['clicks']} clicks this week. "
                                  f"Top topics: {', '.join(r.get('top_topics') or []) or 'n/a'}. Good moment to reach out."),
                 "hs_task_status": "NOT_STARTED", "hs_task_priority": "HIGH", "hs_task_type": "TODO"}
        if co and owner_of.get(co):
            props["hubspot_owner_id"] = owner_of[co]
        assoc = [{"to": {"id": r["contact_id"]}, "types": [{"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": 204}]}]
        if co:
            assoc.append({"to": {"id": co}, "types": [{"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": 192}]})
        try:
            task = await _post("/crm/v3/objects/tasks", {"properties": props, "associations": assoc})
            await db.users.update_one({"user_id": r["user_id"]}, {"$set": {"crm_rising_task_week": week_of}})
            await db.crm_tasks.insert_one({"task_id": str(task.get("id")), "user_id": r["user_id"], "reader": r["name"],
                                           "email": r["email"], "company": r.get("company"), "owner_id": props.get("hubspot_owner_id"),
                                           "week_of": week_of, "score_at_task": r.get("score", 0), "created_at": now_utc()})
            created += 1
        except HubSpotError as exc:
            errors.append(str(exc))
    await db.app_settings.update_one({"key": "hubspot"}, {"$set": {"last_tasks_at": now_utc(), "last_tasks_created": created}}, upsert=True)
    return {"created": created, "error": errors[0] if errors else None}



# ------------------------------------------------------------------ deal risk flags

RISK_KINDS = {"layoffs", "leadership_change", "legal_regulatory", "financial_distress", "acquisition", "security_breach",
              "budget_cuts", "other"}
CLOSED_STAGES = {"closedwon", "closedlost"}


async def open_deals(company_id: str) -> list[dict]:
    return [d for d in await company_deals(company_id) if (d.get("dealstage") or "").lower() not in CLOSED_STAGES]


async def deal_risks(cos: list[dict]) -> dict:
    """AI-classify new company-news stories for deal risk (layoffs, leadership change, lawsuits, …). Stories about a
    company with an open deal and medium/high risk are flagged and the company owner is alerted (email + Slack)."""
    arts = await db.articles.find({"crm_companies.0": {"$exists": True}, "crm_risk": None,
                                   "published_at": {"$gte": now_utc() - timedelta(hours=72)}},
                                  {"_id": 0, "id": 1, "title": 1, "summary": 1, "body": 1, "url": 1, "source": 1,
                                   "crm_companies": 1}).to_list(40)
    if not arts:
        return {"checked": 0, "flagged": 0}
    from lib.ai import _chat_json

    prompt = ("For each story, judge whether the news could hurt an open B2B sales deal with the named company "
              "(e.g. layoffs, leadership change, lawsuit or regulator action, financial distress, being acquired, security breach, "
              "budget cuts). Reply with ONLY a JSON array: "
              '[{"i": 0, "level": "high|medium|none", "kind": "layoffs|leadership_change|legal_regulatory|financial_distress|'
              'acquisition|security_breach|budget_cuts|other", "reason": "max 20 words"}]\n\n'
              + "\n".join(f"{i}. [{', '.join(c['name'] for c in a['crm_companies'])}] {a['title']} — "
                          f"{(a.get('summary') or a.get('body') or '')[:300]}" for i, a in enumerate(arts)))
    verdicts = await _chat_json("deal-risk", "You assess news for sales deal risk. Reply with JSON only.", prompt)
    by_i = {int(v["i"]): v for v in (verdicts if isinstance(verdicts, list) else []) if isinstance(v, dict) and "i" in v}
    owner_of = {c["id"]: str(c["owner_id"]) for c in cos if c.get("owner_id")}
    flagged = []
    for i, a in enumerate(arts):
        v = by_i.get(i) or {}
        level = v.get("level") if v.get("level") in ("high", "medium", "none") else "none"
        risk = {"level": level, "kind": v.get("kind") if v.get("kind") in RISK_KINDS else "other",
                "reason": str(v.get("reason") or "")[:200], "checked_at": now_utc(), "deals": []}
        if level != "none":
            for c in a["crm_companies"]:
                try:
                    deals = await open_deals(c["id"])
                except Exception:
                    deals = []
                if deals:
                    risk["deals"] += [{"company_id": c["id"], "company": c["name"], "owner_id": owner_of.get(c["id"]),
                                       "deal": d.get("dealname"), "stage": d.get("dealstage"), "amount": d.get("amount")}
                                      for d in deals]
        risk["at_risk"] = bool(risk["deals"])
        await db.articles.update_one({"id": a["id"]}, {"$set": {"crm_risk": risk}})
        if risk["at_risk"]:
            flagged.append((a, risk))
    if flagged:
        await _alert_risks(flagged)
    return {"checked": len(arts), "flagged": len(flagged)}


def _deal_list(risk: dict, owner_id: str | None = None) -> str:
    return ", ".join(f"{d['deal']} ({d['stage']})" for d in risk["deals"] if owner_id is None or d.get("owner_id") == owner_id)


async def _alert_risks(flagged: list[tuple[dict, dict]]) -> None:
    """Email each affected owner and post one Slack alert tagging them. Each story alerts once."""
    from html import escape
    from emailer import send_email
    from lib import slack

    who = await owners()
    per_owner: dict[str, list] = {}
    for a, risk in flagged:
        for oid in {d["owner_id"] for d in risk["deals"] if d.get("owner_id")}:
            per_owner.setdefault(oid, []).append((a, risk))
    for oid, items in per_owner.items():
        o = who.get(oid)
        if not o:
            continue
        rows = "".join(
            f'<li style="margin:0 0 12px;"><span style="background:{"#C0392B" if r["level"] == "high" else "#D68910"};color:#fff;'
            f'font-size:11px;padding:1px 6px;border-radius:3px;text-transform:uppercase;">{r["level"]} · {escape(r["kind"].replace("_", " "))}</span> '
            f'<a href="{escape(a["url"])}" style="color:#141618;font-weight:bold;">{escape(a["title"])}</a><br>'
            f'<span style="font-size:13px;color:#575E66;">{escape(r["reason"])}</span><br>'
            f'<span style="font-size:13px;color:#2E3338;">Open deals: {escape(_deal_list(r, oid))}</span></li>'
            for a, r in items)
        html = (f'<div style="font-family:Arial,sans-serif;max-width:600px;margin:0 auto;padding:24px;color:#141618;">'
                f'<p style="font-size:11px;letter-spacing:.12em;text-transform:uppercase;color:#C0392B;font-weight:bold;margin:0;">BriefStream · Deal risk</p>'
                f'<h1 style="font-family:Georgia,serif;font-size:22px;margin:8px 0 14px;">News that could affect your open deals</h1>'
                f'<ul style="padding-left:18px;">{rows}</ul></div>')
        try:
            await send_email(to=[o["email"]], subject=f"Deal risk: {items[0][0]['title'][:70]}", html=html,
                             idempotency_key=f"deal-risk-{oid}-{'-'.join(sorted(a['id'][:8] for a, _ in items))}")
        except Exception as exc:
            logger.warning("deal risk email to %s failed: %s", o["email"], exc)
    lines = []
    for a, r in flagged[:6]:
        tags = []
        for oid in {d["owner_id"] for d in r["deals"] if d.get("owner_id")}:
            try:
                tags.append(f"<@{await slack.lookup_user(who[oid]['email'])}>")
            except Exception:
                tags.append((who.get(oid) or {}).get("name", "owner"))
        deals = ", ".join(f"{d['deal']} ({d['stage']})" for d in r["deals"][:3])
        lines.append(f"{'🔴' if r['level'] == 'high' else '🟠'} <{a['url']}|{a['title']}> · {r['kind'].replace('_', ' ')}: {r['reason']}\n"
                     f"   Open deals: {deals} · owner: {', '.join(tags) or 'none'}")
    await slack.post_alert(f"{len(flagged)} stor{'y' if len(flagged) == 1 else 'ies'} may put open deals at risk", lines)
    await db.articles.update_many({"id": {"$in": [a["id"] for a, _ in flagged]}}, {"$set": {"crm_risk_alerted_at": now_utc()}})


# ------------------------------------------------------------------ follow-up task outcomes

async def task_outcomes(days: int = 60) -> dict:
    """Rising-reader tasks: completed in HubSpot or not, and whether the reader stayed engaged
    (last 7 days' score at least half of the score that made them rising)."""
    docs = await db.crm_tasks.find({"created_at": {"$gte": now_utc() - timedelta(days=days)}}, {"_id": 0}).sort("created_at", -1).to_list(200)
    status: dict[str, dict] = {}
    ids = [d["task_id"] for d in docs if d.get("task_id") and d["task_id"] != "None"]
    for k in range(0, len(ids), 100):
        res = await _post("/crm/v3/objects/tasks/batch/read", {"properties": ["hs_task_status", "hs_task_completion_date"],
                                                               "inputs": [{"id": i} for i in ids[k:k + 100]]})
        for t in res.get("results", []):
            status[str(t["id"])] = t.get("properties") or {}
    who = await owners() if docs else {}
    rows = []
    for d in docs:
        p = status.get(d["task_id"]) or {}
        e = await engagement_for(d["user_id"])
        now_score = engagement_score(e)
        rows.append({"task_id": d["task_id"], "reader": d["reader"], "email": d["email"], "company": d.get("company"),
                     "owner": (who.get(d.get("owner_id") or "") or {}).get("name"), "created_at": d["created_at"],
                     "status": p.get("hs_task_status") or ("DELETED" if status and d["task_id"] not in status else "UNKNOWN"),
                     "completed": p.get("hs_task_status") == "COMPLETED", "completed_at": p.get("hs_task_completion_date"),
                     "score_at_task": d.get("score_at_task", 0), "score_now": now_score,
                     "stayed_engaged": now_score >= max(1, d.get("score_at_task", 0) / 2)})

    def rate(xs):
        return round(sum(r["stayed_engaged"] for r in xs) / len(xs), 3) if xs else None
    done = [r for r in rows if r["completed"]]
    open_ = [r for r in rows if not r["completed"]]
    return {"tasks": rows, "total": len(rows), "completed": len(done),
            "stayed_when_completed": rate(done), "stayed_when_open": rate(open_)}
