import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

os.environ["FAIRTAXI_BACKEND"]="sqlite"
scratch = tempfile.TemporaryDirectory()
os.environ["FAIRTAXI_DB"] = str(Path(scratch.name)/"pilot.sqlite3")
from fastapi.testclient import TestClient
import app
from accounts import derive, STARTERS
import base64, io
from PIL import Image

def sample_photo():
    data=io.BytesIO()
    Image.new("RGB",(8,8),"teal").save(data,"PNG")
    return base64.b64encode(data.getvalue()).decode()
TEST_DIGEST=derive("local-test-only","01"*16)
from matching import IST, evaluate

class MatchTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2030,1,1,8,tzinfo=IST)
        self.leg=dict(origin="Nilambur",destination="Kochi Airport",early="2030-01-01T11:50",late="2030-01-01T12:00",
                      seats=4,bags=2,detour=20,deadline="2030-01-01T16:00",buffer=15)
        self.request=dict(origin="Thrissur",destination="Kochi Airport",early="2030-01-01T14:20",late="2030-01-01T14:40",seats=2,bags=2)
    def test_original_pickup_buffer(self):
        self.assertEqual(evaluate(self.leg,self.request,self.now)["latest_pickup"],"2030-01-01 14:25")
        self.request["early"]="2030-01-01T14:35"
        self.assertIsNone(evaluate(self.leg,self.request,self.now))
    def test_return_detour(self):
        self.leg.update(origin="Kochi Airport",destination="Nilambur",deadline=None)
        self.request.update(origin="Kochi Airport",destination="Thrissur East",early=self.leg["early"],late=self.leg["late"])
        self.assertEqual(evaluate(self.leg,self.request,self.now)["extra_minutes"],16)
        self.leg["detour"]=15
        self.assertIsNone(evaluate(self.leg,self.request,self.now))
    def test_direction_and_capacity(self):
        for change in [dict(origin="Kochi Airport",destination="Thrissur"),dict(seats=5),dict(bags=3)]:
            self.assertIsNone(evaluate(self.leg,{**self.request,**change},self.now))

