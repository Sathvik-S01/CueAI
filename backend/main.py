import asyncio
import csv
import hashlib
import hmac
import json
import os
import re
import secrets
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated
from urllib.parse import urlsplit

from alembic import command
from alembic.config import Config
from fastapi import Depends, FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.encoders import jsonable_encoder
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import delete, inspect, select
from sqlalchemy.orm import Session
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import core
from .acquisition import PRODUCTS, sanitize_file
from .analysis import Owner, Priority, classify
from .case_links import case_link, instance_origin
from .reporting import report
from .seed import seed
from .storage import Account, Directory, ImportBatch, Preferences, Settings, Ticket, engine_for, home, now, pw_hash
from scraper.fixture import extract_fixture

COOKIE = "cueai_sid"
TTL = timedelta(hours=12)


def directory():
    return engine_for("directory.sqlite")


def database(ticket):
    return engine_for(ticket.digest + ".sqlite" if ticket.demo else "operations.sqlite")


def init_db(engine):
    core.Base.metadata.create_all(engine)
    Settings.metadata.create_all(engine)


def migrate_database(engine, *, legacy_demo=False):
    config = Config(str(Path(__file__).resolve().parents[1]/"alembic.ini"))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        if legacy_demo and not inspect(connection).has_table("alembic_version"):
            # Previous demo schemas were built with create_all, not Alembic.
            columns = {col["name"] for col in inspect(connection).get_columns("cases")}
            command.stamp(config,"0002" if "servicenow_url" in columns else "0001")
        command.upgrade(config,"head")


def pref_dict(db):
    return {p.username:{"threshold_hours":p.threshold_hours,"reminders":p.reminders}
            for p in db.scalars(select(Preferences))}


def upkeep():
    clock = now()
    with Session(directory()) as registry, registry.begin():
        expired = registry.scalars(select(Ticket).where(Ticket.expires <= clock)).all()
        for ticket in expired:
            if ticket.demo:
                (home() / (ticket.digest + ".sqlite")).unlink(missing_ok=True)
            registry.delete(ticket)
        active = registry.scalars(select(Ticket).where(Ticket.demo, Ticket.expires > clock)).all()
        engines = [engine_for("operations.sqlite")] + [database(t) for t in active]
    for engine in engines:
        with Session(engine) as db, db.begin():
            core.sweep(db,clock,pref_dict(db))
            db.execute(delete(ImportBatch).where(~ImportBatch.approved,ImportBatch.created < clock-timedelta(days=1)))


@asynccontextmanager
async def lifespan(app):
    Directory.metadata.create_all(directory())
    migrate_database(engine_for("operations.sqlite"))
    with Session(directory()) as registry:
        for ticket in registry.scalars(select(Ticket).where(Ticket.demo, Ticket.expires > now())):
            migrate_database(database(ticket),legacy_demo=True)
    async def tick():
        import logging
        from sqlalchemy.exc import SQLAlchemyError
        while True:
            try:
                await asyncio.to_thread(upkeep)
            except (OSError, SQLAlchemyError):
                logging.getLogger("cueai.scheduler").exception("Reminder sweep failed")
            await asyncio.sleep(60)
    worker = asyncio.create_task(tick())
    try:
        yield
    finally:
        worker.cancel()
        try:
            await worker
        except asyncio.CancelledError:
            pass


app = FastAPI(title="CueAI",version="0.1.0",lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware,allowed_hosts=["127.0.0.1","localhost","[::1]"]+
                   [h.strip() for h in os.getenv("CUEAI_ALLOWED_HOSTS","").split(",") if h.strip()])


@app.middleware("http")
async def protect(request:Request, call_next):
    if request.method not in {"GET","HEAD","OPTIONS"}:
        limit = 1_020_000 if request.url.path=="/api/import" else 32_000
        length = request.headers.get("content-length")
        if request.headers.get("transfer-encoding") or length is None:
            return JSONResponse({"detail":"A bounded Content-Length is required."},status_code=411)
        if not length.isascii() or not length.isdigit() or len(length)>10 or int(length)>limit:
            return JSONResponse({"detail":"Request exceeds the permitted size."},status_code=413)
        origin = request.headers.get("origin")
        if request.headers.get("sec-fetch-site") == "cross-site" or (origin and urlsplit(origin).netloc != request.headers.get("host")):
            return JSONResponse({"detail":"Cross-origin mutation denied"},status_code=403)
    response = await call_next(request)
    if request.url.path.startswith("/api"):
        response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    return response


