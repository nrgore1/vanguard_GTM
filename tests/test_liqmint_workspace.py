import json
import os

import pytest
from fastapi.testclient import TestClient

from vanguard.web import app as webapp
from vanguard.web.db import WebStore
from vanguard.web.liqmint import COOKIE, provision
from vanguard.web.security import hash_password


def test_liqmint_linked_seats_are_isolated_and_only_update_existing_tasks(tmp_path, monkeypatch):
    monkeypatch.setenv("VANGUARD_JWT_SECRET", "synthetic-test-signing-secret")
    monkeypatch.setenv("VANGUARD_DATABASE_URL", "")
    s = WebStore(tmp_path/"test.db", url=os.getenv("VANGUARD_DISPOSABLE_TEST_DATABASE", ""))
    monkeypatch.setattr(webapp, "_store", s)
    origin = "https://gtm.vireoka.com"
    headers = {"Origin": origin}
    password = "synthetic-first-password"
    admin_id = s.create_user("admin@example.com", "Admin", "admin", hash_password(password))
    amit, created = provision(s, "liqmint.amit", password)
    assert created and provision(s, "liqmint.amit", "not-a-password-reset") == (amit, False)
    ray, _ = provision(s, "liqmint.ray", password)
    s.create_user("myron@vireoka.com", "Different scope", "user", hash_password(password))
    with pytest.raises(ValueError, match="different access scope"):
        provision(s, "liqmint.myron", password)
    own, other, forbidden, older = [
        s.insert("tasks", dict(run_id=run, property_id=prop, task_id=f"T-{i}",
                              day=1, status="Not started", body=json.dumps({"description": f"QA task {i}"}),
                              assignee_id=owner))
        for i, (run, prop, owner) in enumerate((
            ("manual", "liqmint", amit), ("manual", "liqmint-institutional", ray),
            ("manual", "weddingos", amit), ("old", "liqmint", amit),
        ))
    ]
    before = s.q("SELECT rowid,assignee_id,property_id,task_id FROM tasks ORDER BY rowid")
    with TestClient(webapp.create_app(),base_url=origin) as c:
        initial = {"email": "amit@vireoka.com", "password": password}
        new = "synthetic-personal-password"
        assert c.get("/liqmint/").status_code == 200
        assert c.get("/liqmint/workspace.js").status_code == 200
        assert c.post("/api/auth/login",json=initial).status_code == 401
        assert c.post("/api/liqmint/login",json=initial).status_code == 403
        assert c.post("/api/liqmint/login",json=initial,headers=headers).json() == {"change_required":True}
        assert c.get("/api/liqmint/tasks").status_code == 403
        assert c.post("/api/liqmint/password",json={"current":password,"new":new},headers=headers).status_code == 200
        assert c.get("/api/liqmint/tasks").status_code == 401
        assert c.post("/api/liqmint/login",json=initial,headers=headers).status_code == 401
        assert c.post("/api/liqmint/login",json=dict(initial,password=new),headers=headers).json() == {"change_required":False}
        assert c.get("/api/dashboard").status_code == 401
        assert c.get("/api/marketing/workspace").status_code == 401
        assert [t["id"] for t in c.get("/api/liqmint/tasks").json()["tasks"]] == [own]
        for tid in (other,forbidden,older):
            assert c.patch(f"/api/liqmint/tasks/{tid}",json={"status":"Done"},headers=headers).status_code == 404
        assert c.patch(f"/api/liqmint/tasks/{own}",json={"status":"Done","assignee_id":ray},headers=headers).status_code == 422
        assert c.patch(f"/api/liqmint/tasks/{own}",json={"status":"Done"},headers={"Origin":"https://example.com"}).status_code == 403
        assert c.patch(f"/api/liqmint/tasks/{own}",json={"status":"Done"},headers=headers).status_code == 200
        assert c.get("/api/liqmint/tasks").json()["tasks"][0]["status"] == "Done"
        assert c.post("/api/liqmint/tasks",json={},headers=headers).status_code == 405
        assert c.post("/api/liqmint/logout",json={},headers=headers).status_code == 200
        assert c.get("/api/liqmint/tasks").status_code == 401
        assert c.cookies.get(COOKIE) is None
        assert c.post("/api/auth/login",json={"email":"admin@example.com","password":password}).json()["user"]["id"] == admin_id
    assert s.q("SELECT rowid,assignee_id,property_id,task_id FROM tasks ORDER BY rowid") == before
