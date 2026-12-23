import json

from fastapi.testclient import TestClient

from vanguard.web import app as webapp
from vanguard.web.db import WebStore
from vanguard.web.security import hash_password


def test_scoped_seat_can_only_work_its_own_weddingos_records(tmp_path, monkeypatch):
    monkeypatch.setenv("VANGUARD_JWT_SECRET", "synthetic-marketing-test")
    monkeypatch.setenv("VANGUARD_DATABASE_URL", "")
    # An opt-in disposable test database exercises the same flow on PostgreSQL.
    import os
    s = WebStore(tmp_path / "workspace.db", url=os.environ.get("VANGUARD_DISPOSABLE_TEST_DATABASE", ""))
    monkeypatch.setattr(webapp, "_store", s)
    client = TestClient(webapp.create_app())
    password = "Synthetic-test-password"
    s.create_user("admin@example.com", "Synthetic admin", "admin", hash_password(password))

    def login(email):
        response = client.post("/api/auth/login", json={"email": email, "password": password})
        assert response.status_code == 200
        return {"Authorization": "Bearer " + response.json()["token"]}

    admin = login("admin@example.com")
    seat = {"email": "marketing@example.com", "name": "Synthetic lead", "role": "user",
            "password": password, "work_scope": "weddingos_marketing"}
    assert client.post("/api/users", json=dict(seat, role="admin"), headers=admin).status_code == 422
    created = client.post("/api/users", json=seat, headers=admin)
    assert created.status_code == 201
    uid = created.json()["id"]
    assert client.post("/api/users", json=seat, headers=admin).status_code == 409
    headers = login(seat["email"])
    assert client.get("/api/me", headers=headers).json()["work_scope"] == "weddingos_marketing"
    assert client.patch(f"/api/users/{uid}", json={"role": "admin"}, headers=admin).status_code == 422

    task_ids, campaign_ids, partner_ids = [], [], []
    for index, (property_id, owner) in enumerate([("weddingos", uid), ("weddingos", 1), ("liqmint", uid)]):
        task_ids.append(s.insert("tasks", dict(run_id="manual", property_id=property_id, task_id=f"T-{index}",
                                              day=1, body=json.dumps({"description": "Synthetic task"}), assignee_id=owner)))
        campaign_ids.append(s.insert("campaigns", dict(property_id=property_id, owner_id=owner, name=f"Campaign {index}")))
        partner_ids.append(s.insert("partners", dict(property_id=property_id, owner_id=owner, name=f"Partner {index}",
                                                    kind="design_partner", contact_email="not-shared@example.com")))
    response = client.get("/api/marketing/workspace", headers=headers)
    assert response.status_code == 200
    workspace = response.json()
    for key, ids in (("tasks", task_ids), ("campaigns", campaign_ids), ("partners", partner_ids)):
        assert [row["id"] for row in workspace[key]] == ids[:1]
    assert "not-shared@example.com" not in response.text

    for path in ("/api/dashboard", "/api/properties", "/api/tasks", "/api/partners", "/api/campaigns",
                 "/api/users", "/api/audit", "/api/outreach/stats"):
        assert client.get(path, headers=headers).status_code == 403
    assert client.post("/api/partners", json={"property_id": "oratoplus", "name": "Denied",
                                              "kind": "design_partner"}, headers=headers).status_code == 403
    assert client.get("/api/marketing/workspace", headers=admin).status_code == 403
    assert client.get("/api/marketing/workspace").status_code == 401
    task = {"status": "Done", "notes": "Verified"}
    result = {"date": "2026-12-15", "signups": 5, "conversions": 2, "spend_usd": 15.50}
    for tid, cid in zip(task_ids[1:], campaign_ids[1:]):
        assert client.patch(f"/api/marketing/tasks/{tid}", json=task, headers=headers).status_code == 404
        assert client.post(f"/api/marketing/campaigns/{cid}/results", json=result, headers=headers).status_code == 404
    assert client.patch(f"/api/marketing/tasks/{task_ids[0]}", json=dict(task, assignee_id=1), headers=headers).status_code == 422
    assert client.patch(f"/api/marketing/tasks/{task_ids[0]}", json=task, headers=headers).status_code == 200
    assert client.post(f"/api/marketing/campaigns/{campaign_ids[0]}/results", json=result, headers=headers).status_code == 201
    workspace = client.get("/api/marketing/workspace", headers=headers).json()
    assert workspace["tasks"][0]["status"] == "Done"
    assert workspace["campaigns"][0]["signups"] == 5
    assert workspace["campaigns"][0]["spend_usd"] == 15.50
    assert client.patch(f"/api/users/{uid}", json={"active": False}, headers=admin).status_code == 200
    assert client.get("/api/marketing/workspace", headers=headers).status_code == 401