Text = Annotated[str,StringConstraints(strip_whitespace=True,min_length=1,max_length=4000)]
Short = Annotated[str,StringConstraints(strip_whitespace=True,min_length=1,max_length=160)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Login(Input):
    username: Short
    password: str = Field(min_length=1,max_length=256)


class NewCase(Input):
    title: Short
    product: Short
    priority: Priority
    owner: Owner = "Support"


class Update(Input):
    team: Owner
    text: Text


class Confirmation(Input):
    owner: Owner
    reason: Short
    event_id: int|None = Field(None,gt=0)
    resolve: bool = False


class PrefInput(Input):
    threshold_hours: float = Field(ge=0.1,le=168,allow_inf_nan=False)
    reminders: bool


@dataclass
class Context:
    db: Session
    username: str
    role: str
    group_name: str
    demo: bool


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def issue(registry, response, username, demo):
    token = secrets.token_urlsafe(32)
    ticket = Ticket(digest=digest(token), username=username, demo=demo, expires=now()+TTL)
    registry.add(ticket)
    response.set_cookie(COOKIE,token,max_age=int(TTL.total_seconds()),httponly=True,samesite="strict",
                        secure=os.getenv("CUEAI_HTTPS") == "1",path="/")
    return ticket


def context(request:Request):
    with Session(directory()) as registry:
        ticket = registry.get(Ticket,digest(request.cookies.get(COOKIE,"")))
        if not ticket or ticket.expires <= now():
            raise HTTPException(401,"Sign in to CueAI.")
        user = registry.get(Account,ticket.username) if not ticket.demo else None
        if not ticket.demo and not user:
            raise HTTPException(401,"Account unavailable.")
        with Session(database(ticket)) as db:
            if request.method not in {"GET","HEAD","OPTIONS"}:
                # Read owner/timer state only after competing SQLite writers have finished.
                db.connection().exec_driver_sql("BEGIN IMMEDIATE")
            yield Context(db,ticket.username,user.role if user else "demo",user.group_name if user else "Cloud Support",ticket.demo)


Auth = Annotated[Context, Depends(context)]


@app.post("/api/login")
def login(data:Login,response:Response):
    with Session(directory()) as reg:
        account = reg.get(Account,data.username)
        if account and account.locked_until and account.locked_until > now():
            raise HTTPException(429,"Account temporarily locked.")
        stored = account.password_hash if account else ("0"*32 + ":" + "0"*128)
        if not hmac.compare_digest(stored,pw_hash(data.password,stored.split(":")[0])) or not account:
            if account:
                account.failed += 1
                if account.failed >= 5:
                    account.locked_until,account.failed = now()+timedelta(minutes=5),0
                reg.commit()
            raise HTTPException(401,"Invalid username or password.")
        account.failed,account.locked_until = 0,None
        issue(reg,response,account.username,False)
        result = dict(username=account.username,role=account.role,group_name=account.group_name)
        reg.commit()
        return result


@app.post("/api/demo")
def demo(response:Response,request:Request):
    with Session(directory()) as reg, reg.begin():
        existing = reg.get(Ticket,digest(request.cookies.get(COOKIE,"")))
        if existing and existing.demo and existing.expires > now():
            return dict(username="demo",role="demo",group_name="Cloud Support")
        from sqlalchemy import func
        if reg.scalar(select(func.count()).select_from(Ticket).where(Ticket.demo,Ticket.expires>now())) >= 32:
            raise HTTPException(429,"Demo session limit reached.")
        ticket = issue(reg,response,"demo",True)
        engine = database(ticket)
        init_db(engine)
        with Session(engine) as db, db.begin():
            seed(db,now())
    return dict(username="demo",role="demo",group_name="Cloud Support")


@app.post("/api/logout")
def logout(request:Request,response:Response):
    with Session(directory()) as reg, reg.begin():
        ticket = reg.get(Ticket,digest(request.cookies.get(COOKIE,"")))
        if ticket:
            ticket.expires = now()
    response.delete_cookie(COOKIE,path="/")
    return {"signed_out":True}


@app.get("/api/me")
def me(c:Auth):
    return dict(username=c.username,role=c.role,group_name=c.group_name)


def personal_cases(c):
    return select(core.Case).where(core.Case.engineer==c.username, core.Case.status=="Active")


def get_case(c,id):
    case = c.db.scalar(personal_cases(c).where(core.Case.id==id))
    if not case:
        raise HTTPException(404,"Case not found.")
    return case


def utc(value):
    return value.replace(tzinfo=timezone.utc).isoformat() if not value.tzinfo else value.isoformat()


def serialize(value):
    return jsonable_encoder(value,custom_encoder={datetime:utc})


def views(c):
    stmt = personal_cases(c)
    clock = now()
    prefs = pref_dict(c.db)
    result = []
    for case in c.db.scalars(stmt.order_by(core.Case.id.desc())):
        item = core.case_view(c.db,case,clock)
        item["overdue"] = (case.status!="Resolved" and case.owner=="Support" and
                           item["age_seconds"] >= prefs.get(case.engineer,{}).get("threshold_hours",4)*3600)
        result.append(item)
    return result


@app.get("/api/cases")
def cases(c:Auth):
    return serialize(views(c))


@app.get("/api/analytics")
def analytics(c:Auth):
    return report(c.db,views(c),pref_dict(c.db),now())


@app.get("/api/cases/{id}")
def details(id:int,c:Auth):
    case = get_case(c,id)
    view = core.detail_view(c.db,case,now())
    pref = c.db.get(Preferences,case.engineer)
    view["overdue"] = case.status!="Resolved" and case.owner=="Support" and view["age_seconds"] >= (pref.threshold_hours if pref else 4)*3600
    return serialize(view)


@app.post("/api/cases",status_code=201)
def create(data:NewCase,c:Auth):
    if data.product not in PRODUCTS:
        raise HTTPException(422,"Unsupported product.")
    clock = now()
    case = core.create_case(c.db,dict(**data.model_dump(),number="CUE-"+secrets.token_hex(5).upper(),engineer=c.username,
                                      group_name=c.group_name,source="manual",status="Active",
                                      sla_at=clock+timedelta(hours={"P1":4,"P2":12,"P3":24,"P4":48}[data.priority])),c.username,clock)
    c.db.commit()
    return serialize(core.case_view(c.db,case,clock))


def record(c,case,team,text,synthetic,source_id=None):
    source = "synthetic" if synthetic else "manual"
    if source_id:
        existing = c.db.scalar(select(core.Event).where(core.Event.case_id==case.id,core.Event.source==source,
                                                        core.Event.source_id==source_id))
        if existing:
            if existing.team!=team or existing.text!=text:
                raise HTTPException(409,"This idempotency key already identifies a different update.")
            return {"id":existing.id,"analysis":existing.analysis}
    analysis = classify(text,team,case.owner,case.priority,synthetic=synthetic)
    clock = now()
    event = core.add_event(c.db,case,team,text,analysis,c.username,clock,source,
                           source_id or secrets.token_hex(16),clock)
    c.db.commit()
    return {"id":event.id,"analysis":analysis}


@app.post("/api/cases/{id}/events")
def update(id:int,data:Update,c:Auth,request:Request):
    source_id = request.headers.get("idempotency-key")
    if source_id and not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}",source_id):
        raise HTTPException(422,"Invalid idempotency key.")
    return record(c,get_case(c,id),data.team,data.text,False,source_id)


