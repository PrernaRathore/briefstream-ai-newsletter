"""Weekly analytics export to a Google Sheet through the builder's Google Sheets connection.
SHEETS_CONNECTION_ID in backend/.env names the connection; the sheet is created from /admin."""

import logging
import os
import time
from datetime import datetime
from urllib.parse import quote

import httpx

from lib.dates import now_utc
from lib.db import db

logger = logging.getLogger(__name__)
API = "https://sheets.googleapis.com/v4/spreadsheets"
_tok: tuple[str, float] = ("", 0.0)

TABS = {
    "Weekly": ["Week of", "Review run (UTC)", "Overall CTR", "Best segment", "Worst segment",
               "Segments tuned", "Segments locked", "Weights changed", "AI review"],
    "Weight changes": ["Week of", "Review run (UTC)", "Segment", "Topic group", "From", "To", "Change",
                       "Segment CTR", "More votes", "Less votes"],
    "Segment CTR": ["Week of", "Review run (UTC)", "Seniority", "CTR"],
    "Monthly summary": ["Month", "Period", "Weekly reviews", "Avg overall CTR", "Best segment", "Worst segment",
                        "Segment CTR (first → latest)", "AI summary", "Written (UTC)"],
    "Source ideas": ["Name", "Feed URL", "Notes", "Status (filled by BriefStream)", "Checked (UTC)", "Quality (30d, 0-100)"],
    "Source suggestions": ["Name", "Feed URL", "Why (AI)", "Similar to", "Stories found", "Suggested (UTC)"],
}
PERCENT_COLS = {"Weekly": [2], "Weight changes": [6, 7], "Segment CTR": [3], "Monthly summary": [3]}
MAX_CUSTOM_SOURCES = 20


class SheetsError(Exception):
    pass


def configured() -> bool:
    return bool(os.environ.get("SHEETS_CONNECTION_ID"))


async def _token(fresh: bool = False) -> str:
    global _tok
    if _tok[0] and not fresh and time.time() < _tok[1] - 60:
        return _tok[0]
    cid = os.environ.get("SHEETS_CONNECTION_ID")
    if not cid:
        raise SheetsError("Google Sheets is not connected")
    base = (os.environ.get("INTEGRATION_PROXY_URL") or "").strip() or "https://integrations.emergentagent.com"
    async with httpx.AsyncClient(timeout=15) as c:
        r = await c.post(f"{base.rstrip('/')}/connectors/v2/access-token",
                         headers={"Authorization": f"Bearer {os.environ.get('EMERGENT_LLM_KEY', '')}"},
                         json={"connection_id": cid})
    body = r.json() if r.content else {}
    if r.status_code != 200:
        raise SheetsError(body.get("message") or f"Google Sheets connection unavailable ({r.status_code})")
    try:
        exp = datetime.fromisoformat(body["expires_at"].replace("Z", "+00:00")).timestamp()
    except (KeyError, AttributeError, ValueError):
        exp = time.time() + 300
    _tok = (body["access_token"], exp)
    return _tok[0]


async def _call(method: str, url: str, **kwargs) -> dict:
    for fresh in (False, True):
        tok = await _token(fresh)
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.request(method, url, headers={"Authorization": f"Bearer {tok}"}, **kwargs)
        if r.status_code != 401:
            break
    if r.status_code >= 400:
        try:
            msg = r.json()["error"]["message"]
        except Exception:
            msg = r.text[:200]
        if r.status_code in (403, 404):
            msg = f"the analytics sheet can't be reached ({msg})"
        raise SheetsError(msg)
    return r.json() if r.content else {}


async def check() -> bool:
    try:
        await _token()
        return True
    except Exception:
        return False


async def settings() -> dict:
    return await db.app_settings.find_one({"key": "sheets"}, {"_id": 0}) or {"key": "sheets"}


