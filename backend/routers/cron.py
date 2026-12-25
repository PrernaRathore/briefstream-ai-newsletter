"""Platform cron webhooks (.emergent/crons.yml). Bearer-checked, idempotent, ack fast."""

import hmac
import os

from fastapi import APIRouter, HTTPException, Request
from pymongo.errors import DuplicateKeyError

from lib import pipeline
from lib.dates import now_utc
from lib.db import db
from lib.origin import public_origin

router = APIRouter()

JOBS = {
    "ingest": ["ingest", "classify", "dedupe", "score"],
    "generate": ["briefings"],
    "deliver": ["send"],
    "weekly": ["review"],
    "picks": ["picks"],
    "shoutout": ["shoutout"],
}


@router.post("/cron/{job}")
async def cron(job: str, request: Request):
    # Cron endpoints must ack 2xx immediately; enqueue/background the actual work.
    secret = os.environ.get("WEBHOOK_CRON_SECRET", "")
    auth = request.headers.get("authorization", "")
    token = auth[7:] if auth.lower().startswith("bearer ") else ""
    if not secret or not token or not hmac.compare_digest(token, secret):
        raise HTTPException(401, "unauthorized")
    if job not in JOBS:
        raise HTTPException(404, "unknown job")
    try:
        envelope = await request.json()
    except Exception:
        envelope = None
    if envelope is not None and not isinstance(envelope, dict):
        raise HTTPException(400, "invalid body")
    run_key = request.headers.get("x-webhook-id") or (envelope or {}).get("run_id")
    if run_key:
        try:
            await db.cron_deliveries.insert_one({"run_id": run_key, "job": job, "received_at": now_utc()})
        except DuplicateKeyError:
            return {"status": "duplicate"}
    run = await pipeline.start_run(JOBS[job], trigger=f"cron:{job}", base_url=public_origin(request))
    return {"status": "accepted", "run_id": run["id"]}
