"""Isolated WeddingOS marketing workspace; legacy portfolio routes stay closed."""
import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from ..store import now
from .db import METRICS, RESULT_FIELDS
from .marketing_password import PasswordChange, REVIEWER, SCOPE, rotate

PROPERTY = "weddingos"
ATMAKOSH = ("atmakosh", "weddingos", "jodibana", "jodiusa", "oratoplus", "memoire", "coffeebook")


class TaskUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["Not started", "In progress", "Done", "Blocked"]
    notes: str = Field(default="", max_length=2000)


def router(store, signed_in_user, ResultIn):
    api = APIRouter(prefix="/api/marketing")

    def scoped(u=Depends(signed_in_user)):
        if (u["role"], u["work_scope"]) != ("user", SCOPE):
            raise HTTPException(403, "WeddingOS marketing seat required")
        return u

    def member(u=Depends(scoped)):
        if u.get("change_required"):
            raise HTTPException(403, "Change your password before opening the Atmakosh workspace")
        return u

    @api.post("/password")
    def password_change(body: PasswordChange, request: Request, u=Depends(scoped)):
        if request.headers.get("origin") != "https://gtm.vireoka.com":
            raise HTTPException(403, "Request origin rejected")
        return rotate(store(), u, body)

    @api.get("/workspace")
    def workspace(u=Depends(member)):
        s = store()
        reviewer = u["email"] == REVIEWER
        scope = ATMAKOSH if reviewer else (PROPERTY, u["id"])
        clause = "IN (" + ",".join("?" for _ in ATMAKOSH) + ")" if reviewer else "=?"
        own = "" if reviewer else " AND assignee_id=?"
        tasks = s.q(
            "SELECT rowid AS id,task_id,priority,status,due_date,notes,body FROM tasks "
            "WHERE property_id "+clause+own+" ORDER BY due_date IS NULL,due_date,priority,rowid", scope)
        for task in tasks:
            content = json.loads(task.pop("body"))
            task["description"] = content.get("description", "")
            task["kpi"] = content.get("kpi", "")
        totals = ",".join(f"COALESCE(SUM(r.{m}),0) AS {m}" for m in METRICS)
        owned_campaign = "" if reviewer else " AND c.owner_id=?"
        campaigns = s.q(
            f"SELECT c.id,c.name,c.kind,c.status,COUNT(r.id) AS result_count,{totals} "
            "FROM campaigns c LEFT JOIN campaign_results r ON r.campaign_id=c.id "
            "WHERE c.property_id "+clause+owned_campaign+" GROUP BY c.id ORDER BY c.name,c.id", scope)
        owned_partner = "" if reviewer else " AND owner_id=?"
        partners = s.q(
            "SELECT id,name,stage,next_step,next_step_date FROM partners "
            "WHERE property_id "+clause+owned_partner+" ORDER BY name,id", scope)
        return {"property_id": "atmakosh" if reviewer else PROPERTY,
                "role": "Atmakosh company review (read-only)" if reviewer else "Partner / marketing lead",
                "read_only": reviewer, "tasks": tasks,
                "campaigns": campaigns, "partners": partners}

    @api.patch("/tasks/{tid}")
    def update_task(tid: int, body: TaskUpdate, u=Depends(member)):
        if u["email"] == REVIEWER:
            raise HTTPException(403, "WeddingOS review is read-only")
        s = store()
        with s.conn() as conn:
            changed = conn.execute(
                "UPDATE tasks SET status=?,notes=?,updated_at=? "
                "WHERE rowid=? AND property_id=? AND assignee_id=?",
                (body.status, body.notes, now(), tid, PROPERTY, u["id"])).rowcount
            if not changed:
                raise HTTPException(404, "assigned task not found")
        s.audit(u["id"], "update", "task", tid, {"status": body.status, "workspace": PROPERTY})
        return {"ok": True}

    @api.post("/campaigns/{cid}/results", status_code=201)
    def add_result(cid: int, body: ResultIn, u=Depends(member)):
        if u["email"] == REVIEWER:
            raise HTTPException(403, "WeddingOS review is read-only")
        # Set result columns explicitly and enforce campaign ownership in the same write.
        data = body.model_dump()
        data["date"] = body.date.isoformat()
        columns = (*RESULT_FIELDS, "created_by", "created_at")
        args = [data[k] for k in RESULT_FIELDS] + [u["id"], now(), cid, PROPERTY, u["id"]]
        s = store()
        with s.conn() as conn:
            inserted = conn.execute(
                f"INSERT INTO campaign_results(campaign_id,{','.join(columns)}) "
                f"SELECT id,{','.join('?' for _ in columns)} FROM campaigns "
                "WHERE id=? AND property_id=? AND owner_id=? RETURNING id", args).fetchone()
            if inserted is None:
                raise HTTPException(404, "assigned campaign not found")
        s.audit(u["id"], "create", "result", inserted["id"], {"campaign_id": cid, "workspace": PROPERTY})
        return {"id": inserted["id"]}

    return api
