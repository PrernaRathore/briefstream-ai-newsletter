"""Admin operations: pipeline runs, article feed, audits, insights, analytics."""

from fastapi import APIRouter, Depends, HTTPException

from lib import pipeline
from lib.auth import require_role
from lib.db import db
from lib.demo import ensure_demo_cohort
from lib.topics import INDUSTRIES, JOB_ROLES, SENIORITY, TOPICS
from models.schemas import ArticleOut, AuditOut, InsightOut, RunCreate, RunOut

router = APIRouter()
admin_only = Depends(require_role("admin"))

STAGE_SETS = {
    "all": pipeline.ALL_STAGES,
    "ingest": ["ingest", "classify", "dedupe", "score"],
    **{s: [s] for s in pipeline.STAGES},
}


@router.get("/meta/taxonomy")
async def taxonomy():
    """Public catalogue for onboarding: 40 topics, industries, roles, seniority."""
    return {"topics": TOPICS, "industries": INDUSTRIES, "job_roles": JOB_ROLES, "seniority": SENIORITY}


@router.get("/admin/overview", dependencies=[admin_only])
async def overview():
    snap = await pipeline.analytics_snapshot()
    runs = await db.pipeline_runs.find({}, {"_id": 0}).sort("started_at", -1).limit(8).to_list(8)
    audit = await db.audits.find_one({}, {"_id": 0}, sort=[("created_at", -1)])
    insight = await db.insights.find_one({}, {"_id": 0}, sort=[("created_at", -1)])
    return {
        **snap,
        "runs": [RunOut(**r).model_dump(mode="json") for r in runs],
        "audit": AuditOut(**audit).model_dump(mode="json") if audit else None,
        "insight": InsightOut(**insight).model_dump(mode="json") if insight else None,
    }


@router.post("/admin/runs", response_model=RunOut, dependencies=[admin_only])
async def start_run(body: RunCreate):
    stages = STAGE_SETS.get(body.stage)
    if not stages:
        raise HTTPException(422, f"unknown stage '{body.stage}'")
    return RunOut(**await pipeline.start_run(stages, trigger="admin"))


@router.get("/admin/runs/{run_id}", response_model=RunOut, dependencies=[admin_only])
async def get_run(run_id: str):
    doc = await db.pipeline_runs.find_one({"id": run_id}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "run not found")
    return RunOut(**doc)


@router.get("/admin/articles", response_model=list[ArticleOut], dependencies=[admin_only])
async def articles(filter: str = "all", limit: int = 60):
    q: dict = {}
    if filter == "passed":
        q = {"passed": True}
    elif filter == "duplicates":
        q = {"is_canonical": False}
    elif filter == "rejected":
        q = {"passed": False}
    docs = await db.articles.find(q, {"_id": 0}).sort("ingested_at", -1).limit(min(limit, 200)).to_list(200)
    return [ArticleOut(**d) for d in docs]


@router.get("/admin/audits", response_model=list[AuditOut], dependencies=[admin_only])
async def audits():
    return [AuditOut(**d) for d in await db.audits.find({}, {"_id": 0}).sort("created_at", -1).limit(14).to_list(14)]


@router.get("/admin/insights", response_model=list[InsightOut], dependencies=[admin_only])
async def insights():
    return [InsightOut(**d) for d in await db.insights.find({}, {"_id": 0}).sort("created_at", -1).limit(10).to_list(10)]


@router.post("/admin/demo-cohort", dependencies=[admin_only])
async def demo_cohort():
    return await ensure_demo_cohort()
