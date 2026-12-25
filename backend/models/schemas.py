"""Pydantic request/response models. Each one has a hand-written TS interface twin in
frontend/src/lib/types.ts — keep the pair in sync in the same edit."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel


class ProfileOut(BaseModel):
    user_id: str
    email: str | None = None
    name: str | None = None
    role: str = "member"
    industry: str | None = None
    job_role: str | None = None
    seniority: str | None = None
    topics: list[str] = []
    keywords: list[str] = []
    onboarding_complete: bool = False
    synthetic: bool = False
    created_at: datetime | None = None


class ProfileUpdate(BaseModel):
    name: str | None = None
    industry: str | None = None
    job_role: str | None = None
    seniority: str | None = None
    topics: list[str] | None = None
    keywords: list[str] | None = None
    onboarding_complete: bool | None = None


class TopicStat(BaseModel):
    topic: str
    clicks: int


class MeStatsOut(BaseModel):
    briefings_received: int
    opens: int
    clicks: int
    open_rate: float
    ctr: float
    top_topics: list[TopicStat]


class RunOut(BaseModel):
    id: str
    stage: str
    trigger: str
    status: str
    stats: dict[str, Any] = {}
    log: list[str] = []
    started_at: datetime | None = None
    finished_at: datetime | None = None
    error: str | None = None


class RunCreate(BaseModel):
    stage: str = "all"


class ArticleOut(BaseModel):
    id: str
    title: str
    source: str
    author: str | None = None
    url: str
    topic: str | None = None
    urgency: str | None = None
    importance: int | None = None
    significance_score: int | None = None
    passed: bool | None = None
    summary: str | None = None
    read_time_min: int | None = None
    is_canonical: bool = True
    paywalled: bool = False
    kind: str = "news"
    published_at: datetime | None = None
    ingested_at: datetime | None = None


class AuditOut(BaseModel):
    id: str
    date: str
    stats: dict[str, Any]
    narrative: str
    created_at: datetime | None = None


class InsightOut(BaseModel):
    id: str
    week_of: str
    stats: dict[str, Any]
    narrative: str
    created_at: datetime | None = None


class FeedbackIn(BaseModel):
    article_id: str
    value: Literal["more", "less"]


class RoleUpdate(BaseModel):
    role: Literal["admin", "member"]


class UserAdminOut(BaseModel):
    user_id: str
    email: str | None = None
    name: str | None = None
    role: str
    industry: str | None = None
    job_role: str | None = None
    seniority: str | None = None
    onboarding_complete: bool = False
    synthetic: bool = False
    created_at: datetime | None = None


class GroupWeight(BaseModel):
    topic_group: str
    weight: float
    prev_weight: float
    ctr: float
    slots: int
    votes_more: int = 0
    votes_less: int = 0


class SegmentWeights(BaseModel):
    segment: str
    label: str
    level: Literal["segment", "seniority"]
    slots: int
    ctr: float
    projected_ctr: float
    weights: list[GroupWeight]
    locked: bool = False
    locked_by: str | None = None
    locked_at: datetime | None = None
    reset_by: str | None = None
    reset_at: datetime | None = None


class WeightsOut(BaseModel):
    updated_at: datetime | None = None
    segments: list[SegmentWeights]


class LeanItem(BaseModel):
    topic_group: str
    weight: float


class LeaningOut(BaseModel):
    tuned: bool
    segment_label: str
    level: Literal["segment", "seniority"]
    toward: list[LeanItem]
    away: list[LeanItem]
    updated_at: datetime | None = None
    sentence: str


class TopicFeedback(BaseModel):
    topic: str
    topic_label: str
    topic_group: str
    more: int
    less: int
    net: int


class FeedbackInsightsOut(BaseModel):
    days: int
    total_votes: int
    voters: int
    from_email: int
    from_app: int
    topics: list[TopicFeedback]


class LockUpdate(BaseModel):
    locked: bool


class StoryVotes(BaseModel):
    article_id: str
    title: str
    source: str
    url: str
    more: int
    less: int


class SegmentVotes(BaseModel):
    segment: str
    label: str
    more: int
    less: int


class TopicDrillOut(BaseModel):
    topic: str
    topic_label: str
    days: int
    more: int
    less: int
    stories: list[StoryVotes]
    segments: list[SegmentVotes]


class HistoryPoint(BaseModel):
    at: datetime
    ctr: float
    projected_ctr: float
    locked: bool
    weights: dict[str, float]


class WeightEvent(BaseModel):
    at: datetime
    action: Literal["lock", "unlock", "reset"]
    by: str | None = None


class WeightHistoryOut(BaseModel):
    segment: str
    label: str
    points: list[HistoryPoint]
    events: list[WeightEvent]


class SpotlightCard(BaseModel):
    article_id: str
    title: str
    source: str
    url: str
    summary: str
    topic_label: str
    clicks: int
    real_clicks: int
    more: int
    less: int
    love: int


class FeaturedSpotlight(BaseModel):
    article: SpotlightCard
    featured_by: str | None = None
    featured_at: datetime
    until: datetime


class SpotlightOut(BaseModel):
    candidates: list[SpotlightCard]
    featured: FeaturedSpotlight | None = None


class SpotlightFeature(BaseModel):
    article_id: str


class SlackChannel(BaseModel):
    id: str
    name: str
    private: bool = False


class SlackStatusOut(BaseModel):
    connected: bool
    team: str | None = None
    channel_id: str | None = None
    channel_name: str | None = None
    last_post_at: datetime | None = None
    last_error: str | None = None
    alerts_enabled: bool = True
    last_alert_at: datetime | None = None
    last_alert: str | None = None
    slack_readers: int = 0


class PickItem(BaseModel):
    n: int
    article_id: str
    title: str
    votes: int = 0


class PicksOut(BaseModel):
    enabled: bool
    date: str | None = None
    channel_name: str | None = None
    posted_at: datetime | None = None
    checked_at: datetime | None = None
    items: list[PickItem] = []
    last_shoutout_at: datetime | None = None
    last_shoutout_label: str | None = None
    last_shoutout_name: str | None = None


class SlackAlertsIn(BaseModel):
    enabled: bool


class ReaderSlackOut(BaseModel):
    available: bool
    team: str | None = None
    enabled: bool = False
    last_sent_at: datetime | None = None
    last_error: str | None = None


class ReaderSlackIn(BaseModel):
    enabled: bool


class SlackSettingsIn(BaseModel):
    channel_id: str
    channel_name: str


class SheetsStatusOut(BaseModel):
    connected: bool
    spreadsheet_id: str | None = None
    url: str | None = None
    auto_export: bool = False
    exported_count: int = 0
    pending_count: int = 0
    last_export_at: datetime | None = None
    last_week: str | None = None
    last_error: str | None = None
    last_monthly_at: datetime | None = None
    team_sources: list["TeamSource"] = []
    paused_sources: list["PausedSource"] = []
    auto_trials: bool = True


class PausedSource(BaseModel):
    name: str
    url: str
    paused_at: datetime | None = None
    pause_score: int | None = None


class TeamSource(BaseModel):
    name: str
    url: str
    checked_at: datetime | None = None


class SheetsSettingsIn(BaseModel):
    auto_export: bool


SheetsStatusOut.model_rebuild()


class CrmSuggestionOut(BaseModel):
    available: bool
    found: bool = False
    company: str | None = None
    jobtitle: str | None = None
    industry: str | None = None
    job_role: str | None = None
    seniority: str | None = None
    topics: list[str] = []


class HubSpotStatusOut(BaseModel):
    connected: bool
    readers_missing: int = 0
    readers_enriched: int = 0
    last_enrich_at: datetime | None = None
    last_checked: int = 0
    last_matched: int = 0
    last_filled: int = 0
    engagement_enabled: bool = True
    last_engagement_at: datetime | None = None
    last_engagement_matched: int = 0
    last_engagement_logged: int = 0
    last_engagement_error: str | None = None
    companies_watched: int = 0
    last_scan_at: datetime | None = None
    last_scan_flagged: int = 0
    company_alerts_enabled: bool = True
    engaged_list_url: str | None = None
    engaged_list_at: datetime | None = None
    engaged_top: list["EngagedReader"] = []
    rising: list["EngagedReader"] = []
    rising_list_url: str | None = None
    digest_enabled: bool = True
    last_digest_at: datetime | None = None
    last_digest_owners: int = 0
    last_digest_with_news: int = 0
    last_digest_sent: int = 0
    rising_alerts_enabled: bool = True
    last_rising_alert_at: datetime | None = None
    tasks_enabled: bool = True
    last_tasks_at: datetime | None = None
    last_tasks_created: int = 0


class EngagedReader(BaseModel):
    rank: int
    name: str
    email: str
    company: str | None = None
    score: int
    opens: int
    clicks: int
    top_topics: list[str] = []
    baseline: float = 0
    jump: float | None = None


class CompanyRef(BaseModel):
    id: str
    name: str


class CompanyNewsItem(BaseModel):
    article_id: str
    title: str
    source: str
    url: str | None = None
    published_at: datetime | None = None
    companies: list[CompanyRef]
    readers_at_company: int = 0
    risk_level: str | None = None
    risk_kind: str | None = None
    risk_reason: str | None = None
    at_risk: bool = False
    risk_deals: list[str] = []


class SourceQuality(BaseModel):
    name: str
    url: str
    ingested: int
    passed: int
    in_briefings: int
    slots: int
    clicks: int
    ctr: float
    score: int | None = None
    low_since: datetime | None = None


class LeaderRow(BaseModel):
    slack_user_id: str
    name: str
    picks: int
    in_briefings: int
    clicks: int
    ctr: float
    best_story: str | None = None
    badges: list[str] = []

HubSpotStatusOut.model_rebuild()


class SourceSuggestion(BaseModel):
    id: str
    name: str
    url: str
    why: str
    similar_to: str | None = None
    stories: int
    basis: str
    status: str
    created_at: datetime


class SourceTrial(BaseModel):
    id: str
    name: str
    url: str
    trial_until: datetime
    ended: bool
    active: bool
    ingested: int
    in_briefings: int
    clicks: int
    score: int | None = None


class CompanyOwnerRow(BaseModel):
    id: str
    name: str
    owner_id: str | None = None
    owner_name: str | None = None
    target: bool = False
    suggested_owner_id: str | None = None
    suggested_owner_name: str | None = None
    suggested_reason: str | None = None


class OwnerOption(BaseModel):
    id: str
    name: str
    email: str


class CompaniesOut(BaseModel):
    companies: list[CompanyOwnerRow]
    owners: list[OwnerOption]


class OwnerIn(BaseModel):
    owner_id: str


class DigestPreview(BaseModel):
    owner_name: str
    email: str
    subject: str
    stories: int
    companies: list[str]
    highlights: dict[str, str | None] = {}
    html: str


class TaskOutcome(BaseModel):
    task_id: str
    reader: str
    email: str
    company: str | None = None
    owner: str | None = None
    created_at: datetime
    status: str
    completed: bool
    completed_at: str | None = None
    score_at_task: int
    score_now: int
    stayed_engaged: bool


class TaskOutcomesOut(BaseModel):
    tasks: list[TaskOutcome]
    total: int
    completed: int
    stayed_when_completed: float | None = None
    stayed_when_open: float | None = None
