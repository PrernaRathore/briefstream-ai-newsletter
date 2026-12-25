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
- Roles in `users` collection: `admin` | `member`. First admin = ADMIN_EMAIL on first verified sign-in.
- Admin-only: `/admin` page, `/api/admin/*`, `/api/users*`. Members only see their own briefings (404 otherwise).

## Data model (Mongo)
- users {user_id, email, name, role, env, industry, job_role, seniority, topics[], keywords[], onboarding_complete, synthetic, cohort_group}
- articles {id, title, body, source, url(unique), author, published_at, kind(news|opinion), paywalled, is_seed, topic, urgency, importance(0-4), significance_score, passed, summary, read_time_min, dedupe_group_id, is_canonical, duplicate_of}
- briefings {id, user_id, date (unique per user/day), subject, variant a|b, stories[{article_id, position, why}], status generated|sent, synthetic}
- events {user_id, briefing_id, article_id, topic, type open|click|feedback}
- pipeline_runs, audits (one/day), insights (weekly), cron_deliveries (idempotency)
- segment_weights {segment "seniority|industry" or "seniority|*", topic_group, weight 0.5-2.0, prev_weight, ctr, slots, clicks}
- segment_stats {segment, label, slots, ctr, projected_ctr}

## Auto weight tuning (lib/tuning.py)
- Runs inside the weekly review (cron Monday 07:00 UTC, or "Run tuning now" on /admin → Topic weights tab).
- Last 14 days of sent briefings: per segment × topic group (6 groups), click rate per story slot (smoothed, prior 20 slots).
  With at least 30 slots, the weight moves halfway toward (group CTR / segment avg), clamped to [0.5, 2.0].
- Ranker (personalize.score_article) adds 0.3 × (weight − 1): exact seniority×industry weight first, then seniority-wide fallback.
- The weekly AI narrative reports the top adjustments and the projected CTR for the most-improved segment. GET /api/admin/weights (admin only).
- Weight freeze (admin only): PATCH /api/admin/weights/{segment}/lock {locked} skips the segment in weekly tuning; the ranker keeps using its frozen weights. POST /api/admin/weights/{segment}/reset sets every group weight in it to 1.0 (old value kept in prev_weight, projected_ctr = ctr). Segment keys like "vp|finance" are URL-encoded. Both record who did it and when (locked_by/at, reset_by/at on segment_stats). A reset segment that isn't locked gets re-tuned the next Monday.
- Reader explainer: GET /api/me/leaning (signed-in reader) returns the up-to-3 groups weighted ≥1.05 ("toward") and up-to-2 groups weighted ≤0.95 ("away") for the segment the ranker actually uses (exact first, else seniority-wide). /today shows it as a collapsible note under the masthead; untuned segments get a "balanced for now" line.
- The sentence is built once in the backend (tuning.leaning_sentence → `sentence` field) and reused at the top of every morning email (render_briefing_email `leaning=`). If building the line fails, the email still sends without it.

## Reader feedback ("more / less of this")
- In-app thumbs (POST /api/briefings/{id}/feedback, signed in) and one-tap email links (GET /api/track/feedback/{briefing_id}/{article_id}/{more|less}, public; the unguessable briefing id is the credential) both go through `record_feedback`: one vote per briefing+story (later votes replace earlier ones), and only for stories in that briefing.
- The email link returns a small confirmation page with "Open today's briefing" and an "Actually, less/more of this" switch.
- The ranker uses votes: net (more − less) per topic over 30 days adds 0.12 per net vote, capped at +0.24 / −0.30.
- Email links use the public origin of the request that started the run (cron or admin button, lib/origin.py), falling back to APP_URL for local calls.
- Feedback insights: GET /api/admin/feedback?days=7|30|90 (admin only; other values fall back to 30). Real readers only (demo_* excluded): per-topic more/less/net (top 15 by volume), total votes, distinct voters, email vs app split. Ops console → Engagement tab shows a two-sided bar chart plus most-requested / most-muted (ties: net, then votes, then label).
- Topic drill-down: GET /api/admin/feedback/{topic}?days= (admin only; 404 for unknown topic slugs, empty 200 for a real topic with no votes). Real readers only: up to 20 stories (title, source, url, more/less) and up to 12 reader segments (seniority · industry, more/less). Opened by clicking a chart bar or a topic button under the chart; uses the chart's selected period.