async def create_sheet(who: str) -> dict:
    """Create the analytics spreadsheet: three tabs with headers, % formats and a CTR line chart."""
    created = await _call("POST", API, json={
        "properties": {"title": "BriefStream weekly analytics"},
        "sheets": [{"properties": {"title": t, "gridProperties": {"frozenRowCount": 1}}} for t in TABS],
    })
    sid = created["spreadsheetId"]
    ids = {s["properties"]["title"]: s["properties"]["sheetId"] for s in created["sheets"]}
    await _call("POST", f"{API}/{sid}/values:batchUpdate", json={
        "valueInputOption": "RAW",
        "data": [{"range": f"'{t}'!A1", "values": [h]} for t, h in TABS.items()],
    })
    reqs: list = _format_reqs(ids)
    for t in TABS:
        reqs.append({"repeatCell": {"range": {"sheetId": ids[t], "startRowIndex": 0, "endRowIndex": 1},
                                    "cell": {"userEnteredFormat": {"textFormat": {"bold": True}}},
                                    "fields": "userEnteredFormat.textFormat.bold"}})
    w = ids["Weekly"]
    col = lambda c: {"sourceRange": {"sources": [{"sheetId": w, "startRowIndex": 0, "endRowIndex": 2000,  # noqa: E731
                                                  "startColumnIndex": c, "endColumnIndex": c + 1}]}}
    reqs.append({"addChart": {"chart": {
        "spec": {"title": "Overall click rate by weekly review", "basicChart": {
            "chartType": "LINE", "legendPosition": "NO_LEGEND", "headerCount": 1,
            "axis": [{"position": "BOTTOM_AXIS", "title": "Review run"}, {"position": "LEFT_AXIS", "title": "CTR"}],
            "domains": [{"domain": col(1)}],
            "series": [{"series": col(2), "targetAxis": "LEFT_AXIS"}]}},
        "position": {"overlayPosition": {"anchorCell": {"sheetId": w, "rowIndex": 1, "columnIndex": 10}}}}}})
    await _call("POST", f"{API}/{sid}:batchUpdate", json={"requests": reqs})
    doc = {"key": "sheets", "spreadsheet_id": sid, "url": created.get("spreadsheetUrl"), "auto_export": True,
           "exported_ids": [], "created_by": who, "created_at": now_utc(), "last_error": None}
    await db.app_settings.update_one({"key": "sheets"}, {"$set": doc}, upsert=True)
    return doc


def _format_reqs(ids: dict[str, int]) -> list:
    return [{"repeatCell": {
        "range": {"sheetId": ids[t], "startRowIndex": 1, "startColumnIndex": col, "endColumnIndex": col + 1},
        "cell": {"userEnteredFormat": {"numberFormat": {"type": "PERCENT", "pattern": "0.0%"}}},
        "fields": "userEnteredFormat.numberFormat"}} for t, cols in PERCENT_COLS.items() if t in ids for col in cols]


async def apply_formats(sid: str) -> None:
    """Re-apply % formats: rows inserted by append don't inherit the column format."""
    meta = await _call("GET", f"{API}/{sid}", params={"fields": "sheets.properties(title,sheetId)"})
    ids = {x["properties"]["title"]: x["properties"]["sheetId"] for x in meta.get("sheets", [])}
    await _call("POST", f"{API}/{sid}:batchUpdate", json={"requests": _format_reqs(ids)})


async def ensure_tabs(sid: str) -> None:
    """Add any tab missing from an older sheet (with its header row)."""
    meta = await _call("GET", f"{API}/{sid}", params={"fields": "sheets.properties.title"})
    have = {x["properties"]["title"] for x in meta.get("sheets", [])}
    missing = [t for t in TABS if t not in have]
    if not missing:
        return
    await _call("POST", f"{API}/{sid}:batchUpdate", json={"requests": [
        {"addSheet": {"properties": {"title": t, "gridProperties": {"frozenRowCount": 1}}}} for t in missing]})
    await _call("POST", f"{API}/{sid}/values:batchUpdate", json={
        "valueInputOption": "RAW", "data": [{"range": f"'{t}'!A1", "values": [TABS[t]]} for t in missing]})


