// Hand-written mirrors of backend/models/schemas.py + the dict-shaped responses in
// backend/lib/personalize.py & lib/pipeline.py. Keep each pair in sync in the same edit.

export interface Profile {
  user_id: string;
  email: string | null;
  name: string | null;
  role: "admin" | "member" | string;
  industry: string | null;
  job_role: string | null;
  seniority: string | null;
  topics: string[];
  keywords: string[];
  onboarding_complete: boolean;
  synthetic: boolean;
  created_at: string | null;
}

export interface ProfileUpdate {
  name?: string;
  industry?: string;
  job_role?: string;
  seniority?: string;
  topics?: string[];
  keywords?: string[];
  onboarding_complete?: boolean;
}

export interface TopicStat {
  topic: string;
  clicks: number;
}

export interface MeStats {
  briefings_received: number;
  opens: number;
  clicks: number;
  open_rate: number;
  ctr: number;
  top_topics: TopicStat[];
}

export interface Topic {
  slug: string;
  label: string;
  group: string;
}

export interface Option {
  slug: string;
  label: string;
}

export interface Taxonomy {
  topics: Topic[];
  industries: Option[];
  job_roles: Option[];
  seniority: Option[];
}

export type Urgency = "breaking" | "significant" | "background";

export interface StoryArticle {
  id: string;
  title: string;
  summary: string;
  source: string;
  url: string;
  author: string | null;
  topic: string | null;
  topic_label: string;
  urgency: Urgency | null;
  significance_score: number | null;
  read_time_min: number;
  published_at: string;
}

export interface Story {
  position: number;
  why: string;
  ai_note: boolean;
  article: StoryArticle;
}

export interface Briefing {
  id: string;
  date: string;
  subject: string;
  variant: string | null;
  status: string | null;
  generated_at: string | null;
  sent_at: string | null;
  stories: Story[];
}

export interface TodayResponse {
  briefing: Briefing | null;
  reason: "onboarding_required" | "warming_up" | null;
}

export interface BriefingRef {
  id: string;
  date: string;
  subject: string;
  variant: string | null;
  status: string | null;
  story_count: number;
  sent_at: string | null;
}

export interface Run {
  id: string;
  stage: string;
  trigger: string;
  status: "running" | "complete" | "failed" | string;
  stats: Record<string, Record<string, unknown>>;
  log: string[];
  started_at: string | null;
  finished_at: string | null;
  error: string | null;
}

export interface Article {
  id: string;
  title: string;
  source: string;
  author: string | null;
  url: string;
  topic: string | null;
  urgency: Urgency | null;
  importance: number | null;
  significance_score: number | null;
  passed: boolean | null;
  summary: string | null;
  read_time_min: number | null;
  is_canonical: boolean;
  paywalled: boolean;
  kind: string;
  published_at: string | null;
  ingested_at: string | null;
}

export interface Audit {
  id: string;
  date: string;
  stats: Record<string, number>;
  narrative: string;
  created_at: string | null;
}

export interface Insight {
  id: string;
  week_of: string;
  stats: Record<string, unknown>;
  narrative: string;
  created_at: string | null;
}

export interface AbVariant {
  sends: number;
  opens: number;
  clicks: number;
  open_rate: number;
  ctr: number;
}

export interface AdminOverview {
  overview: {
    ingested_today: number;
    articles_total: number;
    duplicates_merged: number;
    passed_threshold: number;
    briefings_sent_total: number;
    briefings_sent_today: number;
    subscribers: number;
    demo_cohort: number;
  };
  ab_test: Record<string, AbVariant>;
  ctr_by_topic: { topic: string; topic_label: string; slots: number; ctr: number }[];
  tenure: { bucket: string; sends: number; ctr: number }[];
  groups: { group: string; sends: number; ctr: number }[];
  runs: Run[];
  audit: Audit | null;
  insight: Insight | null;
}

export interface UserAdmin {
  user_id: string;
  email: string | null;
  name: string | null;
  role: string;
  industry: string | null;
  job_role: string | null;
  seniority: string | null;
  onboarding_complete: boolean;
  synthetic: boolean;
  created_at: string | null;
}

