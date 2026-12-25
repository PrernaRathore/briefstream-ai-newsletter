"""Auto weight tuning: every weekly review recomputes per-segment topic-group weights
from observed click-through, nudges them halfway toward the observed lift, and stores
them in `segment_weights`. The briefing ranker reads them (personalize.score_article).

Segment = seniority × industry (e.g. "vp|finance"); a seniority-wide fallback
("vp|*") covers segments without enough history. Weights live in [0.5, 2.0]."""

from datetime import timedelta

from lib.dates import now_utc
from lib.db import db
from lib.topics import INDUSTRIES, SENIORITY, TOPIC_GROUPS

WINDOW_DAYS = 14
MIN_SLOTS = 30          # story slots a segment×group needs before its weight moves
PRIOR = 20              # pseudo-slots pulling a group's CTR toward the segment average
LEARNING_RATE = 0.5     # move halfway toward the observed lift each week
VOTE_WEIGHT = 0.3       # how far "more / less of this" votes can bend the click-based target (±30%)
VOTE_PRIOR = 2          # pseudo-votes: a single vote barely moves anything
W_MIN, W_MAX = 0.5, 2.0

_SEN = {s["slug"]: s["label"] for s in SENIORITY}
_IND = {i["slug"]: i["label"] for i in INDUSTRIES}


def segment_keys(user: dict) -> tuple[str, str]:
    sen = user.get("seniority") or "unknown"
    return f"{sen}|{user.get('industry') or 'unknown'}", f"{sen}|*"


def segment_label(key: str) -> str:
    sen, ind = key.split("|", 1)
    return f"{_SEN.get(sen, sen)} · {'all industries' if ind == '*' else _IND.get(ind, ind)}"


async def weights_for(user: dict) -> dict[str, float]:
    """{topic_group: weight} for this reader: exact segment first, then seniority-wide."""
    exact, wide = segment_keys(user)
    docs = await db.segment_weights.find({"segment": {"$in": [exact, wide]}}, {"_id": 0}).to_list(40)
    out: dict[str, float] = {}
    for d in sorted(docs, key=lambda d: d["segment"] == exact):  # exact overrides wide
        out[d["topic_group"]] = d["weight"]
    return out


def topic_weight(weights: dict[str, float] | None, topic: str) -> float:
    if not weights:
        return 1.0
    return weights.get(TOPIC_GROUPS.get(topic, ""), 1.0)