## Key flows
1. Reader: sign up → /onboarding (industry, role, seniority, ≥3 of 40 topics) → /today (8 stories, generated on first view) → /archive, /briefings/:id, /settings (edit interests, own stats). Thumbs feedback per story.
2. Admin: /admin ops console — telemetry, 5-stage pipeline with "Run full pipeline" / per-stage run buttons + live run log, "Send today's emails", AI daily audit, weekly review, A/B chart, CTR by topic, personalised vs control, tenure CTR, article feed table (filters), subscriber role management.
3. Crons (.emergent/crons.yml → POST /api/cron/{ingest|generate|deliver|weekly}, bearer WEBHOOK_CRON_SECRET): ingest every 2h, generate 05:00 UTC, deliver 06:30 UTC, weekly review Monday 07:00 UTC.

## Seed facts
- `python seed.py` loads ~78 curated seed articles (8 duplicate clusters, 3 opinion pieces, paywalled sources).
- SIMULATED demo cohort: 40 synthetic users `demo_000..demo_039` (synthetic=True, no email, never sent mail) with ~14 days of sent briefings + modelled opens/clicks; created automatically after the first score stage. 1 in 4 is a non-personalised "control".
- Real subscribers only get email for briefings where synthetic != True.

## Vote-driven tuning, tuning history, spotlight, Slack digest
- Vote-driven tuning: tune_weights also counts "more/less" votes (14-day window) per segment × topic group. target = click_lift × (1 + 0.3 × vote_score), where vote_score = (more − less)/(more + less + 2). Votes only bend groups that already have ≥30 slots. segment_weights stores votes_more/votes_less, shown on the Topic weights cards.
- Tuning history: every tuning run snapshots all segments into weight_history {segment, at, ctr, projected_ctr, locked, weights{group:w}}. Lock/unlock/reset write weight_events {segment, action, by, at}. GET /api/admin/weights/{segment}/history → points + events; the History button on each card opens a line chart (one line per group, CTR dashed, event markers keyed by run number).
- Story Spotlight (lib/spotlight.py): love = clicks + 3·(more − less) over 7 days; only canonical, summarised stories. GET /api/admin/spotlight (top 3 + featured), POST /api/admin/spotlight {article_id} features it for 7 days (one active at a time), POST /api/admin/spotlight/clear ends it (soft: active=false). run_send_stage adds a "Readers' pick of the week" block under the leaning line unless the story is already in that reader's 8.
- Slack weekly digest (lib/slack.py): uses the builder's Slack connector (Emergent bot token via /connectors/v2/access-token, SLACK_CONNECTION_ID in backend/.env). Channel stored in app_settings {key:"slack", channel_id, channel_name}. run_weekly_review posts Block Kit (AI narrative, overall CTR, segments tuned/locked, top 5 weight changes with votes, console button); it never raises, and the outcome is recorded as last_post_at / last_error. Admin endpoints: GET /api/admin/slack (status), GET /api/admin/slack/channels, PUT /api/admin/slack {channel_id, channel_name}, POST /api/admin/slack/test (post the latest review now).

