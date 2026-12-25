"""AI layer: batched chat-model calls (topic tagging, summaries, why-lines, narratives)
and Jev typed decisions (urgency + importance, duplicate confirmation)."""

import asyncio
import json
import logging
import os
import re
from collections.abc import Callable

import httpx
from emergentintegrations.llm.chat import LlmChat, UserMessage
from typesafe_sdk import AsyncTypeSafeClient, Choice, Noul, RetryPolicy, Score, TypeSafeAPIError

from lib.topics import TOPIC_SLUGS

logger = logging.getLogger(__name__)

CHAT_MODEL_PROVIDER = "anthropic"
CHAT_MODEL = "claude-sonnet-5-5"

# Free Universal Key plans allow one in-flight model request: serialize every AI call.
_ai_lock = asyncio.Lock()

TOPIC_LIST_TEXT = "\n".join(f"- {slug}: {label}" for slug, label in TOPIC_SLUGS.items())


def _llm_key() -> str:
    return os.environ.get("EMERGENT_LLM_KEY", "")


def new_chat(session_id: str, system_message: str) -> LlmChat:
    return LlmChat(
        api_key=_llm_key(),
        session_id=session_id,
        system_message=system_message,
    ).with_model(CHAT_MODEL_PROVIDER, CHAT_MODEL)


def _extract_json(text: str):
    """Pull the first JSON array/object out of a model reply (handles code fences)."""
    fence = re.search(r"```(?:json)?\s*(.+?)\s*```", text, re.S)
    raw = fence.group(1) if fence else text
    start = min((i for i in (raw.find("["), raw.find("{")) if i >= 0), default=-1)
    if start < 0:
        raise ValueError(f"no json in reply: {text[:120]}")
    opener = raw[start]
    closer = "]" if opener == "[" else "}"
    end = raw.rfind(closer)
    return json.loads(raw[start:end + 1])


async def _chat_json(session_id: str, system: str, prompt: str):
    async with _ai_lock:
        chat = new_chat(session_id, system)
        reply = await chat.send_message(UserMessage(text=prompt))
    return _extract_json(reply)


# ---------------------------------------------------------------- topic tagging

def _topic_prompt(batch: list[dict]) -> str:
    lines = "\n".join(f"{i}. [{a['source']}] {a['title']} — {(a.get('body') or '')[:160]}" for i, a in enumerate(batch))
    return (
        "Classify each news article into exactly one topic slug from this list:\n"
        f"{TOPIC_LIST_TEXT}\n\n"
        "Articles:\n"
        f"{lines}\n\n"
        'Reply with ONLY a JSON array: [{"i": 0, "topic": "<slug>"}, ...] — one entry per article, same order.'
    )


async def tag_topics(articles: list[dict], batch_size: int = 20) -> dict[int, str]:
    """Assign each article a topic slug. Returns {index_in_input: topic}; failures leave gaps."""
    result: dict[int, str] = {}
    for start in range(0, len(articles), batch_size):
        batch = articles[start:start + batch_size]
        try:
            out = await _chat_json(
                f"tag-{start}",
                "You are a precise newsroom classification engine. Answer with valid JSON only.",
                _topic_prompt(batch),
            )
            for row in out:
                i = int(row.get("i", -1))
                topic = row.get("topic")
                if 0 <= i < len(batch) and topic in TOPIC_SLUGS:
                    result[start + i] = topic
        except Exception as exc:
            logger.warning("tag_topics batch failed: %s", exc)
    return result


# ------------------------------------------------------- Jev: urgency + importance

def _jev_client() -> AsyncTypeSafeClient:
    proxy = (os.getenv("INTEGRATION_PROXY_URL") or "https://integrations.emergentagent.com").rstrip("/")
    return AsyncTypeSafeClient(
        api_key=_llm_key(),
        base_url=f"{proxy}/llm/typesafe",
        retry=RetryPolicy(max_retries=2, respect_retry_after=False),
    )


