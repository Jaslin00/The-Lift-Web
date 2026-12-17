"""Run the PostgreSQL pilot from an operator terminal."""
import getpass
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from datetime import date

import psycopg
from pg_store import connect
from postgres_setup import prepare
from storage import database_path

ROOT=Path(__file__).resolve().parent

def pg_tool(name,major):
    directory=os.environ.get("FAIRTAXI_PG_BIN")
    if directory:
        executable=shutil.which(name,path=directory)
    else:
        default=Path(os.environ.get("ProgramFiles","C:/Program Files"))/"PostgreSQL"/str(major)/"bin"
        executable=shutil.which(name,path=str(default)) or shutil.which(name)
    if not executable:
        raise RuntimeError(f"Set FAIRTAXI_PG_BIN to the PostgreSQL bin folder containing {name}.")
    return executable

def backup(major,identity):
    folder=database_path().parent/"backups"/"postgres"
    folder.mkdir(parents=True,exist_ok=True)
    key=hashlib.sha256(identity.encode()).hexdigest()[:12]
    target=folder/f"fairtaxi-{key}-{date.today().isoformat()}.dump"
    if target.exists():
        return target
    with tempfile.NamedTemporaryFile(dir=folder,delete=False) as file:
        staged=Path(file.name)
    try:
        subprocess.run([pg_tool("pg_dump",major),"--no-password","--format=custom","--schema=fairtaxi",
                        "--file",str(staged)],check=True)
        subprocess.run([pg_tool("pg_restore",major),"--file",os.devnull,str(staged)],check=True)
        os.replace(staged,target)
    finally:
        staged.unlink(missing_ok=True)
    return target

def main():
    os.environ["FAIRTAXI_BACKEND"]="postgres"
    for name,default in (("PGUSER","fairtaxi_app"),("PGDATABASE","fairtaxi"),("PGHOST","127.0.0.1"),("PGPORT","5432")):
        os.environ.setdefault(name,default)
    target=f"{os.environ['PGUSER']}@{os.environ['PGHOST']}:{os.environ['PGPORT']}/{os.environ['PGDATABASE']}"
    print("Fair Taxi PostgreSQL:",target,flush=True)
    try:
        probe=connect()
    except psycopg.OperationalError as error:
        if "no password supplied" not in str(error).lower():
            raise
        os.environ["PGPASSWORD"]=getpass.getpass("PostgreSQL role password: ")
        probe=connect()
    with probe:
        major=probe.info.server_version//10000
    prepare(interactive=True)
    subprocess.run([sys.executable,"setup_accounts.py"],cwd=ROOT,check=True)
    print("Daily PostgreSQL backup:",backup(major,target),flush=True)
    subprocess.run([sys.executable,"-m","uvicorn","app:app","--host","127.0.0.1","--port","8000"],cwd=ROOT,check=True)

if __name__=="__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (ValueError,OSError,RuntimeError,psycopg.Error,subprocess.CalledProcessError) as error:
        sys.exit(f"PostgreSQL startup stopped: {error}")
