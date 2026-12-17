import json
import pg_store
from storage import database_path
from fastapi.responses import FileResponse
import profiles
import reviews
import activity
import places
from functools import lru_cache
from accounts import STARTERS, install, identity, router
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal
from fastapi import FastAPI, Request, Response, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from matching import IST, STOPS, SPURS, evaluate, moment, duration, meeting_match

from accounts import provision_admin

ROOT = Path(__file__).parent
import os, re, secrets, tempfile, shutil, threading
from contextvars import ContextVar
from fastapi.responses import HTMLResponse

DEMO = os.getenv("VERCEL") == "1" and not pg_store.using_postgres()
demo_dir = Path(tempfile.mkdtemp(prefix="lift-")) if DEMO else None
DB = str(demo_dir / "template.sqlite" if DEMO else database_path())
active_db = ContextVar("active_db", default=DB)
demo_lock = threading.Lock()
if not pg_store.using_postgres():
    Path(DB).parent.mkdir(parents=True,exist_ok=True)
def account(db,uid):
    return db.execute("SELECT id,name,role,approved FROM accounts WHERE id=?",(uid,)).fetchone()

def now():
    return datetime.now(IST)
def check(ok, message, code=409):
    if not ok:
        raise HTTPException(code, message)

@contextmanager
def transaction(readonly=False):
    if pg_store.using_postgres():
        with pg_store.transaction(readonly) as session:
            yield session
        return
    db = sqlite3.connect(active_db.get(), timeout=10)
    db.row_factory = sqlite3.Row
    try:
        db.execute("BEGIN" if readonly else "BEGIN IMMEDIATE")
        yield db
        db.commit()
    finally:
        db.close()

def tomorrow():
    return (now()+timedelta(days=1)).date().isoformat()

def init():
    with transaction() as db:
        if pg_store.using_postgres():
            check(db.execute("SELECT obj_description(to_regnamespace('fairtaxi'),'pg_namespace')").fetchone()[0]==pg_store.SCHEMA_VERSION,
                  "Run postgres_setup.py before starting the PostgreSQL application.",503)
            provision_admin(db)
        else:
            for sql in [
                "CREATE TABLE IF NOT EXISTS checkins(offer INTEGER, action TEXT, stamped TEXT, PRIMARY KEY(offer,action))",
                "CREATE TABLE IF NOT EXISTS tips(offer INTEGER PRIMARY KEY, amount INTEGER NOT NULL)",
                "CREATE TABLE IF NOT EXISTS settings(id INTEGER PRIMARY KEY, approved INTEGER)",
                "CREATE TABLE IF NOT EXISTS posts(id INTEGER PRIMARY KEY, owner TEXT, kind TEXT, data TEXT, open INTEGER DEFAULT 1)",
                """CREATE TABLE IF NOT EXISTS offers(id INTEGER PRIMARY KEY, leg INTEGER, rider INTEGER, proposer TEXT,
                quote TEXT, expires TEXT, status TEXT DEFAULT 'pending')""",
                "CREATE UNIQUE INDEX IF NOT EXISTS active_leg ON offers(leg) WHERE status IN ('confirmed','started','completed')",
                "CREATE UNIQUE INDEX IF NOT EXISTS active_request ON offers(rider) WHERE status IN ('confirmed','started','completed')"]:
                db.execute(sql)
            install(db)
            reviews.install(db)
        for index in ("posts_owner ON posts(owner)","offers_leg ON offers(leg)",
                      "offers_rider ON offers(rider)","pending_expiry ON offers(expires) WHERE status='pending'"):
            db.execute("CREATE INDEX IF NOT EXISTS "+index)
        setting=db.execute("SELECT approved FROM settings WHERE id=1").fetchone()
        for uid,(name,role) in STARTERS.items():
            approved=uid=="devan" and (setting[0] if setting else 1)
            db.execute("INSERT INTO accounts VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO NOTHING",(uid,name,role,"00"*16,"locked",int(approved)))
        if not db.execute("SELECT 1 FROM settings").fetchone():
            db.execute("INSERT INTO settings VALUES (1,1)")
            day = tomorrow()
            for owner,kind,end,early,late in [("devan","leg","Nilambur","14:00","14:30"),("maya","request","Thrissur","14:10","14:25")]:
                body = dict(origin="Kochi Airport",destination=end,early=day+"T"+early,late=day+"T"+late,
                            seats=4 if kind=="leg" else 2,bags=2,detour=20,buffer=15,deadline=None,leg_type="return")
                db.execute("INSERT INTO posts(owner,kind,data) VALUES(?,?,?)",(owner,kind,json.dumps(body)))

