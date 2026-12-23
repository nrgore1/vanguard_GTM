"""Isolated LiqMint seats. Existing task rows only; no portfolio or sending access."""
import hashlib
import json
import secrets
import time
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from ..store import now
from .security import hash_password, verify_password

SCOPE = "liqmint_tasks"
MARKER = "liqmint-tasks:"
COOKIE = "__Secure-vanguard_liqmint"
LIMIT = 12
SESSION_SECONDS = 28800
ASSETS = Path(__file__).with_name("liqmint_ui")
TEAM = {
    "liqmint.amit": ("Amit", "amit@vireoka.com"),
    "liqmint.ray": ("Ray", "ray@vireoka.com"),
    "liqmint.myron": ("Myron", "myron@vireoka.com"),
    "liqmint_Navaz": ("Navaz Pathan", "dev.mzafar@gmail.com"),
    "Liqmint_anchit": ("Anchit Srivastava", "anchit@ekasmi.com"),
}
INSTITUTIONAL_ONLY = frozenset({"liqmint_Navaz", "Liqmint_anchit"})
REVIEWER = "naren@vireoka.com"
HOLD_IDS = ("LQI-M001", "LQR-M001")
IDENTITIES = {**TEAM, REVIEWER: ("Narendra Gore", REVIEWER)}
SCHEMA = (
    "CREATE TABLE IF NOT EXISTS liqmint_seats (user_id BIGINT PRIMARY KEY, agentvire_id TEXT UNIQUE NOT NULL, change_required INTEGER NOT NULL DEFAULT 1)",
    "CREATE TABLE IF NOT EXISTS liqmint_sessions (token_hash TEXT PRIMARY KEY, user_id BIGINT NOT NULL, expires_at BIGINT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS liqmint_login_limits (bucket TEXT PRIMARY KEY, count INTEGER NOT NULL, expires_at BIGINT NOT NULL)",
)


def install(conn):
    for sql in SCHEMA:
        conn.execute(sql)


def hash_token(token):
    return hashlib.sha256(token.encode()).hexdigest()


def provision(store, identity, password):
    """Idempotent trusted operator path; does not assign or create tasks."""
    name, email = IDENTITIES[identity]
    stored = MARKER + hash_password(password)
    with store.conn() as conn:
        install(conn)
        conn.execute(
            "INSERT INTO users(email,name,role,password_hash,active,created_at,work_scope) VALUES(?,?,?,?,?,?,?) "
            "ON CONFLICT(email) DO NOTHING",
            (email, name, "user", stored, 1, now(), SCOPE))
        user = conn.execute("SELECT id,role,active,work_scope,password_hash FROM users WHERE email=?", (email,)).fetchone()
        if user is None or (user["role"], user["active"], user["work_scope"]) != ("user", 1, SCOPE) or not user["password_hash"].startswith(MARKER):
            raise ValueError("Existing Vanguard account has a different access scope")
        uid = user["id"]
        link = conn.execute("SELECT agentvire_id FROM liqmint_seats WHERE user_id=?", (uid,)).fetchone()
        if link:
            if link["agentvire_id"] != identity:
                raise ValueError("Existing identity link points to another account")
            return uid, False
        conn.execute("INSERT INTO liqmint_seats(user_id,agentvire_id) VALUES(?,?)", (uid, identity))
        conn.execute("INSERT INTO audit_log(at,action,entity,entity_id,detail) VALUES(?,?,?,?,?)",
                     (now(), "link", "user", str(uid), json.dumps({"scope": SCOPE, "agentvire_id": identity})))
        return uid, True


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=256)


class PasswordChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current: str = Field(min_length=1, max_length=256)
    new: str = Field(min_length=14, max_length=256)


class TaskUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["Not started", "In progress", "Blocked", "Done"]