async def tune_weights() -> dict:
    """Recompute weights from the last 14 days of sends and clicks. Returns a summary."""
    now = now_utc()
    since = now - timedelta(days=WINDOW_DAYS)
    briefs = await db.briefings.find(
        {"status": "sent", "sent_at": {"$gte": since}}, {"_id": 0, "id": 1, "user_id": 1, "stories": 1}
    ).to_list(10000)
    users = await db.users.find({}, {"_id": 0, "user_id": 1, "seniority": 1, "industry": 1}).to_list(10000)
    keys_of = {u["user_id"]: segment_keys(u) for u in users}

    aids = list({s["article_id"] for b in briefs for s in b.get("stories", [])})
    group_of: dict[str, str] = {}
    if aids:
        for d in await db.articles.find({"id": {"$in": aids}}, {"_id": 0, "id": 1, "topic": 1}).to_list(len(aids)):
            group_of[d["id"]] = TOPIC_GROUPS.get(d.get("topic") or "", "")

    slots: dict[str, dict[str, int]] = {}
    clicks: dict[str, dict[str, int]] = {}
    brief_user = {}
    for b in briefs:
        brief_user[b["id"]] = b["user_id"]
        for key in keys_of.get(b["user_id"], ()):
            for s in b.get("stories", []):
                g = group_of.get(s["article_id"])
                if g:
                    slots.setdefault(key, {}).setdefault(g, 0)
                    slots[key][g] += 1

    seen: set[tuple[str, str]] = set()
    click_docs = await db.events.find(
        {"type": "click", "created_at": {"$gte": since}}, {"_id": 0, "briefing_id": 1, "article_id": 1}
    ).to_list(50000)
    for c in click_docs:
        pair = (c.get("briefing_id"), c.get("article_id"))
        uid = brief_user.get(c.get("briefing_id"))
        g = group_of.get(c.get("article_id"))
        if pair in seen or not uid or not g:
            continue
        seen.add(pair)
        for key in keys_of.get(uid, ()):
            clicks.setdefault(key, {}).setdefault(g, 0)
            clicks[key][g] += 1

    votes: dict[str, dict[str, list[int]]] = {}  # key -> group -> [more, less]
    vote_docs = await db.events.find(
        {"type": "feedback", "created_at": {"$gte": since}}, {"_id": 0, "user_id": 1, "topic": 1, "value": 1}
    ).to_list(50000)
    for v in vote_docs:
        g = TOPIC_GROUPS.get(v.get("topic") or "")
        if not g:
            continue
        for key in keys_of.get(v["user_id"], ()):
            mv = votes.setdefault(key, {}).setdefault(g, [0, 0])
            mv[0 if v.get("value") == "more" else 1] += 1

    existing = {(d["segment"], d["topic_group"]): d["weight"]
                for d in await db.segment_weights.find({}, {"_id": 0}).to_list(5000)}
    locked = {d["segment"] for d in await db.segment_stats.find({"locked": True}, {"_id": 0, "segment": 1}).to_list(500)}
    adjustments: list[dict] = []
    segments_out: list[dict] = []
    for key, by_group in slots.items():
        if key in locked:
            continue  # an admin froze this segment: keep its weights exactly as they are
        total_slots = sum(by_group.values())
        total_clicks = sum(clicks.get(key, {}).values())
        if total_slots < MIN_SLOTS or total_clicks == 0:
            continue
        avg = total_clicks / total_slots
        changed = {}
        group_ctr = {}
        for g, n in by_group.items():
            k = clicks.get(key, {}).get(g, 0)
            ctr = (k + PRIOR * avg) / (n + PRIOR)  # smoothed toward the segment average
            group_ctr[g] = ctr
            if n < MIN_SLOTS:
                continue
            old = existing.get((key, g), 1.0)
            vm, vl = votes.get(key, {}).get(g, [0, 0])
            vote_score = (vm - vl) / (vm + vl + VOTE_PRIOR)  # -1..1, damped for few votes
            target = min(max((ctr / avg) * (1 + VOTE_WEIGHT * vote_score), W_MIN), W_MAX)
            new = round(min(max(old + LEARNING_RATE * (target - old), W_MIN), W_MAX), 3)
            changed[g] = (old, new, n, k / n)
            await db.segment_weights.update_one(
                {"segment": key, "topic_group": g},
                {"$set": {"weight": new, "prev_weight": old, "ctr": round(k / n, 4), "slots": n,
                          "clicks": k, "votes_more": vm, "votes_less": vl, "updated_at": now}},
                upsert=True,
            )
            if abs(new - old) >= 0.02:
                adjustments.append({"segment": segment_label(key), "topic_group": g, "from": old,
                                    "to": new, "ctr": round(k / n, 4), "slots": n, "votes_more": vm, "votes_less": vl})
        if not changed:
            continue
        # Projection: slot share shifts in proportion to the weight change.
        share = {g: n / total_slots for g, n in by_group.items()}
        ratio = {g: (changed[g][1] / changed[g][0]) if g in changed else 1.0 for g in by_group}
        norm = sum(share[g] * ratio[g] for g in by_group) or 1.0
        projected = sum(share[g] * ratio[g] / norm * group_ctr[g] for g in by_group)
        segments_out.append({"segment": key, "label": segment_label(key), "slots": total_slots,
                             "ctr": round(avg, 4), "projected_ctr": round(projected, 4)})
        await db.segment_stats.update_one(
            {"segment": key},
            {"$set": {"label": segment_label(key), "slots": total_slots, "ctr": round(avg, 4),
                      "projected_ctr": round(projected, 4), "updated_at": now}},
            upsert=True,
        )

    await snapshot_history(now)
    adjustments.sort(key=lambda a: -abs(a["to"] - a["from"]))
    segments_out.sort(key=lambda s: -(s["projected_ctr"] - s["ctr"]))
    return {
        "segments_locked": len(locked),
        "segments_tuned": len(segments_out),
        "weights_changed": len(adjustments),
        "top_adjustments": adjustments[:6],
        "top_projections": segments_out[:4],
    }