export interface GroupWeight {
  topic_group: string;
  weight: number;
  prev_weight: number;
  ctr: number;
  slots: number;
  votes_more: number;
  votes_less: number;
}

export interface SegmentWeights {
  segment: string;
  label: string;
  level: "segment" | "seniority";
  slots: number;
  ctr: number;
  projected_ctr: number;
  weights: GroupWeight[];
  locked: boolean;
  locked_by: string | null;
  locked_at: string | null;
  reset_by: string | null;
  reset_at: string | null;
}

export interface WeightsOut {
  updated_at: string | null;
  segments: SegmentWeights[];
}

export interface LeanItem {
  topic_group: string;
  weight: number;
}

export interface Leaning {
  tuned: boolean;
  segment_label: string;
  level: "segment" | "seniority";
  toward: LeanItem[];
  away: LeanItem[];
  updated_at: string | null;
  sentence: string;
}

export interface TopicFeedback {
  topic: string;
  topic_label: string;
  topic_group: string;
  more: number;
  less: number;
  net: number;
}

export interface FeedbackInsights {
  days: number;
  total_votes: number;
  voters: number;
  from_email: number;
  from_app: number;
  topics: TopicFeedback[];
}

export interface StoryVotes {
  article_id: string;
  title: string;
  source: string;
  url: string;
  more: number;
  less: number;
}

export interface SegmentVotes {
  segment: string;
  label: string;
  more: number;
  less: number;
}

export interface TopicDrill {
  topic: string;
  topic_label: string;
  days: number;
  more: number;
  less: number;
  stories: StoryVotes[];
  segments: SegmentVotes[];
}

export interface HistoryPoint {
  at: string;
  ctr: number;
  projected_ctr: number;
  locked: boolean;
  weights: Record<string, number>;
}

export interface WeightEvent {
  at: string;
  action: "lock" | "unlock" | "reset";
  by: string | null;
}

export interface WeightHistory {
  segment: string;
  label: string;
  points: HistoryPoint[];
  events: WeightEvent[];
}

export interface SpotlightCard {
  article_id: string;
  title: string;
  source: string;
  url: string;
  summary: string;
  topic_label: string;
  clicks: number;
  real_clicks: number;
  more: number;
  less: number;
  love: number;
}

export interface FeaturedSpotlight {
  article: SpotlightCard;
  featured_by: string | null;
  featured_at: string;
  until: string;
}

export interface SpotlightOut {
  candidates: SpotlightCard[];
  featured: FeaturedSpotlight | null;
}

export interface SlackChannel {
  id: string;
  name: string;
  private: boolean;
}

export interface SlackStatus {
  connected: boolean;
  team: string | null;
  channel_id: string | null;
  channel_name: string | null;
  last_post_at: string | null;
  last_error: string | null;
  alerts_enabled: boolean;
  last_alert_at: string | null;
  last_alert: string | null;
  slack_readers: number;
}

export interface ReaderSlack {
  available: boolean;
  team: string | null;
  enabled: boolean;
  last_sent_at: string | null;
  last_error: string | null;
}

export interface SheetsStatus {
  connected: boolean;
  spreadsheet_id: string | null;
  url: string | null;
  auto_export: boolean;
  exported_count: number;
  pending_count: number;
  last_export_at: string | null;
  last_week: string | null;
  last_error: string | null;
  last_monthly_at: string | null;
  team_sources: TeamSource[];
  paused_sources: PausedSource[];
  auto_trials: boolean;
}

export interface PausedSource {
  name: string;
  url: string;
  paused_at: string | null;
  pause_score: number | null;
}

export interface TeamSource {
  name: string;
  url: string;
  checked_at: string | null;
}

export interface PickItem {
  n: number;
  article_id: string;
  title: string;
  votes: number;
}

