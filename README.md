# BriefStream AI Newsletter

**Created by Prerna Rathore**

BriefStream turns overlapping news coverage into a personalized eight-story briefing for each reader. It merges duplicate stories, ranks articles by relevance, and explains why each selected story matters to that reader.

**My role.** I defined the product requirements, designed the newsletter workflow, selected the integrations, and reviewed each release against the requirements.

**Demo snapshot.** Across its preview runs, BriefStream has ingested 139 articles from live RSS feeds and a sample corpus. 67 articles passed the significance threshold. The walkthrough follows two overlapping articles through deduplication to a single newsletter entry.

## [▶ Try the Live Demo](https://brief-stream-3.emergent.host) &nbsp;·&nbsp; [🎬 Watch the Walkthrough](https://prernarathore.github.io/briefstream-ai-newsletter/)

<!-- WALKTHROUGH VIDEO URL: currently the GitHub Pages player (docs/index.html → docs/media/briefstream-walkthrough.mp4).
     To use YouTube/Loom instead, replace BOTH github.io links: the "Watch the Walkthrough" link above and the thumbnail link below. -->
[![Watch the walkthrough (2:53)](docs/media/walkthrough-thumbnail.png)](https://prernarathore.github.io/briefstream-ai-newsletter/)

**In the video (2:53, captioned):**

| Time | What you see |
|---|---|
| 0:00 | The problem and the app |
| 0:21 | A sample reader's preferences and the raw source articles |
| 0:52 | One story followed through duplicate detection, scoring and summarisation |
| 1:39 | The finished 8-story briefing, why story #1 was chosen, and the email |
| 2:21 | How the frontend, backend, database and LLM connect |

The non-visual pipeline steps are also explained page by page in the [**worked example**](https://prernarathore.github.io/briefstream-ai-newsletter/walkthrough/).

---

## Try it

- **Live app:** https://brief-stream-3.emergent.host. The landing page and sign-up open in any browser without an account.
- **Reading a briefing** needs a free account; there is no guest mode or shared demo login.
  1. Click **Get your briefing**.
  2. Sign up with any email address or with Google.
  3. Pick an industry, role, seniority and at least 3 topics.
  4. Press **Build my briefing**. Your first 8 stories are built on the spot.
- **The ops console** (pipeline, analytics, tuning, integrations) is limited to the owner's admin account. It's shown in the walkthrough and screenshots.

---

## Who it serves and the problem it solves

**The problem.** A B2B company usually sends the same newsletter to every customer. A founder in tech and a finance VP at a bank get identical stories, so most of each issue is irrelevant to most readers, and they stop opening it.

**Who it serves**
- **Readers:** busy professionals who want only the handful of stories that matter to their job, explained in plain terms.
- **The company sending it:** marketing and customer teams who want a newsletter people actually read, plus sales teams who want to know which customers are engaged.

**What a good outcome looks like.** Every reader gets 8 stories that are:
- free of duplicates and filler,
- each summarised in 3 sentences,
- each with a line saying why it matters to *them*.

The system also learns from what readers click and vote on, without an editor in the loop.

---

## How the pipeline works

| Step | What happens | Where in the code |
|---|---|---|
| **1. Ingest** | Every 2 hours, pull live RSS: TechCrunch, The Verge, Ars Technica, BBC Business, CNBC, Hacker News, Yahoo Finance and Reuters, plus any feeds the team has added. A curated sample corpus keeps the demo working if feeds are down. | `backend/lib/ingest.py`, `seed_corpus.py` |
| **2. Tag** | The AI assigns one of 40 topics, an urgency level (Breaking / Significant / Background) and a business importance score from 0 to 4. | `lib/ai.py`, `lib/topics.py` |
| **3. Merge duplicates** | TF-IDF text similarity finds candidate pairs (≥ 0.45). An AI decision model confirms "same story?". The copy from the highest-quality source is kept and the rest are marked `duplicate_of`. | `lib/dedupe.py` |
| **4. Score & summarise** | Significance = 100 × (0.45·importance + 0.25·recency + 0.30·source quality). Stories at 72 or above pass and get a 3-sentence AI summary. | `lib/scoring.py` |
| **5. Personalise** | Every passed story is scored for each reader on topic match, urgency, role and industry fit, their click history, their votes and their segment's auto-tuned weights. The top 8 become the briefing, each with an AI "why this matters for you" line. | `lib/personalize.py`, `lib/tuning.py` |
| **6. Deliver & learn** | The briefing appears in the app and goes out as an email at 06:30 UTC with one-tap "more / less of this" links. Every Monday, segment weights are retuned from clicks and votes. | `lib/render_email.py`, `lib/pipeline.py` |

---

## Worked example: two source items → one newsletter entry

These values are real records from the app's database, using two items from the sample corpus. The [worked-example page](https://prernarathore.github.io/briefstream-ai-newsletter/walkthrough/) shows each step.

**The two overlapping items** (ingested 2026-12-24, 18:44 UTC):

| | CNBC | Reuters |
|---|---|---|
| Headline | *S&P 500 notches record close as Fed minutes signal one cut before September* | *Fed minutes hint at September cut; markets rally to records* |
| AI tags | Markets & Equities · Breaking · importance 2/4 | Markets & Equities · Breaking · importance 3/4 |

**1. Duplicate detection.**
- Their TF-IDF similarity is **0.516**, above the 0.45 threshold, so the AI "same story?" check runs and answers **yes**.
- Both items join one duplicate group. **Reuters is kept** because its source quality is 0.95 against CNBC's 0.90.
- The CNBC copy is stored with `duplicate_of` pointing to the Reuters URL. It is never scored, summarised or sent, and appears under **Merged duplicates** in the ops console.

![Duplicate detection for the example](docs/screenshots/12-dedupe-example.png)

**2. Scoring and summary.** 100 × (0.45 × 0.75 + 0.25 × 1.00 + 0.30 × 0.95) = 87.25 → **87**, which passes the bar of 72. The AI summary reads:

> *Federal Reserve minutes showed majority support for one interest rate cut before September. Two-year Treasury yields fell 8 basis points following the release. Equities rallied to record closes on the report.*

**3. Personalisation for one reader.** The sample reader is a Technology · Founder / Executive · C-Suite reader whose profile was pre-filled from a HubSpot sample contact. They follow Markets & Equities, Venture Capital, M&A and three AI/security topics.

| Signal | Points |
|---|---|
| Significance 87/100 | 0.870 |
| Follows Markets & Equities | +0.350 |
| Breaking | +0.080 |
| Role fit (founder/exec × markets) | +0.250 |
| Industry fit (technology) | +0.200 |
| C-Suite segment weight 1.154× | +0.046 |
| **Total (with today's weights)** | **≈ 1.80 → story #1 of 8** |

**4. The final entry.** It appears as story #1 in the reader's 2026-12-25 briefing, with the AI line *"A likely September cut and record highs improve IPO windows and funding valuations for your next raise or exit."* The same Reuters story is #4 for a sample finance VP, with a different line.

| Reader's preferences | Story #1 in their briefing | The merged CNBC copy |
|---|---|---|
| ![Preferences](docs/screenshots/14-reader-preferences.png) | ![Story one](docs/screenshots/15-story-one-why.png) | ![Merged duplicates](docs/screenshots/16-merged-duplicates.png) |

---

## Features

**For readers**
- Email/password or Google sign-up.
- Onboarding with a 40-topic picker and keywords to watch. Profiles can be pre-filled from HubSpot.
- Today's briefing with urgency filters, AI summaries and "why this matters" lines.
- An archive of past briefings.
- A note explaining what their briefing leans toward, and thumbs up/down feedback on each story.
- Optional delivery as a Slack message.

**For the team (ops console)**
- Run the full pipeline or any single stage, with a run log, a daily AI audit and a weekly AI review.
- Charts for A/B subject lines, click-through rate by topic, and "more vs less" votes with drill-down.
- Per-segment topic weights with lock and reset, and a week-by-week tuning history.
- Story Spotlight: the week's most-loved story, featured in the next week's emails.

**Integrations (optional)**
- **Slack:** weekly digest, pipeline and audit alerts, and a daily "story picks" post. Teammates' emoji reactions on it boost stories in the next briefings.
- **Google Sheets:** weekly results, a monthly AI summary, and a team "source ideas" tab. Each source gets a quality score; low scorers are paused automatically, and AI-suggested feeds can be trialled.
- **HubSpot:** profile pre-fill, engagement notes on contacts, lists of engaged and rising readers with follow-up tasks, account-news emails, and deal-risk flags.

| Today's briefing | Ops console | Segment weights |
|---|---|---|
| ![Today](docs/screenshots/03-today-briefing.png) | ![Ops](docs/screenshots/06-ops-pipeline.png) | ![Weights](docs/screenshots/09-segment-weights.png) |

---

## Architecture

```mermaid
flowchart LR
  subgraph Browser
    UI["React 19 + TypeScript<br/>Vite · TanStack Query"]
  end
  subgraph Backend["FastAPI backend (/api)"]
    R["Routers<br/>users · briefings · admin · cron"]
    P["Pipeline (backend/lib)<br/>ingest → tag → dedupe → score → personalise → email"]
  end
  UI -- "relative /api calls + Clerk session token" --> R
  R --> P
  R -- verify token --> CL["Clerk"]
  P -- "tags, same-story check,<br/>summaries, why-lines" --> LLM["LLM via Emergent universal key"]
  P <--> DB[("MongoDB<br/>users · articles · briefings ·<br/>events · segment_weights")]
  P -- "06:30 briefing email" --> EM["Emergent managed email"]
  CRON["Scheduler (.emergent/crons.yml)"] -- "POST /api/cron/{job}<br/>bearer secret" --> R
  P -. optional .-> INT["Slack · Google Sheets · HubSpot<br/>(Emergent connectors)"]
```

**From a click to the screen: a reader opens "Today"**
1. The React page calls `GET /api/briefings/today` through the typed fetch helper in `frontend/src/lib/api.ts`, sending the Clerk session token.
2. FastAPI verifies the token (`backend/clerk_auth.py`) and loads the reader from MongoDB. Readers who haven't onboarded are sent to onboarding.
3. If today's briefing exists it is returned. Otherwise `generate_today_briefing` (`lib/personalize.py`) builds it:
   - it ranks the passed articles for this reader,
   - keeps the top 8,
   - asks the LLM for the "why this matters" lines,
   - and saves the briefing to MongoDB.
4. The page renders the story cards. A thumbs-up calls `POST /api/briefings/{id}/feedback`, which stores an event that the Monday tuning job reads.

**Schedules (UTC).** All jobs are defined in `.emergent/crons.yml`.

| Job | When |
|---|---|
| Ingest + tag + dedupe + score | Every 2 hours |
| Build briefings | 05:00 daily |
| Send email | 06:30 daily |
| Weekly review and tuning | Monday 07:00 |

---

## Pipeline numbers

These are counts from the preview database on 2026-12-25, readable in the ops console under "Article feed":

| | Count |
|---|---|
| Articles ingested | 139 (61 live RSS, 78 sample corpus) |
| Duplicate copies merged | 12, into 8 stories |
| Scored | 127 |
| Passed the significance bar (≥ 72) | 67 |

The console's engagement charts also include a labelled **simulated cohort** of synthetic readers, so the A/B and lift charts have data before real history exists. Those numbers are modelled, not measured, and are not quoted as results here.

---

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | React 19, TypeScript (strict), Vite, Tailwind CSS v4, shadcn/ui, TanStack Query, Recharts |
| Backend | Python 3.11, FastAPI, Pydantic v2, motor (async MongoDB), httpx, feedparser; TF-IDF similarity implemented in plain Python |
| Database | MongoDB |
| AI | LLMs through the Emergent universal key (`emergentintegrations`) |
| Auth / email | Clerk (email + Google) / Emergent managed email |
| Integrations | Slack, Google Sheets and HubSpot through Emergent connectors (optional) |

---

## Run it locally

Requirements: Python 3.11, Node 20+ with Yarn, and a local MongoDB.

```bash
# Backend
cd backend
cp .env.example .env     # fill in the values listed below
pip install -r requirements.txt --extra-index-url https://d33sy5i8bnduwe.cloudfront.net/simple/
python seed.py           # loads the sample article corpus (safe to re-run)
uvicorn server:app --host 0.0.0.0 --port 8001 --reload

# Frontend (second terminal)
cd frontend
yarn install
yarn dev                 # http://localhost:3000, proxies /api to :8001
```

Then sign up with the email you set as `ADMIN_EMAIL`, finish onboarding, open `/admin`, and press **Run full pipeline**.

**Environment variables** (see `backend/.env.example`)
- **Required:** `MONGO_URL`, `DB_NAME`, `CORS_ORIGINS`, `APP_URL`, `ADMIN_EMAIL`, `WEBHOOK_CRON_SECRET`
- **Sign-in:** `CLERK_PUBLISHABLE_KEY` and `CLERK_SECRET_KEY`
- **AI and email:** `EMERGENT_LLM_KEY` and `EMERGENT_EMAIL_KEY`. Without them, AI and email steps fail and the rest still runs.
- **Optional:** `SLACK_CONNECTION_ID`, `SHEETS_CONNECTION_ID` and `HUBSPOT_CONNECTION_ID`. Leave them blank and those panels show "not connected".

How these steps were checked:
- The pip install resolves in a dry run.
- `python seed.py` runs.
- `uvicorn server:app` starts and serves `/api`: 401 when signed out, 200 for `/api/clerk/config`.
- `yarn build` succeeds.

---

## Project layout

```
backend/   server.py · routers/ (users, briefings, admin, cron) · lib/ (pipeline modules) · models/schemas.py · seed.py
frontend/  src/pages (Home, Onboarding, Today, Reader, Admin) · src/components · src/lib (api.ts, types.ts, hooks.ts)
docs/      walkthrough video + player page, worked-example page, screenshots
.emergent/crons.yml   schedules
```

---

## My Role in Building BriefStream

I defined BriefStream’s product requirements and designed the workflow for turning incoming articles into a personalized eight-story newsletter. I chose the integrations, prioritized features, and reviewed each release against the requirements.

- **Newsletter pipeline:** Defined the requirements for article ingestion, deduplication, relevance scoring, summarization, and email delivery.
- **Personalization:** Specified how readers could update their interests through email links, how topic weights would adjust automatically, and when those weights could be frozen.
- **Operations and analytics:** Defined the ops console requirements, including topic drill-downs, Slack digests, Google Sheets analytics, and HubSpot features.

## How I built it

I defined the product through prompts and guided development using **Emergent**, an AI development platform. Emergent generated the implementation (backend, frontend, data model and integrations) and tested each feature against the running app. I reviewed each release against my requirements before moving to the next feature.

---

*BriefStream AI Newsletter · Created by Prerna Rathore*
