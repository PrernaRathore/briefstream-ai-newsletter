# BriefStream: AI-Personalised Newsletter Platform

BriefStream is an automated content system. It reads news from dozens of sources every day, removes duplicate stories, scores each one for real significance, and sends every reader their own 8-story morning briefing. No editorial team is involved.

> A B2B company sends one generic newsletter to 10,000 customers (18% open rate, 4% click-through). BriefStream gives each reader a different briefing based on their industry, role and reading history.

## How it works

| Stage | What happens | AI layer |
|---|---|---|
| **1. Ingest** (every 2h) | Live RSS from 8 publications (TechCrunch, The Verge, Ars Technica, BBC, CNBC, Reuters, Hacker News, Yahoo Finance), with a curated seed corpus as fallback. Everything is normalised to title, body, source, URL, author and date. | The LLM tags every article with one of **40 topics**. A decision model rates **urgency** (Breaking / Significant / Background) and **business importance** (0–4). |
| **2. Dedupe** | TF-IDF cosine similarity shortlists likely duplicates. Clusters are merged and the version from the highest-quality source is kept. | The decision model judges *"same underlying story?"*, which catches reworded coverage that headline matching misses. |
| **3. Score & summarise** | Significance = 0.45 × importance + 0.25 × recency + 0.30 × source quality, with a threshold of 72. | The LLM writes a three-sentence factual summary for each story that passes. A **daily AI audit** flags paywalled stories that may be under-scored and opinion pieces that scored too high. |
| **4. Personalise** | Each story is scored against each reader using their chosen topics and keywords, a role-to-topic fit matrix, industry fit, and 30-day click history. The top 8 are picked. | New readers get a **hybrid mix** of global top stories and role-based picks. Each story gets a *"why this matters for you"* note. A **weekly AI review** compares CTR across segments and recommends weight changes. |
| **5. Deliver** (05:00 build, 06:30 send) | HTML email template with summary, source credit, read time and article link. Open-pixel and click-redirect tracking. | Automatic **A/B test** on subject lines, plus CTR by category, by reader tenure, and personalised vs a non-personalised control group. |

## Features
- **Reader app:** sign-in (email/password or Google), onboarding (industry, role, seniority, 40-topic picker), today's briefing filterable by urgency, archive, interest settings with personal reading stats, and thumbs up/down feedback on each story.
- **Ops console (admin):** live pipeline telemetry, run buttons for the full pipeline or any single stage with a streaming run log, "send today's emails", the AI daily audit, the weekly review, A/B and engagement charts, an article feed with filters, and subscriber role management.
- **Scheduling:** platform crons (`.emergent/crons.yml`) call bearer-protected, idempotent webhooks.

## Tech stack
- **Backend:** Python, FastAPI, Pydantic v2, MongoDB (motor), feedparser, httpx
- **AI:** Claude (LLM tagging, summaries, notes, narratives) plus a typed decision model (urgency, importance, duplicate judging)
- **Frontend:** React 19, TypeScript (strict), Vite, Tailwind CSS v4, shadcn/ui, TanStack Query, Recharts
- **Auth:** Clerk · **Email:** Resend-based transactional email · **Scheduling:** cron webhooks

## Project layout
```
backend/
  server.py              FastAPI app; every route under /api
  lib/ingest.py          RSS fetch + normalisation + seed top-up
  lib/dedupe.py          TF-IDF cosine shortlist + AI same-story judge + union-find clustering
  lib/scoring.py         topic tagging, urgency/importance, significance score, summaries
  lib/personalize.py     per-reader ranking, hybrid new-reader strategy, A/B subject variants
  lib/pipeline.py        stage orchestration, daily audit, weekly review, analytics
  lib/render_email.py    HTML briefing email
  lib/topics.py          40-topic taxonomy, role/industry fit, source-quality tiers
  routers/               users, briefings (+ tracking), admin, cron
frontend/src/
  pages/                 Home, Auth, Onboarding, Today, Reader (archive/settings), Admin
  components/            StoryCard, AppShell, auth provider
memory/SPEC.md           living product spec
```

## Running locally
1. Copy `backend/.env.example` to `backend/.env` and fill in the values. You'll need MongoDB, a Clerk app, an LLM key and an email API key.
2. Backend: `cd backend && pip install -r requirements.txt && python seed.py && uvicorn server:app --port 8001 --reload`
3. Frontend: `cd frontend && yarn && yarn dev`. Vite proxies `/api` to the backend.
4. Sign in, complete onboarding, then trigger **Run full pipeline** from `/admin` (admin = `ADMIN_EMAIL`).

> The engagement analytics include a clearly labelled **simulated demo cohort** (40 synthetic readers with modelled opens and clicks). It exists so the A/B, tenure and lift charts have data before real subscriber history builds up. Synthetic readers are never emailed.