async def _append(sid: str, tab: str, rows: list[list]) -> None:
    rng = quote(f"'{tab}'!A1", safe="")
    await _call("POST", f"{API}/{sid}/values/{rng}:append",
                params={"valueInputOption": "USER_ENTERED", "insertDataOption": "INSERT_ROWS"}, json={"values": rows})


def _rows(insight: dict) -> dict[str, list[list]]:
    st = insight.get("stats") or {}
    wt = st.get("weight_tuning") or {}
    week = insight.get("week_of")
    run = insight["created_at"].strftime("%Y-%m-%d %H:%M")
    weekly = [[week, run, st.get("overall_ctr", 0), st.get("best_segment"), st.get("worst_segment"),
               wt.get("segments_tuned", 0), wt.get("segments_locked", 0), wt.get("weights_changed", 0),
               (insight.get("narrative") or "")[:1000]]]
    changes = [[week, run, a.get("segment"), a.get("topic_group"), a.get("from"), a.get("to"),
                round((a["to"] - a["from"]) / a["from"], 4) if a.get("from") else 0, a.get("ctr", 0),
                a.get("votes_more", 0), a.get("votes_less", 0)] for a in wt.get("top_adjustments") or []]
    segs = [[week, run, seg, ctr] for seg, ctr in sorted((st.get("ctr_by_segment") or {}).items())]
    return {"Weekly": weekly, "Weight changes": changes, "Segment CTR": segs}


WEEKLY_TABS = ["Weekly", "Weight changes", "Segment CTR"]


async def sync() -> dict:
    """Append every weekly review not yet in the sheet (oldest first). Records the outcome; raises SheetsError."""
    cfg = await settings()
    if not cfg.get("spreadsheet_id"):
        raise SheetsError("create the analytics sheet first")
    done = set(cfg.get("exported_ids") or [])
    pending = [i for i in await db.insights.find({}, {"_id": 0}).sort("created_at", 1).to_list(500) if i["id"] not in done]
    if not pending:
        return {"exported": 0, "url": cfg.get("url")}
    out: dict[str, list] = {t: [] for t in WEEKLY_TABS}
    for i in pending:
        for t, rows in _rows(i).items():
            out[t] += rows
    try:
        for t, rows in out.items():
            if rows:
                await _append(cfg["spreadsheet_id"], t, rows)
        await apply_formats(cfg["spreadsheet_id"])
    except SheetsError as exc:
        await db.app_settings.update_one({"key": "sheets"}, {"$set": {"last_error": str(exc), "last_error_at": now_utc()}})
        raise
    await db.app_settings.update_one({"key": "sheets"}, {
        "$addToSet": {"exported_ids": {"$each": [i["id"] for i in pending]}},
        "$set": {"last_export_at": now_utc(), "last_week": pending[-1].get("week_of"), "last_error": None}})
    return {"exported": len(pending), "url": cfg.get("url")}


async def auto_sync() -> dict:
    """Called after the weekly review when auto-export is on; never raises."""
    cfg = await settings()
    if not configured() or not cfg.get("spreadsheet_id") or not cfg.get("auto_export"):
        return {"exported": 0, "reason": "auto export off"}
    try:
        res = await sync()
    except Exception as exc:
        logger.warning("sheets export failed: %s", exc)
        return {"exported": 0, "reason": str(exc)}
    month = now_utc().strftime("%Y-%m")
    if month not in (cfg.get("monthly_done") or []):  # first Monday review of a month writes the summary
        try:
            res["monthly"] = await write_monthly_summary()
        except Exception as exc:
            logger.warning("monthly summary failed: %s", exc)
            res["monthly"] = {"written": False, "reason": str(exc)}
    return res


# ------------------------------------------------------------------ monthly AI summary