async def decide_urgency_importance(article: dict) -> dict:
    """Jev decision: urgency label + business-importance score (0-4) for one article."""
    state = {
        "title": article.get("title", ""),
        "excerpt": (article.get("body") or "")[:400],
        "source": article.get("source", ""),
        "age_hours": article.get("age_hours", 24),
    }
    try:
        async with _ai_lock:
            r = await _jev_client().system_one(
                model="jev-latest",
                state=state,
                questions={
                    "urgency": Choice(
                        instructions="How urgent is this news for business readers today?",
                        criteria={
                            "breaking": "Developing event in the last hours with market or operational impact",
                            "significant": "Notable development professionals should know this week",
                            "background": "Context, commentary or slow-moving trend",
                        },
                    ),
                    "importance": Score(
                        instructions="How genuinely important is this development for businesses (not just commentary)?",
                        criteria=["routine", "mildly interesting", "notable", "major", "landmark"],
                    ),
                },
            )
        level = max(r.scores["importance"].probabilities, key=lambda k: r.scores["importance"].probabilities[k])
        return {"urgency": r.choices["urgency"].choice, "importance": level}
    except TypeSafeAPIError as exc:
        logger.warning("jev decision failed for %r: %s", article.get("title", "")[:60], exc)
    except Exception as exc:
        logger.warning("jev decision error: %s", exc)
    # Degrade honestly, flagged for the audit trail.
    return {"urgency": "background", "importance": 1, "ai_decided": False}


# ------------------------------------------------------------------ summaries

def _summary_prompt(batch: list[dict]) -> str:
    lines = "\n".join(f"{i}. [{a['source']}] {a['title']}: {(a.get('body') or '')[:400]}" for i, a in enumerate(batch))
    return (
        "Write a clean, factual three-sentence summary for each article, in a consistent professional "
        "briefing tone (no hype, no first person, no emoji). Each sentence under 30 words.\n\n"
        "Articles:\n"
        f"{lines}\n\n"
        'Reply with ONLY a JSON array: [{"i": 0, "summary": "three sentences"}, ...] — one per article, same order.'
    )


async def summarize_articles(articles: list[dict], batch_size: int = 5) -> dict[int, str]:
    result: dict[int, str] = {}
    for start in range(0, len(articles), batch_size):
        batch = articles[start:start + batch_size]
        try:
            out = await _chat_json(
                f"sum-{start}",
                "You are a newsroom briefing editor. Answer with valid JSON only.",
                _summary_prompt(batch),
            )
            for row in out:
                i = int(row.get("i", -1))
                summary = (row.get("summary") or "").strip()
                if 0 <= i < len(batch) and summary:
                    result[start + i] = summary
        except Exception as exc:
            logger.warning("summarize batch failed: %s", exc)
    return result


# ------------------------------------------------------------------ why-lines

async def why_lines(user: dict, articles: list[dict]) -> dict[int, str]:
    prompt = (
        f"Reader profile: role={user.get('job_role') or 'unknown'}, industry={user.get('industry') or 'unknown'}, "
        f"seniority={user.get('seniority') or 'unknown'}, interests={', '.join(user.get('topics') or [])}.\n\n"
        "For each selected briefing story write ONE short sentence (max 16 words) explaining why it matters "
        "to THIS reader specifically. Concrete, not flattery. No emoji.\n\n"
        + "\n".join(f"{i}. [{a['topic']}] {a['title']}" for i, a in enumerate(articles))
        + '\n\nReply with ONLY a JSON array: [{"i": 0, "why": "..."}, ...] — one per story, same order.'
    )
    result: dict[int, str] = {}
    try:
        out = await _chat_json(
            f"why-{user.get('user_id', 'x')[:12]}",
            "You are a personalisation editor. Answer with valid JSON only.",
            prompt,
        )
        for row in out:
            i = int(row.get("i", -1))
            why = (row.get("why") or "").strip()
            if 0 <= i < len(articles) and why:
                result[i] = why
    except Exception as exc:
        logger.warning("why_lines failed: %s", exc)
    return result


