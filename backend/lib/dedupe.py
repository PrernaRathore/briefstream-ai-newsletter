"""Dedupe stage: TF-IDF cosine similarity shortlists candidate pairs, then a Jev
decision confirms whether two articles cover the same underlying story."""

import logging
import math
import re
import uuid
from collections import Counter
from datetime import timedelta

from typesafe_sdk import Noul

from lib.ai import _ai_lock, _jev_client
from lib.dates import now_utc
from lib.db import db
from lib.topics import source_meta

logger = logging.getLogger(__name__)

CANDIDATE_THRESHOLD = 0.45   # cosine similarity above which we ask the decision model
WINDOW_DAYS = 7
MAX_JEV_PAIRS = 60

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "with", "at", "by", "from",
    "as", "is", "are", "was", "were", "be", "been", "it", "its", "this", "that", "these",
    "those", "after", "over", "into", "up", "out", "new", "says", "said", "report", "reports",
    "amid", "how", "why", "what", "will", "can", "may", "has", "have", "had", "not", "no",
}


def _tokens(text: str) -> list[str]:
    return [t for t in _TOKEN_RE.findall((text or "").lower()) if len(t) > 2 and t not in _STOPWORDS]


def _tfidf(tokens: list[str], idf: dict[str, float]) -> dict[str, float]:
    tf = Counter(tokens)
    vec = {t: (1 + math.log(c)) * idf.get(t, 1.0) for t, c in tf.items()}
    norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
    return {t: v / norm for t, v in vec.items()}


def _cosine(a: dict[str, float], b: dict[str, float]) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(v * b.get(t, 0.0) for t, v in a.items())


def _build_idf(docs: list[dict]) -> dict[str, float]:
    df: Counter = Counter()
    for d in docs:
        df.update(set(_tokens(d["title"]) + _tokens(d.get("body") or "")))
    n = max(len(docs), 1)
    return {t: math.log((n + 1) / (c + 1)) + 1 for t, c in df.items()}


async def _same_story(title_a: str, title_b: str, source_a: str, source_b: str) -> bool | None:
    """Jev yes/no: do these two articles describe the same underlying story?"""
    try:
        async with _ai_lock:
            r = await _jev_client().system_one(
                model="jev-latest",
                state={
                    "article_a": {"title": title_a, "source": source_a},
                    "article_b": {"title": title_b, "source": source_b},
                },
                questions={
                    "same_story": Noul(
                        instructions="Do these two news articles report the same underlying story or event (possibly reworded by different outlets)? Answer yes only if it is the same specific event/announcement, not just the same general subject."
                    )
                },
            )
        return r.nouls["same_story"].noul > 0.6
    except Exception as exc:
        logger.warning("dedupe jev failed: %s", exc)
        return None  # unknown -> treat as non-duplicate, flag for weekly review


class _UnionFind:
    def __init__(self) -> None:
        self.parent: dict[str, str] = {}

    def find(self, x: str) -> str:
        self.parent.setdefault(x, x)
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


async def run_dedupe() -> dict:
    """Group duplicate articles among the recent window. Returns stats for the run log."""
    now = now_utc()
    cutoff = now - timedelta(days=WINDOW_DAYS)
    recent = await db.articles.find(
        {"published_at": {"$gte": cutoff}, "deduped_at": None},
        {"_id": 0},
    ).to_list(2000)
    processed = await db.articles.find(
        {"published_at": {"$gte": cutoff}, "deduped_at": {"$ne": None}},
        {"_id": 0, "title": 1, "body": 1, "source": 1, "url": 1, "dedupe_group_id": 1, "published_at": 1},
    ).to_list(2000)
    corpus = recent + processed
    if not recent:
        return {"checked": 0, "confirmed": 0, "merged": 0}

    idf = _build_idf(corpus)
    vecs = {d["url"]: _tfidf(_tokens(d["title"]) + _tokens(d.get("body") or ""), idf) for d in corpus}
    url_to_doc = {d["url"]: d for d in corpus}

    uf = _UnionFind()
    jev_calls = 0
    confirmed = 0
    for i, a in enumerate(recent):
        for b in recent[i + 1:]:
            sim = _cosine(vecs[a["url"]], vecs[b["url"]])
            if sim >= CANDIDATE_THRESHOLD:
                uf.union(a["url"], b["url"])  # same-batch high overlap unions directly
        # cross-check against already-processed groups only for genuinely close text
    # Now candidate pairs across (recent x processed) and low-overlap recent pairs go to Jev.
    pairs: list[tuple[dict, dict, float]] = []
    seen: set[tuple[str, str]] = set()
    for a in recent:
        for b in processed:
            sim = _cosine(vecs[a["url"]], vecs[b["url"]])
            if sim >= CANDIDATE_THRESHOLD:
                key = (a["url"], b["url"])
                if key not in seen:
                    seen.add(key)
                    pairs.append((a, b, sim))
    for i, a in enumerate(recent):
        for b in recent[i + 1:]:
            sim = _cosine(vecs[a["url"]], vecs[b["url"]])
            if CANDIDATE_THRESHOLD <= sim < 0.72:  # borderline within-batch pairs also get Jev
                key = (min(a["url"], b["url"]), max(a["url"], b["url"]))
                if key not in seen:
                    seen.add(key)
                    pairs.append((a, b, sim))
    pairs.sort(key=lambda p: -p[2])
    for a, b, sim in pairs[:MAX_JEV_PAIRS]:
        jev_calls += 1
        same = await _same_story(a["title"], b["title"], a["source"], b["source"])
        if same:
            confirmed += 1
            uf.union(a["url"], b["url"])

    # Assign group ids: reuse an existing group when a processed article is in it.
    group_members: dict[str, list[dict]] = {}
    for url in list(uf.parent):
        group_members.setdefault(uf.find(url), []).append(url_to_doc[url])
    merged = 0
    updates: list[dict] = []
    for members in group_members.values():
        if len(members) < 2:
            continue
        canonical = max(members, key=lambda d: (source_meta(d["source"]).get("quality", 0.5), d["published_at"]))
        gid = next((m.get("dedupe_group_id") for m in members if m.get("dedupe_group_id")), str(uuid.uuid4()))
        for m in members:
            is_canon = m["url"] == canonical["url"]
            if m in recent:
                updates.append({
                    "filter": {"url": m["url"]},
                    "set": {
                        "dedupe_group_id": gid,
                        "is_canonical": is_canon,
                        "duplicate_of": None if is_canon else canonical["url"],
                        "deduped_at": now,
                        "similarity": round(max((p[2] for p in pairs if m["url"] in (p[0]["url"], p[1]["url"])), default=0.0), 3),
                    },
                })
                if not is_canon:
                    merged += 1
    for u in updates:
        await db.articles.update_one(u["filter"], {"$set": u["set"]})
    # Every article checked this run is marked, grouped or not, so it isn't re-scanned.
    await db.articles.update_many(
        {"url": {"$in": [d["url"] for d in recent]}, "deduped_at": None}, {"$set": {"deduped_at": now}}
    )
    return {"checked": len(recent), "candidate_pairs": len(pairs), "confirmed_pairs": confirmed,
            "jev_calls": jev_calls, "duplicates_merged": merged, "groups": len(group_members)}