async def monthly_stats() -> dict:
    """Segments compared across the last four weeks of reviews (latest run per week)."""
    from datetime import timedelta

    since = now_utc() - timedelta(days=28)
    docs = await db.insights.find({"created_at": {"$gte": since}}, {"_id": 0}).sort("created_at", 1).to_list(200)
    by_week: dict[str, dict] = {}
    for d in docs:
        by_week[d["week_of"]] = d  # latest run of each week wins
    weeks = list(by_week.values())
    segs: dict[str, list[float]] = {}
    for w in weeks:
        for seg, ctr in ((w.get("stats") or {}).get("ctr_by_segment") or {}).items():
            segs.setdefault(seg, []).append(ctr)
    compare = {seg: {"first": v[0], "latest": v[-1], "avg": round(sum(v) / len(v), 4), "change": round(v[-1] - v[0], 4)}
               for seg, v in segs.items()}
    overall = [(w.get("stats") or {}).get("overall_ctr", 0) for w in weeks]
    changes = [a for w in weeks for a in ((w.get("stats") or {}).get("weight_tuning") or {}).get("top_adjustments") or []]
    return {
        "period_start": (weeks[0]["week_of"] if weeks else since.strftime("%Y-%m-%d")),
        "period_end": now_utc().strftime("%Y-%m-%d"),
        "weekly_reviews": len(weeks),
        "avg_overall_ctr": round(sum(overall) / len(overall), 4) if overall else 0,
        "segments": compare,
        "best_segment": max(compare, key=lambda k: compare[k]["avg"]) if compare else "n/a",
        "worst_segment": min(compare, key=lambda k: compare[k]["avg"]) if compare else "n/a",
        "biggest_mover": max(compare, key=lambda k: abs(compare[k]["change"])) if compare else "n/a",
        "weight_changes": changes[:12],
    }


async def write_monthly_summary() -> dict:
    """Append an AI-written four-week segment comparison to the Monthly summary tab."""
    from lib.ai import monthly_summary_narrative

    cfg = await settings()
    if not cfg.get("spreadsheet_id"):
        raise SheetsError("create the analytics sheet first")
    sid = cfg["spreadsheet_id"]
    await ensure_tabs(sid)
    st = await monthly_stats()
    if not st["weekly_reviews"]:
        raise SheetsError("no weekly reviews in the last four weeks")
    narrative = await monthly_summary_narrative(st)
    seg_text = "; ".join(f"{k} {v['first'] * 100:.1f}% → {v['latest'] * 100:.1f}%" for k, v in sorted(st["segments"].items()))
    month = now_utc().strftime("%Y-%m")
    row = [month, f"{st['period_start']} → {st['period_end']}", st["weekly_reviews"], st["avg_overall_ctr"],
           st["best_segment"], st["worst_segment"], seg_text, narrative[:2000], now_utc().strftime("%Y-%m-%d %H:%M")]
    await _append(sid, "Monthly summary", [row])
    await apply_formats(sid)
    await db.app_settings.update_one({"key": "sheets"}, {"$addToSet": {"monthly_done": month},
                                                         "$set": {"last_monthly_at": now_utc(), "last_error": None}})
    return {"written": True, "month": month, "summary": narrative}


# ------------------------------------------------------------------ source ideas tab → ingest

