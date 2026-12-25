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