@app.post("/api/cases/{id}/simulate")
def simulate(id:int,c:Auth):
    if not c.demo:
        raise HTTPException(403,"Simulation is available only in the private demo.")
    return record(c,get_case(c,id),"GTS","Firewall configuration is complete. Please validate connectivity and update the case.",True)


@app.post("/api/cases/{id}/confirm")
def confirm(id:int,data:Confirmation,c:Auth):
    case = get_case(c,id)
    try:
        core.transition(c.db,case,data.owner,data.reason,c.username,now(),event_id=data.event_id,resolve=data.resolve)
    except ValueError as exc:
        raise HTTPException(409,str(exc)) from exc
    c.db.commit()
    if data.resolve:
        return {"id":id,"status":"Resolved"}
    return details(id,c)


@app.get("/api/notifications")
def notifications(c:Auth):
    core.sweep(c.db,now(),pref_dict(c.db))
    c.db.commit()
    stmt = personal_notifications(c).order_by(core.Notification.id.desc())
    return serialize([{k:getattr(n,k) for k in ("id","case_id","message","severity","created_at","is_read")} for n in c.db.scalars(stmt)])


def personal_notifications(c):
    return select(core.Notification).where(core.Notification.engineer==c.username,
            core.Notification.case_id.in_(personal_cases(c).with_only_columns(core.Case.id)))