init()
app = FastAPI(title="Fair Taxi")
app.include_router(router(transaction))

if DEMO:
    # Each browser gets a private disposable copy, including its own demo staff.
    from accounts import derive
    with transaction() as db:
        for uid in ("maya", "devan", "admin"):
            salt = secrets.token_hex(16)
            db.execute("UPDATE accounts SET salt=?, digest=? WHERE id=?",
                       (salt, derive("TryLift2026", salt), uid))

    @app.middleware("http")
    async def demo_session(req: Request, call_next):
        key = req.cookies.get("__Host-liftdemo", "")
        fresh = not re.fullmatch("[0-9a-f]{64}", key)
        if fresh:
            key = secrets.token_hex(32)
        path = req.url.path
        if path in ("/", "/index.html", "/client", "/driver", "/operations"):
            user = {"/driver":"devan", "/operations":"admin"}.get(path, "maya")
            banner = ('<aside style="background:#ffedbf;color:#243732;text-align:center;padding:10px;font:15px/1.5 system-ui">'
                      'Private demo · Data may reset. Use fictional details only. '
                      f'Sign in with <b>{user}</b> and <b>TryLift2026</b></aside>')
            html = (ROOT/"web"/"index.html").read_text(encoding="utf-8")
            response = HTMLResponse(html.replace("<body>", "<body>"+banner))
        elif path.startswith("/api/"):
            target = demo_dir / (key + ".sqlite")
            with demo_lock:
                if not target.exists():
                    if len(list(demo_dir.glob("*.sqlite"))) >= 501 or shutil.disk_usage(demo_dir).free < 32*1024**2:
                        return Response('{"detail":"Demo is at capacity."}', status_code=503, media_type="application/json")
                    shutil.copyfile(DB, target)
            token = active_db.set(str(target))
            try:
                response = await call_next(req)
            finally:
                active_db.reset(token)
        else:
            return await call_next(req)
        if fresh:
            response.set_cookie("__Host-liftdemo", key, secure=True, httponly=True, samesite="lax")
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["X-Robots-Tag"] = "noindex"
        return response

class Post(BaseModel):
    origin:str
    destination:str
    early:str
    late:str
    deadline:str|None=None
    buffer:int=Field(15,ge=0,le=180)
    detour:int=Field(20,ge=0,le=180)
    seats:int=Field(1,ge=1,le=8)
    bags:int=Field(1,ge=0,le=10)
    leg_type:Literal["return","outbound"]="return"

@app.post("/api/posts")
def publish(body:Post,req:Request):
    with transaction() as db:
        return insert_post(db,identity(db,req),body)

def insert_post(db,person,body):
    data=body.model_dump()
    profiles.ready_for_booking(db,person)
    role=account(db,person)["role"]
    check(role!="admin","Choose a driver or passenger.",403)
    if role=="driver":
        check(account(db,person)["approved"],"Driver approval is required.",403)
        check(body.leg_type!="outbound" or body.deadline,"Enter the original pickup deadline.",422)
    if role!="driver" or body.leg_type!="outbound":
        data.update(deadline=None,leg_type="return")
    allowed=places.VALID
    check(body.origin in allowed and body.destination in allowed and body.origin!=body.destination,"Select two different places from the Kerala directory.",422)
    try:
        early,late=moment(body.early),moment(body.late)
        check(now()<=late and early<=late,"Check the date and time window.",422)
        for key in ("early","late","deadline"):
            if data[key]:
                stamp=moment(data[key])
                check(stamp.year<9999 and stamp.isoformat(timespec="minutes")[:16]==data[key],
                      "Enter local IST dates and times to the minute.",422)
        if data["deadline"]:
            travel=duration(body.origin,body.destination)[0] if all(
                x in STOPS or x in SPURS for x in (body.origin,body.destination)) else 0
            check(moment(body.deadline)>early and max(early,now())+timedelta(minutes=travel+body.buffer)<=moment(body.deadline),
                  "Leave earlier to reach the next pickup with your arrival buffer.",422)
    except ValueError:
        raise HTTPException(422,"Enter valid local dates and times.")
    for field in ("early","late","deadline"):
        if data[field]: data[field]=moment(data[field]).strftime("%Y-%m-%dT%H:%M")
    kind="leg" if role=="driver" else "request"
    cur=db.execute("INSERT INTO posts(owner,kind,data) VALUES(?,?,?) RETURNING id",(person,kind,json.dumps(data)))
    pid=cur.fetchone()[0]
    notify_matches(db,person,kind,data)
    return {"id":pid}