LEAN_THRESHOLD = 0.05  # a weight counts as a lean once it is ≥5% away from neutral


async def leaning_for(user: dict) -> dict:
    """Plain summary of the tuned weights the ranker applies to this reader."""
    exact, wide = segment_keys(user)
    docs = await db.segment_weights.find({"segment": {"$in": [exact, wide]}}, {"_id": 0}).to_list(40)
    exact_docs = [d for d in docs if d["segment"] == exact]
    used, level = (exact, "segment") if exact_docs else (wide, "seniority")
    merged: dict[str, dict] = {}
    for d in sorted(docs, key=lambda d: d["segment"] == exact):  # exact overrides wide, as in weights_for
        merged[d["topic_group"]] = d
    toward = sorted((d for d in merged.values() if d["weight"] >= 1 + LEAN_THRESHOLD), key=lambda d: -d["weight"])
    away = sorted((d for d in merged.values() if d["weight"] <= 1 - LEAN_THRESHOLD), key=lambda d: d["weight"])
    updated = max((d["updated_at"] for d in merged.values() if d.get("updated_at")), default=None)
    out = {
        "tuned": bool(merged),
        "segment_label": segment_label(used),
        "level": level,
        "toward": [{"topic_group": d["topic_group"], "weight": d["weight"]} for d in toward[:3]],
        "away": [{"topic_group": d["topic_group"], "weight": d["weight"]} for d in away[:2]],
        "updated_at": updated,
    }
    out["sentence"] = leaning_sentence(out)
    return out


def _join(xs: list[str]) -> str:
    return xs[0] if len(xs) == 1 else f"{', '.join(xs[:-1])} and {xs[-1]}"


def leaning_sentence(lean: dict) -> str:
    """The one-line explainer shown on /today and at the top of the morning email."""
    toward = [t["topic_group"] for t in lean["toward"]]
    away = [t["topic_group"] for t in lean["away"]]
    if not lean["tuned"] or not (toward or away):
        return "Your briefing is balanced across topics for now. It's re-tuned every Monday from what readers like you click."
    label = lean["segment_label"]
    who = f"{label} readers" if lean["level"] == "segment" else f"{label.split(' · ')[0]} readers across industries"
    parts = []
    if toward:
        parts.append(f"leans toward {_join(toward)}")
    if away:
        parts.append(f"{'and away from' if toward else 'leans away from'} {_join(away)}")
    return f"Your briefing {' '.join(parts)}, based on what {who} clicked over the last two weeks."



async def snapshot_history(at) -> int:
    """One history point per segment per tuning run (locked segments included, frozen values)."""
    stats = await db.segment_stats.find({}, {"_id": 0}).to_list(500)
    weights = await db.segment_weights.find({}, {"_id": 0, "segment": 1, "topic_group": 1, "weight": 1}).to_list(5000)
    by_seg: dict[str, dict[str, float]] = {}
    for w in weights:
        by_seg.setdefault(w["segment"], {})[w["topic_group"]] = w["weight"]
    docs = [{"segment": s["segment"], "at": at, "ctr": s["ctr"], "projected_ctr": s["projected_ctr"],
             "locked": bool(s.get("locked")), "weights": by_seg.get(s["segment"], {})}
            for s in stats if by_seg.get(s["segment"])]
    if docs:
        await db.weight_history.insert_many(docs)
    return len(docs)
