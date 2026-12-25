# BriefStream

**Created by Prerna Rathore**

BriefStream helps B2B companies replace one generic customer newsletter with an AI-curated, 8-story morning briefing that is personalised for each reader's industry, role, seniority and reading history.

### [▶ Try the Live Demo](https://brief-stream-3.emergent.host) · [🎬 Watch the Demo Video](https://prernarathore.github.io/briefstream-ai-newsletter/)

<!-- DEMO VIDEO LINK: the video plays on GitHub Pages (docs/index.html). If you upload it to YouTube/Loom instead,
     replace BOTH occurrences of the github.io URL (the link above and the thumbnail link below) with that public URL. -->
[![Watch the BriefStream demo (2:53)](docs/media/demo-thumbnail.png)](https://prernarathore.github.io/briefstream-ai-newsletter/)

---

## Try it

**Live app:** https://brief-stream-3.emergent.host

- The landing page and sign-up open in any browser without an account.
- Reading a briefing requires an account. Click **Get your briefing** and sign up with any email address or with Google. Then pick your industry, role, seniority and at least 3 topics, and press **Build my briefing**. Your first 8-story briefing is built on the spot.
- The **Ops console** (pipeline, analytics, tuning and integrations) is limited to the owner's admin account. It's shown in the video and screenshots below.
- No shared demo password is published in this repo.

---

## The problem

A B2B company typically sends the same newsletter to every customer. A CFO in manufacturing and a security engineer at a bank get identical stories, so most of each issue is irrelevant to most readers. Opens and clicks fall, and readers stop paying attention.

**Who it's for**
- **Readers:** busy professionals (executives, finance, security and strategy roles) who want the few stories that matter to their job, without scrolling dozens of sites.
- **The company running it:** marketing and customer teams who want a newsletter people actually read, plus sales teams who want to know which customers are engaged.

**What success looks like**
- Each reader gets 8 stories ranked for *them*, each with an AI summary and a "why this matters for you" line.
- The system learns from clicks and "more / less of this" votes every week, without an editor.
- The ops team can see the pipeline, the results and the tuning, and plug the newsletter into Slack, Google Sheets and HubSpot.

---

## A walkthrough: from raw news to one reader's briefing

**1. News comes in.** Every 2 hours a scheduled job pulls live RSS from TechCrunch, The Verge, Ars Technica, BBC Business, CNBC, Hacker News, Yahoo Finance and Reuters, plus any feeds the team has added through the shared sheet. A curated seed corpus keeps the demo working if feeds are down. AI tags each story with one of 40 topics, rates its urgency (Breaking / Significant / Background) and business importance, merges duplicate coverage, and writes a 3-sentence summary for stories that pass the significance threshold.

![Landing page](docs/screenshots/01-landing.png)

**2. A new reader signs up.** Here the reader's email matches a contact in the company's HubSpot CRM, so their industry, role, seniority and 6 starter topics are pre-filled ("Executive Chairperson at HubSpot" → Technology / Founder-Executive / C-Suite). They can change anything before building the briefing.

![Onboarding pre-filled from HubSpot](docs/screenshots/02-onboarding-hubspot-prefill.png)

**3. Their first briefing is built on the spot.** Today's scored stories are ranked against the reader's topics and keywords, a role-to-topic fit matrix, industry fit, their reader segment's tuned weights and their click history. The top 8 become the briefing. A note explains the tuning, for example "leans toward Technology & AI and Macro & Finance, based on what C-Suite readers clicked over the last two weeks".

![Today's briefing](docs/screenshots/03-today-briefing.png)

**4. The reader reacts.** Each story has a "why this matters for you" line and thumbs up/down buttons. The 6:30 UTC email carries the same stories with one-tap "more of this / less of this" links, and opens and clicks are tracked.

![Story feedback](docs/screenshots/04-story-feedback.png)

**5. The system learns.** Every Monday the weekly review compares each segment's click rate per topic group with its average and moves the weights toward what works, adjusted by up to ±30% by votes. Admins can lock a segment or reset it to 1.0.

![Segment weights](docs/screenshots/09-segment-weights.png)

**6. The ops team watches and acts.** The console shows every pipeline stage and run, the AI daily audit and weekly review, A/B subject-line results, click-through rate by topic, and a drill-down into which stories and segments drove the votes.

![Ops console](docs/screenshots/06-ops-pipeline.png)

| Analytics | Topic drill-down |
|---|---|
| ![Analytics](docs/screenshots/07-ops-analytics.png) | ![Drill-down](docs/screenshots/08-topic-drilldown.png) |

**7. Integrations close the loop** (Google Sheets and HubSpot panels below):

| Google Sheets | HubSpot |
|---|---|
| ![Sheets panel](docs/screenshots/10-sheets-panel.png) | ![HubSpot panel](docs/screenshots/11-hubspot-panel.png) |

---

## Features

**Reader app**
- Sign-up and sign-in with email/password or Google. Onboarding with industry, role, seniority, a 40-topic picker and optional keywords to watch.
- Today's briefing with urgency filters, AI summaries, "why this matters for you" lines and source credit. Also an archive of past briefings, interest settings with personal reading stats, and thumbs up/down feedback.
- Optional delivery of the briefing as a Slack message, if the reader's email belongs to a member of the company's Slack workspace.

**Pipeline and personalisation**
- Hybrid ingestion: live RSS with seed fallback. AI topic tagging, urgency and importance rating, and duplicate detection (TF-IDF shortlist plus an AI "same story?" check).
- Significance score from importance, recency and source quality. Per-reader ranking with a mix of global top stories and role-based picks for new readers.
- Weekly auto-tuning of topic weights per reader segment from clicks and votes, with lock/reset and a week-by-week tuning history.
- Story Spotlight: the week's most-loved story, featured in the next week's emails.
- An HTML email at 06:30 UTC with A/B subject lines, open and click tracking, and one-tap feedback links.

**Ops console (admin)**
- Run the full pipeline or any single stage, read the run log, and view the AI daily audit and weekly review.
- Charts for A/B subject-line results, CTR by topic, personalised vs control, and "more vs less" votes with drill-down.
- Article feed, subscriber management and segment weight controls.

**Integrations**
- **Slack:** weekly review digest, pipeline-failure and AI-audit alerts, and a daily "story picks" post where teammates' emoji reactions boost stories in the next morning's briefings. Also a picks leaderboard with monthly "top picker" shout-outs, and alerts about company news, rising readers and deal risks.
- **Google Sheets:** weekly results export with a chart, an AI monthly segment summary, and a "Source ideas" tab where the team adds feeds. Each source gets a 0–100 quality score and is auto-paused after 2 weeks under 20. Also AI-suggested feeds, each checked to make sure it returns stories, with one-week trials that are kept or dropped automatically.
- **HubSpot:**
  - Readers: onboarding pre-fill, weekly engagement notes on contacts, and lists of the most engaged and the rising readers with follow-up tasks for the owner. A view of task outcomes shows whether readers stayed engaged.
  - Accounts: company news watch, where stories about a reader's own company are boosted. AI deal-risk flags email and tag the account owner, and owners get a weekly account-news email with an AI "why it matters" line. The console shows a preview and suggests owners for unowned companies.

> **Note on the analytics data:** the engagement charts include a clearly labelled **simulated demo cohort** of 40 synthetic readers with modelled opens and clicks. It exists so the A/B, tenure and lift charts have data before real subscriber history builds up. Synthetic readers are never emailed. In the run shown, the console reported 139 articles ingested, 12 duplicates merged and 67 stories past the significance threshold.

---

## Architecture

```
Browser (React app)
   │  every call is a relative /api/... request (typed fetch helpers + TanStack Query)
   ▼
FastAPI backend ──── Clerk (verifies the signed-in user on every request)
   │   routers: users · briefings (+ email tracking) · admin · cron
   │   lib/: ingest → dedupe → scoring → personalize → render_email → pipeline
   │                    │                │
   │                    └── AI models via the Emergent universal key (tagging, summaries, audits, reviews)
   ├── MongoDB: users, articles, briefings, events, segment_weights, weight_history, pipeline_runs, ...
   ├── Emergent managed email: morning briefings, account digests, deal-risk alerts
   ├── Slack · Google Sheets · HubSpot (through Emergent connectors; each is optional)
   └── Scheduler (.emergent/crons.yml) → bearer-protected POST /api/cron/{job}
```

**In plain language**
- **Frontend:** a React 19 + TypeScript single-page app. Pages are Home, Sign-in/Sign-up, Onboarding, Today, Archive, Briefing view, Interests and the Ops console. It never talks to a database or a third party directly; everything goes through the backend's `/api` routes.
- **Backend:** FastAPI with Pydantic models. Each page's data comes from one endpoint, and every TypeScript type has a matching backend model.
- **Data storage:** MongoDB holds readers and their profiles, articles with their AI tags and scores, each day's briefing per reader, every open, click and vote, segment weights with their history, pipeline runs, and integration settings.
- **Scheduled work:**

  | When (UTC) | Job |
  |---|---|
  | Every 2 hours | Ingest |
  | 05:00 daily | Build briefings |
  | 06:30 daily | Send emails |
  | Mondays 07:00 | Weekly review and tuning |
  | 16:00 daily | Slack story picks |
  | 1st of the month, 09:00 | Top-picker shout-out |

**Tracing one action: a reader opens "Today"**
1. The Today page asks for `GET /api/briefings/today` with the reader's Clerk session token.
2. The backend verifies the token and loads the reader's profile. If they haven't finished onboarding, it tells the page to send them there.
3. If today's briefing already exists in MongoDB it's returned. Otherwise the backend builds one now. It takes today's scored articles, ranks them against the reader's topics, role, industry, segment weights and click history, keeps the top 8, writes the "why this matters" lines, and saves the briefing.
4. The page renders the 8 story cards and the tuning note. A thumbs-up sends `POST /api/briefings/{id}/feedback`, which stores an event that next Monday's tuning reads.

---

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | React 19, TypeScript (strict), Vite 8, Tailwind CSS v4, shadcn/ui, TanStack Query 5, Recharts 3 |
| Backend | Python 3.11, FastAPI, Pydantic v2, motor (async MongoDB), httpx, feedparser |
| Database | MongoDB |
| AI | LLMs via the Emergent universal key (`emergentintegrations`): tagging, summaries, notes, audits, reviews, deal-risk checks, source suggestions |
| Auth | Clerk (email/password and Google) |
| Email | Emergent managed email |
| Integrations | Slack, Google Sheets and HubSpot through Emergent connectors |
| Scheduling | Platform cron webhooks (`.emergent/crons.yml`) |

---

## Run it locally

Requirements: Python 3.11, Node 20+ with Yarn, and MongoDB running locally.

```bash
# 1. Backend
cd backend
cp .env.example .env            # then fill in the values (see below)
pip install -r requirements.txt --extra-index-url https://d33sy5i8bnduwe.cloudfront.net/simple/
python seed.py                  # loads the curated article corpus (safe to re-run)
uvicorn server:app --host 0.0.0.0 --port 8001 --reload

# 2. Frontend (second terminal)
cd frontend
yarn install
yarn dev                        # http://localhost:3000, proxies /api to the backend on :8001
```

Then sign up with the email you set as `ADMIN_EMAIL`, complete onboarding, open `/admin`, and press **Run full pipeline**.

**Environment variables** (`backend/.env.example`)
- **Required:**
  - `MONGO_URL`, `DB_NAME`, `CORS_ORIGINS`, `APP_URL`
  - `ADMIN_EMAIL` (who gets the admin role)
  - `WEBHOOK_CRON_SECRET`
- **Sign-in:** `CLERK_PUBLISHABLE_KEY` and `CLERK_SECRET_KEY` from a Clerk application.
- **AI and email:** `EMERGENT_LLM_KEY` and `EMERGENT_EMAIL_KEY`. Without them, AI and email steps fail; the rest of the app still runs.
- **Optional:** `SLACK_CONNECTION_ID`, `SHEETS_CONNECTION_ID`, `HUBSPOT_CONNECTION_ID`. These come from connections made on the Emergent platform. Leave them blank and each integration panel simply shows "not connected".

What was checked for these steps:
- The dependency install resolves (pip dry-run with the extra index).
- `python seed.py` runs.
- `uvicorn server:app` starts and serves `/api` (401 when signed out, 200 for `/api/clerk/config`).
- `yarn build` succeeds.

---

## Project layout

```
backend/
  server.py            FastAPI app; every route under /api
  routers/             users · briefings (+ open/click/feedback tracking) · admin · cron
  lib/                 ingest, dedupe, scoring, personalize, tuning, spotlight, render_email,
                       pipeline, slack, sheets, hubspot, ai, topics (40-topic taxonomy)
  models/schemas.py    Pydantic request/response models
  seed.py              curated fallback corpus loader
frontend/src/
  pages/               Home, Auth, Onboarding, Today, Reader (archive/settings), Admin
  components/          StoryCard, AppShell, AdminExtras (Spotlight, Slack, Sheets, HubSpot panels)
  lib/                 api.ts (typed fetch), types.ts (TS mirrors of the Pydantic models), hooks.ts
.emergent/crons.yml    schedules
docs/                  demo video, thumbnail and screenshots used in this README
memory/SPEC.md         living product spec
```

---

## How I built it

I built BriefStream with **Emergent**, an AI development platform.

- **My part:** I defined the product, including the problem and the audience. I set the requirements for the pipeline, personalisation, email delivery and ops console, and chose the integrations. Then I guided development through a series of prompts, one feature at a time (auto weight tuning, email interest links, weight freeze, topic drill-down, Slack digest, Sheets analytics, the HubSpot features and more). After each step I reviewed the result and decided what to build next.
- **Emergent's part:** it generated the implementation: backend, frontend, data model, integrations and tests. It checked each feature against the running app before I moved on.

---

*BriefStream · Created by Prerna Rathore*