def notify_matches(db,person,kind,data):
    stamp=now()
    notified=set()
    rows=db.execute("""SELECT p.owner,p.data FROM posts p JOIN accounts a ON a.id=p.owner
        WHERE p.open=1 AND p.kind<>? AND (p.kind='request' OR a.approved=1) ORDER BY p.id""",(kind,))
    for row in rows:
        owner=row["owner"]
        if owner in notified: continue
        other=json.loads(row["data"])
        leg,rider=(data,other) if kind=="leg" else (other,data)
        q=evaluate(leg,rider,stamp)
        if q:
            details=dict(origin=rider["origin"],destination=rider["destination"],pickup=q["pickup"])
            db.execute("INSERT INTO alerts(recipient,subject,event,details) VALUES(?,?,'matched',?)",
                       (owner,person,json.dumps(details)))
            notified.add(owner)

def retire_post(db,uid,pid,reason):
    row=db.execute("SELECT * FROM posts WHERE id=? AND owner=?",(pid,uid)).fetchone()
    check(row,"Post unavailable.",404)
    data=json.loads(row["data"])
    check(row["open"] and now()<=moment(data["late"]),"Only an open, unexpired post can be changed.")
    expire_offers(db)
    data["closure"]=reason
    db.execute("UPDATE posts SET open=0,data=? WHERE id=?",(json.dumps(data),pid))
    db.execute("UPDATE offers SET status='superseded' WHERE (leg=? OR rider=?) AND status='pending'",(pid,pid))

@app.put("/api/posts/{pid}")
def edit_post(pid:int,body:Post,req:Request):
    with transaction() as db:
        uid=identity(db,req)
        retire_post(db,uid,pid,"revised")
        return insert_post(db,uid,body)

@app.delete("/api/posts/{pid}")
def withdraw_post(pid:int,req:Request):
    with transaction() as db:
        retire_post(db,identity(db,req),pid,"withdrawn")
        return {"ok":True}

def posts(db,where="",params=()):
    return {r["id"]:{**dict(r),**json.loads(r["data"])} for r in db.execute("SELECT * FROM posts "+where+" ORDER BY id",params)}
def quote(db,l,r):
    check(l["kind"]=="leg" and r["kind"]=="request","Invalid pairing.")
    if not (l["open"] and r["open"] and account(db,l["owner"])["approved"]):
        return None
    return evaluate(l,r,now())
def fare_range(reference):
    base=(reference+2)//3
    return base, base+700

def fare_fields(q):
    low,high=fare_range(q["reference"])
    return {"minimum":low,"maximum":high,"revision":q.get("revision",0)}

def expire_offers(db):
    db.execute("UPDATE offers SET status='expired' WHERE status='pending' AND expires<=?",(now().isoformat(),))


@app.post("/api/requests/{rid}/meet/{lid}")
def change_pickup(rid:int,lid:int,req:Request):
    with transaction() as db:
        person=identity(db,req)
        items=posts(db,"WHERE id IN (?,?) AND open=1",(rid,lid))
        r,l=items.get(rid),items.get(lid)
        check(r and l and r["owner"]==person and r["kind"]=="request" and l["kind"]=="leg"
              and account(db,l["owner"])["approved"],"Unavailable pickup.",409)
        suggestion=meeting_match(l,r,now())
        check(suggestion,"This pickup is no longer available.")
        data=json.loads(r["data"])
        data["origin"]=suggestion["origin"]
        retire_post(db,person,rid,"revised")
        return insert_post(db,person,Post(**data))

def later_match(db,leg,rider):
    # Offer an extension only when a real route fits within the following hour.
    latest = moment(rider["late"])
    if latest < now() or quote(db,leg,rider):
        return None
    return later_quote(leg,rider,now())

def later_quote(leg,rider,stamp):
    latest=moment(rider["late"])
    widened = {**rider, "late": (latest+timedelta(hours=1)).isoformat()}
    result = evaluate(leg,widened,stamp)
    if result and moment(result["pickup"]) > latest:
        return result
    return None

