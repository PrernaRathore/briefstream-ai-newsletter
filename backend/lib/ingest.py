"""Ingest stage: live RSS pulls + seed-corpus top-up, normalised into `articles`."""

import asyncio
import logging
import re
import uuid
from datetime import timedelta
from html import unescape

import feedparser
import httpx
from starlette.concurrency import run_in_threadpool

from lib.dates import now_utc
from lib.db import db
from lib.topics import source_meta

logger = logging.getLogger(__name__)

FEEDS: list[tuple[str, str]] = [
    ("https://techcrunch.com/feed/", "TechCrunch"),
    ("https://www.theverge.com/rss/index.xml", "The Verge"),
    ("https://feeds.arstechnica.com/arstechnica/index", "Ars Technica"),
    ("https://feeds.bbci.co.uk/news/business/rss.xml", "BBC Business"),
    ("https://www.cnbc.com/id/100003114/device/rss/rss.html", "CNBC"),
    ("https://hnrss.org/frontpage", "Hacker News"),
    ("https://finance.yahoo.com/news/rssindex", "Yahoo Finance"),
    ("https://www.reuters.com/rssFeed/businessNews", "Reuters"),
]

MAX_PER_FEED = 8
RECENT_WINDOW = timedelta(hours=48)
UA = "BriefStreamBot/1.0 (+https://briefstream.app)"


def _strip_html(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw or "")
    text = unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def _entry_date(entry) -> object:
    for key in ("published_parsed", "updated_parsed"):
        val = getattr(entry, key, None)
        if val:
            try:
                from calendar import timegm
                from datetime import datetime, timezone
                return datetime.fromtimestamp(timegm(val), tz=timezone.utc).replace(tzinfo=None)
            except Exception:
                continue
    return now_utc()


def _parse_feed(content: bytes, source: str) -> list[dict]:
    parsed = feedparser.parse(content)
    out: list[dict] = []
    cutoff = now_utc() - RECENT_WINDOW
    for entry in parsed.entries[:MAX_PER_FEED * 2]:
        title = _strip_html(getattr(entry, "title", ""))
        if not title:
            continue
        link = getattr(entry, "link", "")
        if not link.startswith("http"):
            continue
        published = _entry_date(entry)
        if published < cutoff:
            continue
        body = _strip_html(getattr(entry, "summary", "") or getattr(entry, "description", ""))[:500]
        author = getattr(entry, "author", None) or source
        out.append({
            "title": title,
            "body": body,
            "source": source,
            "url": link.split("?")[0],
            "author": author,
            "published_at": published,
            "kind": "news",
            "paywalled": bool(source_meta(source).get("paywalled", False)),
            "is_seed": False,
        })
        if len(out) >= MAX_PER_FEED:
            break
    return out


async def _fetch_one(url: str, source: str) -> list[dict]:
    async with httpx.AsyncClient(timeout=10, follow_redirects=True, headers={"User-Agent": UA}) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        content = resp.content
    return await run_in_threadpool(_parse_feed, content, source)


async def fetch_rss(extra: list[tuple[str, str]] | None = None) -> tuple[list[dict], int, int]:
    """Fetch all feeds (built-in + team source ideas) concurrently; returns (docs, feeds_ok, feeds_failed)."""
    builtin = {u for u, _ in FEEDS}
    tasks = [_fetch_one(url, source) for url, source in FEEDS + [e for e in (extra or []) if e[0] not in builtin]]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    docs: list[dict] = []
    ok = failed = 0
    for res in results:
        if isinstance(res, Exception):
            failed += 1
            logger.info("feed failed: %s", res)
            continue
        ok += 1
        docs.extend(res)
    return docs, ok, failed


async def insert_articles(docs: list[dict]) -> int:
    """Insert new articles, skipping ones whose URL is already known."""
    if not docs:
        return 0
    urls = [d["url"] for d in docs]
    existing = await db.articles.find({"url": {"$in": urls}}, {"url": 1}).to_list(len(urls))
    known = {e["url"] for e in existing}
    fresh = []
    for d in docs:
        if d["url"] in known:
            continue
        known.add(d["url"])  # also dedupe within the batch
        fresh.append({
            "id": str(uuid.uuid4()),
            "title": d["title"],
            "body": d["body"],
            "source": d["source"],
            "url": d["url"],
            "author": d["author"],
            "published_at": d["published_at"],
            "kind": d.get("kind", "news"),
            "paywalled": d.get("paywalled", False),
            "is_seed": d.get("is_seed", False),
            "topic": None,
            "urgency": None,
            "importance": None,
            "significance_score": None,
            "passed": None,
            "summary": None,
            "read_time_min": None,
            "dedupe_group_id": None,
            "is_canonical": True,
            "duplicate_of": None,
            "similarity": None,
            "deduped_at": None,
            "tagged_at": None,
            "scored_at": None,
            "ingested_at": now_utc(),
        })
    if fresh:
        try:
            await db.articles.insert_many(fresh, ordered=False)
        except Exception as exc:  # duplicate urls from a concurrent ingest are fine
            logger.info("insert_articles partial: %s", exc)
    return len(fresh)


async def top_up_from_seed(limit: int = 3) -> int:
    """Insert a few untouched seed stories so there is always fresh content to process."""
    from lib.seed_corpus import corpus_docs

    existing = await db.articles.find({"is_seed": True}, {"cluster_hint": 1}).to_list(500)
    inserted_clusters = {e.get("cluster_hint") for e in existing}
    inserted_titles = {e.get("title") for e in await db.articles.find({"is_seed": True}, {"title": 1}).to_list(500)}
    pool = [d for d in corpus_docs() if d["title"] not in inserted_titles]
    if not pool:
        return 0
    # Prefer stories whose cluster is entirely new (keeps duplicate groups forming naturally).
    pool.sort(key=lambda d: 0 if d.get("cluster_hint") in inserted_clusters else 1)
    return await insert_articles(pool[:limit])


async def run_ingest() -> dict:
    """One ingest cycle: live RSS + seed top-up. Returns stats for the run log."""
    from lib.sheets import sync_source_ideas
    from lib.sheets import auto_decide_trials
    try:
        await auto_decide_trials()  # keep/drop source trials whose week is up (posts to Slack)
    except Exception as exc:
        logger.warning("auto trial decisions failed: %s", exc)
    extra = await sync_source_ideas()  # team-suggested feeds from the analytics sheet; never raises
    docs, feeds_ok, feeds_failed = await fetch_rss(extra)
    live_inserted = await insert_articles(docs)
    top_up = 0
    if live_inserted < 12:
        top_up = await top_up_from_seed(limit=3)
    stats = {
        "feeds_ok": feeds_ok,
        "feeds_failed": feeds_failed,
        "team_sources": len(extra),
        "fetched_live": len(docs),
        "inserted_live": live_inserted,
        "inserted_seed_topup": top_up,
        "inserted_total": live_inserted + top_up,
    }
    logger.info("ingest: %s", stats)
    return stats
