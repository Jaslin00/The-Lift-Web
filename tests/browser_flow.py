"""Optional end-to-end check. Uses a temporary SQLite database and local Chromium."""
import argparse
import io
import os
from pathlib import Path
import secrets
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen

from PIL import Image
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def journeys(base, db_path, credentials):
    secret = secrets.token_urlsafe(16)
    picture = io.BytesIO()
    Image.new("RGB", (16, 16), "#20513d").save(picture, "PNG")

    def button(page, name):
        return page.get_by_role("button", name=name, exact=True)

    def nav(page, dest):
        page.wait_for_function("document.querySelector('#page').ariaBusy !== 'true'")
        with page.expect_response(lambda response: response.url.endswith("/api/state")):
            page.locator(f'#nav button[data-args="{dest}"]').click()
        page.wait_for_function("document.querySelector('#page').ariaBusy !== 'true'")

    def register(page, role):
        button(page, "Create an account").click()
        for key, value in dict(username="test"+role, password=secret, email=role+"@example.org",
                               phone="9000000001" if role=="client" else "9000000002").items():
            page.locator(f'#login [name="{key}"]').fill(value)
        if role=="driver":
            page.locator('[name="plate"]').fill("KL 08 AB 1234")
            page.locator('[name="remarks"]').fill("White taxi")
        button(page, "Create account").click()
        avatar = page.locator(".profile-link")
        expect(avatar.locator(".avatar")).to_have_text("T")
        avatar.click()
        page.locator('[name="photoFile"]').set_input_files(
            {"name":"profile.png","mimeType":"image/png","buffer":picture.getvalue()})
        for key, value in dict(name="Test "+role, town="Thrissur").items():
            page.locator(f'#profileForm [name="{key}"]').fill(value)
        if role=="driver":
            page.locator('[name="make"]').fill("Toyota")
            page.locator('[name="model"]').fill("Innova")
        button(page,"Save profile").click()
        expect(avatar.locator("img")).to_be_visible()
        avatar.click()
        expect(page.locator('[name="town"]')).to_have_value("Thrissur")
        nav(page,"home")

    def post(page):
        nav(page,"home")
        page.locator("#planner button[type=submit]").click()
        expect(page.locator("#notice")).to_have_text("Journey published.")

    def agree(client, driver, revise=False):
        nav(client,"home")
        card=client.locator(".ticket").filter(has_text="White taxi").first
        button(card,"Request taxi").click()
        expect(client.locator(".tag").first).to_have_text("PENDING")
        nav(driver,"trips")
        if revise:
            driver.get_by_text("Edit fare before agreement",exact=True).first.click()
            driver.locator("[data-fare] select").first.select_option("yes")
            driver.locator('[name="extra"]').first.fill("600")
            button(driver,"Send price for approval").first.click()
            nav(client,"trips")
            button(client,"Agree to ₹1,120").first.click()
        else:
            button(driver,"Agree to ₹520").first.click()
        nav(client,"trips")
        expect(client.get_by_role("link",name="Call driver",exact=False)).to_be_visible()
        nav(driver,"trips")
        expect(driver.get_by_role("link",name="Call client",exact=False)).to_be_visible()

    def cancel(actor, other, choice):
        nav(actor,"posts")
        button(actor,"Cancel booking").first.click()
        dialog=actor.get_by_role("dialog")
        dialog.locator("select").select_option(choice)
        button(dialog,"Cancel booking").click()
        expect(dialog).to_be_hidden()
        nav(other,"alerts")
        expect(other.get_by_role("heading",name="Booking cancelled").first).to_be_visible()
        nav(other,"trips")
        expect(other.get_by_role("link",name="Call",exact=False)).to_have_count(0)

    with sync_playwright() as engine:
        browser=engine.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH") or shutil.which("chromium"),args=["--no-sandbox"])
        context=browser.new_context(viewport={"width":int(os.getenv("FAIRTAXI_TEST_WIDTH","360")),"height":820})
        errors=[]
        def page(path):
            tab=context.new_page()
            tab.on("pageerror",lambda error: errors.append(str(error)))
            tab.goto(base+"/"+path)
            return tab
        staff,driver,client=page("operations"),page("driver"),page("client")
        staff.locator('[name="username"]').fill("admin")
        staff.locator('[name="password"]').fill(credentials)
        button(staff,"Sign in").click()
        expect(staff.get_by_role("heading",name="Trip monitor")).to_be_visible()
        register(driver,"driver")
        nav(staff,"alerts")
        button(staff,"View driver").click()
        expect(staff.locator("#page")).to_contain_text("KL08AB1234")
        button(staff,"Approve driver").click()
        nav(driver,"alerts")
        expect(driver.locator("#page")).to_contain_text("Your driver account is approved")
        register(client,"client")
        nav(driver,"home")
        button(driver,"On my way to a booked pickup").click()
        expect(driver.locator("#arriveBy")).to_contain_text("3:45")
        button(driver,"Returning after a drop-off").click()
        for tab in (driver,client):
            assert tab.evaluate("document.documentElement.scrollWidth <= innerWidth")
            post(tab)
        agree(client,driver)
        cancel(client,driver,"keep")
        agree(client,driver)
        cancel(driver,client,"withdraw")
        nav(driver,"history")
        expect(driver.locator("#page")).to_contain_text("Withdrawn")
        post(driver)
        agree(client,driver,True)
        expect(client.locator("#page")).to_contain_text("28.2%")
        expect(client.locator("#page")).to_contain_text("Board by")
        for label,signal in [("Waiting for bags","waiting for bags"),("Walking to pickup","walking to pickup"),("I’m ready","ready at pickup")]:
            button(client,label).click()
            expect(client.locator("#page")).to_contain_text(signal)
            nav(driver,"trips")
            expect(driver.locator("#page")).to_contain_text(signal)
        button(driver,"Start trip").click()
        button(driver,"Complete trip").click()
        nav(client,"trips")
        client.locator('[data-tip] input').fill("50")
        button(client,"Record tip").click()
        client.get_by_text("Review this trip",exact=True).click()
        client.locator('[name="driver_stars"]').select_option("5")
        client.locator('[name="taxi_stars"]').select_option("4")
        button(client,"Submit review").click()
        expect(client.locator(".review-result")).to_contain_text("Taxi ★ 4/5")
        nav(driver,"earnings")
        driver.locator('[name="amount"]').fill("1120")
        driver.locator('[name="method"]').select_option("UPI")
        button(driver,"Record payment").click()
        expect(driver.locator(".balance")).to_contain_text("₹50")
        nav(client,"payments")
        expect(client.locator(".balance")).to_contain_text("₹50")
        button(driver,"Record payment").click()
        for tab,section in ((client,"payments"),(driver,"earnings")):
            nav(tab,section)
            expect(tab.locator(".balance")).to_contain_text("Paid in full")
            expect(tab.locator("#page")).to_contain_text("₹50 received by Cash")
            expect(tab.locator("#page")).to_contain_text("₹1,120 received by UPI")
        nav(client,"posts")
        expect(client.locator("#page")).to_contain_text("Completed")
        # Advance a synthetic completion timestamp past the retention period.
        with sqlite3.connect(db_path) as connection:
            connection.execute("UPDATE checkins SET stamped=datetime('now','-16 minutes')||'+00:00' WHERE action='completed'")
        nav(client,"history")
        expect(client.locator("#page")).to_contain_text("Completed")
        post(driver)
        post(client)
        expect(client.locator(".ticket").filter(has_text="White taxi").first).to_contain_text("5.0/5")
        assert not errors,errors
        browser.close()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--previous",type=Path,help="Optional unpacked v7.1 project to generate an upgrade fixture")
    args=parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        db=Path(folder)/"pilot.sqlite3"
        env={**os.environ,"FAIRTAXI_BACKEND":"sqlite","FAIRTAXI_DB":str(db)}
        if args.previous:
            legacy=Path(folder)/"v71.sqlite3"
            subprocess.run([sys.executable,"-c","import app"],cwd=args.previous,env={**env,"FAIRTAXI_DB":str(legacy)},check=True)
            subprocess.run([sys.executable,"storage.py","--import-from",str(legacy)],cwd=ROOT,env=env,check=True)
        for _ in range(2):
            subprocess.run([sys.executable,"-c","import app"],cwd=ROOT,env=env,check=True)
        setup=subprocess.check_output([sys.executable,"setup_accounts.py","--reset","admin"],cwd=ROOT,env=env,text=True)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0))
            port=sock.getsockname()[1]
        base=f"http://127.0.0.1:{port}"
        proc=subprocess.Popen([sys.executable,"-m","uvicorn","app:app","--host","127.0.0.1","--port",str(port),"--log-level","warning"],cwd=ROOT,env=env)
        try:
            for _ in range(80):
                try:
                    with urlopen(base+"/client",timeout=1): break
                except OSError: time.sleep(.1)
            journeys(base,db,setup.split()[-1])
            print("Three-role browser journey passed.")
        finally:
            proc.terminate()
            proc.wait(timeout=10)

if __name__=="__main__":
    main()