@app.post("/api/requests/{rid}/extend/{lid}")
def extend_window(rid:int,lid:int,req:Request):
    with transaction() as db:
        person=identity(db,req)
        items=posts(db,"WHERE id IN (?,?)",(rid,lid))
        r,l=items.get(rid),items.get(lid)
        check(r and l and r["owner"]==person and r["kind"]=="request" and l["kind"]=="leg",
              "Request unavailable.",403)
        suggestion=later_match(db,l,r)
        check(suggestion,"This later pickup is no longer available.")
        data=json.loads(r["data"])
        data["late"]=suggestion["pickup"].replace(" ","T")
        db.execute("UPDATE posts SET data=? WHERE id=?",(json.dumps(data),rid))
        return {"late":data["late"]}

def require_staff(db, req):
    check(account(db,identity(db,req))["role"]=="admin","Admin access required.",403)

@app.get("/api/operations/accounts/{role}")
def registered_accounts(role:Literal["client","driver"], req:Request, res:Response):
    with transaction(readonly=True) as db:
        require_staff(db,req)
        rows=db.execute("""SELECT a.id,a.name,a.approved,p.town,p.complete,p.vehicle,p.plate
            FROM accounts a LEFT JOIN profiles p ON p.owner=a.id WHERE a.role=?
            ORDER BY lower(a.name),a.id""",(role,))
        res.headers["Cache-Control"]="no-store"
        return [dict(row) for row in rows]

@app.get("/api/operations/matches")
def suggested_matches(req:Request, res:Response):
    with transaction(readonly=True) as db:
        require_staff(db,req)
        active_pairs={(o["leg"],o["rider"]) for o in db.execute("SELECT leg,rider FROM offers WHERE status='pending' AND expires>?",(now().isoformat(),))}
        available=[p for p in posts(db,"WHERE open=1").values() if moment(p["late"])>=now()]
        names={row["id"]:row["name"] for row in db.execute("SELECT id,name FROM accounts")}
        approved={row["id"] for row in db.execute("SELECT id FROM accounts WHERE role='driver' AND approved=1")}
        legs=[p for p in available if p["kind"]=="leg" and p["owner"] in approved]
        requests=[p for p in available if p["kind"]=="request"]
        matches=[]
        stamp=now()
        for leg in legs:
            for rider in requests:
                if (leg["id"],rider["id"]) in active_pairs: continue
                result=evaluate(leg,rider,stamp)
                if result:
                    matches.append(dict(driver=names[leg["owner"]],client=names[rider["owner"]],
                                        leg=leg["id"],rider=rider["id"],origin=rider["origin"],
                                        destination=rider["destination"],pickup=result["pickup"],fare=result["fare"]))
        res.headers["Cache-Control"]="no-store"
        return sorted(matches,key=lambda m:m["pickup"])

def trip_history(db, visible, include_payments):
    """Batch only authorized offer IDs, below SQLite's bind parameter limit."""
    events, tips, feedback, receipts = {}, {}, {}, {}
    for start in range(0,len(visible),500):
        batch=visible[start:start+500]
        ids=[o["id"] for o in batch]
        where=" WHERE offer IN ("+",".join("?" for _ in ids)+")"
        for row in db.execute("SELECT offer,action,stamped FROM checkins"+where,ids):
            events.setdefault(row["offer"],{})[row["action"]]=row["stamped"]
        for row in db.execute("SELECT offer,amount FROM tips"+where,ids):
            tips[row["offer"]]=row["amount"]
        if not any(o["status"]=="completed" for o in batch):
            continue
        for row in db.execute("SELECT offer,driver_stars,taxi_stars,driver_comment,taxi_comment FROM reviews"+where,ids):
            review=dict(row)
            key=review.pop("offer")
            feedback[key]=review
        if include_payments:
            for row in db.execute("SELECT offer,amount,method,stamped FROM collections"+where+" ORDER BY offer,total",ids):
                receipt=dict(row)
                key=receipt.pop("offer")
                receipts.setdefault(key,[]).append(receipt)
    return events,tips,feedback,receipts