async def sync_source_ideas() -> list[tuple[str, str]]:
    """Read the Source ideas tab; check new feed URLs, write a status back, and return the feeds to ingest.
    The sheet is the source of truth: a row deleted from the sheet stops being ingested. Never raises."""
    from lib.ingest import _fetch_one

    cfg = await settings()
    if not configured() or not cfg.get("spreadsheet_id"):
        return []
    sid = cfg["spreadsheet_id"]
    try:
        await ensure_tabs(sid)
        rng = quote("'Source ideas'!A2:E200", safe="")
        rows = (await _call("GET", f"{API}/{sid}/values/{rng}")).get("values", [])
    except Exception as exc:
        logger.warning("source ideas unreadable: %s", exc)
        return [(s["url"], s["name"]) for s in await db.custom_sources.find({"active": True}, {"_id": 0}).to_list(MAX_CUSTOM_SOURCES)]
    known = {s["url"]: s for s in await db.custom_sources.find({"active": True}, {"_id": 0}).to_list(500)}
    active: list[dict] = []
    updates: list[dict] = []
    stamp = now_utc().strftime("%Y-%m-%d %H:%M")
    for idx, r in enumerate(rows):
        r = (r + [""] * 5)[:5]
        name, url, status = r[0].strip(), r[1].strip(), r[3].strip()
        if not url:
            continue
        line = idx + 2
        new_status = status
        if status.startswith(("Paused", "Dropped")):
            continue  # auto-paused / dropped after a trial; clearing the Status cell retries it
        if not url.startswith(("http://", "https://")):
            new_status = "Not added: the Feed URL must start with https://"
        elif len(active) >= MAX_CUSTOM_SOURCES:
            new_status = f"Not added: limit of {MAX_CUSTOM_SOURCES} extra sources reached"
        elif url in known and status.startswith("Added"):
            active.append({**known[url], "name": name or known[url]["name"], "row": line})
        else:
            try:
                docs = await _fetch_one(url, name or url)
                if not docs:
                    raise ValueError("no stories found")
                label = name or url.split("/")[2]
                active.append({"url": url, "name": label, "row": line, "added_at": now_utc()})
                new_status = f"Added: {len(docs)} stories found"
            except Exception as exc:
                new_status = f"Not added: not a readable RSS/Atom feed ({str(exc)[:80]})"
        if new_status != status:
            updates.append({"range": f"'Source ideas'!D{line}:E{line}", "values": [[new_status, stamp]]})
    if updates:
        try:
            await _call("POST", f"{API}/{sid}/values:batchUpdate", json={"valueInputOption": "RAW", "data": updates})
        except Exception as exc:
            logger.warning("source ideas status write failed: %s", exc)
    active_urls = {a["url"] for a in active}
    for a in active:
        await db.custom_sources.update_one({"url": a["url"]}, {"$set": {**a, "active": True, "checked_at": now_utc()}}, upsert=True)
    await db.custom_sources.update_many({"url": {"$nin": list(active_urls)}}, {"$set": {"active": False}})
    try:  # quality score beside each active source (column F) + auto-pause after 2 weeks under 20
        q = {x["url"]: x for x in await source_quality()}
        paused = await _auto_pause(active, q, stamp)
        updates2 = [{"range": f"'Source ideas'!D{a['row']}:E{a['row']}", "values": [[msg, stamp]]} for a, msg in paused]
        if updates2:
            await _call("POST", f"{API}/{sid}/values:batchUpdate", json={"valueInputOption": "RAW", "data": updates2})
            gone = {a["url"] for a, _ in paused}
            active = [a for a in active if a["url"] not in gone]
        score_rows = [{"range": "'Source ideas'!F1", "values": [["Quality (30d, 0-100)"]]}]
        for a in active:
            x = q.get(a["url"])
            if x and a.get("row"):
                score_rows.append({"range": f"'Source ideas'!F{a['row']}",
                                   "values": [[x["score"] if x["score"] is not None else "not enough data yet"]]})
        await _call("POST", f"{API}/{sid}/values:batchUpdate", json={"valueInputOption": "RAW", "data": score_rows})
    except Exception as exc:
        logger.warning("source quality write failed: %s", exc)
    return [(a["url"], a["name"]) for a in active]


LOW_SCORE = 20
LOW_DAYS = 14