@app.post("/api/notifications/{id}/read")
def mark_read(id:int,c:Auth):
    n = c.db.scalar(personal_notifications(c).where(core.Notification.id==id))
    if not n:
        raise HTTPException(404,"Notification not found.")
    n.is_read = True
    c.db.commit()
    return {"is_read":True}


def preference(c):
    p = c.db.get(Preferences,c.username)
    if not p:
        p = Preferences(username=c.username,threshold_hours=4,reminders=True)
        c.db.add(p)
    return p


@app.get("/api/preferences")
def preferences(c:Auth):
    p = preference(c)
    return dict(threshold_hours=p.threshold_hours,reminders=p.reminders)


@app.put("/api/preferences")
def set_preferences(data:PrefInput,c:Auth):
    p = preference(c)
    p.threshold_hours,p.reminders = data.threshold_hours,data.reminders
    c.db.commit()
    return data


@app.post("/api/shift")
def shift(c:Auth):
    p = preference(c)
    p.previous_shift,p.shift_start = p.shift_start or now()-timedelta(hours=12),now()
    c.db.commit()
    return briefing(c)


@app.get("/api/briefing")
def briefing(c:Auth):
    clock = now()
    previous = preference(c).previous_shift or clock-timedelta(hours=12)
    items = views(c)
    action = [i for i in items if i["owner"]=="Support"]
    def imminent(i):
        stamp = i["sla_at"]
        if isinstance(stamp,str):
            stamp = datetime.fromisoformat(stamp.replace("Z","+00:00")).replace(tzinfo=None)
        return stamp and stamp <= clock+timedelta(hours=2)
    return serialize(dict(username=c.username,active=len(items),action_required=len(action),waiting=len(items)-len(action),
                          previous_shift=previous,cases=items,overdue=[i["id"] for i in items if i["overdue"]],
                          sla=[i["id"] for i in items if imminent(i)],
                          new_actionable=[i["id"] for i in action if clock-timedelta(seconds=i["age_seconds"])>=previous]))


def import_ok(c):
    return c.role=="admin" and not c.demo and os.getenv("CUEAI_APPROVED_IMPORT")=="1" and len(os.getenv("CUEAI_IMPORT_KEY",""))>=32


@app.get("/api/sources")
def sources(c:Auth):
    batch = c.db.scalar(select(ImportBatch).where(ImportBatch.approved).order_by(ImportBatch.completed.desc()).limit(1)) if import_ok(c) else None
    return serialize(dict(scraper_enabled=False,session_active=False,manual_intervention=True,import_enabled=import_ok(c),
                          last_success=batch.completed if batch else None,cases_retrieved=batch.case_count if batch else 0,
                          new_updates=batch.added if batch else 0,error=None))


@app.post("/api/import")
def stage(c:Auth,file:UploadFile=File(...)):
    if not import_ok(c):
        raise HTTPException(403,"Historical import requires administrator approval and configured pseudonymization.")
    filename = file.filename or ""
    content = file.file.read(1_000_001)
    key = os.environ["CUEAI_IMPORT_KEY"].encode()
    snapshot = filename.lower().endswith(".html")
    if snapshot and not instance_origin():
        raise HTTPException(403,"Configure the approved ServiceNow origin before reviewing a scoped snapshot.")
    try:
        if snapshot:
            if len(content)>1_000_000:
                raise ValueError("Snapshot exceeds limit.")
            rows = extract_fixture(content.decode("utf-8-sig"),key,authenticated_user_id=c.username,
                                   approved_origin=instance_origin())
            if not rows:
                raise ValueError("No matching active cases.")
        else:
            rows = sanitize_file(filename,content,key)
    except (ValueError,csv.Error) as exc:
        if snapshot:
            raise HTTPException(422,"Snapshot rejected. Check personal active-case scope, fields and record links.") from exc
        raise HTTPException(422,"Invalid import: check column names, categories, timestamps and file limits.") from exc
    encoded = json.dumps(rows,sort_keys=True)
    key = digest(c.username+"\n"+encoded if snapshot else encoded)
    batch = c.db.scalar(select(ImportBatch).where(ImportBatch.digest==key))
    duplicate = batch is not None
    if not batch:
        batch = ImportBatch(digest=key,reviewer=c.username,records=encoded)
        c.db.add(batch)
        c.db.commit()
    return dict(batch_id=batch.id,records=rows,duplicate=duplicate,approved=batch.approved)


