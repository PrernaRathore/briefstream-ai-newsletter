"""Current-member dependency + role enforcement (Clerk identity, roles in our DB)."""

import os

import requests
from fastapi import Depends, HTTPException
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError
from starlette.concurrency import run_in_threadpool

from clerk_auth import require_user
from lib.db import db
from lib.dates import now_utc

# Highest first; keep `admin`.
ROLES = ["admin", "member"]
DEFAULT_ROLE = "member"
RETIRED_ROLES: dict[str, str] = {}  # removed role -> its replacement
RANK = {r: len(ROLES) - i for i, r in enumerate(ROLES)}

ENV = "live" if os.environ.get("CLERK_PUBLISHABLE_KEY", "").startswith("pk_live_") else "preview"
IN_ENV = {"env": {"$in": [ENV, None]}}


def effective_role(role) -> str:
    role = RETIRED_ROLES.get(role, role)
    return role if role in ROLES else DEFAULT_ROLE


def _admins() -> set[str]:
    return {e.strip().lower() for e in os.environ.get("ADMIN_EMAIL", "").split(",") if e.strip()}


def _clerk_user(uid: str) -> dict | None:
    """One Clerk lookup when a user first signs in: verified email + display name."""
    try:
        r = requests.get(
            f"https://api.clerk.com/v1/users/{uid}",
            timeout=10,
            headers={"Authorization": f"Bearer {os.environ['CLERK_SECRET_KEY']}", "User-Agent": "emergent-app"},
        )
        r.raise_for_status()
        data = r.json()
    except Exception:
        return None
    primary = next((e for e in data.get("email_addresses", []) if e.get("id") == data.get("primary_email_address_id")), None)
    email = (primary or {}).get("email_address")
    verified = bool(primary) and (primary.get("verification") or {}).get("status") == "verified"
    name = " ".join(x for x in [data.get("first_name"), data.get("last_name")] if x) or email
    return {"email": email, "name": name, "email_verified": verified}


def _is_admin_email(uid: str) -> bool:
    info = _clerk_user(uid)
    if not info or not info.get("email"):
        return False
    return info["email"].lower() in _admins() and info.get("email_verified")


async def current_member(user: dict = Depends(require_user)) -> dict:
    """The signed-in user's app profile. Creates it on first sign-in; admin comes from ADMIN_EMAIL."""
    uid = user["user_id"]
    member = await db.users.find_one({"user_id": uid}, {"_id": 0})
    if member is None or not member.get("role"):
        is_admin = await run_in_threadpool(_is_admin_email, uid)
        role = "admin" if is_admin else DEFAULT_ROLE
        info = await run_in_threadpool(_clerk_user, uid)
        doc = {
            "user_id": uid,
            "email": (info or {}).get("email"),
            "name": (info or {}).get("name"),
            "role": role,
            "env": ENV,
            "industry": None,
            "job_role": None,
            "seniority": None,
            "topics": [],
            "keywords": [],
            "onboarding_complete": False,
            "synthetic": False,
            "created_at": now_utc(),
        }
        await db.users.update_one(
            {"user_id": uid, "role": {"$in": [None, ""]}},
            {"$setOnInsert": doc},
            upsert=True,
        )
        try:
            member = await db.users.find_one_and_update(
                {"user_id": uid},
                {"$setOnInsert": doc},
                upsert=True,
                projection={"_id": 0},
                return_document=ReturnDocument.AFTER,
            )
        except DuplicateKeyError:
            member = await db.users.find_one({"user_id": uid}, {"_id": 0})
    if member.get("env") != ENV:
        await db.users.update_one({"user_id": uid}, {"$set": {"env": ENV}})
        member["env"] = ENV
    member["role"] = effective_role(member.get("role"))
    return member


def require_role(*roles: str):
    async def check(member: dict = Depends(current_member)) -> dict:
        if member["role"] not in roles:
            raise HTTPException(status_code=403, detail="Not allowed")
        return member
    return check