# ----------------------------------------------------------------- narratives

async def audit_narrative(stats: dict) -> str:
    prompt = (
        "Write the daily data-pipeline audit for the ops team, 3-4 sentences, plain factual tone. "
        "State how many articles were ingested, how many passed the significance threshold, and call out "
        "the two flagged quality risks below explicitly (potential under-scored stories from paywalled "
        "sources, and opinion/commentary pieces that scored high).\n\n"
        f"Today's stats: {json.dumps(stats)}\n\n"
        "Reply with ONLY the audit paragraph text."
    )
    try:
        async with _ai_lock:
            chat = new_chat("audit-daily", "You write terse, factual daily audits for a data pipeline team.")
            return (await chat.send_message(UserMessage(text=prompt))).strip()
    except Exception as exc:
        logger.warning("audit_narrative failed: %s", exc)
        fallback = (
            f"Ingested {stats.get('ingested_today', 0)} articles today; {stats.get('passed_today', 0)} passed the "
            f"significance threshold. {stats.get('paywalled_misses', 0)} stories from paywalled sources scored below "
            f"threshold and are flagged for review; {stats.get('opinion_over', 0)} opinion pieces scored above it. "
            "(LLM narrative unavailable — rule-based fallback.)"
        )
        return fallback


async def weekly_review_narrative(stats: dict) -> str:
    prompt = (
        "Write the weekly personalisation review, 3-4 sentences: compare click-through across reader segments, "
        "name the strongest and weakest topic groups, then report the automatic weight adjustments that were "
        "just applied (weight_tuning.top_adjustments: segment, topic group, from -> to, observed click rate) and "
        "the projected CTR change for the most-improved segment (weight_tuning.top_projections: ctr -> projected_ctr). "
        "Click rates are clicks per story slot; write them as percentages with one decimal.\n\n"
        f"Weekly stats: {json.dumps(stats)}\n\n"
        "Reply with ONLY the review paragraph text."
    )
    try:
        async with _ai_lock:
            chat = new_chat("review-weekly", "You write terse weekly performance reviews for a personalisation engine.")
            return (await chat.send_message(UserMessage(text=prompt))).strip()
    except Exception as exc:
        logger.warning("weekly_review_narrative failed: %s", exc)
        return (
            f"Personalised CTR averaged {stats.get('overall_ctr', 0):.1%} this week. Strongest segment: "
            f"{stats.get('best_segment', 'n/a')}; weakest: {stats.get('worst_segment', 'n/a')}. "
            "(LLM narrative unavailable — rule-based fallback.)"
        )


async def monthly_summary_narrative(stats: dict) -> str:
    prompt = (
        "Write a monthly summary for a personalised-newsletter team, 4-5 sentences: compare reader segments "
        "(by seniority) across the last four weeks using segments.{first, latest, avg, change}, name the best and "
        "worst segments and the biggest mover, note the overall average CTR, and say what the topic weight changes "
        "(weight_changes) suggest the team should watch next month. Click rates are clicks per story slot; write them "
        "as percentages with one decimal.\n\n"
        f"Four-week stats: {json.dumps(stats, default=str)}\n\nReply with ONLY the summary paragraph."
    )
    try:
        async with _ai_lock:
            chat = new_chat("review-monthly", "You write terse monthly performance summaries for a personalisation engine.")
            return (await chat.send_message(UserMessage(text=prompt))).strip()
    except Exception as exc:
        logger.warning("monthly_summary_narrative failed: %s", exc)
        return (f"Over {stats.get('weekly_reviews', 0)} weekly reviews, CTR averaged {stats.get('avg_overall_ctr', 0):.1%}. "
                f"Best segment: {stats.get('best_segment')}; weakest: {stats.get('worst_segment')}; biggest mover: "
                f"{stats.get('biggest_mover')}. (AI summary unavailable — rule-based fallback.)")
