"""Initialize an empty pilot or import a v8 SQLite snapshot into a new PostgreSQL schema."""
import argparse
from collections import Counter
from contextlib import closing
import hashlib
from pathlib import Path
import pickle
import sqlite3

from pg_store import connect, LOCK_ID, SCHEMA_VERSION
from storage import database_path

TABLES=("accounts","profiles","settings","logins","login_failures","posts","offers",
        "checkins","tips","reviews","alerts","collections")
GENERATED=("posts","offers","alerts")
SCHEMA=Path(__file__).with_name("postgres_schema.sql")

def fingerprint(row):
    # Encode each scalar independently so object identity cannot change a digest.
    digest=hashlib.sha256()
    for value in row:
        payload=pickle.dumps(value,protocol=4)
        digest.update(len(payload).to_bytes(8,"big"))
        digest.update(payload)
    return digest.digest()

def import_data(pg,source):
    from psycopg import sql
    with closing(sqlite3.connect(source.resolve().as_uri()+"?mode=ro",uri=True)) as old:
        old.execute("BEGIN")
        if old.execute("PRAGMA integrity_check").fetchall()!=[("ok",)]:
            raise ValueError("Source SQLite integrity check failed.")
        tables={r[0] for r in old.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
        if set(TABLES)!=tables:
            raise ValueError("Expected the 12 Fair Taxi v8 tables. Use the v8 database or its verified backup.")
        if not old.execute("SELECT 1 FROM settings WHERE id=1").fetchone():
            raise ValueError("Missing pilot settings in source.")
        for table in TABLES:
            incoming=old.execute(f'SELECT * FROM "{table}"')
            columns=[col[0] for col in incoming.description]
            dest=sql.Identifier(table)
            known=[c.name for c in pg.execute(sql.SQL("SELECT * FROM {} LIMIT 0").format(dest)).description]
            if set(columns)!=set(known):
                raise ValueError("Source columns differ for "+table)
            names=sql.SQL(",").join(map(sql.Identifier,columns))
            insert=sql.SQL("COPY {} ({}) FROM STDIN").format(dest,names)
            expected=Counter()
            with pg.cursor().copy(insert) as stream:
                for row in incoming:
                    expected[fingerprint(row)]+=1
                    stream.write_row(row)
            with pg.cursor(name="verify_import") as cursor:
                cursor.execute(sql.SQL("SELECT {} FROM {}").format(names,dest))
                if Counter(map(fingerprint,cursor))!=expected:
                    raise ValueError("Imported values differ for "+table)
            print(table,sum(expected.values()),"rows verified")
        for table in GENERATED:
            next_id=pg.execute(sql.SQL("SELECT COALESCE(MAX(id),0)+1 FROM {}").format(sql.Identifier(table))).fetchone()[0]
            pg.execute(sql.SQL("ALTER TABLE {} ALTER COLUMN id RESTART WITH {}").format(sql.Identifier(table),sql.Literal(next_id)))

def prepare(source=None,fresh=False,interactive=False):
    with connect() as pg:
        pg.execute("SELECT pg_advisory_xact_lock(%s)",(LOCK_ID,))
        exists,version=pg.execute("SELECT to_regnamespace('fairtaxi'),obj_description(to_regnamespace('fairtaxi'),'pg_namespace')").fetchone()
        if exists:
            if version!=SCHEMA_VERSION or source or fresh:
                raise ValueError("The destination schema already exists. Choose an empty destination for an import.")
            print("Using the existing Fair Taxi PostgreSQL database.")
            return
        if interactive and not source and not fresh:
            default=database_path()
            answer=input(f'First PostgreSQL setup. Enter your SQLite path, press Enter for {default}, or type NEW: ').strip().strip('"')
            fresh=answer.upper()=="NEW"
            if not fresh: source=Path(answer) if answer else default
        if not (source or fresh):
            raise ValueError("Specify --import-from with your v8 database, or --new for a fresh pilot.")
        pg.execute(SCHEMA.read_text(encoding="utf-8"))
        if source: import_data(pg,source)
        from psycopg import sql
        pg.execute(sql.SQL("COMMENT ON SCHEMA fairtaxi IS {}").format(sql.Literal(SCHEMA_VERSION)))
    print("PostgreSQL setup committed.")

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    group=parser.add_mutually_exclusive_group()
    group.add_argument("--new",action="store_true")
    group.add_argument("--import-from",type=Path)
    group.add_argument("--startup",action="store_true")
    args=parser.parse_args()
    prepare(args.import_from,args.new,args.startup)