class BookingTests(unittest.TestCase):
    def setUp(self):
        self.db=tempfile.TemporaryDirectory()
        self.addCleanup(self.db.cleanup)
        app.DB=str(Path(self.db.name)/"test.sqlite3")
        app.init()
        self.clients={}
        with app.transaction() as db:
            db.execute("UPDATE accounts SET salt=?,digest=?",("01"*16,TEST_DIGEST))
        for person,(_,role) in STARTERS.items():
            c=TestClient(app.app,headers={"X-FairTaxi-Portal":role})
            endpoint="staff-login" if role=="admin" else "login"
            self.assertTrue(c.post("/api/auth/"+endpoint,json=dict(username=person,role=role,password="local-test-only")).is_success)
            self.clients[person]=c
    def test_pickup_change_and_match_alert(self):
        client,driver=self.clients["maya"],self.clients["devan"]
        day=client.get("/api/state").json()["day"]
        leg=dict(origin="Nilambur",destination="Kochi Airport",leg_type="outbound",
                 deadline=day+"T16:30",early=day+"T11:50",late=day+"T12:00",detour=0)
        lid=driver.post("/api/posts",json=leg).json()["id"]
        rider=dict(origin="Thrissur East",destination="Kochi Airport",early=day+"T14:20",late=day+"T14:50")
        rid=client.post("/api/posts",json=rider).json()["id"]
        state=client.get("/api/state").json()
        self.assertEqual(state["meetings"][0]["origin"],"Thrissur")
        self.assertEqual(state["mine"][-1]["origin"],"Thrissur East")
        path=f"/api/requests/{rid}/meet/{lid}"
        self.assertEqual(self.clients["anu"].post(path).status_code,409)
        new_id=client.post(path).json()["id"]
        self.assertEqual(client.post(path).status_code,409)
        updated=client.get("/api/state").json()
        self.assertTrue(any(m["rider"]==new_id for m in updated["matches"]))
        self.assertEqual(updated["offers"],[])
        alerts=driver.get("/api/alerts").json()
        self.assertEqual([x["event"] for x in alerts],["matched"])
        self.assertNotIn("phone",alerts[0]["details"])

    def test_recheck_pickup_preserves_supplement(self):
        from unittest.mock import patch
        client,driver=self.clients["maya"],self.clients["devan"]
        day=client.get("/api/state").json()["day"]
        with patch("app.now",return_value=app.moment(day+"T14:05")):
            driver.post("/api/offers",json=dict(leg=1,rider=2,fare=1120)).raise_for_status()
        with patch("app.now",return_value=app.moment(day+"T14:16")):
            client.post("/api/offers/1/accept").raise_for_status()
            trip=client.get("/api/state").json()["offers"][0]
            self.assertEqual((trip["pickup"],trip["fare"],trip["latest_pickup"]),
                             (day+" 14:16",1120,day+" 14:25"))

    def test_account_change_and_invalid_windows(self):
        c=self.clients["maya"]
        self.assertEqual(c.get("/api/state",headers={"X-FairTaxi-Account":"anu"}).status_code,401)
        post=c.get("/api/state").json()["mine"][0]
        for late in ("9999-12-31T23:59",post["late"]+"Z","bad date"):
            self.assertEqual(c.post("/api/posts",json=dict(post,late=late)).status_code,422)
        self.assertEqual(self.clients["devan"].post("/api/posts",json=dict(
            post,leg_type="outbound",deadline=post["late"])).status_code,422)

    def test_competing_acceptances(self):
        maya,anu,driver=[self.clients[x] for x in ("maya","anu","devan")]
        post=maya.get("/api/state").json()["mine"][0]
        rid=anu.post("/api/posts",json=post).json()["id"]
        for r in (2,rid):
            self.assertTrue(driver.post("/api/offers",json=dict(leg=1,rider=r)).is_success)
        offers=driver.get("/api/state").json()["offers"]
        clients={2:maya,rid:anu}
        def accept(o):
            return clients[o["rider"]].post(f"/api/offers/{o['id']}/accept").status_code
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(accept,offers)),[200,409])
        active=next(o for o in driver.get("/api/state").json()["offers"] if o["status"]=="confirmed")
        self.assertEqual(accept(active),200)
        for action in ("start","complete"):
            self.assertEqual(driver.post(f"/api/offers/{active['id']}/{action}").status_code,200)
    def test_permissions_and_cancel(self):
        maya,anu,driver=[self.clients[x] for x in ("maya","anu","devan")]
        self.assertEqual(maya.post("/api/drivers/devan/approval/false").status_code,403)
        maya.post("/api/offers",json=dict(leg=1,rider=2))
        self.assertEqual(maya.post("/api/offers/1/accept").status_code,403)
        self.assertEqual(anu.post("/api/offers/1/accept").status_code,403)
        self.assertEqual(driver.post("/api/offers/1/accept").status_code,200)
        self.assertEqual(maya.post("/api/offers/1/cancel").status_code,200)
        self.assertEqual(len(maya.get("/api/state").json()["matches"]),1)

    def test_cancel_choice_expiry_and_stale_offer(self):
        from datetime import timedelta
        from unittest.mock import patch
        client,driver=self.clients["maya"],self.clients["devan"]
        client.post("/api/offers",json={"leg":1,"rider":2}).raise_for_status()
        path="/api/offers/1/cancel"
        self.assertEqual(driver.post(path+"?expected_status=pending").status_code,403)
        driver.post("/api/offers/1/accept").raise_for_status()
        self.assertEqual(client.post(path+"?expected_status=pending").status_code,409)
        cutoff=app.moment(driver.get("/api/state").json()["mine"][0]["late"])
        with patch("app.now",return_value=cutoff+timedelta(minutes=1)):
            driver.post(path+"?expected_status=confirmed&post_action=withdraw").raise_for_status()
            self.assertEqual(driver.post(path).status_code,409)
            state=client.get("/api/state").json()
            self.assertEqual(state["mine"][0]["activity"],"expired")
            self.assertEqual(state["matches"],[])
            self.assertNotIn("contact_phone",state["offers"][0])
            self.assertEqual(driver.get("/api/state").json()["mine"][0]["activity"],"withdrawn")
            self.assertEqual([n["event"] for n in client.get("/api/alerts").json()],["cancelled"])

    def test_partial_payment_retry_and_private_receipt(self):
        client,driver=self.clients["maya"],self.clients["devan"]
        driver.post("/api/offers",json={"leg":1,"rider":2,"fare":1120}).raise_for_status()
        client.post("/api/offers/1/accept").raise_for_status()
        for stage in ("start","complete"):
            driver.post("/api/offers/1/"+stage).raise_for_status()
        client.put("/api/offers/1/tip",json={"amount":50}).raise_for_status()
        url="/api/offers/1/collection"
        first=dict(total=1170,received=0,amount=1120,method="UPI")
        for _ in range(2): driver.put(url,json=first).raise_for_status()
        self.assertEqual(driver.put(url,json=dict(first,amount=50)).status_code,409)
        self.assertEqual(driver.put(url,json=dict(first,received=1120,amount=51)).status_code,409)
        final=dict(first,amount=50,received=1120,method="Cash")
        driver.put(url,json=final).raise_for_status()
        driver.put(url,json=first).raise_for_status()
        client_rows=client.get("/api/state").json()["offers"][0]["collections"]
        self.assertEqual(client_rows,driver.get("/api/state").json()["offers"][0]["collections"])
        self.assertEqual([(r["method"],r["amount"]) for r in client_rows],[("UPI",1120),("Cash",50)])
        self.assertEqual(self.clients["anu"].get("/api/state").json()["offers"],[])

    def test_checkin_roles_and_retries(self):
        maya,driver=self.clients["maya"],self.clients["devan"]
        maya.post("/api/offers",json={"leg":1,"rider":2})
        driver.post("/api/offers/1/accept")
        self.assertEqual(driver.post("/api/offers/1/ready").status_code,403)
        for c,action in [(maya,"bags"),(maya,"walking"),(maya,"ready"),(maya,"ready"),(driver,"arrived")]:
            self.assertTrue(c.post("/api/offers/1/"+action).is_success)
        self.assertEqual(set(maya.get("/api/state").json()["offers"][0]["signals"]),{"ready","arrived"})

    def test_later_window_requires_consent(self):
        maya=self.clients["maya"]
        request=maya.get("/api/state").json()["mine"][0]
        day=request["early"][:10]
        request.update(early=day+"T13:30",late=day+"T13:55")
        rid=maya.post("/api/posts",json=request).json()["id"]
        state=maya.get("/api/state").json()
        self.assertTrue(any(a["rider"]==rid for a in state["alternatives"]))
        self.assertFalse(any(m["rider"]==rid for m in state["matches"]))
        url=f"/api/requests/{rid}/extend/1"
        self.assertEqual(self.clients["anu"].post(url).status_code,403)
        self.assertTrue(maya.post(url).is_success)
        self.assertTrue(any(m["rider"]==rid for m in maya.get("/api/state").json()["matches"]))

    def test_fare_review_and_tip(self):
        c,d,other=[self.clients[n] for n in ("maya","devan","anu")]
        self.assertTrue(c.post("/api/offers",json=dict(leg=1,rider=2)).is_success)
        self.assertEqual(c.get("/api/state").json()["offers"][0]["awaiting_role"],"driver")
        edit="/api/offers/1/fare"
        for extra in (-1,1,499,701):
            self.assertEqual(d.put(edit,json=dict(amount=520+extra,revision=0)).status_code,422)
        self.assertEqual(c.put(edit,json=dict(amount=1020,revision=0)).status_code,403)
        self.assertTrue(d.put(edit,json=dict(amount=1020,revision=0)).is_success)
        self.assertEqual(c.get("/api/state").json()["offers"][0]["awaiting_role"],"client")
        self.assertTrue(d.put(edit,json=dict(amount=1220,revision=1)).is_success)
        self.assertEqual(c.post("/api/offers/1/decline?revision=1").status_code,409)
        self.assertEqual(c.post("/api/offers/1/accept?revision=1").status_code,409)
        self.assertEqual(d.post("/api/offers/1/accept?revision=2").status_code,403)
        self.assertTrue(c.post("/api/offers/1/accept?revision=2").is_success)
        self.assertEqual(d.put(edit,json=dict(amount=520,revision=2)).status_code,409)
        tip="/api/offers/1/tip"
        self.assertEqual(c.put(tip,json={"amount":50}).status_code,409)
        for a in ("start","complete"): self.assertTrue(d.post("/api/offers/1/"+a).is_success)
        for actor in (other,d,self.clients["admin"]):
            self.assertEqual(actor.put(tip,json={"amount":50}).status_code,403)
        self.assertTrue(c.put(tip,json={"amount":50}).is_success)
        self.assertTrue(c.put(tip,json={"amount":50}).is_success)
        self.assertEqual(c.put(tip,json={"amount":60}).status_code,409)
        o=d.get("/api/state").json()["offers"][0]
        self.assertEqual((o["fare"],o["payout"],o["tip"]),(1220,1220,50))

    def test_new_accounts_and_driver_approval(self):
        c=TestClient(app.app)
        self.assertEqual(c.get("/api/state").status_code,401)
        self.assertFalse(c.post("/api/session/desk").is_success)
        c.headers.update({"X-FairTaxi-Portal":"driver"})
        body=dict(phone="9876501234",email="driver@example.org",username="newd",password="test-password-123",role="admin")
        self.assertEqual(c.post("/api/auth/register",json=body).status_code,422)
        body["role"]="driver"
        self.assertEqual(c.post("/api/auth/register",json=body).status_code,422)
        body.update(plate="KL-07 AB 1234",remarks="White taxi with a roof rack.")
        self.assertEqual(c.post("/api/auth/register",json=body).status_code,201)
        self.assertEqual(c.post("/api/auth/login",json={**body,"role":"admin"}).status_code,401)
        self.assertTrue(c.post("/api/auth/login",json=body).is_success)
        initial=c.get("/api/profile").json()
        self.assertEqual((initial["plate"],initial["remarks"]),("KL07AB1234",body["remarks"]))
        leg=self.clients["devan"].get("/api/state").json()["mine"][0]
        self.assertEqual(c.post("/api/posts",json=leg).status_code,409)
        profile=dict(name="New Driver",town="Nilambur",email=body["email"],phone=body["phone"],vehicle="Sedan",plate="KL 01 A 1234",photo=sample_photo())
        self.assertTrue(c.put("/api/profile",json=profile).is_success)
        self.assertEqual(c.post("/api/posts",json=leg).status_code,403)
        self.assertTrue(self.clients["admin"].post("/api/drivers/newd/approval/true").is_success)
        self.assertTrue(c.post("/api/posts",json=leg).is_success)
        c.post("/api/auth/logout")
        self.assertEqual(c.get("/api/state").status_code,401)

    def test_driver_initiates_adjusted_fare(self):
        c,d=self.clients["maya"],self.clients["devan"]
        pair=dict(leg=1,rider=2,fare=1170)
        self.assertEqual(c.post("/api/offers",json=pair).status_code,403)
        self.assertTrue(d.post("/api/offers",json=pair).is_success)
        self.assertEqual(c.get("/api/state").json()["offers"][0]["fare"],1170)
        self.assertTrue(c.post("/api/offers/1/accept").is_success)

    def test_parallel_sessions_same_cookie_jar(self):
        browser=TestClient(app.app)
        def headers(role): return {"X-FairTaxi-Portal":role}
        for uid,role in [("maya","client"),("devan","driver"),("admin","admin")]:
            body=dict(role=role,password="local-test-only",username=uid)
            if role=="admin":
                self.assertEqual(browser.post("/api/auth/login",json=body,headers=headers(role)).status_code,401)
            path="staff-login" if role=="admin" else "login"
            self.assertTrue(browser.post("/api/auth/"+path,json=body,headers=headers(role)).is_success)
        for uid,role in [("maya","client"),("devan","driver"),("admin","admin")]:
            self.assertEqual(browser.get("/api/state",headers=headers(role)).json()["person"],uid)
        browser.post("/api/offers",json={"leg":1,"rider":2},headers=headers("client")).raise_for_status()
        browser.post("/api/offers/1/accept",headers=headers("driver")).raise_for_status()
        browser.post("/api/auth/logout",headers=headers("driver"))
        self.assertEqual(browser.get("/api/state",headers=headers("driver")).status_code,401)
        self.assertEqual(browser.get("/api/state",headers=headers("client")).json()["offers"][0]["status"],"confirmed")

    def test_client_profile_validation_and_privacy(self):
        browser=TestClient(app.app)
        creds=dict(username="travel01",password="examplepass1",role="client")
        for contacts in [{},{"phone":"invalid","email":"ok@example.org"},{"phone":"9876500000","email":"invalid"}]:
            self.assertEqual(browser.post("/api/auth/register",json={**creds,**contacts}).status_code,422)
        contacts=dict(phone="9876500000",email="TRAVEL@example.org")
        browser.post("/api/auth/register",json={**creds,**contacts}).raise_for_status()
        browser.post("/api/auth/login",json=creds).raise_for_status()
        pf=browser.get("/api/profile").json()
        self.assertEqual((pf["phone"],pf["email"]),("+919876500000","travel@example.org"))
        data=dict(name="Mira",town="Kochi",**contacts)
        for photo in [None,"invalid",base64.b64encode(b"not a picture").decode()]:
            self.assertEqual(browser.put("/api/profile",json={**data,"photo":photo}).status_code,422)
        browser.put("/api/profile",json={**data,"photo":sample_photo()}).raise_for_status()
        browser.put("/api/profile",json={**data,"town":"Thrissur"}).raise_for_status()
        self.assertEqual(browser.get("/api/profile").json()["town"],"Thrissur")
        self.assertEqual(browser.get("/api/state").json()["profile_status"],"complete")
        self.assertIsNone(self.clients["maya"].get("/api/profile").json()["photo"])
        self.assertNotIn(contacts["phone"],self.clients["admin"].get("/api/state").text)

    def test_operations_directory_and_trip_lifecycle(self):
        staff,client,driver=[self.clients[k] for k in ("admin","maya","devan")]
        base="/api/operations/"
        for endpoint in ("accounts/client","accounts/driver","matches"):
            for user in (client,driver):
                self.assertEqual(user.get(base+endpoint).status_code,403)
            self.assertEqual(TestClient(app.app).get(base+endpoint).status_code,401)
        self.assertEqual({r["id"] for r in staff.get(base+"accounts/client").json()},{"maya","anu"})
        self.assertEqual([r["id"] for r in staff.get(base+"accounts/driver").json()],["devan"])
        self.assertEqual(len(staff.get(base+"matches").json()),1)
        staff.post("/api/drivers/devan/approval/false").raise_for_status()
        self.assertEqual(staff.get(base+"matches").json(),[])
        staff.post("/api/drivers/devan/approval/true").raise_for_status()
        client.post("/api/offers",json={"leg":1,"rider":2}).raise_for_status()
        self.assertEqual(staff.get(base+"matches").json(),[])
        for transition,status in [("accept","confirmed"),("start","started"),("complete","completed")]:
            driver.post("/api/offers/1/"+transition).raise_for_status()
            booking=staff.get("/api/state").json()["offers"][0]
            self.assertEqual(booking["status"],status)
            self.assertIn(status,booking["events"])
            self.assertEqual((booking["client_id"],booking["driver_id"]),("maya","devan"))
            self.assertEqual(booking["seats"],2)

    def test_verified_reviews_and_next_listing(self):
        c,d,other=[self.clients[n] for n in ("maya","devan","anu")]
        profile=dict(name="Devan",town="Kochi",email="private@example.org",phone="9876543210",
                     make="Toyota",model="Innova Crysta",plate="KL-07 AB 1234",
                     remarks="Blue roof rack",photo=sample_photo())
        d.put("/api/profile",json=profile).raise_for_status()
        match=c.get("/api/state").json()["matches"][0]
        self.assertEqual(match["taxi"],dict(vehicle="Toyota Innova Crysta",plate="KL07AB1234",remarks="Blue roof rack"))
        self.assertNotIn(profile["email"],str(match))
        self.assertEqual(match["ratings"]["driver"]["count"],0)
        leg=d.get("/api/state").json()["mine"][0]
        rider=c.get("/api/state").json()["mine"][0]
        c.post("/api/offers",json=dict(leg=1,rider=2)).raise_for_status()
        url="/api/offers/1/review"
        review=dict(driver_stars=5,taxi_stars=4,driver_comment="On time",taxi_comment="Clean interior")
        for step in ("accept","start","complete"):
            self.assertEqual(c.put(url,json=review).status_code,409)
            d.post("/api/offers/1/"+step).raise_for_status()
        for actor in (d,other,self.clients["admin"]):
            self.assertEqual(actor.put(url,json=review).status_code,403)
        self.assertEqual(c.put(url,json=dict(review,taxi_stars=6)).status_code,422)
        self.assertEqual(c.put(url,json=dict(review,taxi_stars=None)).status_code,422)
        d.put("/api/profile",json=dict(profile,make="Other maker",model="Custom taxi",plate="KL01Y9999")).raise_for_status()
        for _ in range(2):
            self.assertEqual(c.put(url,json=review).json(),review)
        self.assertEqual(c.put(url,json=dict(review,driver_stars=3)).status_code,409)
        o=c.get("/api/state").json()["offers"][0]
        self.assertEqual((o["taxi"]["plate"],o["review"]),("KL07AB1234",review))
        d.post("/api/posts",json=leg).raise_for_status()
        other.post("/api/posts",json=rider).raise_for_status()
        listing=other.get("/api/state").json()["matches"][0]
        self.assertEqual(listing["taxi"]["vehicle"],"Other maker Custom taxi")
        self.assertEqual(listing["ratings"]["driver"],dict(count=1,average=5,comments=["On time"]))
        self.assertEqual(listing["ratings"]["taxi"]["count"],0)
        d.put("/api/profile",json=profile).raise_for_status()
        ratings=other.get("/api/state").json()["matches"][0]["ratings"]
        self.assertEqual(ratings["taxi"],dict(count=1,average=4,comments=["Clean interior"]))
        self.assertEqual(d.get("/api/profile").json()["ratings"],ratings)
        other.post("/api/offers",json=dict(leg=listing["leg"],rider=listing["rider"])).raise_for_status()
        for step in ("accept","start","complete"):
            d.post("/api/offers/2/"+step).raise_for_status()
        other.put("/api/offers/2/review",json=dict(driver_stars=4,taxi_stars=3)).raise_for_status()
        updated=d.get("/api/profile").json()["ratings"]
        self.assertEqual((updated["driver"]["count"],updated["driver"]["average"]),(2,4.5))
        self.assertEqual((updated["taxi"]["count"],updated["taxi"]["average"]),(2,3.5))

    def test_existing_database_and_historical_review(self):
        # Recreate the previous profile schema, keeping a completed historical booking.
        c,d=self.clients["maya"],self.clients["devan"]
        c.post("/api/offers",json=dict(leg=1,rider=2)).raise_for_status()
        for step in ("accept","start","complete"):
            d.post("/api/offers/1/"+step).raise_for_status()
        import json
        with app.transaction() as db:
            db.execute("DROP TABLE profiles")
            db.execute("""CREATE TABLE profiles(owner TEXT PRIMARY KEY,phone TEXT,email TEXT,town TEXT,
                       vehicle TEXT,plate TEXT,photo BLOB,complete INTEGER)""")
            db.execute("INSERT INTO profiles VALUES('devan','123','old@example.org','Kochi','Legacy Car','KL 01 A 2345',NULL,1)")
            q=json.loads(db.execute("SELECT quote FROM offers WHERE id=1").fetchone()[0])
            q.pop("taxi")
            db.execute("UPDATE offers SET quote=? WHERE id=1",(json.dumps(q),))
        app.init()
        app.init()
        profile=d.get("/api/profile").json()
        self.assertEqual((profile["vehicle"],profile["plate"],profile["complete"]),("Legacy Car","KL 01 A 2345",1))
        self.assertEqual(c.put("/api/offers/1/review",json=dict(driver_stars=4,taxi_stars=5)).status_code,422)
        c.put("/api/offers/1/review",json=dict(driver_stars=4)).raise_for_status()
        summary=d.get("/api/profile").json()["ratings"]
        self.assertEqual((summary["driver"]["average"],summary["taxi"]["count"]),(4,0))

    def test_v6_registration_alerts_and_staff_detail(self):
        staff=self.clients["admin"]
        d=TestClient(app.app,headers={"X-FairTaxi-Portal":"driver"})
        registration=dict(username="alertdriver",password="examplepass1",role="driver",
                          phone="9876500000",email="new@example.org",plate="KL 08 AB 1234",remarks="Roof rack")
        d.post("/api/auth/register",json=registration).raise_for_status()
        d.post("/api/auth/login",json=registration).raise_for_status()
        n=staff.get("/api/alerts").json()[0]
        self.assertEqual((n["event"],n["subject"],n["details"]["phone"]),("registered","alertdriver","+919876500000"))
        self.assertEqual(staff.get("/api/alerts/count").json()["unread"],1)
        self.assertEqual(d.get("/api/alerts").json(),[])
        self.assertEqual(d.put(f"/api/alerts/{n['id']}/read").status_code,404)
        url="/api/operations/driver/alertdriver"
        self.assertEqual(d.get(url).status_code,403)
        self.assertEqual(staff.get(url).json()["email"],registration["email"])
        for _ in range(2):
            staff.put(f"/api/alerts/{n['id']}/read").raise_for_status()
            staff.post("/api/drivers/alertdriver/approval/true").raise_for_status()
        self.assertEqual(staff.get("/api/alerts/count").json()["unread"],0)
        self.assertEqual([x["event"] for x in d.get("/api/alerts").json()],["approved"])
        app.init()
        self.assertEqual(d.get("/api/state").json()["unread"],1)

    def test_v6_private_contacts_collections_and_archive(self):
        from datetime import timedelta
        from unittest.mock import patch
        c,d,staff=self.clients["maya"],self.clients["devan"],self.clients["admin"]
        with app.transaction() as db:
            for uid,phone in [("maya","+919000000001"),("devan","+919000000002")]:
                db.execute("INSERT INTO profiles(owner,phone,email,complete) VALUES(?,?,?,1)",(uid,phone,uid+"@example.org"))
        c.post("/api/offers",json=dict(leg=1,rider=2)).raise_for_status()
        def booking(client):return client.get("/api/state").json()["offers"][0]
        self.assertNotIn("contact_phone",booking(c))
        d.post("/api/offers/1/accept").raise_for_status()
        self.assertEqual(booking(c)["contact_phone"],"+919000000002")
        self.assertEqual(booking(d)["contact_phone"],"+919000000001")
        self.assertNotIn("contact_phone",booking(staff))
        self.assertEqual(self.clients["anu"].get("/api/state").json()["offers"],[])
        d.post("/api/offers/1/start").raise_for_status()
        cutoff=app.moment(d.get("/api/state").json()["mine"][0]["late"])
        with patch("app.now",return_value=cutoff+timedelta(minutes=1)):
            self.assertFalse(d.get("/api/state").json()["mine"][0]["archived"])
        url="/api/offers/1/collection"
        data=dict(method="UPI",total=520)
        self.assertEqual(d.put(url,json=data).status_code,409)
        d.post("/api/offers/1/complete").raise_for_status()
        self.assertNotIn("contact_phone",booking(d))
        self.assertEqual(c.put(url,json=data).status_code,403)
        self.assertEqual(d.put(url,json=dict(data,total=521)).status_code,409)
        for _ in range(2): d.put(url,json=data).raise_for_status()
        c.put("/api/offers/1/tip",json={"amount":50}).raise_for_status()
        d.put(url,json=dict(method="Cash",total=570)).raise_for_status()
        rows=booking(d)["collections"]
        self.assertEqual([(r["method"],r["amount"]) for r in rows],[("UPI",520),("Cash",50)])
        self.assertEqual(booking(c)["collections"],rows)
        completed=datetime.fromisoformat(booking(d)["completed_at"])
        for delta,archived in [(899,False),(900,True)]:
            with patch("app.now",return_value=completed+timedelta(seconds=delta)):
                self.assertEqual(d.get("/api/state").json()["mine"][0]["archived"],archived)

    def test_v6_offline_places_and_expired_vacancy(self):
        from unittest.mock import patch
        from datetime import timedelta
        c,d,staff=self.clients["maya"],self.clients["devan"],self.clients["admin"]
        catalog=d.get("/api/places").json()
        self.assertGreater(len(catalog),5000)
        destination=next(p for p in catalog if p.endswith("Kottayam 686001"))
        post=dict(d.get("/api/state").json()["mine"][0],destination=destination)
        pid=d.post("/api/posts",json=post).json()["id"]
        self.assertFalse(any(m["leg"]==pid for m in c.get("/api/state").json()["matches"]))
        self.assertFalse(any(m["leg"]==pid for m in staff.get("/api/operations/matches").json()))
        with patch("app.now",return_value=app.moment(post["late"])+timedelta(seconds=1)):
            expired=next(p for p in d.get("/api/state").json()["mine"] if p["id"]==pid)
            self.assertEqual((expired["activity"],expired["archived"]),("expired",True))

    def test_post_revision_and_withdrawal(self):
        d,c,other=[self.clients[k] for k in ("devan","maya","anu")]
        leg=d.get("/api/state").json()["mine"][0]
        c.post("/api/offers",json=dict(leg=1,rider=2)).raise_for_status()
        self.assertEqual(other.delete("/api/posts/2").status_code,404)
        self.assertEqual(d.put("/api/posts/1",json=dict(leg,destination=leg["origin"])).status_code,422)
        self.assertEqual(c.get("/api/state").json()["offers"][0]["status"],"pending")
        new=d.put("/api/posts/1",json=dict(leg,seats=4)).json()["id"]
        self.assertEqual(c.get("/api/state").json()["offers"][0]["status"],"superseded")
        self.assertEqual(d.post("/api/offers/1/accept").status_code,409)
        c.post("/api/offers",json=dict(leg=new,rider=2)).raise_for_status()
        d.post("/api/offers/2/accept").raise_for_status()
        self.assertEqual(c.delete("/api/posts/2").status_code,409)
        self.assertEqual(d.put(f"/api/posts/{new}",json=leg).status_code,409)
        c.post("/api/offers/2/cancel").raise_for_status()
        c.delete("/api/posts/2").raise_for_status()
        old=c.get("/api/state").json()["mine"][0]
        self.assertTrue(old["archived"])
        self.assertEqual(old["activity"],"withdrawn")
        self.assertFalse(d.get("/api/state").json()["matches"])
