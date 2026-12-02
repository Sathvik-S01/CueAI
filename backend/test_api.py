from pathlib import Path
import socket
import subprocess
import webbrowser

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from .main import app
from .storage import Account,engine_for,pw_hash


@pytest.fixture
def api(tmp_path,monkeypatch):
    monkeypatch.setenv("CUEAI_HOME",str(tmp_path))
    monkeypatch.delenv("CUEAI_OLLAMA_MODEL",raising=False)
    with TestClient(app,base_url="http://127.0.0.1") as client:
        yield client


def test_shift_handoff_requires_confirmation(api):
    assert api.get("/api/cases").status_code==401
    assert api.post("/api/demo").status_code==200
    cases = api.get("/api/cases").json()
    assert cases and all(c["engineer"]=="demo" and c["status"]=="Active" for c in cases)
    case = next(c for c in cases if c["owner"]=="GTS" and c["engineer"]=="demo" and c["status"]=="Active")
    path = "/api/cases/"+str(case["id"])
    before = api.get("/api/briefing").json()
    result = api.post(path+"/simulate").json()
    assert result["analysis"]["suggested_owner"]=="Support"
    assert api.get(path).json()["owner"]=="GTS"
    changed = api.post(path+"/confirm",json={"owner":"Support","reason":"Confirmed validation request","event_id":result["id"]}).json()
    assert changed["owner"]=="Support" and changed["segments"][-1]["ended_at"] is None
    assert api.get("/api/briefing").json()["action_required"]==before["action_required"]+1
    notices = api.get("/api/notifications").json()
    assert any(n["case_id"]==case["id"] for n in notices)
    assert api.post(f"/api/notifications/{notices[0]['id']}/read").json()["is_read"]
    assert api.post("/api/admin/reset").status_code==200
    assert api.get(path).json()["owner"]=="GTS"
    assert api.post("/api/logout").status_code==200
    assert api.get(path).status_code==401


def test_reviewed_import_and_access_boundaries(api,monkeypatch):
    monkeypatch.setenv("CUEAI_APPROVED_IMPORT","1")
    monkeypatch.setenv("CUEAI_IMPORT_KEY","test"*10)
    password = "only-in-test-fixture"
    with Session(engine_for("directory.sqlite")) as db, db.begin():
        db.add_all([Account(username="pilot",role="admin",group_name="Blue",password_hash=pw_hash(password)),
                    Account(username="reader",role="engineer",group_name="Amber",password_hash=pw_hash(password))])
    assert api.post("/api/login",json={"username":"pilot","password":password}).status_code==200
    assert api.get("/api/sources").json()["import_enabled"]
    rows = "case_number,product,priority,owner,classification,team,timestamp\nPRIVATE-12,OTDS,P2,GTS,WAITING,GTS,2025-01-15T10:00:00Z"
    upload = api.post("/api/import",files={"file":("a.csv",rows)}).json()
    assert "PRIVATE-12" not in str(upload) and not api.get("/api/cases").json()
    url = f"/api/import/{upload['batch_id']}/approve"
    assert api.post(url).json()=={"cases_retrieved":1,"new_updates":1}
    assert api.post(url).status_code==409
    assert api.post("/api/import",files={"file":("a.csv",rows)}).json()["duplicate"]
    case = api.get("/api/cases").json()[0]
    assert api.post("/api/admin/reset").status_code==403
    assert api.post("/api/logout",headers={"Origin":"http://untrusted.invalid"}).status_code==403
    api.post("/api/login",json={"username":"reader","password":password})
    assert api.get("/api/cases").json()==[]
    assert api.get(f"/api/cases/{case['id']}").status_code==404
    assert api.post("/api/import",files={"file":("a.csv",rows)}).status_code==403


def test_private_demo_and_settings(api):
    api.post("/api/demo")
    create = dict(title="Private manual case",product="OTDS",priority="P3",owner="Support")
    assert api.post("/api/cases",json=create).status_code==201
    assert api.put("/api/preferences",json={"threshold_hours":2,"reminders":False}).json()["threshold_hours"]==2
    assert api.post("/api/shift").json()["username"]=="demo"
    api.cookies.clear()
    assert api.post("/api/demo").status_code==200
    assert all(c["title"]!=create["title"] for c in api.get("/api/cases").json())
    assert api.get("/api/preferences").json()["threshold_hours"]==4