@app.post("/api/import/{id}/approve")
def approve(id:int,c:Auth):
    if not import_ok(c):
        raise HTTPException(403,"Approval unavailable.")
    batch = c.db.get(ImportBatch,id)
    if not batch or batch.approved:
        raise HTTPException(409,"Batch unavailable or already approved.")
    clock = now()
    seen = set()
    added = 0
    for row in sorted(json.loads(batch.records),key=lambda r:r["timestamp"] or utc(clock)):
        snapshot = "servicenow_url" in row
        if snapshot and (batch.reviewer!=c.username or not instance_origin()):
            raise HTTPException(403,"Scope or configuration no longer permits approving this snapshot.")
        link = row.pop("servicenow_url",None)
        if link:
            try:
                link = case_link(link,instance_origin())
            except ValueError as exc:
                raise HTTPException(409,"The recorded link no longer matches the configured instance.") from exc
        case = c.db.scalar(select(core.Case).where(core.Case.number==row["number"]))
        if snapshot and case and (case.engineer!=c.username or case.status!="Active"):
            raise HTTPException(409,"Snapshot conflicts with the personal active-case scope.")
        at = datetime.fromisoformat(row["timestamp"]).replace(tzinfo=None) if row["timestamp"] else clock
        if not case:
            case = core.create_case(c.db,dict(**{k:row[k] for k in ("number","title","product","priority","owner")},
                                      engineer=c.username,group_name=c.group_name,
                                      source="ServiceNow snapshot" if snapshot else "approved import",status="Active",sla_at=None),c.username,at)
        if link:
            if case.servicenow_url and case.servicenow_url!=link:
                raise HTTPException(409,"Conflicting ServiceNow record links for one case.")
            case.servicenow_url = link
        seen.add(case.id)
        analysis = classify(row["text"],row["team"],case.owner,case.priority)
        analysis.update(classification=row["classification"],provider="Reviewed import",
                        action_required=row["classification"] not in ("FYI","WAITING"),
                        suggested_owner=row["owner"],responsible_team=row["owner"],
                        recorded_owner=row["owner"],timing_estimated=not bool(row["timestamp"]))
        source_id = digest(json.dumps(row,sort_keys=True))
        existing = c.db.scalar(select(core.Event.id).where(core.Event.case_id==case.id,core.Event.source_id==source_id))
        if not existing:
            if case.status=="Resolved":
                raise HTTPException(409,"Batch contains a new update for a resolved case. No rows were imported.")
            event = core.add_event(c.db,case,row["team"],row["text"],analysis,c.username,at,"approved import",source_id,clock)
            latest = c.db.scalar(select(core.Transition).where(core.Transition.case_id==case.id)
                                 .order_by(core.Transition.id.desc()).limit(1))
            if case.engineer==c.username and case.status=="Active" and case.owner!=row["owner"] and at>=latest.effective_at:
                core.transition(c.db,case,row["owner"],"Confirmed owner in reviewed historical record.",
                                c.username,clock,event_id=event.id)
            added += 1
    batch.completed,batch.approved,batch.reviewer,batch.case_count,batch.added = clock,True,c.username,len(seen),added
    c.db.commit()
    return dict(cases_retrieved=len(seen),new_updates=added)


@app.post("/api/admin/reset")
def reset(c:Auth):
    if not c.demo:
        raise HTTPException(403,"Only a private demo can be reset.")
    for table in reversed(core.Base.metadata.sorted_tables):
        c.db.execute(table.delete())
    c.db.execute(delete(Preferences))
    seed(c.db,now())
    c.db.commit()
    return {"reset":True}


dist = Path(__file__).resolve().parents[1] / "frontend" / "dist"
if dist.is_dir():
    @app.get("/sign-in", include_in_schema=False)
    def sign_in_page():
        return FileResponse(dist / "index.html")

    app.mount("/",StaticFiles(directory=dist,html=True),name="console")