export interface PicksOut {
  enabled: boolean;
  date: string | null;
  channel_name: string | null;
  posted_at: string | null;
  checked_at: string | null;
  items: PickItem[];
  last_shoutout_at: string | null;
  last_shoutout_label: string | null;
  last_shoutout_name: string | null;
}

export interface CrmSuggestion {
  available: boolean;
  found: boolean;
  company: string | null;
  jobtitle: string | null;
  industry: string | null;
  job_role: string | null;
  seniority: string | null;
  topics: string[];
}

export interface HubSpotStatus {
  connected: boolean;
  readers_missing: number;
  readers_enriched: number;
  last_enrich_at: string | null;
  last_checked: number;
  last_matched: number;
  last_filled: number;
  engagement_enabled: boolean;
  last_engagement_at: string | null;
  last_engagement_matched: number;
  last_engagement_logged: number;
  last_engagement_error: string | null;
  companies_watched: number;
  last_scan_at: string | null;
  last_scan_flagged: number;
  company_alerts_enabled: boolean;
  engaged_list_url: string | null;
  engaged_list_at: string | null;
  engaged_top: EngagedReader[];
  rising: EngagedReader[];
  rising_list_url: string | null;
  digest_enabled: boolean;
  last_digest_at: string | null;
  last_digest_owners: number;
  last_digest_with_news: number;
  last_digest_sent: number;
  rising_alerts_enabled: boolean;
  last_rising_alert_at: string | null;
  tasks_enabled: boolean;
  last_tasks_at: string | null;
  last_tasks_created: number;
}

export interface EngagedReader {
  rank: number;
  name: string;
  email: string;
  company: string | null;
  score: number;
  opens: number;
  clicks: number;
  top_topics: string[];
  baseline: number;
  jump: number | null;
}

export interface CompanyRef {
  id: string;
  name: string;
}

export interface CompanyNewsItem {
  article_id: string;
  title: string;
  source: string;
  url: string | null;
  published_at: string | null;
  companies: CompanyRef[];
  readers_at_company: number;
  risk_level: string | null;
  risk_kind: string | null;
  risk_reason: string | null;
  at_risk: boolean;
  risk_deals: string[];
}

export interface SourceQuality {
  name: string;
  url: string;
  ingested: number;
  passed: number;
  in_briefings: number;
  slots: number;
  clicks: number;
  ctr: number;
  score: number | null;
  low_since: string | null;
}

export interface LeaderRow {
  slack_user_id: string;
  name: string;
  picks: number;
  in_briefings: number;
  clicks: number;
  ctr: number;
  best_story: string | null;
  badges: string[];
}

export interface SourceSuggestion {
  id: string;
  name: string;
  url: string;
  why: string;
  similar_to: string | null;
  stories: number;
  basis: string;
  status: string;
  created_at: string;
}

export interface SourceTrial {
  id: string;
  name: string;
  url: string;
  trial_until: string;
  ended: boolean;
  active: boolean;
  ingested: number;
  in_briefings: number;
  clicks: number;
  score: number | null;
}

export interface CompanyOwnerRow {
  id: string;
  name: string;
  owner_id: string | null;
  owner_name: string | null;
  target: boolean;
  suggested_owner_id: string | null;
  suggested_owner_name: string | null;
  suggested_reason: string | null;
}

export interface OwnerOption {
  id: string;
  name: string;
  email: string;
}

export interface CompaniesOut {
  companies: CompanyOwnerRow[];
  owners: OwnerOption[];
}

export interface DigestPreview {
  owner_name: string;
  email: string;
  subject: string;
  stories: number;
  companies: string[];
  highlights: Record<string, string | null>;
  html: string;
}

export interface TaskOutcome {
  task_id: string;
  reader: string;
  email: string;
  company: string | null;
  owner: string | null;
  created_at: string;
  status: string;
  completed: boolean;
  completed_at: string | null;
  score_at_task: number;
  score_now: number;
  stayed_engaged: boolean;
}

export interface TaskOutcomesOut {
  tasks: TaskOutcome[];
  total: number;
  completed: number;
  stayed_when_completed: number | null;
  stayed_when_open: number | null;
}