def test_company_review_is_atmakosh_only_and_founder_retains_portfolio(tmp_path, monkeypatch):
    monkeypatch.setenv("VANGUARD_JWT_SECRET","synthetic-company-test")
    monkeypatch.setenv("VANGUARD_DATABASE_URL","")
    s=WebStore(tmp_path/"company.db")
    monkeypatch.setattr(webapp,"_store",s)
    password="synthetic-company-password"
    uid=s.create_user("founder","Founder","admin",hash_password(password))
    with TestClient(webapp.create_app()) as c:
        def login(email):
            r=c.post("/api/auth/login",json={"email":email,"password":password})
            assert r.status_code==200
            return {"Authorization":"Bearer "+r.json()["token"]}
        founder=login("founder")
        assert c.get("/api/properties",headers=founder).status_code==200
        answer=c.post("/api/users",headers=founder,json=dict(email="naren@atmakosh.com",name="Reviewer",
                      password=password,role="user",work_scope="weddingos_marketing"))
        assert answer.status_code==201
        ids=[s.insert("campaigns",dict(property_id=prop,owner_id=uid,name=prop))
             for prop in ("weddingos","jodibana","liqmint")]
        atmakosh=login("naren@atmakosh.com")
        assert c.get("/api/me",headers=atmakosh).json()["change_required"]
        assert c.get("/api/marketing/workspace",headers=atmakosh).status_code==403
        assert c.get("/api/properties",headers=atmakosh).status_code==403
        assert c.post(f"/api/marketing/campaigns/{ids[0]}/results",headers=atmakosh,
                      json={"date":"2026-12-15","signups":1}).status_code==403
        from vanguard.web.security import make_token
        legacy={"Authorization":"Bearer wos-marketing:"+make_token(answer.json()["id"],"user",scoped=True)}
        assert c.get("/api/marketing/workspace",headers=legacy).status_code==401
        target="/api/marketing/password"
        changed="synthetic-new-personal-password"
        assert c.post(target,headers=atmakosh,json={"current":password,"new":changed}).status_code==403
        rotation=atmakosh | {"Origin":"https://gtm.vireoka.com"}
        assert c.post(target,headers=rotation,json={"current":password,"new":password}).status_code==422
        assert c.post(target,headers=rotation,json={"current":"incorrect","new":changed}).status_code==422
        assert c.post(target,headers=rotation,json={"current":password,"new":changed}).status_code==200
        assert c.get("/api/marketing/workspace",headers=atmakosh).status_code==401
        assert c.post("/api/auth/login",json={"email":"naren@atmakosh.com","password":password}).status_code==401
        r=c.post("/api/auth/login",json={"email":"naren@atmakosh.com","password":changed})
        assert r.status_code==200 and not r.json()["user"]["change_required"]
        atmakosh={"Authorization":"Bearer "+r.json()["token"]}
        workspace=c.get("/api/marketing/workspace",headers=atmakosh).json()
        assert workspace["read_only"] and {r["id"] for r in workspace["campaigns"]}==set(ids[:2])
        assert c.get("/api/properties",headers=atmakosh).status_code==403
        assert c.get("/api/liqmint/tasks",headers=atmakosh).status_code==401
        assert c.post(f"/api/marketing/campaigns/{ids[0]}/results",headers=atmakosh,
                      json={"date":"2026-12-15","signups":1}).status_code==403