@app.get("/api/state")
def state(req:Request,res:Response):
    res.headers["Cache-Control"]="no-store"
    with transaction(readonly=True) as db:
        person=identity(db,req)
        role=account(db,person)["role"]
        people={row["id"]:row for row in db.execute("SELECT id,name,role,approved FROM accounts")}
        stamp=now()
        scope="" if role=="admin" else "WHERE l.owner=? OR r.owner=?"
        params=() if role=="admin" else (person,person)
        visible=list(db.execute("""SELECT o.* FROM offers o JOIN posts l ON l.id=o.leg
            JOIN posts r ON r.id=o.rider """+scope+" ORDER BY o.id DESC",params))
        items=posts(db) if role=="admin" else posts(db,"""WHERE owner=? OR open=1
            OR id IN (SELECT leg FROM offers WHERE rider IN (SELECT id FROM posts WHERE owner=?))
            OR id IN (SELECT rider FROM offers WHERE leg IN (SELECT id FROM posts WHERE owner=?))""",
            (person,person,person))
        mine=[p for p in items.values() if p["owner"]==person]
        @lru_cache(maxsize=None)
        def listing(driver_id):
            taxi=profiles.public_taxi(db,driver_id)
            return dict(taxi=taxi, ratings=reviews.summary(db,driver_id,profiles.plate_key(taxi["plate"])))

        matches=[]
        alternatives=[]
        meetings=[]
        eligible=[p for p in items.values() if p["open"] and moment(p["late"])>=stamp
                  and (p["kind"]=="request" or people[p["owner"]]["approved"])]
        own_posts=[p for p in eligible if p["owner"]==person]
        others=[p for p in eligible if p["kind"]==("request" if role=="driver" else "leg")]
        for own in own_posts:
            for other in others:
                l,r=(own,other) if role=="driver" else (other,own)
                q=evaluate(l,r,stamp)
                if q:
                    matches.append(dict(leg=l["id"], rider=r["id"], name=people[other["owner"]]["name"],
                                        origin=r["origin"], destination=r["destination"], planned_from=l["origin"],
                                        planned_to=l["destination"], seats=r["seats"], bags=r["bags"],
                                        capacity=l["seats"], bag_capacity=l["bags"], deadline=l["deadline"], **(listing(l["owner"]) if role=="client" else {}), **fare_fields(q), **q))
                elif role=="client":
                    meeting=meeting_match(l,r,stamp)
                    if meeting: meetings.append(meeting)
                    later = later_quote(l,r,stamp)
                    if later:
                        alternatives.append(dict(leg=l["id"],rider=r["id"],origin=r["origin"],
                                                 destination=r["destination"],pickup=later["pickup"],name=people[l["owner"]]["name"],**listing(l["owner"])))
        events,tips,feedback,receipts=trip_history(db,visible,role!="admin")
        inbox=[]
        for row in visible:
            o=dict(row)
            if o["status"]=="pending" and o["expires"]<=stamp.isoformat():
                o["status"]="expired"
            l,r=items[o["leg"]],items[o["rider"]]
            if person in (l["owner"],r["owner"]) or role=="admin":
                recorded=events.get(o["id"],{})
                signals={key:value for key,value in recorded.items() if key in ("ready","bags","walking","arrived")}
                stored=json.loads(o["quote"])
                details={"completed_at":recorded.get("completed")}
                if role in ("client","driver") and o["status"] in ("confirmed","started"):
                    partner=l["owner"] if role=="client" else r["owner"]
                    contact=db.execute("SELECT phone FROM profiles WHERE owner=?",(partner,)).fetchone()
                    details["contact_phone"]=contact[0] if contact else ""
                if role in ("driver","client") and o["status"]=="completed":
                    details["collections"]=receipts.get(o["id"],[])
                staff_details = {"events":recorded,"driver_id":l["owner"],"client_id":r["owner"],"seats":r["seats"],"bags":r["bags"]} if role=="admin" else {}
                inbox.append({**details,"review":feedback.get(o["id"]) if o["status"]=="completed" else None, "awaiting_role":"driver" if o["proposer"]==r["owner"] else "client", **staff_details,**fare_fields(stored),"tip":tips.get(o["id"]), "signals":signals, **dict(o),**stored, "origin":r["origin"],"destination":r["destination"],
                              "driver":people[l["owner"]]["name"],"passenger":people[r["owner"]]["name"]})
        pf=db.execute("SELECT complete FROM profiles WHERE owner=?",(person,)).fetchone()
        stamp=now()
        activity.classify_posts(mine,inbox,role,stamp)
        return dict(server_time=stamp.isoformat(),unread=activity.unread(db,person),profile_status=("complete" if pf["complete"] else "required") if pf else "legacy",person=person,name=people[person]["name"],role=role,stops=list(STOPS)+list(SPURS),day=tomorrow(),
                    mine=mine,meetings=meetings,matches=matches,alternatives=alternatives,offers=inbox,approved=bool(people[person]["approved"]), drivers=[dict(p) for p in people.values() if p["role"]=="driver"] if role=="admin" else [])
class Pair(BaseModel):
    leg:int
    rider:int
    fare:int|None=Field(None,ge=1,strict=True)
