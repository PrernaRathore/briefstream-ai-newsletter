# BriefStream — AI-personalised newsletter platform (SPEC)

## What it does
Automated content system: ingests news (live RSS from 8 publications + curated seed corpus fallback) every 2h,
AI-tags each article into one of 40 topics, rates urgency (breaking/significant/background) and business
importance, removes duplicate stories (TF-IDF cosine shortlist + Jev "same story?" judge), scores
significance (0.45 importance + 0.25 recency + 0.30 source quality; threshold 72), writes 3-sentence AI
summaries, and assembles a unique 8-story briefing per reader with "why this matters for you" notes.
Briefings are emailed (Emergent managed email, from "BriefStream") with click/open tracking, A/B subject variants.

## AI layers
- Topic tagging, summaries, why-notes, daily audit, weekly review: Claude (claude-sonnet-5-5) via EMERGENT_LLM_KEY (lib/ai.py).
- Urgency + importance, duplicate confirmation: Jev decision model (typesafe-sdk).
- All AI calls serialized with one asyncio lock (free plan = 1 in-flight request).

## Roles / auth
- Clerk (Emergent-managed), email+password and Google. `/sign-in`, `/sign-up`.
- Roles in `users` collection: `admin` | `member`. First admin = ADMIN_EMAIL (prernar55@gmail.com) on first verified sign-in.
- Admin-only: `/admin` page, `/api/admin/*`, `/api/users*`. Members only see their own briefings (404 otherwise).

## Data model (Mongo)
- users {user_id, email, name, role, env, industry, job_role, seniority, topics[], keywords[], onboarding_complete, synthetic, cohort_group}
- articles {id, title, body, source, url(unique), author, published_at, kind(news|opinion), paywalled, is_seed, topic, urgency, importance(0-4), significance_score, passed, summary, read_time_min, dedupe_group_id, is_canonical, duplicate_of}
- briefings {id, user_id, date (unique per user/day), subject, variant a|b, stories[{article_id, position, why}], status generated|sent, synthetic}
- events {user_id, briefing_id, article_id, topic, type open|click|feedback}
- pipeline_runs, audits (one/day), insights (weekly), cron_deliveries (idempotency)

## Key flows
1. Reader: sign up → /onboarding (industry, role, seniority, ≥3 of 40 topics) → /today (8 stories, generated on first view) → /archive, /briefings/:id, /settings (edit interests, own stats). Thumbs feedback per story.
2. Admin: /admin ops console — telemetry, 5-stage pipeline with "Run full pipeline" / per-stage run buttons + live run log, "Send today's emails", AI daily audit, weekly review, A/B chart, CTR by topic, personalised vs control, tenure CTR, article feed table (filters), subscriber role management.
3. Crons (.emergent/crons.yml → POST /api/cron/{ingest|generate|deliver|weekly}, bearer WEBHOOK_CRON_SECRET): ingest every 2h, generate 05:00 UTC, deliver 06:30 UTC, weekly review Monday 07:00 UTC.

## Seed facts
- `python seed.py` loads ~78 curated seed articles (8 duplicate clusters, 3 opinion pieces, paywalled sources).
- SIMULATED demo cohort: 40 synthetic users `demo_000..demo_039` (synthetic=True, no email, never sent mail) with ~14 days of sent briefings + modelled opens/clicks; created automatically after the first score stage. 1 in 4 is a non-personalised "control".
- Real subscribers only get email for briefings where synthetic != True.