async def _auto_pause(active: list[dict], quality: dict, stamp: str) -> list[tuple[dict, str]]:
    """Track how long each source has scored under 20; pause it after two weeks. Returns (source, status) to write."""
    from datetime import timedelta

    paused = []
    for a in active:
        score = (quality.get(a["url"]) or {}).get("score")
        doc = await db.custom_sources.find_one({"url": a["url"]}, {"_id": 0, "low_since": 1}) or {}
        if score is None or score >= LOW_SCORE:
            if doc.get("low_since"):
                await db.custom_sources.update_one({"url": a["url"]}, {"$set": {"low_since": None}})
            continue
        low_since = doc.get("low_since") or now_utc()
        if not doc.get("low_since"):
            await db.custom_sources.update_one({"url": a["url"]}, {"$set": {"low_since": low_since}})
        if low_since <= now_utc() - timedelta(days=LOW_DAYS):
            msg = (f"Paused: quality under {LOW_SCORE} since {low_since.strftime('%Y-%m-%d')} (now {score}). "
                   "Clear this cell to try it again")
            await db.custom_sources.update_one({"url": a["url"]}, {"$set": {"active": False, "paused_at": now_utc(),
                                                                            "low_since": None, "pause_score": score}})
            paused.append((a, msg))
    if paused:
        from lib import slack
        await slack.post_alert(f"Paused {len(paused)} team source{'s' if len(paused) > 1 else ''} for low quality",
                               [f"{a['name']} ({a['url']}) scored under {LOW_SCORE} for two weeks" for a, _ in paused]
                               + ["Clear its Status cell on the Source ideas tab to try it again"])
    return paused



# ------------------------------------------------------------------ source quality score

async def source_quality(days: int = 30, sources: list[dict] | None = None) -> list[dict]:
    """Per active team source: stories ingested, how many made briefings, reader clicks, and a 0-100 score
    (half: share of its stories that made briefings; half: its click rate against the all-source average)."""
    from datetime import timedelta

    since = now_utc() - timedelta(days=days)
    if sources is None:
        sources = await db.custom_sources.find({"active": True}, {"_id": 0}).to_list(50)
    if not sources:
        return []
    briefs = await db.briefings.find({"date": {"$gte": since.strftime("%Y-%m-%d")}}, {"_id": 0, "stories.article_id": 1}).to_list(20000)
    slots_by_article: dict[str, int] = {}
    for b in briefs:
        for st in b.get("stories", []):
            slots_by_article[st["article_id"]] = slots_by_article.get(st["article_id"], 0) + 1
    all_clicks = await db.events.count_documents({"type": "click", "created_at": {"$gte": since}})
    overall_ctr = all_clicks / max(sum(slots_by_article.values()), 1)
    out = []
    for src in sources:
        arts = await db.articles.find({"source": src["name"], "ingested_at": {"$gte": since}}, {"_id": 0, "id": 1, "passed": 1}).to_list(5000)
        ids = [a["id"] for a in arts]
        made = [i for i in ids if slots_by_article.get(i)]
        slots = sum(slots_by_article.get(i, 0) for i in ids)
        clicks = await db.events.count_documents({"type": "click", "article_id": {"$in": ids}}) if ids else 0
        ctr = clicks / slots if slots else 0
        score = None
        if ids:
            inclusion = len(made) / len(ids)
            rel = ctr / overall_ctr if overall_ctr else 0
            score = round(50 * min(inclusion / 0.5, 1) + 50 * min(rel / 1.5, 1))
        out.append({"low_since": src.get("low_since"), "name": src["name"], "url": src["url"], "ingested": len(ids), "passed": sum(1 for a in arts if a.get("passed")),
                    "in_briefings": len(made), "slots": slots, "clicks": clicks, "ctr": round(ctr, 4), "score": score})
    return sorted(out, key=lambda r: -(r["score"] if r["score"] is not None else -1))



# ------------------------------------------------------------------ AI source suggestions