@app.post("/api/offers")
def propose(pair:Pair,req:Request):
    with transaction() as db:
        person=identity(db,req)
        profiles.ready_for_booking(db,person)
        items=posts(db,"WHERE id IN (?,?)",(pair.leg,pair.rider))
        check(pair.leg in items and pair.rider in items,"Missing trip.",404)
        l,r=items[pair.leg],items[pair.rider]
        check(person in (l["owner"],r["owner"]),"Access denied.",403)
        q=quote(db,l,r)
        check(q,"This journey no longer fits.")
        q["taxi"]=profiles.public_taxi(db,l["owner"])
        if pair.fare is not None:
            check(person==l["owner"],"Only the driver can edit the fare.",403)
            low,high=fare_range(q["reference"])
            check(pair.fare==low or low+500<=pair.fare<=high,"Fare is outside the allowed range.",422)
            q.update(fare=pair.fare,payout=pair.fare)
        expire_offers(db)
        check(not db.execute("SELECT 1 FROM offers WHERE leg=? AND rider=? AND status='pending'",(pair.leg,pair.rider)).fetchone(),"An offer is already waiting for a response.")
        db.execute("INSERT INTO offers(leg,rider,proposer,quote,expires) VALUES(?,?,?,?,?)",
                   (pair.leg,pair.rider,person,json.dumps(q),min(now()+timedelta(minutes=15),moment(l["late"]),moment(r["late"])).isoformat()))
        return {"ok":True}

class FareEdit(BaseModel):
    amount:int=Field(ge=1,strict=True)
    revision:int=Field(ge=0)

@app.put("/api/offers/{oid}/fare")
def edit_fare(oid:int,body:FareEdit,req:Request):
    with transaction() as db:
        person=identity(db,req)
        expire_offers(db)
        o=db.execute("SELECT * FROM offers WHERE id=?",(oid,)).fetchone()
        check(o,"Unknown offer.",404)
        items=posts(db,"WHERE id IN (?,?)",(o["leg"],o["rider"]))
        l,r=items[o["leg"]],items[o["rider"]]
        check(l["owner"]==person,"Driver access required.",403)
        check(o["status"]=="pending" and quote(db,l,r),"Fare editing has closed.")
        q=json.loads(o["quote"])
        check(body.revision==q.get("revision",0),"The offer changed. Refresh My trips.")
        low,high=fare_range(q["reference"])
        check(body.amount==low or low+500<=body.amount<=high,"Fare is outside the allowed range.",422)
        q.update(fare=body.amount,payout=body.amount,revision=body.revision+1)
        db.execute("UPDATE offers SET quote=?,proposer=? WHERE id=?",(json.dumps(q),person,oid))
        return {"revision":q["revision"]}

@app.put("/api/offers/{oid}/review")
def review_trip(oid:int,body:reviews.TripReview,req:Request):
    with transaction() as db:
        person=identity(db,req)
        trip=db.execute("""SELECT o.status,o.quote,l.owner AS driver,r.owner AS client
            FROM offers o JOIN posts l ON l.id=o.leg JOIN posts r ON r.id=o.rider
            WHERE o.id=?""",(oid,)).fetchone()
        check(trip,"Unknown trip.",404)
        check(person==trip["client"],"Only the client who took this trip can review it.",403)
        check(trip["status"]=="completed","Reviews open after the trip is completed.")
        plate=profiles.plate_key(json.loads(trip["quote"]).get("taxi",{}).get("plate"))
        return reviews.record(db,oid,trip["driver"],plate,body,now().isoformat())

class Tip(BaseModel):
    amount:int=Field(gt=0,le=99999999,strict=True)

@app.put("/api/offers/{oid}/tip")
def give_tip(oid:int,body:Tip,req:Request):
    with transaction() as db:
        person=identity(db,req)
        o=db.execute("SELECT rider,status FROM offers WHERE id=?",(oid,)).fetchone()
        check(o,"Unknown trip.",404)
        owner=db.execute("SELECT owner FROM posts WHERE id=?",(o["rider"],)).fetchone()[0]
        check(owner==person,"Only this trip's client can tip.",403)
        check(o["status"]=="completed","Tips open after completion.")
        existing=db.execute("SELECT amount FROM tips WHERE offer=?",(oid,)).fetchone()
        if existing: check(existing[0]==body.amount,"A tip was already recorded.")
        else: db.execute("INSERT INTO tips VALUES(?,?)",(oid,body.amount))
        return {"tip":body.amount}

