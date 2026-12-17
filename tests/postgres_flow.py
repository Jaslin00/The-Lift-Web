"""PostgreSQL integration suite. Requires a local PostgreSQL role with CREATEDB."""
import os
from pathlib import Path
import sys
import unittest
from uuid import uuid4

import psycopg
from psycopg import sql

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import test_flow
import postgres_setup

class PostgresBookingTests(test_flow.BookingTests):
    def setUp(self):
        with psycopg.connect() as connection:
            connection.execute("DROP SCHEMA IF EXISTS fairtaxi CASCADE")
        postgres_setup.prepare(fresh=True)
        super().setUp()

    @unittest.skip("Legacy SQLite format check runs in the SQLite suite")
    def test_existing_database_and_historical_review(self):
        pass

def exercise_import():
    from tempfile import TemporaryDirectory
    import shutil
    import sqlite3
    with TemporaryDirectory() as folder:
        source=Path(folder)/"v8.sqlite3"
        os.environ["FAIRTAXI_BACKEND"]="sqlite"
        original=test_flow.BookingTests()
        original.setUp()
        try:
            original.test_verified_reviews_and_next_listing()
            original.test_v6_registration_alerts_and_staff_detail()
            original.clients["maya"].put("/api/offers/1/tip",json={"amount":50}).raise_for_status()
            original.clients["devan"].put("/api/offers/1/collection",json={"method":"Cash","total":570}).raise_for_status()
            shutil.copyfile(test_flow.app.DB,source)
        finally:
            original.doCleanups()
        os.environ["FAIRTAXI_BACKEND"]="postgres"
        damaged=Path(folder)/"invalid.sqlite3"
        shutil.copyfile(source,damaged)
        with sqlite3.connect(damaged) as fixture:
            fixture.execute("UPDATE offers SET leg=-1 WHERE id=1")
        try:
            postgres_setup.prepare(source=damaged)
        except psycopg.errors.ForeignKeyViolation:
            pass
        else:
            raise AssertionError("Invalid migration was accepted")
        postgres_setup.prepare(source)
        test_flow.app.init()
        postgres_setup.prepare()
        try:
            postgres_setup.prepare(source)
        except ValueError:
            pass
        else:
            raise AssertionError("Repeated import was accepted")
        # v8 login sessions, completed trips and exact receipts survived the switch.
        state=original.clients["maya"].get("/api/state").json()
        assert state["offers"][0]["collections"][0]["amount"]==570
        assert state["offers"][0]["review"]["taxi_stars"]==4
        assert original.clients["devan"].get("/api/profile").json()["photo"]
        with sqlite3.connect(source) as old, psycopg.connect() as pg:
            pg.execute("SET search_path TO fairtaxi, pg_catalog")
            for table in postgres_setup.GENERATED:
                highest=old.execute(f"SELECT MAX(id) FROM {table}").fetchone()[0]
                seq=pg.execute("SELECT nextval(pg_get_serial_sequence(%s,'id'))",(table,)).fetchone()[0]
                assert seq==highest+1

def main():
    name="fairtaxi_test_"+uuid4().hex
    with psycopg.connect(autocommit=True) as control:
        control.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        try:
            os.environ["PGDATABASE"]=name
            exercise_import()
            suite=unittest.defaultTestLoader.loadTestsFromTestCase(PostgresBookingTests)
            result=unittest.TextTestRunner(verbosity=2).run(suite)
            if not result.wasSuccessful():
                raise SystemExit(1)
        finally:
            control.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))

if __name__=="__main__":
    main()