def router(store):
    api = APIRouter()
    prefix = "/api/liqmint"
    task_filter = ("(property_id='liqmint-institutional' OR (?=0 AND property_id='liqmint')) AND assignee_id=? AND "
                   "(run_id='manual' OR run_id=(SELECT id FROM runs ORDER BY created_at DESC,rowid DESC LIMIT 1))")

    def guard(request):
        # This workspace runs on the configured Vanguard public origin; no cross-origin write flow.
        if request.headers.get("origin") not in {"https://gtm.vireoka.com"}:
            raise HTTPException(403, "Request origin rejected")

    def session(request: Request):
        raw = request.cookies.get(COOKIE, "")
        if not raw or len(raw) > 128:
            raise HTTPException(401, "Sign in to your LiqMint workspace")
        s = store()
        with s.conn() as conn:
            install(conn)
            u = conn.execute(
                "SELECT u.id,u.name,u.password_hash,l.agentvire_id,l.change_required "
                "FROM liqmint_sessions ss JOIN users u ON u.id=ss.user_id "
                "JOIN liqmint_seats l ON l.user_id=u.id "
                "WHERE ss.token_hash=? AND ss.expires_at>? AND u.active=1 AND u.role='user' AND u.work_scope=?",
                (hash_token(raw), int(time.time()), SCOPE)).fetchone()
        if not u or u["agentvire_id"] not in IDENTITIES or not u["password_hash"].startswith(MARKER):
            raise HTTPException(401, "Sign in to your LiqMint workspace")
        return u

    def member(u=Depends(session)):
        if u["change_required"]:
            raise HTTPException(403, "Set your personal password first")
        return u

    @api.get("/liqmint/", include_in_schema=False)
    def page():
        return FileResponse(ASSETS / "index.html", headers={
            "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
            "Referrer-Policy": "no-referrer",
        })

    @api.get("/liqmint/workspace.js", include_in_schema=False)
    def js():
        return FileResponse(ASSETS / "workspace.js", media_type="text/javascript", headers={"Cache-Control": "no-store"})

    @api.get("/liqmint/workspace.css", include_in_schema=False)
    def css():
        return FileResponse(ASSETS / "workspace.css", media_type="text/css")

    @api.post(prefix + "/login")
    def login(body: Login, request: Request, response: Response):
        guard(request)
        response.headers["Cache-Control"] = "no-store"
        email = body.email.casefold().strip()
        if email not in {e for _, e in IDENTITIES.values()}:
            raise HTTPException(401, "Invalid LiqMint credentials")
        s = store()
        stamp = int(time.time())
        bucket = hash_token(email)
        with s.conn() as conn:
            install(conn)
            limit = conn.execute(
                "INSERT INTO liqmint_login_limits(bucket,count,expires_at) VALUES(?,?,?) "
                "ON CONFLICT(bucket) DO UPDATE SET "
                "count=CASE WHEN liqmint_login_limits.expires_at<=? THEN 1 ELSE liqmint_login_limits.count+1 END,"
                "expires_at=CASE WHEN liqmint_login_limits.expires_at<=? THEN excluded.expires_at ELSE liqmint_login_limits.expires_at END "
                "RETURNING count", (bucket, 1, stamp+900, stamp, stamp)).fetchone()
        if limit["count"] > LIMIT:
            raise HTTPException(429, "Try again in 15 minutes")
        u = s.user_by_email(email)
        if not u or (u["active"], u["role"], u["work_scope"]) != (1, "user", SCOPE) or not u["password_hash"].startswith(MARKER) or not verify_password(body.password, u["password_hash"].removeprefix(MARKER)):
            raise HTTPException(401, "Invalid LiqMint credentials")
        raw = secrets.token_urlsafe(32)
        with s.conn() as conn:
            seat = conn.execute("SELECT change_required FROM liqmint_seats WHERE user_id=?", (u["id"],)).fetchone()
            if not seat:
                raise HTTPException(401, "Invalid LiqMint credentials")
            conn.execute("DELETE FROM liqmint_sessions WHERE expires_at<=?", (stamp,))
            conn.execute("INSERT INTO liqmint_sessions VALUES(?,?,?)", (hash_token(raw), u["id"], stamp+SESSION_SECONDS))
            conn.execute("DELETE FROM liqmint_login_limits WHERE bucket=?", (bucket,))
        response.set_cookie(COOKIE,raw,max_age=SESSION_SECONDS,path=prefix,secure=True,httponly=True,samesite="strict")
        return {"change_required": bool(seat["change_required"])}

    @api.get(prefix + "/session")
    def state(response: Response, u=Depends(session)):
        response.headers["Cache-Control"] = "no-store"
        return {"name": u["name"], "change_required": bool(u["change_required"]),
                "company_reviewer": u["agentvire_id"] == REVIEWER}

    @api.post(prefix + "/password")
    def change(body: PasswordChange, request: Request, response: Response, u=Depends(session)):
        guard(request)
        if body.current == body.new or not verify_password(body.current,u["password_hash"].removeprefix(MARKER)):
            raise HTTPException(422, "Provide the current password and a different new password")
        stored = MARKER + hash_password(body.new)
        with store().conn() as conn:
            updated = conn.execute("UPDATE users SET password_hash=? WHERE id=? AND active=1 AND role='user' AND work_scope=? AND password_hash=?",
                                   (stored,u["id"],SCOPE,u["password_hash"])).rowcount
            if not updated:
                raise HTTPException(409, "Account changed; sign in again")
            conn.execute("UPDATE liqmint_seats SET change_required=0 WHERE user_id=?", (u["id"],))
            conn.execute("DELETE FROM liqmint_sessions WHERE user_id=?", (u["id"],))
        response.delete_cookie(COOKIE,path=prefix,secure=True,httponly=True,samesite="strict")
        return {"ok": True}

    @api.post(prefix + "/logout")
    def logout(request: Request,response: Response,u=Depends(session)):
        guard(request)
        with store().conn() as conn:
            conn.execute("DELETE FROM liqmint_sessions WHERE token_hash=?", (hash_token(request.cookies[COOKIE]),))
        response.delete_cookie(COOKIE,path=prefix,secure=True,httponly=True,samesite="strict")
        return {"ok": True}

    @api.get(prefix + "/tasks")
    def tasks(response: Response,u=Depends(member)):
        response.headers["Cache-Control"] = "no-store"
        reviewer = u["agentvire_id"] == REVIEWER
        where, args = (("property_id IN ('liqmint','liqmint-institutional') AND "
                        "assignee_id IN (SELECT id FROM users WHERE active=1 AND work_scope='liqmint_tasks') "
                        "AND (run_id='manual' OR run_id=(SELECT id FROM runs ORDER BY created_at DESC,rowid DESC LIMIT 1))", ())
                       if reviewer else (task_filter, (int(u["agentvire_id"] in INSTITUTIONAL_ONLY),u["id"])))
        rows = store().q(
            "SELECT rowid AS id,task_id,property_id,status,priority,due_date,body FROM tasks WHERE "+where+
            " ORDER BY due_date IS NULL,due_date,priority,rowid", args)
        for row in rows:
            row["description"] = json.loads(row.pop("body")).get("description","")
            row["locked"] = row["task_id"] in HOLD_IDS
            row["can_update"] = not reviewer and not row["locked"]
        return {"tasks":rows}

    @api.get(prefix + "/company")
    def company(response: Response,u=Depends(member)):
        if u["agentvire_id"] != REVIEWER:
            raise HTTPException(403, "Vireoka company reviewer required")
        response.headers["Cache-Control"] = "no-store"
        return {"company": "Vireoka", "campaigns": store().q(
            "SELECT id,property_id,name,status FROM campaigns "
            "WHERE property_id IN ('vireoka','liqmint','liqmint-institutional') ORDER BY property_id,id LIMIT 200")}

    @api.patch(prefix + "/tasks/{tid}")
    def update(tid: int,body: TaskUpdate,request: Request,u=Depends(member)):
        guard(request)
        if u["agentvire_id"] == REVIEWER:
            raise HTTPException(403, "The LiqMint review workspace is read-only")
        with store().conn() as conn:
            params = (tid,int(u["agentvire_id"] in INSTITUTIONAL_ONLY),u["id"])
            changed = conn.execute("UPDATE tasks SET status=?,updated_at=? WHERE rowid=? AND "+task_filter+
                                   " AND task_id NOT IN (?,?)", (body.status,now(),*params,*HOLD_IDS)).rowcount
            if not changed:
                task = conn.execute("SELECT task_id FROM tasks WHERE rowid=? AND "+task_filter,params).fetchone()
                if task and task["task_id"] in HOLD_IDS:
                    raise HTTPException(423,"Outreach is locked pending explicit owner approval")
                raise HTTPException(404,"Assigned current task not found")
            conn.execute("INSERT INTO audit_log(at,user_id,action,entity,entity_id,detail) VALUES(?,?,?,?,?,?)",
                         (now(),u["id"],"update","task",str(tid),json.dumps({"status":body.status,"scope":SCOPE})))
        return {"ok":True}

    return api
