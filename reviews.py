"""Trip reviews and the small public summary shown with a taxi listing."""
from fastapi import HTTPException
from pydantic import BaseModel, Field

class TripReview(BaseModel):
    driver_stars: int = Field(ge=1, le=5, strict=True)
    taxi_stars: int | None = Field(None, ge=1, le=5, strict=True)
    driver_comment: str = Field("", max_length=300)
    taxi_comment: str = Field("", max_length=300)

def install(db):
    db.execute("""CREATE TABLE IF NOT EXISTS reviews(
        offer INTEGER PRIMARY KEY, driver TEXT NOT NULL, plate TEXT NOT NULL,
        driver_stars INTEGER NOT NULL CHECK(driver_stars BETWEEN 1 AND 5),
        taxi_stars INTEGER CHECK(taxi_stars BETWEEN 1 AND 5),
        driver_comment TEXT NOT NULL, taxi_comment TEXT NOT NULL,
        created TEXT NOT NULL)""")
    db.execute("CREATE INDEX IF NOT EXISTS reviews_driver ON reviews(driver,created)")
    db.execute("CREATE INDEX IF NOT EXISTS reviews_plate ON reviews(plate,created)")

def read(db, offer):
    row = db.execute("""SELECT driver_stars,taxi_stars,driver_comment,taxi_comment
                     FROM reviews WHERE offer=?""", (offer,)).fetchone()
    return dict(row) if row else None

def record(db, offer, driver, plate, body, created):
    if plate and body.taxi_stars is None:
        raise HTTPException(422, "Choose a taxi rating.")
    if not plate and (body.taxi_stars is not None or body.taxi_comment.strip()):
        raise HTTPException(422, "This booking has no recorded taxi number. Rate the driver only.")
    values = body.model_dump()
    for key in ("driver_comment", "taxi_comment"):
        values[key] = values[key].strip()
    previous = read(db, offer)
    if previous:
        if previous != values:
            raise HTTPException(409, "This trip already has a review.")
        return previous
    db.execute("""INSERT INTO reviews(offer,driver,plate,driver_stars,taxi_stars,
                  driver_comment,taxi_comment,created) VALUES(?,?,?,?,?,?,?,?)""",
               (offer,driver,plate,values["driver_stars"],values["taxi_stars"],
                values["driver_comment"],values["taxi_comment"],created))
    return values

def summary(db, driver, plate):
    def stats(column, subject, value):
        # Column names come solely from the two calls below.
        stars, comment = subject + "_stars", subject + "_comment"
        row = db.execute(f"SELECT COUNT({stars}) AS count, ROUND(AVG({stars}),1) AS average "
                         f"FROM reviews WHERE {column}=?", (value,)).fetchone()
        recent = db.execute(f"SELECT {comment} FROM reviews WHERE {column}=? AND {comment}<>'' "
                            "ORDER BY created DESC,offer DESC LIMIT 3", (value,))
        return dict(count=row["count"],average=float(row["average"]) if row["average"] is not None else None,
                    comments=[r[0] for r in recent])
    return dict(driver=stats("driver","driver",driver),
                taxi=stats("plate","taxi",plate) if plate else dict(count=0,average=None,comments=[]))