def test_scoped_snapshot_and_local_case_changes_need_no_outbound_access(api,monkeypatch):
    origin = "https://fixture.example"
    monkeypatch.setenv("CUEAI_APPROVED_IMPORT","1")
    monkeypatch.setenv("CUEAI_IMPORT_KEY","test"*10)
    monkeypatch.setenv("CUEAI_SERVICENOW_ORIGIN",origin)
    account = "fixture-user-01"
    with Session(engine_for("directory.sqlite")) as db, db.begin():
        db.add(Account(username=account,role="admin",group_name="Blue",password_hash=pw_hash("test-only")))
    api.post("/api/login",json={"username":account,"password":"test-only"})
    fixture = (Path(__file__).parents[1]/"scraper"/"sample.html").read_bytes()
    fixture = fixture.replace(b"</html>", b"""
      <img src="https://fixture.example/image">
      <script src="https://fixture.example/script"></script>
      <form method="post" action="https://fixture.example/update"><button>Save</button></form>
      </html>""")
    def forbidden(*args, **kwargs):
        pytest.fail("The offline ServiceNow workflow attempted network access or browser/process launch.")
    monkeypatch.setattr(socket,"getaddrinfo",forbidden)
    for method in ("connect","connect_ex","sendto"):
        monkeypatch.setattr(socket.socket,method,forbidden)
    monkeypatch.setattr(subprocess,"Popen",forbidden)
    monkeypatch.setattr(webbrowser,"open",forbidden)
    def stage():
        r = api.post("/api/import",files={"file":("scoped.html",fixture)})
        assert r.status_code==200
        return r.json()
    batch = stage()
    url = origin+"/sn_customerservice_case.do?sys_id="+"0"*30+"23"
    assert batch["records"][0]["servicenow_url"]==url
    assert api.get("/api/cases").json()==[]
    assert api.post(f"/api/import/{batch['batch_id']}/approve").json()=={"cases_retrieved":1,"new_updates":1}
    case, = api.get("/api/cases").json()
    assert case["servicenow_url"]==url and case["engineer"]==account
    assert stage()["approved"]
    path = f"/api/cases/{case['id']}"
    assert api.post(path+"/events",json={"team":"GTS","text":"Please validate."}).status_code==200
    assert api.post(path+"/confirm",json={"owner":"Support","reason":"Taking over validation."}).status_code==200
    assert api.get(path).json()["owner"]=="Support"
    monkeypatch.setenv("CUEAI_SERVICENOW_ORIGIN","https://replacement.example")
    assert api.get(f"/api/cases/{case['id']}").json()["servicenow_url"] is None


@pytest.mark.parametrize("role",["engineer","admin"])
def test_personal_active_scope_cannot_be_widened(api,role):
    with Session(engine_for("directory.sqlite")) as db, db.begin():
        db.add_all([Account(username=name,role=r,group_name="Shared",password_hash=pw_hash("test-only"))
                    for name,r in (("peer","engineer"),("viewer",role))])
    def login(name):
        assert api.post("/api/login",json={"username":name,"password":"test-only"}).status_code==200
    def create(title):
        result = api.post("/api/cases",json=dict(title=title,product="OTDS",priority="P2",owner="GTS"))
        assert result.status_code==201
        return result.json()["id"]
    login("peer")
    peer = create("Other engineer, same group")
    login("viewer")
    mine,closed = create("My waiting case"),create("My resolved case")
    path = f"/api/cases/{closed}"
    assert api.post(path+"/events",json={"team":"GTS","text":"Please validate."}).status_code==200
    notice = next(n["id"] for n in api.get("/api/notifications").json() if n["case_id"]==closed)
    assert api.post(path+"/confirm",json={"owner":"GTS","reason":"Validation complete","resolve":True}).status_code==200
    assert [c["id"] for c in api.get("/api/cases?engineer=peer&scope=all").json()]==[mine]
    assert [c["id"] for c in api.get("/api/briefing").json()["cases"]]==[mine]
    assert api.get("/api/analytics").json()["active"]==1
    assert all(n["case_id"]==mine for n in api.get("/api/notifications").json())
    assert api.post(f"/api/notifications/{notice}/read").status_code==404
    for id in (peer,closed):
        assert api.get(f"/api/cases/{id}").status_code==404
        assert api.post(f"/api/cases/{id}/events",json={"team":"Support","text":"FYI"}).status_code==404


def test_reviewed_import_preserves_handoff_and_missing_timestamp(api,monkeypatch):
    monkeypatch.setenv("CUEAI_APPROVED_IMPORT","1")
    monkeypatch.setenv("CUEAI_IMPORT_KEY","test"*10)
    with Session(engine_for("directory.sqlite")) as db, db.begin():
        db.add(Account(username="pilot",role="admin",group_name="Blue",password_hash=pw_hash("pilot-for-test")))
    api.post("/api/login",json={"username":"pilot","password":"pilot-for-test"})
    data = ("case_number,product,priority,owner,classification,team,timestamp\n"
            "ABC,OTDS,P2,GTS,WAITING,GTS,2025-01-15T10:00:00Z\n"
            "ABC,OTDS,P2,Support,ACTION REQUESTED,GTS,")
    stage = api.post("/api/import",files={"file":("a.csv",data)}).json()
    assert api.post(f"/api/import/{stage['batch_id']}/approve").json()["new_updates"]==2
    case = api.get("/api/cases").json()[0]
    detail = api.get(f"/api/cases/{case['id']}").json()
    assert detail["owner"]=="Support"
    assert detail["events"][0]["analysis"]["timing_estimated"]
    assert detail["segments"][0]["started_at"]==detail["events"][0]["at"]
    report = api.get("/api/analytics").json()
    assert report["handoffs"]=={"GTS to Support":1} and len(report["trend"])==7
    assert report["cumulative_actionable_seconds"] < 60


def test_update_replay_is_idempotent(api):
    api.post("/api/demo")
    case = next(c for c in api.get("/api/cases").json() if c["status"]=="Active" and c["engineer"]=="demo")
    path = f"/api/cases/{case['id']}"
    headers = {"Idempotency-Key":"retry-1"}
    update = {"text":"Please review the trace.","team":"Engineering"}
    first = api.post(path+"/events",json=update,headers=headers)
    second = api.post(path+"/events",json=update,headers=headers)
    assert first.status_code==200 and first.json()==second.json()
    assert api.post(path+"/events",json={**update,"text":"Different payload"},headers=headers).status_code==409
    assert sum(e["text"]==update["text"] for e in api.get(path).json()["events"])==1
