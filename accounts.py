"""Local accounts and password-based sessions for the Fair Taxi pilot."""
import hashlib
import hmac
import secrets
import time
from typing import Literal
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
import profiles
import activity

ROLES = Literal["client", "driver", "admin"]
STARTERS = {"devan": ("Devan", "driver"), "maya": ("Maya", "client"),
            "anu": ("Anu", "client"), "admin": ("Pilot desk", "admin")}

def provision_admin(db):
    current = db.execute("SELECT role FROM accounts WHERE id='admin'").fetchone()
    if current:
        if current["role"] != "admin":
            raise RuntimeError("The username admin already belongs to a client or driver. Resolve the username conflict before upgrading.")
        return
    old = db.execute("SELECT role FROM accounts WHERE id='desk'").fetchone()
    if old and old["role"] == "admin":
        db.execute("DELETE FROM logins WHERE person='desk'")
        db.execute("UPDATE accounts SET id='admin' WHERE id='desk'")
    else:
        db.execute("INSERT INTO accounts(id,name,role,salt,digest,approved) VALUES('admin','Pilot desk','admin',?,?,0)",
                   ("00"*16,"locked"))

def install(db):
    db.execute("""CREATE TABLE IF NOT EXISTS accounts(
        id TEXT PRIMARY KEY, name TEXT NOT NULL, role TEXT NOT NULL, salt TEXT NOT NULL,
        digest TEXT NOT NULL, approved INTEGER NOT NULL DEFAULT 0)""")
    db.execute("""CREATE TABLE IF NOT EXISTS logins(
        token TEXT PRIMARY KEY, person TEXT NOT NULL, expires INTEGER NOT NULL)""")
    db.execute("CREATE TABLE IF NOT EXISTS login_failures(ip TEXT, stamp INTEGER)")
    db.execute("DROP TABLE IF EXISTS sessions")
    activity.install(db)
    profiles.install(db)
    provision_admin(db)

def derive(password, salt):
    return hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=32768,r=8,p=3,maxmem=67108864).hex()

def create(db, uid, name, role, password, approved=False):
    salt=secrets.token_hex(16)
    db.execute("INSERT INTO accounts VALUES(?,?,?,?,?,?)",
               (uid,name,role,salt,derive(password,salt),int(approved)))

class Login(BaseModel):
    username: str = Field(min_length=2,max_length=60,pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]*$")
    password: str = Field(min_length=1,max_length=128)
    role: ROLES

class Registration(Login, profiles.Contacts, profiles.TaxiIdentification):
    password: str = Field(min_length=10,max_length=128)
    role: Literal["client","driver"]

def active_role(req):
    role=req.headers.get("X-FairTaxi-Portal","client")
    if role not in ("client","driver","admin"): raise HTTPException(401,"Unknown portal.")
    return role

def identity(db, req):
    role=active_role(req)
    token=req.cookies.get("fairtaxi_"+role,"")
    row=db.execute("SELECT person FROM logins JOIN accounts ON accounts.id=person WHERE token=? AND expires>? AND accounts.role=?",
                   (hashlib.sha256(token.encode()).hexdigest(),int(time.time()),role)).fetchone()
    if not row: raise HTTPException(401,"Sign in to continue.")
    if req.headers.get("X-FairTaxi-Account",row[0]) != row[0]:
        raise HTTPException(401,"This portal changed accounts in another tab. Sign in again.")
    return row[0]

def router(transaction):
    routes=APIRouter(prefix="/api/auth")
    @routes.post("/register",status_code=201)
    def register(body:Registration):
        uid=body.username.lower()
        with transaction() as db:
            if uid in STARTERS or db.execute("SELECT 1 FROM accounts WHERE id=?",(uid,)).fetchone():
                raise HTTPException(409,"Choose a different username.")
            if body.role=="driver" and not body.plate:
                raise HTTPException(422,"Enter your taxi registration number.")
            create(db,uid,body.username,body.role,body.password)
            db.execute("INSERT INTO profiles(owner,phone,email,plate,remarks) VALUES(?,?,?,?,?)",
                       (uid,body.phone,body.email,body.plate if body.role=="driver" else "",
                        body.remarks.strip() if body.role=="driver" else ""))
            if body.role=="driver":
                activity.driver_registered(db,uid)
        return {"ok":True}

    def authenticate(body:Login,req:Request,res:Response):
        if active_role(req)!=body.role: raise HTTPException(401,"Choose the correct sign-in page.")
        cookie="fairtaxi_"+body.role
        ip=req.client.host if req.client else "local"
        stamp=int(time.time())
        with transaction() as db:
            db.execute("DELETE FROM login_failures WHERE stamp<?",(stamp-300,))
            if db.execute("SELECT COUNT(*) FROM login_failures WHERE ip=?",(ip,)).fetchone()[0]>=15:
                raise HTTPException(429,"Too many attempts. Try again in five minutes.")
            row=db.execute("SELECT * FROM accounts WHERE id=?",(body.username.lower(),)).fetchone()
            digest=derive(body.password,row["salt"] if row else "00"*16)
            valid=row and hmac.compare_digest(digest,row["digest"]) and row["role"]==body.role
            if valid:
                token=secrets.token_urlsafe(32)
                db.execute("DELETE FROM logins WHERE expires<=? OR token=?",(stamp,hashlib.sha256(req.cookies.get(cookie,"").encode()).hexdigest()))
                db.execute("INSERT INTO logins VALUES(?,?,?)",(hashlib.sha256(token.encode()).hexdigest(),row["id"],stamp+43200))
                res.set_cookie(cookie,token,httponly=True,samesite="strict",max_age=43200,secure=req.url.scheme=="https")
            else: db.execute("INSERT INTO login_failures VALUES(?,?)",(ip,stamp))
        if not valid: raise HTTPException(401,"Check the role, username and password.")
        return {"ok":True}

    @routes.post("/login")
    def login(body:Login,req:Request,res:Response):
        if body.role=="admin": raise HTTPException(401,"Unable to sign in here.")
        return authenticate(body,req,res)

    @routes.post("/staff-login",include_in_schema=False)
    def staff_login(body:Login,req:Request,res:Response):
        if body.role!="admin": raise HTTPException(403,"Staff credentials required.")
        return authenticate(body,req,res)

    @routes.post("/logout")
    def logout(req:Request,res:Response):
        cookie="fairtaxi_"+active_role(req)
        with transaction() as db:
            if req.headers.get("X-FairTaxi-Account"): identity(db,req)
            digest=hashlib.sha256(req.cookies.get(cookie,"").encode()).hexdigest()
            db.execute("DELETE FROM logins WHERE token=?",(digest,))
        res.delete_cookie(cookie)
        return {"ok":True}
    return routes
