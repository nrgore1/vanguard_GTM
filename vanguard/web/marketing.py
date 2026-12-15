"""Isolated WeddingOS marketing workspace; legacy portfolio routes stay closed."""
import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from ..store import now
from .db import METRICS, RESULT_FIELDS

PROPERTY = "weddingos"
SCOPE = "weddingos_marketing"


class TaskUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["Not started", "In progress", "Done", "Blocked"]
    notes: str = Field(default="", max_length=2000)


def router(store, signed_in_user, ResultIn):
    api = APIRouter(prefix="/api/marketing")

    def member(u=Depends(signed_in_user)):
        if (u["role"], u["work_scope"]) != ("user", SCOPE):
            raise HTTPException(403, "WeddingOS marketing seat required")
        return u

    @api.get("/workspace")
    def workspace(u=Depends(member)):
        s = store()
        scope = (PROPERTY, u["id"])
        tasks = s.q(
            "SELECT rowid AS id,task_id,priority,status,due_date,notes,body FROM tasks "
            "WHERE property_id=? AND assignee_id=? ORDER BY due_date IS NULL,due_date,priority,rowid", scope)
        for task in tasks:
            content = json.loads(task.pop("body"))
            task["description"] = content.get("description", "")
            task["kpi"] = content.get("kpi", "")
        totals = ",".join(f"COALESCE(SUM(r.{m}),0) AS {m}" for m in METRICS)
        campaigns = s.q(
            f"SELECT c.id,c.name,c.kind,c.status,COUNT(r.id) AS result_count,{totals} "
            "FROM campaigns c LEFT JOIN campaign_results r ON r.campaign_id=c.id "
            "WHERE c.property_id=? AND c.owner_id=? GROUP BY c.id ORDER BY c.name,c.id", scope)
        partners = s.q(
            "SELECT id,name,stage,next_step,next_step_date FROM partners "
            "WHERE property_id=? AND owner_id=? ORDER BY name,id", scope)
        return {"property_id": PROPERTY, "role": "Partner / marketing lead", "tasks": tasks,
                "campaigns": campaigns, "partners": partners}

    @api.patch("/tasks/{tid}")
    def update_task(tid: int, body: TaskUpdate, u=Depends(member)):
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
