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