@app.post("/api/offers/{oid}/{action}")
def act(oid:int,action:str,req:Request,revision:int=0,post_action:Literal["keep","withdraw"]="keep",
        expected_status:Literal["pending","confirmed"]|None=None):
    with transaction() as db:
        person=identity(db,req)
        expire_offers(db)
        o=db.execute("SELECT * FROM offers WHERE id=?",(oid,)).fetchone()
        check(o,"Offer unavailable.",404)
        items=posts(db,"WHERE id IN (?,?)",(o["leg"],o["rider"]))
        l,r=items[o["leg"]],items[o["rider"]]
        check(person in (l["owner"],r["owner"]),"Access denied.",403)
        s=o["status"]
        if action in ("decline","cancel") and s=="pending":
            check(revision==json.loads(o["quote"]).get("revision",0),"The fare changed. Review this offer again.")
        if action in ("ready","bags","walking","arrived"):
            owner = r["owner"] if action!="arrived" else l["owner"]
            check(person==owner,"Only the assigned traveller can send this update.",403)
            check(s=="confirmed","Check-in is available for confirmed trips.")
            if action!="arrived":
                db.execute("DELETE FROM checkins WHERE offer=? AND action IN ('ready','bags','walking') AND action<>?",(oid,action))
            db.execute("INSERT INTO checkins VALUES(?,?,?) ON CONFLICT(offer,action) DO NOTHING",(oid,action,now().isoformat()))
            return {"id":oid,"action":action}
        if action=="accept":
            check(person!=o["proposer"],"The other party must accept.",403)
            check(revision==json.loads(o["quote"]).get("revision",0),"The fare changed. Refresh My trips and review the new amount.")
            if s in ("confirmed","started","completed"): return {"id":oid}
            current=quote(db,l,r)
            check(s=="pending" and current,"Offer expired or route unavailable.")
            saved=json.loads(o["quote"])
            for key in ("pickup","arrival","latest_pickup","wait_minutes","margin"):
                saved[key]=current[key]
            db.execute("UPDATE offers SET quote=? WHERE id=?",(json.dumps(saved),oid))
            db.execute("UPDATE posts SET open=0 WHERE id IN (?,?)",(l["id"],r["id"]))
            db.execute("UPDATE offers SET status='superseded' WHERE id<>? AND status='pending' AND (leg=? OR rider=?)",(oid,l["id"],r["id"]))
            new="confirmed"
        elif action=="decline":
            check(s=="pending" and person!=o["proposer"],"Only the recipient can decline a pending offer.")
            new="declined"
        elif action=="cancel":
            check(expected_status is None or s==expected_status,"The booking changed. Refresh My trips before cancelling.")
            check(s in ("pending","confirmed"),"This trip cannot be cancelled.")
            if s=="pending":
                check(person==o["proposer"],"Only the sender can cancel an offer.",403)
            else:
                own,other=(l,r) if person==l["owner"] else (r,l)
                for post in (own,other):
                    data=json.loads(post["data"])
                    if post is own and post_action=="withdraw":
                        data["closure"]="withdrawn"
                    available=not data.get("closure") and moment(data["late"])>=now()
                    db.execute("UPDATE posts SET open=?,data=? WHERE id=?",
                               (int(available),json.dumps(data),post["id"]))
                details=dict(trip=oid,origin=r["origin"],destination=r["destination"])
                db.execute("INSERT INTO alerts(recipient,subject,event,details) VALUES(?,?,'cancelled',?)",
                           (other["owner"],person,json.dumps(details)))
            new="cancelled"
        else:
            check(person==l["owner"] and (action,s) in (("start","confirmed"),("complete","started")),"Trip action unavailable.")
            new="started" if action=="start" else "completed"
        db.execute("INSERT INTO checkins VALUES(?,?,?) ON CONFLICT(offer,action) DO NOTHING",(oid,new,now().isoformat()))
        db.execute("UPDATE offers SET status=? WHERE id=?",(new,oid))
        return {"id":oid,"status":new}
@app.post("/api/drivers/{uid}/approval/{approved}")
def approval(uid:str,approved:bool,req:Request):
    with transaction() as db:
        check(account(db,identity(db,req))["role"]=="admin","Admin access required.",403)
        driver=account(db,uid)
        check(driver and driver["role"]=="driver","Unknown driver.",404)
        if bool(driver["approved"]) != approved:
            db.execute("INSERT INTO alerts(recipient,subject,event) VALUES(?,?,?)",
                       (uid,uid,"approved" if approved else "paused"))
        db.execute("UPDATE accounts SET approved=? WHERE id=?",(int(approved),uid))
        return {"approved":approved}

