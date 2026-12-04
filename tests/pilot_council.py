"""Run on a fully seeded and synthetically approved *_demo database."""
import os
from unittest.mock import patch
from fastapi.testclient import TestClient
from fastapi import HTTPException
from app.main import app
from app.auth_limits import admission
from app.pilot_content import ERROR
from pilot_acceptance import checked,profile,run_quiz

def shared(first,second):
    client,auth = profile("Общий навык")
    first_url = "/api/learn/"+first
    second_url = "/api/learn/"+second
    nodes = checked(client.get(first_url+"/preview"))["nodes"]
    skill = next(n["competency_id"] for n in nodes if n["name"]==ERROR)
    sid = str(skill)
    seen,initial = run_quiz(client,first,{ERROR})
    state = checked(client.get(second_url+"/progress"))
    assert state["history"]==[] and state["results"][sid]["knowledge_status"]=="possible_gap"
    assert state["results"][sid]["session_id"]==initial["session_id"]
    more,_ = run_quiz(client,second,set())
    state = checked(client.get(second_url+"/progress"))
    assert set(seen).isdisjoint(more)
    assert state["results"][sid]["session_id"]==initial["session_id"]
    thin = next(e for e in state["history"][0]["estimates"] if e["competency_id"]==skill)
    assert thin["total"]<=1
    fresh,retake = run_quiz(client,second,set(),skill)
    assert set(fresh).isdisjoint(seen+more)
    last,_ = run_quiz(client,first,{ERROR},skill)
    assert set(last).isdisjoint(fresh+seen+more)
    state = checked(client.get(first_url+"/progress"))
    assert state["results"][sid]["knowledge_status"]=="mastered"
    assert state["results"][sid]["session_id"]==retake["session_id"]
    assert all(row["session_id"]!=retake["session_id"] for row in state["history"])
    routes = checked(client.get("/api/account/routes"))
    assert {r["slug"] for r in routes}=={first,second}
    with patch.dict(os.environ,REMI_SMTP_HOST="fake.invalid",REMI_SMTP_FROM="test@example.invalid"),patch("app.accounts.send_recovery") as mail:
        checked(client.post("/api/account/recovery",json={"email":auth["email"]}))
        address,token = mail.call_args.args
        assert address==auth["email"]
        body = {"token":token,"password":auth["password"]+"new"}
        checked(client.post("/api/account/recovery/finish",json=body))
        assert client.get(first_url+"/progress").status_code==401
        assert client.post("/api/account/recovery/finish",json=body).status_code==400
        checked(client.post("/api/account/login",json={**auth,"password":body["password"]}))
        assert checked(client.get(first_url+"/progress"))==state

if __name__=="__main__":
    assert os.environ["PGDATABASE"].endswith("_demo")
    shared("control","control-signals")
    shared("control-signals","control")
    c = TestClient(app)
    for path in ("/api/pilot/control","/api/pilot/derivatives","/api/pilot/control/retake/1"):
        assert c.get(path).status_code==404
    assert c.get("/demo").status_code==200
    invalid = c.post("/api/account/login",json={"email":"x","password":"demo42"})
    assert invalid.status_code==422 and "demo42" not in invalid.text
    for i in range(16):
        with admission("example-ip","example-key"): pass
    try:
        with admission("example-ip","example-key"): pass
    except HTTPException as e:
        assert e.status_code==429
    else:
        raise AssertionError("Expected account throttle")
    print("Два порядка, обе фазы, история, одноразовое восстановление, отдельное демо и ограничения — OK")