async def suggest_sources(n: int = 8) -> dict:
    """Ask the AI for feeds similar to the best-scoring sources (team sources first, else built-in feeds),
    keep only feeds that actually parse, and write them to the "Source suggestions" tab."""
    import asyncio
    import uuid
    from lib.ai import _chat_json
    from lib.ingest import FEEDS, _fetch_one

    cfg = await settings()
    if not cfg.get("spreadsheet_id"):
        raise SheetsError("create the analytics sheet first")
    team = [x for x in await source_quality() if (x["score"] or 0) >= 40]
    seeds = team[:5]
    basis = "team sources"
    if not seeds:
        builtin = await source_quality(sources=[{"name": nm, "url": u} for u, nm in FEEDS])
        seeds = [x for x in builtin if x["score"] is not None][:5]
        basis = "built-in sources"
    if not seeds:
        raise SheetsError("no source has enough data to compare yet")
    topics: dict[str, list[str]] = {}
    for sd in seeds:
        topics[sd["name"]] = [t for t in await db.articles.distinct("topic", {"source": sd["name"], "passed": True}) if t][:6]
    known = {u for u, _ in FEEDS} | {x["url"] for x in await db.custom_sources.find({}, {"_id": 0, "url": 1}).to_list(500)} \
        | {x["url"] for x in await db.source_suggestions.find({}, {"_id": 0, "url": 1}).to_list(500)}
    prompt = (
        f"These news sources perform best for a business news briefing (score 0-100, click rate, topics):\n"
        + "\n".join(f"- {sd['name']} ({sd['url']}): score {sd['score']}, CTR {sd['ctr'] * 100:.1f}%, topics {topics.get(sd['name'])}"
                    for sd in seeds)
        + f"\n\nSuggest {n + 4} OTHER publications with a public RSS or Atom feed that cover similar ground. Use exact, "
          "currently working feed URLs you are confident about (official publisher feeds). Do not repeat these URLs: "
        + ", ".join(sorted(known)[:40])
        + '\n\nReply with ONLY a JSON array: [{"name": "...", "url": "https://...", "why": "one short sentence", "similar_to": "seed name"}]'
    )
    ideas = await _chat_json("source-suggest", "You recommend real, working RSS feeds for news teams. Reply with JSON only.", prompt)
    ideas = [i for i in (ideas if isinstance(ideas, list) else []) if isinstance(i, dict) and str(i.get("url", "")).startswith("https://")
             and i["url"] not in known][: n + 4]

    async def check(i):
        try:
            return i, len(await _fetch_one(i["url"], i.get("name") or i["url"]))
        except Exception:
            return i, 0
    checked = [(i, c) for i, c in await asyncio.gather(*(check(i) for i in ideas)) if c > 0][:n]
    stamp = now_utc().strftime("%Y-%m-%d %H:%M")
    docs = [{"id": str(uuid.uuid4()), "name": (i.get("name") or "")[:80], "url": i["url"], "why": (i.get("why") or "")[:240],
             "similar_to": i.get("similar_to"), "stories": c, "basis": basis, "status": "suggested", "created_at": now_utc()}
            for i, c in checked]
    if docs:
        await db.source_suggestions.insert_many([d.copy() for d in docs])
        await ensure_tabs(cfg["spreadsheet_id"])
        await _append(cfg["spreadsheet_id"], "Source suggestions",
                      [[d["name"], d["url"], d["why"], d["similar_to"] or "", d["stories"], stamp] for d in docs])
    return {"suggested": len(docs), "checked": len(ideas), "basis": basis}


async def add_suggestion(sug_id: str, trial: bool = False) -> dict:
    """Copy a suggestion onto the Source ideas tab and check it right away so it starts feeding the next ingest.
    trial=True runs it for one week, then the console asks to keep or drop it."""
    from datetime import timedelta

    cfg = await settings()
    if not cfg.get("spreadsheet_id"):
        raise SheetsError("create the analytics sheet first")
    sug = await db.source_suggestions.find_one({"id": sug_id}, {"_id": 0})
    if not sug:
        raise SheetsError("suggestion not found")
    if sug["status"] == "suggested":
        until = now_utc() + timedelta(days=7)
        note = (f"AI suggestion, 1-week trial until {until.strftime('%Y-%m-%d')}: {sug['why']}" if trial
                else f"AI suggestion: {sug['why']}")
        await ensure_tabs(cfg["spreadsheet_id"])
        await _append(cfg["spreadsheet_id"], "Source ideas", [[sug["name"], sug["url"], note]])
        upd = {"status": "trial" if trial else "added", "added_at": now_utc()}
        if trial:
            upd["trial_until"] = until
        await db.source_suggestions.update_one({"id": sug_id}, {"$set": upd})
        sug.update(upd)
        await sync_source_ideas()  # validate + activate now instead of waiting for the next ingest
    return sug


