"""Request dependencies: the signed-in RECALLX user and a simple per-user AI rate limiter."""
import logging
import os
import time
from collections import defaultdict, deque

import httpx
from fastapi import Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from clerk_auth import require_user
from lib.pg import get_session
from models.tables import User

log = logging.getLogger("recallx.auth")


async def _clerk_profile(user_id: str) -> dict:
    try:
        async with httpx.AsyncClient(timeout=10) as c:
            r = await c.get(f"https://api.clerk.com/v1/users/{user_id}", headers={
                "Authorization": f"Bearer {os.environ.get('CLERK_SECRET_KEY', '')}", "User-Agent": "recallx"})
        if r.status_code != 200:
            return {}
        d = r.json()
        primary = next((e["email_address"] for e in d.get("email_addresses", [])
                        if e.get("id") == d.get("primary_email_address_id")), None)
        name = " ".join(x for x in [d.get("first_name"), d.get("last_name")] if x)
        return {"email": primary, "display_name": name or (primary.split("@")[0] if primary else "")}
    except httpx.HTTPError:
        return {}


async def current_user(auth: dict = Depends(require_user), db: AsyncSession = Depends(get_session)) -> User:
    user = await db.get(User, auth["user_id"])
    if user:
        return user
    prof = await _clerk_profile(auth["user_id"])
    user = User(id=auth["user_id"], email=prof.get("email"), display_name=prof.get("display_name") or "Engineer")
    db.add(user)
    try:
        await db.commit()
    except IntegrityError:  # concurrent first request created it
        await db.rollback()
        user = await db.get(User, auth["user_id"])
    log.info("user provisioned id=%s", auth["user_id"])
    return user


_WINDOW = 60.0
_LIMIT = int(os.environ.get("AI_RATE_LIMIT_PER_MIN", "12"))
_hits: dict[str, deque] = defaultdict(deque)


def ai_rate_limit(user: User = Depends(current_user)) -> User:
    now = time.monotonic()
    q = _hits[user.id]
    while q and now - q[0] > _WINDOW:
        q.popleft()
    if len(q) >= _LIMIT:
        raise HTTPException(status_code=429, detail="Too many AI requests — wait a minute and retry")
    q.append(now)
    return user
