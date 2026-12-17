"""Local registration alerts, collection records and post history."""
import json
from datetime import datetime, timedelta
from matching import moment

def install(db):
    db.execute("""CREATE TABLE IF NOT EXISTS alerts(
        id INTEGER PRIMARY KEY, recipient TEXT NOT NULL, subject TEXT NOT NULL,
        event TEXT NOT NULL, created TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
        seen INTEGER NOT NULL DEFAULT 0, details TEXT NOT NULL DEFAULT '{}')""")
    db.execute("CREATE INDEX IF NOT EXISTS alerts_owner ON alerts(recipient,seen,id)")
    db.execute("""CREATE TABLE IF NOT EXISTS collections(
        offer INTEGER, total INTEGER, amount INTEGER NOT NULL,
        method TEXT NOT NULL, stamped TEXT NOT NULL, PRIMARY KEY(offer,total))""")

def driver_registered(db, uid):
    details=db.execute("SELECT phone,email,plate,remarks FROM profiles WHERE owner=?",(uid,)).fetchone()
    db.execute("""INSERT INTO alerts(recipient,subject,event,details)
        SELECT id,?,'registered',? FROM accounts WHERE role='admin'""",(uid,json.dumps(dict(details))))

def unread(db, uid):
    return db.execute("SELECT COUNT(*) FROM alerts WHERE recipient=? AND seen=0",(uid,)).fetchone()[0]

def classify_posts(mine, bookings, role, stamp):
    key = "leg" if role=="driver" else "rider"
    booked = {o[key]:o for o in bookings if o["status"] in ("confirmed","started","completed")}
    for post in mine:
        trip = booked.get(post["id"])
        post["archived"] = False
        if trip:
            post["activity"] = trip["status"]
            post["trip_id"] = trip["id"]
            if trip["status"]=="completed":
                finished = trip["completed_at"]
                post["archived"] = not finished or stamp >= datetime.fromisoformat(finished)+timedelta(minutes=15)
        elif post.get("closure"):
            post.update(activity=post["closure"],archived=True)
        elif stamp > moment(post["late"]):
            post.update(activity="expired", archived=True)
        else:
            post["activity"]="open"