async def trials() -> list[dict]:
    """Running and finished trials with their quality so far."""
    docs = await db.source_suggestions.find({"status": "trial"}, {"_id": 0}).sort("trial_until", 1).to_list(50)
    if not docs:
        return []
    srcs = await db.custom_sources.find({"url": {"$in": [d["url"] for d in docs]}}, {"_id": 0}).to_list(50)
    q = {x["url"]: x for x in await source_quality(days=8, sources=[s_ for s_ in srcs if s_.get("active")])}
    out = []
    for d in docs:
        x = q.get(d["url"]) or {}
        out.append({"id": d["id"], "name": d["name"], "url": d["url"], "trial_until": d["trial_until"],
                    "ended": d["trial_until"] <= now_utc(), "active": any(s_["url"] == d["url"] and s_.get("active") for s_ in srcs),
                    "ingested": x.get("ingested", 0), "in_briefings": x.get("in_briefings", 0), "clicks": x.get("clicks", 0),
                    "score": x.get("score")})
    return out


async def decide_trial(sug_id: str, keep: bool) -> dict:
    """Keep: the source stays as a normal team source. Drop: stop ingesting it and mark its row in the sheet."""
    cfg = await settings()
    sug = await db.source_suggestions.find_one({"id": sug_id, "status": "trial"}, {"_id": 0})
    if not sug:
        raise SheetsError("trial not found")
    score = next((t["score"] for t in await trials() if t["id"] == sug_id), None)
    if not keep:
        rng = quote("'Source ideas'!A2:B200", safe="")
        rows = (await _call("GET", f"{API}/{cfg['spreadsheet_id']}/values/{rng}")).get("values", [])
        line = next((i + 2 for i, r in enumerate(rows) if len(r) > 1 and r[1].strip() == sug["url"]), None)
        if line:
            await _call("POST", f"{API}/{cfg['spreadsheet_id']}/values:batchUpdate", json={"valueInputOption": "RAW", "data": [
                {"range": f"'Source ideas'!D{line}:E{line}", "values": [[
                    f"Dropped after 1-week trial (score {score if score is not None else 'n/a'}). Clear this cell to try it again",
                    now_utc().strftime("%Y-%m-%d %H:%M")]]}]})
        await db.custom_sources.update_one({"url": sug["url"]}, {"$set": {"active": False, "dropped_at": now_utc()}})
    await db.source_suggestions.update_one({"id": sug_id}, {"$set": {"status": "kept" if keep else "dropped",
                                                                     "decided_at": now_utc(), "trial_score": score}})
    return {"id": sug_id, "status": "kept" if keep else "dropped", "score": score}



KEEP_SCORE = 40


async def auto_decide_trials() -> dict:
    """After a trial's week: keep it if its score is 40+, otherwise drop it; post each result to Slack. Never raises."""
    from lib import slack

    if (await settings()).get("auto_trials") is False:
        return {"decided": 0}
    done = []
    for t in await trials():
        if not t["ended"]:
            continue
        keep = t["score"] is not None and t["score"] >= KEEP_SCORE
        try:
            await decide_trial(t["id"], keep)
        except Exception as exc:
            logger.warning("auto trial decision failed for %s: %s", t["name"], exc)
            continue
        await db.source_suggestions.update_one({"id": t["id"]}, {"$set": {"decided_by": "auto"}})
        done.append((t, keep))
    if done:
        await slack.post_alert(f"Source trial results: {sum(k for _, k in done)} kept, {sum(not k for _, k in done)} dropped", [
            f"{'✅ Kept' if keep else '🗑️ Dropped'} *{t['name']}*: score {t['score'] if t['score'] is not None else 'n/a'} "
            f"({t['ingested']} stories, {t['in_briefings']} in briefings, {t['clicks']} clicks)" for t, keep in done
        ] + [f"Rule: keep at {KEEP_SCORE}+ after one week. Dropped rows can be retried by clearing their Status cell."])
    return {"decided": len(done)}