@app.get("/api/profile")
def get_profile(req:Request,res:Response):
    with transaction(readonly=True) as db:
        uid=identity(db,req)
        check(account(db,uid)["role"]!="admin","Client or driver profile required.",403)
        res.headers["Cache-Control"]="no-store"
        profile=profiles.read(db,uid)
        if account(db,uid)["role"]=="driver":
            profile["ratings"]=reviews.summary(db,uid,profiles.plate_key(profile["plate"]))
        return profile

@app.put("/api/profile")
def update_profile(body:profiles.Profile,req:Request):
    with transaction() as db:
        uid=identity(db,req)
        role=account(db,uid)["role"]
        check(role!="admin","Client or driver profile required.",403)
        profiles.save(db,uid,role,body)
        return {"ok":True}

@app.get("/api/places")
def place_directory():
    return places.PLACES

@app.get("/api/alerts/count")
def alert_count(req:Request,res:Response):
    res.headers["Cache-Control"]="no-store"
    with transaction(readonly=True) as db:
        return {"unread":activity.unread(db,identity(db,req))}

@app.get("/api/alerts")
def list_alerts(req:Request,res:Response):
    res.headers["Cache-Control"]="no-store"
    with transaction(readonly=True) as db:
        uid=identity(db,req)
        rows=db.execute("""SELECT n.id,n.subject,n.event,n.created,n.seen,n.details,a.name
            FROM alerts n JOIN accounts a ON a.id=n.subject
            WHERE n.recipient=? ORDER BY n.id DESC""",(uid,))
        return [dict(row,details=json.loads(row["details"])) for row in rows]

@app.put("/api/alerts/{aid}/read")
def mark_alert(aid:int,req:Request):
    with transaction() as db:
        uid=identity(db,req)
        changed=db.execute("UPDATE alerts SET seen=1 WHERE id=? AND recipient=?",(aid,uid))
        check(changed.rowcount,"Notification unavailable.",404)
        return {"ok":True}

@app.get("/api/operations/driver/{uid}")
def driver_details(uid:str,req:Request,res:Response):
    res.headers["Cache-Control"]="no-store"
    with transaction(readonly=True) as db:
        require_staff(db,req)
        driver=account(db,uid)
        check(driver and driver["role"]=="driver","Unknown driver.",404)
        return {**dict(driver),**profiles.read(db,uid)}

class Collection(BaseModel):
    total:int=Field(gt=0,strict=True)
    method:Literal["Cash","UPI"]
    amount:int|None=Field(None,gt=0,strict=True)
    received:int|None=Field(None,ge=0,strict=True)

@app.put("/api/offers/{oid}/collection")
def collect(oid:int,body:Collection,req:Request):
    with transaction() as db:
        uid=identity(db,req)
        trip=db.execute("""SELECT l.owner,o.quote,o.status,COALESCE(t.amount,0) AS tip
            FROM offers o JOIN posts l ON l.id=o.leg LEFT JOIN tips t ON t.offer=o.id
            WHERE o.id=?""",(oid,)).fetchone()
        check(trip,"Unknown trip.",404)
        check(trip["owner"]==uid,"Only the assigned driver can record payment.",403)
        check(trip["status"]=="completed","Complete the trip before recording payment.")
        total=json.loads(trip["quote"])["payout"]+trip["tip"]
        check((body.amount is None)==(body.received is None),"Include the amount and previous balance together.",422)
        target=body.total if body.amount is None else body.received+body.amount
        previous=db.execute("SELECT amount,method FROM collections WHERE offer=? AND total=?",(oid,target)).fetchone()
        if previous:
            check(previous["method"]==body.method and (body.amount is None or previous["amount"]==body.amount),
                  "A different payment was recorded. Refresh Earnings.")
            return {"ok":True}
        received=db.execute("SELECT COALESCE(SUM(amount),0) FROM collections WHERE offer=?",(oid,)).fetchone()[0]
        check(body.total==total and (body.received is None or body.received==received),
              "The balance changed. Refresh Earnings.")
        check(received<target<=total,"Enter an amount within the outstanding balance.")
        db.execute("INSERT INTO collections VALUES(?,?,?,?,?)",
                   (oid,target,target-received,body.method,now().isoformat()))
        return {"ok":True}

@app.get("/client",include_in_schema=False)
@app.get("/driver",include_in_schema=False)
@app.get("/operations",include_in_schema=False)
def portal_page():
    return FileResponse(ROOT/"web"/"index.html",headers={"Cache-Control":"no-store"})

app.mount("/", StaticFiles(directory=ROOT/"web",html=True),name="web")