## Slack pipeline alerts + Slack briefing DMs
- Alerts (lib/slack.post_alert, via pipeline._alert): post to the digest channel when a run fails, when the send stage has email/Slack failures, or when a newly generated daily AI audit flags paywalled misses / opinion pieces. Toggle `app_settings.slack.alerts_enabled` (default on) via PUT /api/admin/slack/alerts; POST /api/admin/slack/alert-test posts a sample (409 without channel / when off). Never break a run.
- Reader DMs: Settings → "Get it in Slack too". PUT /api/me/slack {enabled} matches the sign-in email via users.lookupByEmail (404 if no Slack member), stores `users.slack_dm {enabled, slack_user_id, last_sent_at, last_error}`. Send stage DMs opted-in readers once per briefing (`briefings.slack_sent_at`) with the same 8 stories, leaning line, tracked click links and more/less buttons. POST /api/me/slack/send DMs the latest briefing now. GET /api/admin/slack exposes `slack_readers`.
- The owner is a Slack member of the connected workspace; test accounts are not (404 path).

## Weekly analytics → Google Sheets
- lib/sheets.py on SHEETS_CONNECTION_ID (builder's Google Sheets connection). POST /api/admin/sheets/create makes "BriefStream weekly analytics" (tabs Weekly / Weight changes / Segment CTR, % formats, CTR line chart on Weekly), turns Monday auto-export on and backfills all reviews. POST /api/admin/sheets/sync appends unexported insights (tracked in app_settings.sheets.exported_ids). PUT /api/admin/sheets {auto_export}. run_weekly_review calls sheets.auto_sync() after Slack (never raises). Console card: SheetsPanel.
- HubSpot CRM profile enrichment: built later (see "HubSpot CRM profiles" below).

## Slack team story picks
- slack.post_picks: daily 16:00 UTC cron (`/api/cron/picks`, stage "picks") posts the top ≤8 summarised stories from the last 24h as one numbered message in the digest channel, pre-seeding :one:…:eight: reactions. Stored in `slack_picks` {date, ts, items[{n, article_id, title}], votes}. Toggle `app_settings.slack.picks_enabled` (default on). Admin: GET/PUT/POST /api/admin/slack/picks, POST /api/admin/slack/picks/collect.
- slack.collect_boosts runs at the start of the briefings stage: reads reactions on the last 2 days of picks (bot's own reaction excluded), sets `articles.team_boost {count, until=posted_at+36h}`; personalize.score_article adds min(0.1×count, 0.3).

## Sheet: monthly summary + source ideas
- Sheet tabs now also include "Monthly summary" and "Source ideas" (ensure_tabs adds them to older sheets). % columns re-formatted after every append (apply_formats).
- Monthly: auto_sync writes once per calendar month (app_settings.sheets.monthly_done) after the Monday review; POST /api/admin/sheets/monthly writes now. AI narrative = ai.monthly_summary_narrative over the latest review per week in the last 28 days.
- Source ideas: every ingest calls sheets.sync_source_ideas(): rows (Name, Feed URL) are validated by fetching the feed, Status/Checked written back to D:E, valid feeds (max 20) stored in `custom_sources` (active flag; sheet is source of truth) and fetched with the built-in FEEDS. POST /api/admin/sheets/sources checks now.

## HubSpot CRM profiles (read only)
- lib/hubspot.py on HUBSPOT_CONNECTION_ID. lookup(email) → contact (jobtitle, hs_role, hs_seniority, industry) + primary company (name, industry, domain). map_profile: AI maps to industry/job_role/seniority slugs (validated), hs_seniority overrides via SENIORITY_MAP, starter topics from ROLE_TOPICS + TOPIC_INDUSTRIES. Cached on users.crm_profile for 7 days.
- GET /api/me/crm-suggestion → Onboarding pre-fills empty fields + topics and shows `crm-prefill-banner`. Admin: GET /api/admin/hubspot, POST /api/admin/hubspot/enrich fills only empty fields of real readers (sets crm_enriched_at). Never writes to HubSpot.
- Real HubSpot has 2 contacts (sample contacts → technology / founder-exec / c-suite; technology / sales-revenue / ic).

## HubSpot engagement notes + company news watch
- hubspot.log_engagement: once per reader per ISO week (users.crm_engagement_week), onboarded real readers matched to a HubSpot contact get a Note (association type 202) with 7-day briefings / opens / open rate / clicks / top 3 topics / "more" votes. Auto after the Monday review (run_weekly_review → auto_log_engagement) unless app_settings.hubspot.engagement_enabled is false. Admin: POST/PUT /api/admin/hubspot/engagement. This is the only HubSpot write.
- hubspot.tag_company_news (start of briefings stage, after Slack boosts): HubSpot companies (cached 6h) matched by name (word boundary; ≤4-char names case-sensitive; Inc/LLC/... stripped) against last-72h articles → articles.crm_companies [{id,name}]. score_article +0.3 when it includes the reader's crm_profile.company_id. Admin: POST /api/admin/hubspot/scan, GET /api/admin/hubspot/company-news.

## Source quality score + picks leaderboard
- sheets.source_quality (30 days, active team sources): ingested, in_briefings, slots, clicks, ctr; score = 50·min(inclusion/0.5,1) + 50·min((ctr/overall_ctr)/1.5,1), null when nothing ingested. Shown in Sheets card and written to "Source ideas" column F on every ingest. GET /api/admin/sheets/source-quality.
- collect_boosts stores slack_picks.voters {article_id: [slack user ids]}. slack.leaderboard(days=7): per teammate, picks, briefing slots containing the picked story since the post, reader clicks inside those briefings after the post; names via users.info cached in slack_people. GET /api/admin/slack/leaderboard.

## Engaged readers list, company alerts, source auto-pause, picks of the month
- hubspot.ranking(): matched onboarded readers ranked by opens + 2×clicks + "more" votes (7 days). refresh_engaged_list() keeps a MANUAL HubSpot contact list "BriefStream · Most engaged readers" (top 10 with score>0; created lazily on first non-empty run, id in app_settings.hubspot.engaged_list_id) via /crm/v3/lists memberships add/remove. Runs inside log_engagement (Monday) and POST /api/admin/hubspot/engaged-list; notes include "#N most engaged reader this week".
- hubspot.company_alerts (end of tag_company_news): new stories (≤48h, articles.crm_alerted_at unset) about key companies = HubSpot `hs_is_target_account` true OR a reader's crm_profile.company_id → one Slack alert (via post_alert, so it also needs alerts on + a channel) naming readers there. Toggle app_settings.slack.company_alerts_enabled via PUT /api/admin/hubspot/company-alerts.
- sheets._auto_pause (inside sync_source_ideas): score <20 sets custom_sources.low_since; ≥20 or no data clears it; low for 14 days → active False, paused_at, Status "Paused: …Clear this cell to try it again", Slack alert. Rows whose Status starts with "Paused" are skipped until the cell is cleared.
- slack.post_month_shoutout: cron `picks-of-the-month` 1st 09:00 UTC (/api/cron/shoutout, stage "shoutout") over last calendar month (once per month, app_settings.slack.shoutouts_done); POST /api/admin/slack/shoutout forces month-to-date (last 30 days before the 8th). Top picker by clicks (@mention) + most-clicked pick + runners-up.

## Rising readers, account news digest, AI source suggestions, picker badges
- Rising: hubspot.ranking() adds baseline = (score over the 28 days before this week)/4 and rising = score ≥3 and ≥2×max(baseline,1). Rising readers go to a second MANUAL list "BriefStream · Rising readers" (rising_list_id; via _sync_list) and get "RISING: N× their usual week" in their weekly note. Snapshot in app_settings.hubspot.rising.
- Account digest: hubspot.account_digest(): companies with hubspot_owner_id → owners (/crm/v3/owners) → email (Emergent managed email, digest_html) of the last 7 days' stories whose crm_companies include their companies; once per owner per week (digest_sent). Runs Monday in auto_log_engagement unless digest_enabled false. POST/PUT /api/admin/hubspot/digest. Currently no HubSpot company has an owner → 0 sent.
- Suggestions: sheets.suggest_sources(): seeds = team sources scoring ≥40 else built-in FEEDS by source_quality; AI proposes feeds, each validated with ingest._fetch_one; kept ones stored in source_suggestions and appended to the "Source suggestions" tab. POST /api/admin/sheets/suggestions/{id}/add appends to "Source ideas" (next ingest validates/pulls it). GET/POST /api/admin/sheets/suggestions.
- Badges: scheduled monthly shout-outs push app_settings.slack.winners {month,label,slack_user_id,name}; leaderboard rows carry badges [labels] shown as "Top picker · Nov 2026".

## Owner assignment, rising reader Slack alerts, source trials, digest preview
- Owners: GET /api/admin/hubspot/companies (companies + owners), PUT /api/admin/hubspot/companies/{id}/owner {owner_id} → PATCH hubspot_owner_id (validated against /crm/v3/owners; 422 otherwise). Console OwnersSection.
- Rising alerts: hubspot.rising_alert() posts rising readers to the Slack channel once per week (app_settings.slack.rising_alert_week), tagging each reader's company owner via Slack users.lookupByEmail (fallback owner name). Runs in log_engagement after the lists; toggle rising_alerts_enabled (PUT /api/admin/hubspot/rising-alerts); POST /api/admin/hubspot/rising-alert forces.
- Trials: POST /api/admin/sheets/suggestions/{id}/add?trial=true appends to Source ideas with "1-week trial until …", sets source_suggestions.status=trial + trial_until, runs sync_source_ideas immediately. GET /api/admin/sheets/trials (8-day quality, ended flag); POST /api/admin/sheets/trials/{id}/keep|drop. Drop writes "Dropped after 1-week trial…" to the row's Status and deactivates; rows starting "Paused"/"Dropped" are skipped until the cell is cleared.
- Digest preview: hubspot._digest_payloads() shared by account_digest and GET /api/admin/hubspot/digest-preview (dialog with sandboxed iframe per owner).

## Auto trial decisions, owner suggestions, digest highlights, rising follow-up tasks
- sheets.auto_decide_trials() runs at the start of every ingest (unless app_settings.sheets.auto_trials false; PUT /api/admin/sheets/auto-trials): ended trials keep at score ≥40 else drop (decide_trial), decided_by=auto, one Slack alert with results.
- hubspot.suggest_owners(cos, owners): per unowned company, owner with highest summed similarity over their companies (industry +3, country +1, employee band +1); fallback most companies, then the only owner. Returned in GET /api/admin/hubspot/companies (suggested_owner_*); console "Accept" calls the existing PUT owner endpoint.
- hubspot.digest_highlight(): one AI sentence per company using the week's headlines + up to 5 associated deals (v4 associations companies→deals); rendered as "Why it matters" in digest_html; DigestPreview.highlights.
- hubspot.rising_tasks(): one HIGH-priority TODO task per rising reader per week (users.crm_rising_task_week), owner = their company's hubspot_owner_id, associated to contact (204) and company (192). Runs in log_engagement after the rising Slack alert; toggle tasks_enabled (PUT /api/admin/hubspot/tasks).

## Deal risk flags + follow-up task outcomes
- hubspot.deal_risks(cos) runs inside tag_company_news (after company alerts): new company-news articles (≤72h, crm_risk unset) are AI-classified in one batch (level high/medium/none, kind layoffs/leadership_change/legal_regulatory/financial_distress/acquisition/security_breach/budget_cuts/other, reason). Medium/high + company has open deals (associated deals not closedwon/closedlost) → crm_risk.at_risk, email to each affected owner (Emergent email) + one Slack alert tagging owners (post_alert). Each article classified/alerted once (crm_risk, crm_risk_alerted_at). Shown as "deal risk" badges in company news (CompanyNewsItem.risk_*).
- rising_tasks records db.crm_tasks {task_id, user_id, reader, email, company, owner_id, week_of, score_at_task, created_at}. hubspot.task_outcomes(): batch-reads hs_task_status from HubSpot; stayed_engaged = last-7-day score ≥ half of score_at_task; summary completed / stayed_when_completed / stayed_when_open. GET /api/admin/hubspot/task-outcomes.
