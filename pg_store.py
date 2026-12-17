"""PostgreSQL transactions for the local pilot. Connection settings use libpq's PG* environment."""
from contextlib import contextmanager
import os

LOCK_ID = 642018294
SCHEMA_VERSION = "Fair Taxi 8.1"

def using_postgres():
    backend=os.environ.get("FAIRTAXI_BACKEND","postgres").lower()
    if backend not in ("postgres","sqlite"):
        raise ValueError("FAIRTAXI_BACKEND must be postgres or sqlite")
    return backend=="postgres"

def connect():
    import psycopg
    return psycopg.connect(host=os.environ.get("PGHOST","127.0.0.1"),
                           port=os.environ.get("PGPORT","5432"),
                           dbname=os.environ.get("PGDATABASE","fairtaxi"),
                           user=os.environ.get("PGUSER","fairtaxi_app"),
                           connect_timeout=8, application_name="Fair Taxi")

class Record(dict):
    """Support both named and positional fields used by the shared queries."""
    def __getitem__(self,key):
        if isinstance(key,int):
            return tuple(self.values())[key]
        return super().__getitem__(key)

def records(cursor):
    columns=[column.name for column in cursor.description] if cursor.description else []
    return lambda values: Record(zip(columns,values))

class Session:
    def __init__(self,connection):
        self.connection=connection

    def execute(self,sql,params=()):
        # App SQL uses only positional bind markers. Values always go separately.
        return self.connection.execute(sql.replace("?","%s"),params)

@contextmanager
def transaction(readonly=False):
    with connect() as connection:
        connection.row_factory=records
        # v8 decisions span several queries and may update more than one post.
        # Preserve that atomic decision across every client and worker in this pilot.
        if readonly:
            connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        else:
            connection.execute("SELECT pg_advisory_xact_lock(%s)",(LOCK_ID,))
        connection.execute("SET LOCAL search_path TO fairtaxi, pg_catalog")
        yield Session(connection)
