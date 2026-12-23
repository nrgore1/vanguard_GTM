"""Versioned first-sign-in rotation for the scoped Atmakosh Vanguard account."""
import json

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from ..store import now
from .security import hash_password, verify_password

MARKETING_MARKER = "wos-marketing:"
SCOPE = "weddingos_marketing"
REVIEWER = "naren@atmakosh.com"


class PasswordChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current: str = Field(min_length=1, max_length=256)
    new: str = Field(min_length=14, max_length=256)


def account_password_version(user):
    if (user["email"], user["work_scope"], user["role"]) == (REVIEWER, SCOPE, "user"):
        return user["marketing_password_version"]
    return None


def rotate(store, user, body):
    if user["email"] != REVIEWER or not user.get("change_required"):
        raise HTTPException(403, "No first-sign-in password change is pending")
    if body.current == body.new:
        raise HTTPException(422, "Choose a password different from your current password")
    account = store.user(user["id"])
    if not account or not account["active"] or account_password_version(account) != 0:
        raise HTTPException(409, "Account changed; sign in again")
    old = account["password_hash"]
    if not old.startswith(MARKETING_MARKER) or not verify_password(body.current, old.removeprefix(MARKETING_MARKER)):
        raise HTTPException(422, "Current password is incorrect")
    updated = MARKETING_MARKER + hash_password(body.new)
    with store.conn() as conn:
        changed = conn.execute(
            "UPDATE users SET password_hash=?,marketing_password_version=1 WHERE id=? AND email=? AND "
            "active=1 AND role='user' AND work_scope=? AND marketing_password_version=0 AND password_hash=?",
            (updated, user["id"], REVIEWER, SCOPE, old),
        ).rowcount
        if changed != 1:
            raise HTTPException(409, "Account changed; sign in again")
        conn.execute("INSERT INTO audit_log(at,user_id,action,entity,entity_id,detail) VALUES(?,?,?,?,?,?)",
                     (now(), user["id"], "password_changed", "user", str(user["id"]),
                      json.dumps({"scope": SCOPE, "first_sign_in": True})))
    return {"ok": True, "sign_in_again": True}
