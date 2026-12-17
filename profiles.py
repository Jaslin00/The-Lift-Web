"""Owner-only account details and normalized profile photos."""
import base64
import binascii
import io
import re
from fastapi import HTTPException
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, Field, field_validator

class Contacts(BaseModel):
    phone: str = Field(max_length=30)
    email: str = Field(max_length=254)

    @field_validator("phone")
    @classmethod
    def phone_number(cls,value):
        number=re.sub(r"[ ()-]","",value.strip())
        if re.fullmatch(r"[0-9]{10}",number):
            number="+91"+number
        if not re.fullmatch(r"\+[1-9][0-9]{7,14}",number):
            raise ValueError("Enter a 10-digit Indian number or include the country code.")
        return number

    @field_validator("email")
    @classmethod
    def email_address(cls,value):
        value=value.strip().lower()
        if not re.fullmatch(r"[^\s@]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+",value):
            raise ValueError("Enter a valid email address.")
        return value

class TaxiIdentification(BaseModel):
    plate: str = Field("", max_length=24)
    remarks: str = Field("", max_length=240)

    @field_validator("plate")
    @classmethod
    def registration_number(cls, value):
        plate = re.sub(r"[ -]", "", value.strip().upper())
        if plate and not re.fullmatch(r"(?=[A-Z0-9]*[A-Z])(?=[A-Z0-9]*[0-9])[A-Z0-9]{5,16}", plate):
            raise ValueError("Enter the vehicle registration using letters and digits.")
        return plate

class Profile(Contacts, TaxiIdentification):
    name: str = Field(min_length=1,max_length=70)
    town: str = Field(min_length=1,max_length=80)
    vehicle: str = Field("",max_length=80)
    make: str = Field("",max_length=60)
    model: str = Field("",max_length=80)
    photo: str|None = Field(None,max_length=2_796_204)

def install(db):
    db.execute("""CREATE TABLE IF NOT EXISTS profiles(
        owner TEXT PRIMARY KEY, phone TEXT NOT NULL, email TEXT NOT NULL,
        town TEXT DEFAULT '', vehicle TEXT DEFAULT '', plate TEXT DEFAULT '', photo BLOB,
        complete INTEGER NOT NULL DEFAULT 0)""")

    existing = {row[1] for row in db.execute("PRAGMA table_info(profiles)")}
    for column in ("make", "model", "remarks"):
        if column not in existing:
            db.execute(f"ALTER TABLE profiles ADD COLUMN {column} TEXT NOT NULL DEFAULT ''")

def public_taxi(db, uid):
    row = db.execute("SELECT vehicle,plate,remarks FROM profiles WHERE owner=?", (uid,)).fetchone()
    return dict(row) if row else dict(vehicle="", plate="", remarks="")

def plate_key(plate):
    return re.sub(r"[ -]", "", (plate or "").strip().upper())

def normalize_photo(encoded):
    try:
        raw=base64.b64decode(encoded,validate=True)
        if len(raw)>2*1024*1024: raise ValueError()
        with Image.open(io.BytesIO(raw),formats=["JPEG","PNG","WEBP"]) as image:
            if image.width*image.height>16_000_000: raise ValueError()
            image.thumbnail((480,480))
            picture=ImageOps.exif_transpose(image).convert("RGB")
            out=io.BytesIO()
            picture.save(out,"JPEG",quality=85)
            return out.getvalue()
    except (OSError,ValueError,binascii.Error,UnidentifiedImageError,Image.DecompressionBombError):
        raise HTTPException(422,"Choose a JPEG, PNG or WebP photo up to 2 MB and 16 megapixels.")

def ready_for_booking(db,uid):
    row=db.execute("SELECT complete FROM profiles WHERE owner=?",(uid,)).fetchone()
    if row and not row["complete"]:
        raise HTTPException(409,"Complete your profile before posting a new journey or offer.")

def read(db,uid):
    row=db.execute("SELECT * FROM profiles WHERE owner=?",(uid,)).fetchone()
    profile=dict(row) if row else dict(phone="",email="",town="",vehicle="",plate="",make="",model="",remarks="",photo=None,complete=0)
    profile.pop("owner",None)
    if profile["photo"]: profile["photo"]=base64.b64encode(profile["photo"]).decode()
    return profile

def save(db,uid,role,body):
    name,town=body.name.strip(),body.town.strip()
    make,model=body.make.strip(),body.model.strip()
    if bool(make) != bool(model):
        raise HTTPException(422,"Enter both vehicle make and model.")
    vehicle=" ".join((make,model)) if make else body.vehicle.strip()
    plate,remarks=body.plate,body.remarks.strip()
    if not name or not town: raise HTTPException(422,"Enter your name and town.")
    if role=="driver" and not (vehicle and plate):
        raise HTTPException(422,"Enter the vehicle model and registration number.")
    row=db.execute("SELECT photo,vehicle,make,model,remarks FROM profiles WHERE owner=?",(uid,)).fetchone()
    if role!="driver":
        vehicle=plate=make=model=remarks=""
    elif row:
        if "remarks" not in body.model_fields_set:
            remarks=row["remarks"]
        if not make and row["vehicle"]==vehicle:
            make,model=row["make"],row["model"]
    photo=normalize_photo(body.photo) if body.photo is not None else row and row["photo"]
    if not photo: raise HTTPException(422,"Add your profile photo to finish setup.")
    db.execute("""INSERT INTO profiles(owner,phone,email,town,vehicle,plate,photo,make,model,remarks,complete)
        VALUES (?,?,?,?,?,?,?,?,?,?,1) ON CONFLICT(owner) DO UPDATE SET
        phone=excluded.phone,email=excluded.email,town=excluded.town,vehicle=excluded.vehicle,
        plate=excluded.plate,photo=excluded.photo,make=excluded.make,model=excluded.model,
        remarks=excluded.remarks,complete=1""",
        (uid,body.phone,body.email,town,vehicle,plate,photo,make,model,remarks))
    db.execute("UPDATE accounts SET name=? WHERE id=?",(name,uid))
